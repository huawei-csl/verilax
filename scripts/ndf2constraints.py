#!/usr/bin/env python3
"""Write a design's SDC from its constraint clauses, and gate it against the bound one.

    scripts/ndf2constraints.py --design <d>             # print the SDC the tree states
    scripts/ndf2constraints.py --design <d> --out DIR   # write DIR/constraint.sdc
    scripts/ndf2constraints.py --design <d> --write     # write the role's path, designs/<d>/pnr/constraint.sdc
    scripts/ndf2constraints.py --gate                   # every design: generated against bound
    scripts/ndf2constraints.py --gate --design <d>      # one design

`ndf2constraints` in `harness.yaml`, the generator of the `constraints` role.
An SDC is a transcription of the constraint clauses, and until this script it
was typed out beside them, so the period ORFS ran against and the period the
tree required were two numbers that could drift apart, and did (`fir`'s
2 ns SDC against a ⟨TBD⟩ clause, the role's `why:`).

WHAT IT READS. Rows of ```` ```text ndf:normative ```` blocks, never prose:

  40-constraints   the one clause whose block has a `clock period` row:
                     clock period    <p> ps [on <port>]
                     input delay     <d> ps   <n> % of the period, on every non-clock input
                                              (or: on every input but the clock port)
                     output delay    <d> ps   <n> % of the period, on every output
                     reference clock ... SOURCE latency is <e> ps (early) to <l> ps (late) ...
                     reference pin   the clock pin of the first edge-triggered register
                     pre-CTS latency <l> ps   (ideal network latency on the block's clock)
                     other clock     <name> on <port>   <p> ps
                     asynchronous groups   every clock its own group
                     false path      from|to|from and to <port>, <port> ...
                     max transition  <t> ps   (a design rule)
                   or, with no `clock period` row, the one clause that quotes the
                   PULP suite's SDC (`origin=pulp-suite#<path> origin-status=verbatim`):
                   BY REFERENCE, the SDC states the period of its first period row
                   and sources the suite's file; `--gate` checks every row of the
                   clause against that file (`suite_findings`)
  30-interfaces    the clock port, the one `<port>  in  1  rising-edge clock` row,
                   unless the `clock period` row names it; and
                   any block that pairs a row
                     timing          the <port> port is an N-cycle path: setup N, hold N - 1
                   with a row `N   <k> cycles` (fir10ghz's IO-RST-001)
  design.yaml      the top module, for `current_design`
  ndf.yaml         a deltas-only tree's source trees: a clause it does not
                   replace is read where it is stated (`with_inherited`)

A clause at `level=tbd`, or a tree with no `clock period` row, states no SDC:
the script says which clause and stops (exit 3). It does not fall back to a
period found in prose, in `design.yaml`'s `clock-ns` or in the hand SDC, since
each of those is the number this generator exists to stop trusting. A row
it cannot read, or a delay whose picoseconds and percentage disagree, is an
error (exit 2), not a guess.

`set clk_period <ps>` keeps its spelling: ORFS scrapes it with a regex for the
synthesis delay target, and `pnr.sh --clock-ns`, `power.sh` and `flow.sh` read or
swap it the same way. A delay the clause states as a share of the period is
written as that share (`[expr $clk_period * $clk_io_pct]`), so a swapped period
moves the I/O budget with it, as the hand SDCs always did.

THE GATE (`--gate`) evaluates both SDCs, the one the tree states and the one
the role binds, in a Tcl interpreter whose SDC commands only record what they
are called with (`get_ports clk` becomes the token `ports:clk`), and compares the
constraints rather than the text: comments, variable names and `expr` spelling do
not matter, and a period, a delay, a latency or an exception does. Clocks are
matched by what they are, a real clock by its source port and a virtual one
by its place among the virtual clocks, so a renamed clock is not a difference.
Commands are sorted into three kinds:

  timing       create_clock, latencies, uncertainties, I/O delays, exceptions,
               clock groups, loads and drives, case analysis, and anything
               this script does not know, which is counted as timing so an
               unknown command cannot pass unnoticed
  design-rule  set_max_fanout, set_max_transition, set_max_capacitance: how the
               layout is built, and moving no path's requirement
  meta         current_design

One verdict per design (`<build>/ndf2constraints/gates.tsv`):

  current    the bound SDC is this generator's output, byte for byte
  stale      the bound SDC says it is generated and is not what the tree states
             now: a clause moved and nobody regenerated (fails the gate)
  agrees     a hand SDC equal to the generated one in every timing constraint;
             design-rule and meta differences are listed, not counted
  differs    a hand SDC that is not: each difference is a finding, a clause the
             tree is missing (a Q-* in that tree) or a hand SDC that drifted
  unstated   the tree states no period (the clause holding it open is named,
             where one is); the hand SDC is all there is
  unread     the tree states a clock in a form this script does not read yet
             (`clk on clk_i  1000 ps`, an SDC transcribed into a block); quoted
  error      the tree states one and the script cannot read it (fails the gate)

Exit status of `--gate`: 1 when any design is `stale` or `error`, else 0.
`differs`, `unstated` and `unread` are findings, and `scripts/tests/test_ndf2constraints.py`
pins which designs hold which, so a change in either direction is a red test.

The interpreter is Python's own Tcl (`tkinter.Tcl()`, no display needed); where
that module is missing, `tclsh` on PATH runs the same prelude. With neither,
`--gate` stops (exit 2) rather than reporting a comparison it did not make.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import design as DM  # noqa: E402
import ndf_surface as NS  # noqa: E402

# The `constraints` role's address (harness.yaml, `derived:designs/<name>/pnr/constraint.sdc`).
SDC_REL = "pnr/constraint.sdc"
MARKER = "# Generated by scripts/ndf2constraints.py"

EXIT_ERROR = 2
EXIT_UNSTATED = 3

NUM = r"(\d+(?:\.\d+)?)"


class Unstated(Exception):
    """The tree states no SDC this script can write."""


class Unread(Unstated):
    """The tree states a clock, in a form this script does not read yet."""


class TreeError(Exception):
    """The tree states one, and a row of it cannot be read."""


# ------------------------------------------------------------------ the tree

@dataclass
class Row:
    key: str
    text: str           # everything after the key, continuation lines joined


def rows_of(block: str) -> list[Row]:
    """A normative block as rows: a line at column 0 opens one, indented lines continue it.

    The key is the text before the first run of two or more spaces, which is how
    every timing block in this repository is laid out (`clock period      250 ps`).
    """
    rows: list[Row] = []
    for line in block.splitlines():
        if not line.strip():
            continue
        if line[0].isspace():
            if rows:
                rows[-1].text = f"{rows[-1].text} {line.strip()}".strip()
            continue
        parts = re.split(r"\s{2,}", line.rstrip(), maxsplit=1)
        rows.append(Row(parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""))
    return rows


@dataclass
class Delay:
    ps: float
    pct: float | None   # the share of the period the clause states, if it states one
    scope: str          # "inputs" or "outputs"
    but_clock_port: bool = False   # inputs: every input but the clock port, by name (not -no_clocks)


@dataclass
class Spec:
    """What the tree states, and the clause each fact came from."""
    design: str
    top: str
    clock_port: str
    period_ps: float
    period_from: str
    input_delay: Delay | None = None
    output_delay: Delay | None = None
    delays_from: str = ""
    ref_latency: tuple[float, float] | None = None   # (early, late) source latency of the I/O reference clock
    multicycle: list[tuple[str, int, str]] = field(default_factory=list)   # (port, N, clause)
    clock_from: str = ""
    reference_pin: bool = False          # delays against the first register's clock pin
    network_latency: float | None = None  # pre-CTS ideal latency on the block's own clock
    other_clocks: list[tuple[str, str, float]] = field(default_factory=list)   # (name, port, period)
    async_groups: bool = False           # every clock its own asynchronous group
    false_paths: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)   # (from|to, ports)
    max_transition: float | None = None
    suite: str = ""                      # by reference: the PULP suite SDC the clause quotes verbatim
    suite_rows: list[Row] = field(default_factory=list)
    tree: str = ""                       # where the clauses are stated, when it is not the design's own


def _tree_of(clause: NS.Clause, design: str) -> str:
    """`designs/<t>/ndf` of an inherited clause; "" for the design's own tree."""
    m = re.search(r"designs/([\w-]+)/ndf/", "/" + clause.path)
    return f"designs/{m.group(1)}/ndf" if m and m.group(1) != design else ""


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _delay(row: Row, period: float, clause: str, scope_words: str, scope: str) -> Delay:
    m = re.match(NUM + r"\s*ps\b(.*)$", row.text)
    if not m:
        raise TreeError(f"{clause}: `{row.key}` row does not start with a number of ps: {row.text!r}")
    ps, rest = float(m.group(1)), m.group(2)
    but_clock = scope == "inputs" and BUT_CLOCK in rest
    if scope_words not in rest and not but_clock:
        raise TreeError(f"{clause}: `{row.key}` applies to {rest.strip()!r}; this script writes "
                        f"only a delay {scope_words!r} — a narrower scope needs the ports named, "
                        f"and that is not a row it reads yet")
    pct = None
    p = re.search(NUM + r"\s*%\s*of the period", rest)
    if p:
        pct = float(p.group(1))
        if abs(period * pct / 100 - ps) > 1e-9 * max(1.0, ps):
            raise TreeError(f"{clause}: `{row.key}` says {_num(ps)} ps and {_num(pct)} % of "
                            f"{_num(period)} ps, which is {_num(period * pct / 100)} ps — the "
                            f"clause disagrees with itself")
    return Delay(ps, pct, scope, but_clock)


