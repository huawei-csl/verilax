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
                     clock period    <p> ps
                     input delay     <d> ps   <n> % of the period, on every non-clock input
                     output delay    <d> ps   <n> % of the period, on every output
                     reference clock ... SOURCE latency is <e> ps (early) to <l> ps (late) ...
  30-interfaces    the clock port, the one `<port>  in  1  rising-edge clock` row; and
                   any block that pairs a row
                     timing          the <port> port is an N-cycle path: setup N, hold N - 1
                   with a row `N   <k> cycles` (fir10ghz's IO-RST-001)
  design.yaml      the top module, for `current_design`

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


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def _delay(row: Row, period: float, clause: str, scope_words: str, scope: str) -> Delay:
    m = re.match(NUM + r"\s*ps\b(.*)$", row.text)
    if not m:
        raise TreeError(f"{clause}: `{row.key}` row does not start with a number of ps: {row.text!r}")
    ps, rest = float(m.group(1)), m.group(2)
    if scope_words not in rest:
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
    return Delay(ps, pct, scope)


def read_spec(design: str, root: Path = REPO_ROOT) -> Spec:
    d = DM.load(design, root, hdl="")
    ndf = root / (d.ndf or f"designs/{design}/ndf")
    clauses = NS.load_clauses(ndf)

    def in_dir(c: NS.Clause, prefix: str) -> bool:
        return f"/ndf/{prefix}" in "/" + c.path

    # ---- the period ------------------------------------------------------
    timing = [(c, r) for c in clauses.values() if in_dir(c, "40-constraints")
              for b in c.blocks for r in rows_of(b) if r.key == "clock period"]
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

    # ---- the clock port --------------------------------------------------
    ports = []
    for c in clauses.values():
        if not in_dir(c, "30-"):
            continue
        for b in c.blocks:
            for line in b.splitlines():
                p = re.match(r"^(\w+)\s+in\s+1\s+rising-edge clock\b", line)
                if p:
                    ports.append((p.group(1), c.id))
    if len({p for p, _ in ports}) != 1:
        raise TreeError(f"{design}: the interface names {len(ports)} rising-edge clock ports "
                        f"({', '.join(f'{p} in {c}' for p, c in ports) or 'none'}); "
                        f"this script needs exactly one")
    top = d.top
    if not top:
        raise TreeError(f"{design}: design.yaml names no rtl.top, so `current_design` has no name")

    spec = Spec(design=design, top=top, clock_port=ports[0][0], clock_from=ports[0][1],
                period_ps=period, period_from=clause.id)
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
    spec.delays_from = clause.id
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
    rel_ndf = f"designs/{spec.design}/ndf"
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
    if spec.input_delay:
        o.append("set non_clock_inputs [all_inputs -no_clocks]")
        o.append(f"set_input_delay  {amount(spec.input_delay)} -clock {io_clock} $non_clock_inputs")
    if spec.output_delay:
        o.append(f"set_output_delay {amount(spec.output_delay)} -clock {io_clock} [all_outputs]")

    for port, n, clause in spec.multicycle:
        o.append("")
        o.append(f"# {clause}: the {port} port is an N-cycle path, N = {n}: setup {n}, hold {n - 1}.")
        o.append(f"set_multicycle_path -setup {n} -from [get_ports {port}]")
        o.append(f"set_multicycle_path -hold {n - 1} -from [get_ports {port}]")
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
    script = TCL_PRELUDE + "\n" + sdc_text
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
                    if w == "-clock":                # a name and a [get_clocks] token alike
                        names = v.split(":", 1)[1].split(",") if v.startswith("clocks:") else [v]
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


def gate(design: str, root: Path = REPO_ROOT) -> Verdict:
    sdc = root / "designs" / design / SDC_REL
    if not sdc.is_file():
        return Verdict(design, "unbound", [f"no designs/{design}/{SDC_REL}"])
    bound = sdc.read_text()
    try:
        generated = render(read_spec(design, root))
    except Unstated as e:
        verdict = "unread" if isinstance(e, Unread) else "unstated"
        return Verdict(design, "error" if MARKER in bound else verdict, [str(e)])
    except TreeError as e:
        return Verdict(design, "error", [str(e)])
    if bound == generated:
        return Verdict(design, "current", ["the bound SDC is the generator's output"])
    cmp = compare(bound, generated)
    timing = cmp.lines("timing")
    notes = [f"design-rule, not compared: {x}" for x in cmp.lines("design-rule")] \
        + [f"meta: {x}" for x in cmp.lines("meta")]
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