# The scope of an input delay that excludes the clock port by name, as the hand
# SDCs of two trees do (`lsearch -not -exact [all_inputs] $clk_port`), rather than
# every input that is not a clock (`all_inputs -no_clocks`).
BUT_CLOCK = "every input but the clock port"
REFERENCE_PIN = "the clock pin of the first edge-triggered register"
SUITE_ORIGIN = "pulp-suite#"


def _ports(text: str, clause: str, key: str) -> tuple[str, ...]:
    """A comma-separated list of port names, and nothing else."""
    ports = tuple(p.strip() for p in re.split(r",\s*", text) if p.strip())
    bad = [p for p in ports if not re.fullmatch(r"\w+", p)]
    if not ports or bad:
        raise TreeError(f"{clause}: `{key}` names {', '.join(map(repr, bad)) or 'no port'}; "
                        f"this script reads a comma-separated list of port names")
    return ports


def _false_path(row: Row, clause: str) -> list[tuple[str, tuple[str, ...]]]:
    """`from a, b`, `to a, b` or `from and to a, b`; a ` -- note` and a `:NN` source line are dropped."""
    text = re.sub(r"\s+--\s.*$", "", row.text)
    text = re.sub(r"\s+:\d+(?:-\d+)?$", "", text).strip()
    m = re.match(r"^(from and to|from|to)\s+(.+)$", text)
    if not m:
        raise TreeError(f"{clause}: `false path` row is not `from|to|from and to <ports>`: {row.text!r}")
    ports = _ports(m.group(2), clause, "false path")
    return [(d, ports) for d in (("from", "to") if m.group(1) == "from and to" else (m.group(1),))]


def _suite_spec(design: str, top: str, clause: NS.Clause) -> Spec:
    """By reference: the clause quotes the PULP suite's SDC verbatim, and the SDC sources it.

    The period is the first row whose value is one (`clk on clk_i   1000 ps`,
    `virtual_clk   1500 ps`, `clk_i, clk_sl_i, clk_reg_i   500 ps each`): it is
    the number ORFS scrapes from the SDC the role binds. Every other row is the
    gate's to check against the suite's file (`suite_findings`), not this
    script's to write: the suite's file is the constraint, and the clause and
    the generated SDC both point at it.
    """
    rows = [r for b in clause.blocks for r in rows_of(b)]
    periods = [(r, re.match(NUM + r"\s*ps\b", r.text)) for r in rows]
    periods = [(r, m) for r, m in periods if m]
    if not periods:
        raise TreeError(f"{clause.id}: quotes the PULP suite's SDC and states no period row")
    origin = clause.meta.get("origin", "")
    suite = origin.split(",")[0][len(SUITE_ORIGIN):]
    return Spec(design=design, top=top, clock_port="", period_ps=float(periods[0][1].group(1)),
                period_from=clause.id, clock_from=clause.id, delays_from=clause.id,
                suite=suite, suite_rows=rows)


def source_trees(ndf: Path) -> list[Path]:
    """The trees a deltas-only tree's `ndf.yaml` lists under `sources:` as paths."""
    manifest = ndf / "ndf.yaml"
    if not manifest.is_file():
        return []
    out = []
    for m in re.finditer(r"^\s*-\s*(\S+)", manifest.read_text(errors="replace"), re.M):
        tree = (ndf / m.group(1)).resolve()
        if m.group(1).startswith(".") and (tree / "ndf.yaml").is_file() and tree != ndf.resolve():
            out.append(tree)
    return out


def with_inherited(ndf: Path) -> dict[str, NS.Clause]:
    """The tree's clauses, over every clause it inherits unchanged.

    A deltas-only tree (mempool-pulp's: "every clause this tree does not replace"
    from the tree its `ndf.yaml` lists) states only what it changes. A clause it
    does not replace is read where it is stated, never copied (as `ir-limit:`
    reads one, `scripts/design.py`): an own clause replaces the inherited one of
    the same ID, or the one its `tracks=ndf://<project>/<ID>` names.
    """
    own = NS.load_clauses(ndf)
    merged: dict[str, NS.Clause] = {}
    for tree in source_trees(ndf):
        merged.update(NS.load_clauses(tree))
    for c in own.values():
        tracked = re.match(r"ndf://[\w-]+/(\S+)", c.meta.get("tracks", ""))
        if tracked:
            merged.pop(tracked.group(1), None)
    merged.update(own)
    return merged


def read_spec(design: str, root: Path = REPO_ROOT) -> Spec:
    d = DM.load(design, root, hdl="")
    ndf = root / (d.ndf or f"designs/{design}/ndf")
    clauses = with_inherited(ndf)

    def in_dir(c: NS.Clause, prefix: str) -> bool:
        return f"/ndf/{prefix}" in "/" + c.path

    # ---- the period ------------------------------------------------------
    timing = [(c, r) for c in clauses.values() if in_dir(c, "40-constraints")
              for b in c.blocks for r in rows_of(b) if r.key == "clock period"]
    suite = [c for c in clauses.values() if in_dir(c, "40-constraints")
             and c.meta.get("origin", "").startswith(SUITE_ORIGIN)
             and c.meta.get("origin-status") == "verbatim" and c.blocks]
    if not timing and suite:
        if len(suite) > 1:
            raise TreeError(f"{design}: {len(suite)} clauses quote the PULP suite's SDC "
                            f"({', '.join(c.id for c in suite)}) — which one is the design's?")
        if not d.top:
            raise TreeError(f"{design}: design.yaml names no rtl.top")
        return _suite_spec(design, d.top, suite[0])
    if not timing:
        # A clock stated another way (`clk on clk_i  1000 ps`, an SDC transcribed
        # into a block) is not "unstated": say so, and quote it.
        for c in clauses.values():
            if not in_dir(c, "40-constraints"):
                continue
            for b in c.blocks:
                for line in b.splitlines():
                    if re.search(r"create_clock|\b\w*(clk|clock)\w*\b.*\b\d+(\.\d+)?\s*ps\b", line, re.I):
                        raise Unread(f"{design}: {c.id} states a clock as {line.strip()!r}, a form "
                                     f"this script does not read (it reads a `clock period` row)")
        # Name the clause that holds the period open, so the finding has an owner.
        tbd = [c for c in clauses.values() if in_dir(c, "40-constraints")
               and c.meta.get("kind") == "constraint"
               and (c.meta.get("level") == "tbd"
                    or ("⟨TBD" in c.body and re.search(r"frequency|period", c.body)))]
        named = ", ".join(f"{c.id} ({'level=tbd' if c.meta.get('level') == 'tbd' else '⟨TBD⟩'})"
                          for c in tbd)
        raise Unstated(f"{design}: no ndf:normative `clock period` row in 40-constraints"
                       + (f"; {named}" if named else ""))
    if len({c.id for c, _ in timing}) > 1 or len(timing) > 1:
        raise TreeError(f"{design}: {len(timing)} `clock period` rows "
                        f"({', '.join(c.id for c, _ in timing)}) — which one is the target?")
    clause, row = timing[0]
    if clause.meta.get("level") == "tbd":
        raise Unstated(f"{design}: {clause.id} states a period at level=tbd")
    m = re.match(NUM + r"\s*ps\b", row.text)
    if not m:
        raise TreeError(f"{clause.id}: `clock period` row does not start with a number of ps: {row.text!r}")
    period = float(m.group(1))
    # `clock period   500 ps   on io_clock`: the row may name its port, which a
    # tree with no `rising-edge clock` interface row has to.
    on = re.match(NUM + r"\s*ps\s+on\s+(\w+)\b", row.text)

    # ---- the clock port --------------------------------------------------
    ports = [(on.group(2), clause.id)] if on else []
    for c in clauses.values():
        if not in_dir(c, "30-"):
            continue
        for b in c.blocks:
            for line in b.splitlines():
                p = re.match(r"^(\w+)\s+in\s+1\s+rising-edge clock\b", line)
                if p:
                    ports.append((p.group(1), c.id))
    if len({p for p, _ in ports}) != 1:
        raise TreeError(f"{design}: the tree names {len(ports)} clock ports "
                        f"({', '.join(f'{p} in {c}' for p, c in ports) or 'none'}): a "
                        f"`rising-edge clock` interface row or `clock period <p> ps on <port>`, "
                        f"and this script needs exactly one")
    top = d.top
    if not top:
        raise TreeError(f"{design}: design.yaml names no rtl.top, so `current_design` has no name")

    spec = Spec(design=design, top=top, clock_port=ports[0][0], clock_from=ports[0][1],
                period_ps=period, period_from=clause.id, tree=_tree_of(clause, design))
    for b in clause.blocks:
        for r in rows_of(b):
            if r.key == "input delay":
                spec.input_delay = _delay(r, period, clause.id, "every non-clock input", "inputs")
            elif r.key == "output delay":
                spec.output_delay = _delay(r, period, clause.id, "every output", "outputs")
            elif r.key == "reference clock":
                lat = re.search(r"SOURCE latency is " + NUM + r"\s*ps \(early\) to " + NUM
                                + r"\s*ps \(late\)", r.text)
                if not lat:
                    raise TreeError(f"{clause.id}: `reference clock` row states no "
                                    f"`SOURCE latency is <e> ps (early) to <l> ps (late)`")
                spec.ref_latency = (float(lat.group(1)), float(lat.group(2)))
            elif r.key == "reference pin":
                if REFERENCE_PIN not in r.text:
                    raise TreeError(f"{clause.id}: `reference pin` row is not {REFERENCE_PIN!r}")
                spec.reference_pin = True
            elif r.key in ("pre-CTS latency", "max transition"):
                v = re.match(NUM + r"\s*ps\b", r.text)
                if not v:
                    raise TreeError(f"{clause.id}: `{r.key}` row does not start with a number of ps")
                if r.key == "pre-CTS latency":
                    spec.network_latency = float(v.group(1))
                else:
                    spec.max_transition = float(v.group(1))
            elif r.key == "other clock":
                oc = re.match(r"^(\w+)\s+on\s+(\w+)\s+" + NUM + r"\s*ps\b", r.text)
                if not oc:
                    raise TreeError(f"{clause.id}: `other clock` row is not "
                                    f"`<name> on <port>  <p> ps`: {r.text!r}")
                spec.other_clocks.append((oc.group(1), oc.group(2), float(oc.group(3))))
            elif r.key == "asynchronous groups":
                if not r.text.startswith("every clock its own group"):
                    raise TreeError(f"{clause.id}: `asynchronous groups` reads only "
                                    f"`every clock its own group`: {r.text!r}")
                spec.async_groups = True
            elif r.key == "false path":
                spec.false_paths.extend(_false_path(r, clause.id))
    spec.delays_from = clause.id
    if spec.reference_pin and not (spec.input_delay or spec.output_delay):
        raise TreeError(f"{clause.id}: a reference pin for I/O delays the clause does not state")
    if spec.async_groups and not spec.other_clocks:
        raise TreeError(f"{clause.id}: asynchronous groups with one clock")
    if spec.ref_latency and not (spec.input_delay or spec.output_delay):
        raise TreeError(f"{clause.id}: a reference clock for I/O delays the clause does not state")

    # ---- multicycle ports ------------------------------------------------
    for c in clauses.values():
        for b in c.blocks:
            rs = rows_of(b)
            for r in rs:
                if r.key != "timing":
                    continue
                mc = re.search(r"the (\w+) port is an N-cycle path: setup N, hold N - 1", r.text)
                if not mc:
                    continue
                n = [x for x in rs if x.key == "N"]
                nn = re.match(r"(\d+)\s*cycles?\b", n[0].text) if n else None
                if not nn:
                    raise TreeError(f"{c.id}: an N-cycle path with no `N  <k> cycles` row beside it")
                spec.multicycle.append((mc.group(1), int(nn.group(1)), c.id))
    spec.multicycle.sort()
    return spec


# ------------------------------------------------------------------ the SDC

def render(spec: Spec) -> str:
    """The SDC, deterministic: the same tree gives the same bytes."""
    if spec.suite:
        return render_suite(spec)
    rel_ndf = spec.tree or f"designs/{spec.design}/ndf"
    used = sorted({spec.period_from, spec.delays_from, spec.clock_from}
                  | {c for _, _, c in spec.multicycle})
    o = []
    o.append(f"{MARKER} from {rel_ndf} ({', '.join(used)}).")
    o.append("# Do not edit: change the clause, then regenerate with")
    o.append(f"#   scripts/ndf2constraints.py --design {spec.design} --write")
    o.append(f"# `ndf2constraints.py --gate --design {spec.design}` fails while this file and the")
    o.append("# tree disagree. The clause carries the history of every number below.")
    o.append("#")
    o.append("# `set clk_period <ps>` spelling matters: ORFS scrapes it with a regex to derive")
    o.append("# the synthesis delay target (flow/scripts/variables.mk).")
    o.append("")
    o.append(f"current_design {spec.top}")
    o.append("")
    o.append(f"# {spec.period_from}: clock period {_num(spec.period_ps)} ps; "
             f"{spec.clock_from}: the clock port.")
    o.append("set clk_name        core_clock")
    o.append(f"set clk_port_name   {spec.clock_port}")
    o.append(f"set clk_period      {_num(spec.period_ps)}")
    shares = sorted({x.pct for x in (spec.input_delay, spec.output_delay) if x and x.pct is not None})
    if len(shares) == 1:
        o.append(f"set clk_io_pct      {_num(shares[0] / 100)}")
    o.append("")
    o.append("set clk_port [get_ports $clk_port_name]")
    o.append("create_clock -name $clk_name -period $clk_period $clk_port")
    if spec.network_latency is not None:
        o.append("")
        o.append(f"# {spec.period_from}: pre-CTS latency {_num(spec.network_latency)} ps on the block's "
                 "own clock: ideal NETWORK")
        o.append("# latency, which OpenSTA replaces with the tree's arrival once the clock is propagated.")
        o.append(f"set_clock_latency {_num(spec.network_latency)} [get_clocks $clk_name]")
    if spec.other_clocks:
        o.append("")
        o.append(f"# {spec.period_from}: the other clocks, each on its own port.")
        for name, port, p in spec.other_clocks:
            o.append(f"create_clock -name {name} -period {_num(p)} [get_ports {port}]")
    if spec.async_groups:
        o.append("set_clock_groups -asynchronous -group $clk_name "
                 + " ".join(f"-group {name}" for name, _, _ in spec.other_clocks))

    io_clock = "$clk_name"
    if spec.ref_latency:
        early, late = spec.ref_latency
        o.append("")
        o.append(f"# {spec.delays_from}: the I/O delays are measured from a clock of the same period")
        o.append(f"# whose SOURCE latency is {_num(early)} ps (early) to {_num(late)} ps (late). Source")
        o.append("# latency, because it survives set_propagated_clock and network latency does not.")
        o.append("set io_clk_name      core_clock_io")
        o.append(f"set io_lat_early     {_num(early)}")
        o.append(f"set io_lat_late      {_num(late)}")
        o.append("create_clock -name $io_clk_name -period $clk_period")
        o.append("set_clock_latency -source -early $io_lat_early [get_clocks $io_clk_name]")
        o.append("set_clock_latency -source -late  $io_lat_late  [get_clocks $io_clk_name]")
        io_clock = "$io_clk_name"

    def amount(x: Delay) -> str:
        if x.pct is not None and len(shares) == 1:
            return "[expr $clk_period * $clk_io_pct]"
        if x.pct is not None:
            return f"[expr $clk_period * {_num(x.pct / 100)}]"
        return _num(x.ps)

    if spec.input_delay or spec.output_delay:
        o.append("")
        o.append(f"# {spec.delays_from}: "
                 + "; ".join(f"{k} delay {_num(x.ps)} ps"
                             + (f" ({_num(x.pct)} % of the period)" if x.pct is not None else "")
                             for k, x in (("input", spec.input_delay), ("output", spec.output_delay)) if x)
                 + ".")
    ref = ""
    if spec.reference_pin:
        o.append(f"# measured from {REFERENCE_PIN}.")
        o.append("set neighbour [lindex [get_pins -of_objects [all_registers -edge_triggered] "
                 "-filter \"is_clock==1\"] 0]")
        ref = " -reference_pin $neighbour"
    if spec.input_delay:
        if spec.input_delay.but_clock_port:
            o.append("set non_clock_inputs [lsearch -inline -all -not -exact [all_inputs] $clk_port]")
        else:
            o.append("set non_clock_inputs [all_inputs -no_clocks]")
        o.append(f"set_input_delay  {amount(spec.input_delay)} -clock {io_clock}{ref} $non_clock_inputs")
    if spec.output_delay:
        o.append(f"set_output_delay {amount(spec.output_delay)} -clock {io_clock}{ref} [all_outputs]")

    if spec.false_paths:
        o.append("")
        o.append(f"# {spec.delays_from}: false paths.")
        for direction, ports in spec.false_paths:
            names = ports[0] if len(ports) == 1 else "{" + " ".join(ports) + "}"
            o.append(f"set_false_path -{direction} [get_ports {names}]")

    if spec.max_transition is not None:
        o.append("")
        o.append(f"# {spec.delays_from}: a design rule, not a path requirement.")
        o.append(f"set_max_transition {_num(spec.max_transition)} [current_design]")

    for port, n, clause in spec.multicycle:
        o.append("")
        o.append(f"# {clause}: the {port} port is an N-cycle path, N = {n}: setup {n}, hold {n - 1}.")
        o.append(f"set_multicycle_path -setup {n} -from [get_ports {port}]")
        o.append(f"set_multicycle_path -hold {n - 1} -from [get_ports {port}]")
    return "\n".join(o) + "\n"


def render_suite(spec: Spec) -> str:
    """By reference: the period ORFS scrapes, then the suite's own file, sourced."""
    o = [f"{MARKER} from designs/{spec.design}/ndf ({spec.period_from}).",
         "# Do not edit: change the clause, then regenerate with",
         f"#   scripts/ndf2constraints.py --design {spec.design} --write",
         "#",
         f"# {spec.period_from} quotes the PULP suite's own ASAP7 constraints verbatim",
         f"# ({SUITE_ORIGIN}{spec.suite}), so this file sources that one rather",
         "# than copying it: pnr/config.mk exports PULP_SUITE_SDC as its path",
         f"# (`hdl/scripts/pulp-suite.sh sdc {spec.design}`). `--gate` checks the clause's rows",
         "# against it. The period is stated here as well because ORFS scrapes",
         "# `set clk_period` out of THIS file, and pnr.sh reports against it.",
         f"set clk_period {_num(spec.period_ps)}",
         "source $::env(PULP_SUITE_SDC)"]
    return "\n".join(o) + "\n"


# ------------------------------------------------------------------ the gate

# Every command an SDC calls is recorded rather than run. Object queries return
# tokens, so `[get_ports {a b}]` and `[all_inputs -no_clocks]` compare as written.
TCL_PRELUDE = r"""
set ::__rec {}
proc __tok {kind argv} {
    set names {}
    foreach a $argv {
        if {[string match -* $a]} continue
        foreach n $a { lappend names $n }
    }
    return "$kind:[join [lsort -unique $names] ,]"
}
proc __flags {argv} {
    set f {}
    foreach a $argv { if {[string match -* $a]} { lappend f $a } }
    return [join [lsort $f] ""]
}
proc get_ports  {args} { return [__tok ports  $args] }
proc get_pins   {args} { return [__tok pins   $args] }
proc get_nets   {args} { return [__tok nets   $args] }
proc get_cells  {args} { return [__tok cells  $args] }
proc get_clocks {args} { return [__tok clocks $args] }
proc all_inputs   {args} { return "all_inputs[__flags $args]" }
proc all_outputs  {args} { return "all_outputs[__flags $args]" }
proc all_clocks   {args} { return "all_clocks" }
proc all_registers {args} { return "all_registers[__flags $args]" }
proc current_design {args} {
    if {[llength $args]} { lappend ::__rec [list current_design {*}$args] }
    return "design"
}
proc unknown {args} { lappend ::__rec $args; return "" }
# A shim that sources another SDC (`source $::env(PULP_SUITE_SDC)`) is recorded as
# that, by the variable's name, so the host's path is not a difference.
rename source __source
proc source {args} { lappend ::__rec [list source {*}$args]; return "" }
array set ::__env {}
trace add variable ::__env read {apply {{n i op} {
    if {![info exists ::__env($i)]} { set ::__env($i) "env:$i" }
}}}
"""
# What ORFS scrapes for ABC's delay target and pnr.sh reports against: the
# `clk_period` variable as the script left it, a timing fact of its own.
TCL_EPILOGUE = r"""
if {[info exists ::clk_period]} { lappend ::__rec [list clk_period $::clk_period] }
"""

DESIGN_RULE = {"set_max_fanout", "set_max_transition", "set_max_capacitance"}
META = {"current_design"}
# Flags that take the next word as their value; every other flag is a switch.
VALUED = {"-name", "-period", "-waveform", "-clock", "-reference_pin", "-from", "-to",
          "-through", "-rise_from", "-fall_from", "-rise_to", "-fall_to", "-rise_through",
          "-fall_through", "-group", "-lib_cell", "-pin", "-library", "-from_pin",
          "-to_pin", "-source", "-divide_by", "-multiply_by", "-master_clock", "-edges",
          "-edge_shift", "-comment"}
# ...except where a command uses one of those names as a switch.
SWITCH_IN = {"set_clock_latency": {"-source"}}
NUMERIC = re.compile(r"^-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$")


class NoTcl(Exception):
    pass


def tcl_records(sdc_text: str) -> list[list[str]]:
    """Run an SDC under the recording prelude; every command it called, its words evaluated."""
    body = re.sub(r"\$(?:::)?env\(", "$::__env(", sdc_text)
    script = TCL_PRELUDE + "\n" + body + "\n" + TCL_EPILOGUE
    try:
        import tkinter  # noqa: PLC0415
        interp = tkinter.Tcl()
        interp.eval(script)
        n = int(interp.eval("llength $::__rec"))
        return [list(interp.splitlist(interp.eval(f"lindex $::__rec {i}"))) for i in range(n)]
    except ImportError:
        pass
    tclsh = shutil.which("tclsh")
    if not tclsh:
        raise NoTcl("neither Python's tkinter nor a tclsh is available to evaluate an SDC")
    dump = script + r"""
foreach r $::__rec {
    set out {}
    foreach w $r { lappend out [string map {\\ \\\\ \" \\\" \n \\n \t \\t} $w] }
    puts "\[\"[join $out {", "}]\"\]"
}
"""
    done = subprocess.run([tclsh], input=dump, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"tclsh: {done.stderr.strip()[-400:]}")
    return [json.loads(line) for line in done.stdout.splitlines() if line.strip()]


def _numeric(word: str) -> str:
    return f"{float(word):.6g}" if NUMERIC.match(word) else word


@dataclass(frozen=True)
class Constraint:
    kind: str           # timing, design-rule, meta
    key: str            # the command and every word that is not its value
    value: str          # the numeric positional, or "" for commands without one

    def __str__(self) -> str:
        return f"{self.key} = {self.value}" if self.value else self.key


def canonical(records: list[list[str]]) -> list[Constraint]:
    """Records as comparable constraints, clocks renamed by what they are."""
    # Clocks first: a real clock is its source, a virtual one its order.
    rename: dict[str, str] = {}
    virtual = 0
    for r in records:
        if r and r[0] == "create_clock":
            words, name, sources = r[1:], "", []
            i = 0
            while i < len(words):
                w = words[i]
                if w == "-name":
                    name = words[i + 1]
                    i += 2
                    continue
                if w in VALUED:
                    i += 2
                    continue
                if not w.startswith("-") or NUMERIC.match(w):
                    sources.append(w)
                i += 1
            ident = f"clock[{','.join(sorted(sources))}]" if sources else f"virtual-clock#{virtual}"
            if not sources:
                virtual += 1
            for s in sources:
                for port in s.split(":", 1)[-1].split(","):
                    rename.setdefault(port, ident)   # an unnamed clock is named after its port
            if name:
                rename[name] = ident

    def clocks(word: str) -> str:
        if word.startswith("clocks:"):
            names = word.split(":", 1)[1].split(",")
            return "clocks:" + ",".join(sorted(rename.get(n, n) for n in names))
        return word

    out = []
    for r in records:
        if not r:
            continue
        cmd, words = r[0], r[1:]
        switches_here = SWITCH_IN.get(cmd, set())
        flags: list[str] = []
        positional: list[str] = []
        i = 0
        while i < len(words):
            w = words[i]
            if w.startswith("-") and not NUMERIC.match(w):
                if w in VALUED and w not in switches_here and i + 1 < len(words):
                    v = words[i + 1]
                    if w in ("-name",) and cmd == "create_clock":
                        i += 2
                        continue                     # the name is not a timing fact
                    if w in ("-clock", "-group"):    # a name and a [get_clocks] token alike
                        names = (v.split(":", 1)[1].split(",") if v.startswith("clocks:")
                                 else v.split())
                        v = ",".join(sorted(rename.get(n, n) for n in names))
                    flags.append(f"{w} {_numeric(clocks(v))}")
                    i += 2
                    continue
                flags.append(w)
                i += 1
                continue
            positional.append(w)
            i += 1
        value = ""
        if cmd == "create_clock":
            positional = [f"clock={rename.get(positional[0].split(':', 1)[-1].split(',')[0], '')}"
                          ] if positional else [f"clock=virtual"]
        elif positional and NUMERIC.match(positional[0]):
            value = _numeric(positional.pop(0))
        positional = [clocks(p) for p in positional]
        kind = "meta" if cmd in META else "design-rule" if cmd in DESIGN_RULE else "timing"
        key = " ".join([cmd] + sorted(flags) + positional)
        out.append(Constraint(kind, key, value))
    return sorted(set(out), key=lambda c: (c.kind, c.key, c.value))


@dataclass
class Comparison:
    only_bound: list[Constraint]
    only_generated: list[Constraint]

    def of(self, kind: str) -> tuple[list[Constraint], list[Constraint]]:
        return ([c for c in self.only_bound if c.kind == kind],
                [c for c in self.only_generated if c.kind == kind])

    def lines(self, kind: str) -> list[str]:
        bound, gen = self.of(kind)
        keys = sorted({c.key for c in bound} | {c.key for c in gen})
        out = []
        for k in keys:
            b = [c for c in bound if c.key == k]
            g = [c for c in gen if c.key == k]
            if b and g:
                out.append(f"{k}: bound {', '.join(c.value for c in b)}, "
                           f"tree {', '.join(c.value for c in g)}")
            elif b:
                out.append(f"only in the bound SDC: {b[0]}")
            else:
                out.append(f"only in the tree's: {g[0]}")
        return out


def compare(bound_sdc: str, generated_sdc: str) -> Comparison:
    b = set(canonical(tcl_records(bound_sdc)))
    g = set(canonical(tcl_records(generated_sdc)))
    order = lambda c: (c.kind, c.key, c.value)  # noqa: E731
    return Comparison(sorted(b - g, key=order), sorted(g - b, key=order))


@dataclass
class Verdict:
    design: str
    verdict: str
    detail: list[str]

    @property
    def fails(self) -> bool:
        return self.verdict in ("stale", "error")


def suite_sdc(design: str, root: Path = REPO_ROOT) -> Path | None:
    """The fetched PULP suite SDC `pnr/config.mk` exports, or None where it is not fetched."""
    done = subprocess.run(["bash", str(root / "hdl" / "scripts" / "pulp-suite.sh"), "sdc", design],
                          capture_output=True, text=True)
    path = Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None
    return path if path and path.is_file() else None


def _opts(words: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """A record's valued flags and its positionals (switches dropped)."""
    flags: dict[str, list[str]] = {}
    pos: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        if w.startswith("-") and not NUMERIC.match(w):
            if w in VALUED and i + 1 < len(words):
                flags.setdefault(w, []).append(words[i + 1])
                i += 2
                continue
            i += 1
            continue
        pos.append(w)
        i += 1
    return flags, pos


def _names(token: str) -> set[str]:
    return set(token.split(":", 1)[1].split(",")) if ":" in token else set(token.split())


def suite_findings(rows: list[Row], clause: str, records: list[list[str]]) -> tuple[list[str], list[str]]:
    """Each row of a by-reference clause against the suite SDC's records: (mismatches, notes).

    A row is checked where it names what it constrains (a port, a clock, a cell,
    a value); a row that scopes itself in prose (`the memory, APU, interrupt …
    inputs`) has its number checked and its scope noted as unchecked. A row of a
    kind this function does not know is noted, never passed.
    """
    by: dict[str, list[tuple[dict[str, list[str]], list[str]]]] = {}
    for r in records:
        if r:
            by.setdefault(r[0], []).append(_opts(r[1:]))
    bad: list[str] = []
    notes: list[str] = []

    def num(x: str) -> float | None:
        return float(x) if NUMERIC.match(x) else None

    def values(cmd: str) -> set[float]:
        return {num(p[0]) for _, p in by.get(cmd, []) if p and num(p[0]) is not None}

    def miss(row: Row, why: str) -> None:
        bad.append(f"{clause} `{row.key}  {row.text}`: {why}")

    clocks = by.get("create_clock", [])
    for row in rows:
        k, t = row.key, row.text
        n = re.match(NUM + r"\s*ps\b", t)
        if k in ("input delay", "output delay", "input and output delay") and n:
            want = float(n.group(1))
            cmds = {"input delay": ["set_input_delay"], "output delay": ["set_output_delay"],
                    "input and output delay": ["set_input_delay", "set_output_delay"]}[k]
            got = set().union(*(values(c) for c in cmds))
            if got != {want}:
                miss(row, f"the suite's {'/'.join(cmds)} {sorted(got) or 'none'}")
            if "every output" in t and not any("all_outputs" in p for _, p in by.get("set_output_delay", [])):
                miss(row, "the suite delays no `all_outputs`")
            elif "every output" not in t:
                notes.append(f"{clause} `{k}`: the value checked, its scope ({t[n.end():].strip(' ,')!r}) is prose")
        elif n and k not in ("input delay", "output delay"):
            want = float(n.group(1))
            if " on " in k:
                name, port = (x.strip() for x in k.split(" on ", 1))
                ok = any(f.get("-name") == [name] and any(port in _names(x) for x in p)
                         and f.get("-period") and float(f["-period"][0]) == want for f, p in clocks)
            else:
                names = [x.strip() for x in k.split(",")]
                ok = all(any((any(nm in _names(x) for x in p) or (not p and f.get("-name") == [nm]))
                             and f.get("-period") and float(f["-period"][0]) == want
                             for f, p in clocks) for nm in names)
            if not ok:
                miss(row, "no create_clock of that period on that port or name")
        elif (g := re.match(r"generated from (\w+), divided by (\d+)", t)):
            ok = any(any(k in _names(x) for x in p) and g.group(1) in _names((f.get("-source") or [""])[0])
                     and f.get("-divide_by") == [g.group(2)] for f, p in by.get("create_generated_clock", []))
            if not ok:
                miss(row, "no create_generated_clock of that source and divisor")
        elif k in ("input driving cell", "output load", "driving cell / load"):
            parts = [x.strip() for x in t.split("/")] if "/" in k else [t.strip()]
            cell = parts[0] if k != "output load" else None
            load = parts[-1] if k != "input driving cell" else None
            if cell and not any(f.get("-lib_cell") == [cell] for f, _ in by.get("set_driving_cell", [])):
                miss(row, f"the suite drives with {[f.get('-lib_cell') for f, _ in by.get('set_driving_cell', [])]}")
            if load and values("set_load") != {float(load)}:
                miss(row, f"the suite's set_load {sorted(values('set_load'))}")
        elif k == "case analysis":
            for port, v in re.findall(r"(\w+)\s*=\s*(\d)", t):
                if not any(p and p[0] == v and any(port in _names(x) for x in p[1:])
                           for _, p in by.get("set_case_analysis", [])):
                    miss(row, f"no set_case_analysis {v} on {port}")
        elif k in ("false path", "false paths"):
            froms = set().union(*(_names(x) for f, _ in by.get("set_false_path", [])
                                  for x in f.get("-from", [])))
            words = [w.strip() for w in re.split(r",|\band\b", re.sub(r"^from\s+", "", t))]
            named = [w for w in words if re.fullmatch(r"\w+", w)]
            prose = [w for w in words if w and not re.fullmatch(r"\w+", w)]
            for w in named:
                if w not in froms:
                    miss(row, f"{w} is not a false-path start in the suite")
            if prose:
                notes.append(f"{clause} `{k}`: {', '.join(map(repr, prose))} is prose, not checked")
        elif k == "asynchronous groups":
            want = len(re.findall(r"\{[^}]*\}", t))
            ok = any(f.get("-group") and len(f["-group"]) == want for f, _ in by.get("set_clock_groups", []))
            if not ok:
                miss(row, f"no set_clock_groups of {want} groups")
        else:
            notes.append(f"{clause} `{k}`: a row this gate does not check")
    return bad, notes


def gate(design: str, root: Path = REPO_ROOT) -> Verdict:
    sdc = root / "designs" / design / SDC_REL
    if not sdc.is_file():
        return Verdict(design, "unbound", [f"no designs/{design}/{SDC_REL}"])
    bound = sdc.read_text()
    try:
        spec = read_spec(design, root)
        generated = render(spec)
    except Unstated as e:
        verdict = "unread" if isinstance(e, Unread) else "unstated"
        return Verdict(design, "error" if MARKER in bound else verdict, [str(e)])
    except TreeError as e:
        return Verdict(design, "error", [str(e)])
    # By reference, the clause's rows are held to the suite's file as well: the
    # SDC the role binds only sources it, so the comparison below sees the shim.
    suite_bad: list[str] = []
    suite_notes: list[str] = []
    if spec.suite:
        path = suite_sdc(design, root)
        if path is None:
            suite_notes = [f"the PULP suite is not fetched here: {spec.period_from}'s rows "
                           f"were not checked against {SUITE_ORIGIN}{spec.suite}"]
        else:
            suite_bad, suite_notes = suite_findings(spec.suite_rows, spec.period_from,
                                                    tcl_records(path.read_text()))
            suite_notes.append(f"{spec.period_from}'s rows checked against {SUITE_ORIGIN}{spec.suite}")
    if bound == generated:
        return Verdict(design, "differs" if suite_bad else "current",
                       ["the bound SDC is the generator's output"] + suite_bad + suite_notes)
    cmp = compare(bound, generated)
    timing = cmp.lines("timing") + suite_bad
    notes = [f"design-rule, not compared: {x}" for x in cmp.lines("design-rule")] \
        + [f"meta: {x}" for x in cmp.lines("meta")] + suite_notes
    if MARKER in bound:
        return Verdict(design, "stale", ["generated, and not what the tree states now"]
                       + timing + notes)
    return Verdict(design, "differs" if timing else "agrees", timing + notes)


def write_evidence(v: Verdict, root: Path = REPO_ROOT) -> Path | None:
    try:
        d = DM.load(v.design, root, hdl="")
    except SystemExit:
        return None
    build = Path(d.build) if Path(d.build).is_absolute() else root / d.build
    out = build / "ndf2constraints"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "gates.tsv"
    path.write_text("design\tverdict\tdetail\n"
                    + "".join(f"{v.design}\t{v.verdict}\t{line}\n" for line in (v.detail or [""])))
    return path


def designs_with_sdc(root: Path = REPO_ROOT) -> list[str]:
    return [n for n in DM.known_designs(root) if (root / "designs" / n / SDC_REL).is_file()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--design", action="append", help="repeatable; --gate defaults to every design with an SDC")
    ap.add_argument("--out", type=Path, help="write <out>/constraint.sdc")
    ap.add_argument("--write", action="store_true", help=f"write designs/<d>/{SDC_REL}")
    ap.add_argument("--gate", action="store_true", help="compare the generated SDC with the bound one")
    ap.add_argument("--no-evidence", action="store_true", help="--gate without writing gates.tsv")
    args = ap.parse_args(argv)

    if args.gate:
        names = args.design or designs_with_sdc()
        try:
            verdicts = [gate(n) for n in names]
        except NoTcl as e:
            print(f"ndf2constraints: {e}; no comparison was made", file=sys.stderr)
            return EXIT_ERROR
        width = max(len(n) for n in names)
        for v in verdicts:
            print(f"{v.design:<{width}}  {v.verdict}")
            for line in v.detail:
                print(f"{'':<{width}}    {line}")
            if not args.no_evidence:
                write_evidence(v)
        return 1 if any(v.fails for v in verdicts) else 0

    if not args.design or len(args.design) != 1:
        ap.error("--design <d>, once, unless --gate")
    design = args.design[0]
    try:
        text = render(read_spec(design))
    except Unstated as e:
        print(f"ndf2constraints: {e} — the tree states no SDC to write", file=sys.stderr)
        return EXIT_UNSTATED
    except TreeError as e:
        print(f"ndf2constraints: {e}", file=sys.stderr)
        return EXIT_ERROR
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "constraint.sdc").write_text(text)
    if args.write:
        (REPO_ROOT / "designs" / design / SDC_REL).write_text(text)
    if not args.out and not args.write:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
