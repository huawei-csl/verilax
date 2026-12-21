#!/usr/bin/env python3
"""Drive a compute design's NDF to its program corpus, agentically, until a gate says it is done.

    scripts/ndf2programs.py --design rv32i              # write the corpus, round by round
    scripts/ndf2programs.py --design rv32i --gate-only  # just run the gate and report
    scripts/ndf2programs.py --gate-only                 # every compute design, one verdict each
    scripts/ndf2programs.py --design rv32i --dry-run    # print the brief and the gate, run nothing
    scripts/ndf2programs.py --design rv32i --rounds 8   # more attempts (default 5)

`ndf2programs` in `harness.yaml`, the generator of the `program-corpus` role:
the programs a compute design runs, each handed over with the stream its
architecture model requires of it. `scripts/ndf2harness.py` writes a dataflow
design's oracle; this is its compute-class counterpart (the harness tree's
D-0052), and it has `ndf2harness.py`'s shape for `ndf2harness.py`'s reason: a
corpus is directed programs chosen against an ISA's semantics, which no table
expands into code, and the one thing an agent cannot be relied on to report
accurately is whether its corpus covers what the tree asks.

WHAT THE TREE STATES. One ```` ```text ndf:normative ```` block whose first row
is a `corpus` row (rv32i's is in VER-CORPUS-001):

    corpus  <what an entry is>                         model <clause>   <owning clause>
    group   <name>    <INSTR> <INSTR> ...
    floor   <group> [<group> ...]   <operand>   <value> [<value> ...]   <clause>

The `model` clause is the one whose `model=` names the architecture model. A
`floor` row holds for every instruction of its groups and every value: at
least one event of the corpus's expected streams, retired or halted, executes
that instruction with that operand. Operands are read off the event's word by
the MODEL's decode, never the corpus's: `rs1` `rs2` `rd` (register numbers),
`x[rs1]` `x[rs2]` (the register's value before the instruction), `imm`, a bit
slice `<operand>[h:l]` or `[b]`, the pair `<a>~<b>` with the values
`sign-split` (signed and unsigned `a < b` disagree) and `equal`, and
`executed` with the value `any`. Two group names are reserved: `every`, the
union of the stated groups, and `undecoded`, a word the model's decode refuses.

THE CONTRACTS the gate reads, and nothing else:

  the model    expected_stream(words, regs, memory=, max_steps=) -> events;
               decode(word) -> None or an object with `name` and the fields
               the floor names (`rd` is the register written, 0 for none);
               RESET_VECTOR, where word 0 of a program sits. A retire event
               carries `pc` and `regs` (after write-back), a halt `pc` only.
  the corpus   the module at the role's address: corpus() -> entries, each
               with `name` (unique), `words`, `regs` (all 32 stated),
               `memory` (address -> byte) and `live` (the registers the
               program's meaning depends on); expected(entry) -> its stream.

THE GATE, in order, each depending on the one before:

    bound        the role resolves; the tree states one floor table, its
                 groups and rows parse, and its model clause names a model
                 file with the contract above
    corpus       the module at the role's address imports, with the design's
                 test root on the path, and every entry has the triple's shape
    independent  the corpus module's imports and non-docstring strings,
                 against the design's rtl root and build tree
    attached     every entry's expected(entry) is the model's own stream over
                 that entry, run here, and ends in a halt within the bound —
                 a program without its expected stream is stimulus
    floor        every floor obligation met, measured from the model's
                 decode over the streams; the misses named one by one
    undefined    every entry run again with each register outside `live`
                 inverted gives the same pc sequence, the same halt and the
                 same value in every register the program has written
    reproduce    corpus() in two fresh processes gives identical entries
    suite        pytest over the design's test root, without the artifact
                 (`-m "not needs_sim and not needs_rtl"`): the corpus's own
                 consumers, untouched by the round

`--gate-only` with no design prints one verdict per compute design: `green`,
`short` (a gate after `bound` fails), `unstated` (no floor table, or no
corpus address) or `n/a` (the role is not owed).

Stdlib only, with the loop machinery imported from `scripts/ndf2rtl.py` and the
independence check from `scripts/ndf2harness.py`. Transcripts and the record
land in `<the design's build root>/ndf2programs/`.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as harness_mod                                   # noqa: E402
import ndf2harness as nh                                        # noqa: E402
import ndf2rtl as loop                                          # noqa: E402
import ndf_surface as NS                                        # noqa: E402
from ndf2comparator import columns                              # noqa: E402

design_mod = harness_mod.DM
REPO = Path(__file__).resolve().parent.parent
GENERATOR = "ndf2programs"
ROLE = "program-corpus"
BOUND = 10_000          # model steps per program: a harness bound, not architecture
MASK32 = 0xFFFFFFFF
RESERVED = ("every", "undecoded")
PAIRS = ("sign-split", "equal")

c = loop.c
Gate = loop.Gate


class Unstated(Exception):
    """The tree states no floor table."""


class TreeError(Exception):
    """The tree states one, and it does not hold together."""


# ---------------------------------------------------------------- the tree

@dataclass
class Floor:
    clause: str                  # where the table is
    owner: str                   # the clause the `corpus` row names last
    model_clause: str
    model: str                   # the model file, repository-relative
    groups: dict = field(default_factory=dict)     # name -> [instructions]
    rows: list = field(default_factory=list)       # [{groups, operand, values, why}]


OPERAND = re.compile(r"^(?P<base>rs1|rs2|rd|imm|x\[rs1\]|x\[rs2\])"
                     r"(?:\[(?P<hi>\d+)(?::(?P<lo>\d+))?\])?$")


def _check_operand(expr: str, where: str) -> None:
    for part in expr.split("~"):
        if not OPERAND.match(part):
            raise TreeError(f"{where}: operand `{part}` is not one of rs1, rs2, rd, imm, "
                            f"x[rs1], x[rs2], optionally sliced [h:l]")


def read_floor(design: str, root: Path = REPO) -> Floor:
    d = design_mod.load(design)
    ndf = root / (d.ndf or f"designs/{design}/ndf")
    if not ndf.is_dir():
        raise Unstated(f"{design}: no NDF tree")
    clauses = NS.load_clauses(ndf)
    found = [(cl, rows) for cl in clauses.values() for b in cl.blocks
             for rows in [columns(b)] if rows and rows[0][0] == "corpus"]
    if not found:
        raise Unstated(f"{design}: no ndf:normative block opens with a `corpus` row — the "
                       f"tree does not state the floor a corpus is measured against")
    if len(found) > 1:
        raise TreeError(f"{design}: {len(found)} floor tables "
                        f"({', '.join(cl.id for cl, _ in found)}) — which one is the corpus's?")
    cl, rows = found[0]
    return parse_floor(cl.id, rows, clauses, root)


def parse_floor(where_id: str, rows: list[list[str]], clauses: dict, root: Path = REPO) -> Floor:
    """One floor table's rows, held to the tree's clauses and its model file."""
    head = rows[0]
    model_col = [col for col in head[1:] if col.startswith("model ")]
    if len(head) < 4 or len(model_col) != 1:
        raise TreeError(f"{where_id}: the `corpus` row needs `<entry>  model <clause>  <clause>`, "
                        f"and has {head[1:]}")
    model_clause = model_col[0][len("model "):].strip()
    if model_clause not in clauses:
        raise TreeError(f"{where_id}: the `corpus` row names model {model_clause}, which is no clause")
    model_rel = clauses[model_clause].meta.get("model", "")
    if not model_rel:
        raise TreeError(f"{model_clause} carries no `model=`; the floor has no model to read with")
    if not (root / model_rel).is_file():
        raise TreeError(f"{model_clause}: model={model_rel} is not a file")
    floor = Floor(where_id, head[-1], model_clause, model_rel)
    for r in rows[1:]:
        where = f"{where_id}: row {'  '.join(r)!r}"
        if r[0] == "group":
            if len(r) != 3 or r[1] in RESERVED:
                raise TreeError(f"{where} is not `group  <name>  <INSTR> ...` "
                                f"(names {', '.join(RESERVED)} are reserved)")
            floor.groups[r[1]] = r[2].split()
        elif r[0] == "floor":
            if len(r) != 5:
                raise TreeError(f"{where} is not `floor  <groups>  <operand>  <values>  <clause>`")
            groups, operand, values, why = r[1].split(), r[2], r[3].split(), r[4]
            for g in groups:
                if g not in floor.groups and g not in RESERVED:
                    raise TreeError(f"{where}: group `{g}` is stated nowhere above it")
            if operand == "executed":
                if values != ["any"]:
                    raise TreeError(f"{where}: `executed` takes the one value `any`")
            elif "~" in operand:
                _check_operand(operand, where)
                if operand.count("~") != 1 or any(v not in PAIRS for v in values):
                    raise TreeError(f"{where}: a pair takes {', '.join(PAIRS)}")
            else:
                _check_operand(operand, where)
                for v in values:
                    try:
                        int(v, 0)
                    except ValueError:
                        raise TreeError(f"{where}: value `{v}` is not an integer") from None
            floor.rows.append({"groups": groups, "operand": operand, "values": values,
                               "why": why})
        else:
            raise TreeError(f"{where}: a floor table holds `group` and `floor` rows only")
    if not floor.rows:
        raise TreeError(f"{where_id}: the table states no `floor` row")
    return floor


def members(floor: Floor, groups: list[str]) -> list[str]:
    out: list[str] = []
    for g in groups:
        names = (sorted({i for v in floor.groups.values() for i in v}) if g == "every"
                 else [None] if g == "undecoded" else floor.groups[g])
        out += [n for n in names if n not in out]
    return out


# ---------------------------------------------------------------- the measurement
# Runs in a child process (`--measure`), so an agent-written module that hangs or
# exits cannot take the gate down with it, and two runs share no import state.

def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _signed(v: int) -> int:
    return v - (1 << 32) if v & 0x80000000 else v


def _value(part: str, ins, pre: list) -> int:
    m = OPERAND.match(part)
    base = m["base"]
    if base.startswith("x["):
        v = pre[getattr(ins, base[2:-1])] & MASK32
    else:
        v = getattr(ins, base)
        v = v & MASK32 if base == "imm" else v
    if m["hi"] is not None:
        hi = int(m["hi"])
        lo = int(m["lo"]) if m["lo"] is not None else hi
        v = (v >> lo) & ((1 << (hi - lo + 1)) - 1)
    return v


def _matches(operand: str, value: str, ins, pre: list) -> bool:
    if operand == "executed":
        return True
    if "~" in operand:
        a, b = (_value(p, ins, pre) for p in operand.split("~"))
        if value == "equal":
            return a == b
        return (_signed(a) < _signed(b)) != (a < b)
    want = int(value, 0)
    if not OPERAND.match(operand)["hi"]:
        want &= MASK32
    return _value(operand, ins, pre) == want


def _digest(entries) -> str:
    h = hashlib.sha256()
    for e in entries:
        h.update(repr((e.name, list(e.words), list(e.regs), sorted(dict(e.memory).items()),
                       tuple(e.live))).encode())
    return h.hexdigest()


def _is_halt(ev) -> bool:
    return not hasattr(ev, "regs")


def measure(design: str, digest_only: bool = False) -> dict:
    d = design_mod.load(design)
    floor = read_floor(design)
    manifest = harness_mod.load()
    corpus_rel = harness_mod.resolve(d, ROLE, manifest["roles"][ROLE])["path"]
    tests = REPO / d.tests
    model_path = REPO / floor.model
    for p in (tests, model_path.parent):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    model = _load(model_path, model_path.stem)
    corpus_path = REPO / corpus_rel
    cm = _load(corpus_path, corpus_path.stem)
    out = assess(floor, model, cm.corpus, cm.expected, digest_only)
    out["corpus"] = corpus_rel
    return out


def assess(floor: Floor, model, corpus, expected, digest_only: bool = False) -> dict:
    """Every measured verdict over one corpus: `corpus()` and `expected(entry)`
    are the corpus module's, `model` the tree's."""
    out: dict = {"corpus": "", "model": floor.model, "shape": [], "running": [],
                 "attached": [], "undefined": [], "floor": [], "entries": 0, "events": 0}
    entries = list(corpus())
    out["entries"] = len(entries)
    for e in entries:
        missing = [a for a in ("name", "words", "regs", "memory", "live") if not hasattr(e, a)]
        if missing:
            out["shape"].append(f"{getattr(e, 'name', repr(e)[:40])}: no {', '.join(missing)}")
        elif len(e.regs) != 32:
            out["shape"].append(f"{e.name}: states {len(e.regs)} registers, not all 32")
    names = [getattr(e, "name", None) for e in entries]
    if len(set(names)) != len(names):
        out["shape"].append("entry names are not unique")
    if out["shape"] or not entries:
        if not entries:
            out["shape"].append("corpus() returned no entries")
        return out
    out["digest"] = _digest(entries)
    if digest_only:
        return out

    seen: dict = {}                  # instruction name (None: undecoded) -> [(ins, pre)]
    reset = model.RESET_VECTOR
    for e in entries:
        words, regs, mem = list(e.words), list(e.regs), dict(e.memory)
        stream = list(model.expected_stream(words, regs, memory=mem, max_steps=BOUND))
        out["events"] += len(stream)
        if not stream or not _is_halt(stream[-1]):
            out["running"].append(e.name)
        attached = list(expected(e))
        if [tuple(x) for x in attached] != [tuple(x) for x in stream]:
            at = next((i for i, (a, b) in enumerate(zip(attached, stream)) if tuple(a) != tuple(b)),
                      min(len(attached), len(stream)))
            out["attached"].append(f"{e.name}: event {at} differs from the model's "
                                   f"({len(attached)} attached, {len(stream)} from the model)")

        image = dict(mem)
        for i, w in enumerate(words):
            for j in range(4):
                image[(reset + 4 * i + j) & MASK32] = (w >> (8 * j)) & 0xFF
        pre = [0] + [r & MASK32 for r in regs[1:]]
        written: set = set()
        trail = []                   # (pc, halt?, {written reg: value}) per event
        for ev in stream:
            word = sum(image.get((ev.pc + j) & MASK32, 0) << (8 * j) for j in range(4))
            ins = model.decode(word)
            seen.setdefault(ins.name if ins else None, []).append((ins, pre))
            if not _is_halt(ev):
                if ins is not None and getattr(ins, "rd", 0):
                    written.add(ins.rd)
                pre = list(ev.regs)
            trail.append((ev.pc, _is_halt(ev), tuple(ev) if _is_halt(ev) else None,
                          {r: pre[r] for r in sorted(written)}))

        live = set(e.live) | {0}
        other = [r if i in live else (~r & MASK32) for i, r in enumerate(regs)]
        again = list(model.expected_stream(words, other, memory=dict(mem), max_steps=BOUND))
        if len(again) != len(stream):
            out["undefined"].append(f"{e.name}: {len(again)} events with the dead registers "
                                    f"inverted, {len(stream)} without")
            continue
        for k, (ev, (pc, halt, halt_ev, regs_w)) in enumerate(zip(again, trail)):
            if ev.pc != pc or _is_halt(ev) != halt or (halt and tuple(ev) != halt_ev):
                out["undefined"].append(f"{e.name}: event {k} moves when the dead registers "
                                        f"change — the program reads a register it never wrote")
                break
            diff = [r for r, v in regs_w.items() if not halt and ev.regs[r] != v]
            if diff:
                out["undefined"].append(f"{e.name}: event {k} writes x{diff[0]} from a "
                                        f"register outside `live` that it never wrote")
                break

    for row in floor.rows:
        for name in members(floor, row["groups"]):
            hits = seen.get(name, [])
            for v in row["values"]:
                ok = any(_matches(row["operand"], v, ins, pre) for ins, pre in hits
                         if ins is not None or row["operand"] == "executed")
                out["floor"].append({"instr": name or "undecoded", "operand": row["operand"],
                                     "value": v, "why": row["why"], "met": ok})
    return out


def run_measure(design: str, python: str, digest_only: bool = False,
                timeout: int = 1800) -> tuple[dict | None, str]:
    cmd = [python, str(Path(__file__).resolve()), "--measure", "--design", design]
    if digest_only:
        cmd.append("--digest")
    try:
        proc = subprocess.run(cmd, cwd=REPO, text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"the measurement did not finish in {timeout} s"
    last = proc.stdout.strip().splitlines()[-1:] if proc.stdout.strip() else []
    if proc.returncode != 0 or not last:
        return None, loop.strip_ansi((proc.stdout + proc.stderr).strip()[-4000:])
    return json.loads(last[0]), ""


# ---------------------------------------------------------------- the gate

def gates_for(d, python: str) -> list[Gate]:
    manifest = harness_mod.load()
    corpus = harness_mod.resolve(d, ROLE, manifest["roles"][ROLE])["path"] or "<unbound>"
    unit = [python, "-m", "pytest", d.tests or "<no test root>", "-q", "-p", "no:cacheprovider",
            "-m", "not needs_sim and not needs_rtl"]
    return [
        Gate("bound", f"{ROLE} resolves; the tree's floor table and its model",
             ["python-internal:bound"],
             "nothing names where the corpus goes, or the tree states no floor table it can be "
             "measured against, or the table does not parse — a floor is a clause edit, with "
             "its change-log entry"),
        Gate("corpus", f"import {corpus}; corpus() entries have the triple's shape",
             ["python-internal:corpus"],
             "the module does not import, or corpus() does not return entries with name, "
             "words, regs (all 32), memory and live, or expected() is missing"),
        Gate("independent", f"AST of {corpus} vs {d.rtl_root or '<no rtl root>'} and {d.build}",
             ["python-internal:independent"],
             "the corpus reads the implementation; a program chosen from the design's own "
             "structure tests the design against itself"),
        Gate("attached", "expected(entry) == the model's stream, ending in a halt",
             ["python-internal:attached"],
             "an entry's attached stream is not what the tree's model produces for it, or "
             "the program does not halt within the bound — stimulus, not a test"),
        Gate("floor", "every floor obligation, from the model's decode",
             ["python-internal:floor"],
             "the corpus does not reach an instruction-operand pair the tree's floor table "
             "requires"),
        Gate("undefined", "dead registers inverted: same pcs, halts and written values",
             ["python-internal:undefined"],
             "a program reads a register it neither wrote nor named in `live` — its stream "
             "depends on a value the specification leaves undefined"),
        Gate("reproduce", "corpus() twice, in two processes: identical",
             ["python-internal:reproduce"],
             "the corpus is not a function of its source: an unseeded draw, a set's order, "
             "the clock"),
        Gate("suite", " ".join(unit[1:4]) + " -m 'not needs_sim and not needs_rtl'",
             unit,
             "the corpus's consumers in the design's own suite do not hold over it"),
    ]


def _gate_bound(gate: Gate, d) -> None:
    manifest = harness_mod.load()
    r = harness_mod.resolve(d, ROLE, manifest["roles"][ROLE])
    lines = [f"{ROLE:<16} {r['verdict']:<8} {r['path'] or r['detail']}"]
    ok = r["verdict"] not in (harness_mod.UNBOUND, harness_mod.NA) and not r["conflicts"]
    try:
        fl = read_floor(d.name)
        n = sum(len(members(fl, row["groups"])) * len(row["values"]) for row in fl.rows)
        lines.append(f"floor table      {fl.clause}: {len(fl.groups)} groups, {len(fl.rows)} rows, "
                     f"{n} obligations; model {fl.model} ({fl.model_clause})")
        src = (REPO / fl.model).read_text()
        for name in ("def expected_stream", "def decode", "RESET_VECTOR"):
            if name not in src:
                ok = False
                lines.append(f"model contract   {fl.model} has no `{name.split()[-1]}`")
    except (Unstated, TreeError) as err:
        ok = False
        lines.append(f"floor table      {err}")
    gate.output = "\n".join(lines)
    gate.status = "ok" if ok else "fail"


def run_gate(gate: Gate, d, python: str, env: dict, cache: dict) -> Gate:
    t0 = time.time()
    key = gate.cmd[0] if gate.cmd else ""
    if key == "python-internal:bound":
        _gate_bound(gate, d)
    elif key == "python-internal:independent":
        path = cache.get("corpus_path", "")
        problems = nh.independence_problems(REPO / path, d) if path else ["no corpus path"]
        gate.output = "\n".join(problems) if problems else (
            f"{path}: no import resolves under {d.rtl_root or '—'}/, and no non-docstring "
            f"string names {d.rtl_root or '—'} or {d.build}")
        gate.status = "fail" if problems else "ok"
    elif key.startswith("python-internal:"):
        _gate_measured(gate, d, python, cache)
    else:
        loop.run_gate(gate, d, env)
        return gate
    gate.seconds = time.time() - t0
    return gate


def _gate_measured(gate: Gate, d, python: str, cache: dict) -> None:
    if gate.key == "corpus":
        m, err = run_measure(d.name, python)
        cache["m"], cache["err"] = m, err
        if m is None:
            gate.status, gate.output = "fail", err
            return
        cache["corpus_path"] = m["corpus"]
        gate.output = "\n".join(m["shape"]) or (
            f"{m['corpus']}: {m['entries']} entries, every one (name, words, regs, memory, live)")
        gate.status = "fail" if m["shape"] else "ok"
        return
    m = cache.get("m")
    if gate.key == "attached":
        bad = m["attached"] + [f"{n}: still running at {BOUND} steps — no halt"
                               for n in m["running"]]
        gate.output = "\n".join(bad[:60]) if bad else (
            f"{m['entries']} entries, {m['events']} events: every attached stream is the "
            f"model's, and every one ends in a halt")
        if len(bad) > 60:
            gate.output += f"\n… and {len(bad) - 60} more"
        gate.status = "fail" if bad else "ok"
    elif gate.key == "floor":
        rows = m["floor"]
        miss = [r for r in rows if not r["met"]]
        by: dict = {}
        for r in rows:
            k = (r["operand"], r["why"])
            by.setdefault(k, [0, 0])
            by[k][0] += r["met"]
            by[k][1] += 1
        lines = [f"{op:<14} {met:>4}/{n:<4} {why}" for (op, why), (met, n) in by.items()]
        lines.append(f"{len(rows) - len(miss)} of {len(rows)} obligations met")
        if miss:
            lines.append("not reached:")
            lines += [f"  {r['instr']:<10} {r['operand']} = {r['value']}  ({r['why']})"
                      for r in miss]
        gate.output = "\n".join(lines)
        gate.status = "fail" if miss else "ok"
    elif gate.key == "undefined":
        bad = m["undefined"]
        gate.output = "\n".join(bad[:60]) if bad else (
            f"{m['entries']} entries: none depends on a register outside its `live`")
        gate.status = "fail" if bad else "ok"
    elif gate.key == "reproduce":
        a, err_a = run_measure(d.name, python, digest_only=True)
        b, err_b = run_measure(d.name, python, digest_only=True)
        if a is None or b is None:
            gate.status, gate.output = "fail", err_a or err_b
            return
        same = a.get("digest") == b.get("digest") == m.get("digest")
        gate.output = (f"sha256 {a.get('digest')}" if same else
                       f"three runs, three answers: {m.get('digest')} {a.get('digest')} "
                       f"{b.get('digest')}")
        gate.status = "ok" if same else "fail"


def run_all_gates(name: str, python: str, on_change=None) -> tuple[list[Gate], object]:
    """Every gate in order; a gate after a failure is blocked. The design is
    reloaded so a round that bound the role is measured against its own edit."""
    d = design_mod.load(name)
    env = dict(os.environ, PYTHON=python)
    gates = gates_for(d, python)
    cache: dict = {}
    failed = False
    for gate in gates:
        if failed:
            gate.status, gate.output = "blocked", "not run — an earlier gate failed"
            if on_change:
                on_change(gates)
            continue
        gate.status = "running"
        if on_change:
            on_change(gates)
        run_gate(gate, d, python, env, cache)
        failed = gate.status == "fail"
        if on_change:
            on_change(gates)
    return gates, d


def green(gates: list[Gate]) -> bool:
    return all(g.status in ("ok", "na") for g in gates)


def verdict(design: str, python: str) -> tuple[str, list[Gate] | None, str]:
    """One design's line for the survey: green, short, unstated or n/a."""
    d = design_mod.load(design)
    manifest = harness_mod.load()
    r = harness_mod.resolve(d, ROLE, manifest["roles"][ROLE])
    if r["verdict"] == harness_mod.NA:
        return "n/a", None, r["detail"]
    try:
        read_floor(design)
    except Unstated as err:
        return "unstated", None, str(err)
    except TreeError as err:
        return "short", None, str(err)
    if r["verdict"] == harness_mod.UNBOUND:
        return "unstated", None, f"{design}: the tree states a floor and nothing names the corpus"
    gates, _ = run_all_gates(design, python)
    failing = [g.key for g in gates if g.status == "fail"]
    return ("green" if not failing else "short"), gates, ", ".join(failing)


# ---------------------------------------------------------------- the brief

WORKED_EXAMPLE = [
    ("designs/rv32i/tests/rv32i_corpus.py",
     "594 directed programs against rv32i's VER-CORPUS-001: an encoder transcribed from "
     "the encoding clauses and sharing nothing with the model's decoder, a seeded "
     "splitmix64 for the registers a program does not care about, every entry stating "
     "its `live` registers"),
]


def build_brief(d, gates: list[Gate], round_no: int) -> str:
    manifest = harness_mod.load()
    r = harness_mod.resolve(d, ROLE, manifest["roles"][ROLE])
    role = manifest["roles"][ROLE]
    ndf_files = sorted(str(p.relative_to(REPO)) for p in (REPO / d.ndf).rglob("*.md"))
    try:
        fl = read_floor(d.name)
        floor_where = (f"`{fl.clause}` states the floor table; `{fl.model_clause}` names the "
                       f"model, `{fl.model}`")
    except (Unstated, TreeError) as err:
        floor_where = f"the floor table does not resolve yet: {err}"
    example = "\n".join(f"  - `{p}` — {why}" for p, why in WORKED_EXAMPLE
                        if (REPO / p).is_file() and not p.startswith(f"designs/{d.name}/"))
    example = ("The class's worked example. Read it for shape and rigour — then transcribe "
               "YOUR tree's clauses, not its:\n\n" + example) if example else (
        "This design's corpus is the class's worked example, and it is what you are writing. "
        "There is nothing to copy from: the tree is written to be re-implemented from.")
    gate_list = "\n".join(f"  {i + 1}. **{g.key}** — `{g.what}`\n     a failure means: {g.explain}"
                          for i, g in enumerate(gates))
    why = "\n".join(f"    {line}" for line in role.get("why", "").splitlines())

    head = f"""# Write the program corpus for `{d.name}`, from its NDF

You are writing the PROGRAM CORPUS for **{d.title}**: the programs its
conformance test runs, each with its full initial architectural state and the
event stream its architecture model produces over it. You are NOT implementing
the design, and you MUST NOT read its implementation (`{d.rtl_root or '—'}/`,
`{d.build}/`): the `independent` gate fails that on the module's own AST.

- **{ROLE}** — {role.get('title', '')}
  `{r['path'] or '(unbound — bind it in design.yaml harness:)'}` ({r['verdict']})
{why}

The authority is the tree, `{d.ndf}/` ({len(ndf_files)} files). {floor_where}.
Read the floor table first, then the clauses it cites, then the encoding and
semantics clauses each program depends on. `scripts/ndf.py --design {d.name}
trace <ID>` prints a clause's subtree.

## What "done" means — the gate

`scripts/ndf2programs.py --design {d.name}` re-runs this after your turn ends,
and its verdict is the one that counts. Run it yourself as you go:

```sh
scripts/ndf2programs.py --design {d.name} --gate-only
```

{gate_list}

## Ground rules

- Every program says what it establishes, in its name, and the rule it tests
  cites its clause ID at the point of use.
- Take expected streams from the tree's model and only from it; never write a
  stream by hand, never import the implementation.
- Place instruction words with an encoder you write from the encoding clauses,
  not with the model's decoder: the corpus checks the decode and the decode
  checks the encoder.
- Every entry states all 32 registers; registers the program does not care
  about come from a seeded generator whose seed and draw order are fixed in the
  source, and `live` names the ones it does.
- If the tree does not state a fact you need, record an open question under
  `{d.ndf}/open/` and say so in your final message; never weaken the floor
  table to pass — it is a clause, and editing it needs the change-log approval.
- Write only the corpus module (and the design's `design.yaml` `harness:` block
  if the role has no address). Do not run git. **Never delete
  `{d.build}/{GENERATOR}/`** — it is this wrapper's transcript.

## The worked example

{example}
"""
    if round_no == 1:
        return head + "\n## This round\n\nNothing is measured green yet. Read the floor " \
                      "table, list the obligations, write the corpus, and iterate with " \
                      "`--gate-only` until the gate is green.\n"
    body = [f"\n## This round — round {round_no}\n"]
    passing = [g for g in gates if g.status in ("ok", "na")]
    if passing:
        body.append("Passing, do not break these: " + ", ".join(f"`{g.key}`" for g in passing)
                    + ".\n")
    for g in gates:
        if g.status == "fail":
            tail = "\n".join(g.output.strip().splitlines()[-60:])
            body.append(f"\n### `{g.key}` FAILS — `{g.what}`\n\n{g.explain}\n\n```text\n"
                        f"{tail}\n```\n")
    return head + "".join(body)


# ---------------------------------------------------------------- reporting

def write_record(d, gates: list[Gate], rounds: int) -> Path:
    out = REPO / d.build / GENERATOR
    out.mkdir(parents=True, exist_ok=True)
    tsv = out / "gates.tsv"
    with tsv.open("w") as fh:
        fh.write(f"# scripts/ndf2programs.py --design {d.name} — {rounds} round(s), "
                 f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("# gate\tverdict\tseconds\tcommand\n")
        for g in gates:
            fh.write(f"{g.key}\t{g.status}\t{g.seconds:.1f}\t{g.what}\n")
    for g in gates:
        (out / f"{g.key}.log").write_text(g.output or "")
    return tsv


EXTRA_TOOLS = [
    "Bash(scripts/ndf2programs.py:*)",
    "Bash(scripts/harness.py:*)",
]


def survey(python: str) -> int:
    rows = []
    for name in design_mod.tracked_designs():
        d = design_mod.load(name)
        if d.harness_class != "compute":
            continue
        v, gates, why = verdict(name, python)
        rows.append((name, v, why))
        if gates is not None:
            write_record(d, gates, 0)
    for name, v, why in rows:
        print(f"{name:<14} {v:<9} {why}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ndf2programs.py", description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default="", help="design under designs/")
    ap.add_argument("--rounds", type=int, default=5, help="maximum agent rounds (default: 5)")
    ap.add_argument("--gate-only", action="store_true", help="run the gate; spawn no agent")
    ap.add_argument("--dry-run", action="store_true", help="print the brief and the gate")
    ap.add_argument("--measure", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--digest", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--model", default=None, help="model for the agent (default: the CLI's)")
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--allow", action="append", default=[])
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--no-live", action="store_true", help="plain lines, no redrawn board")
    ap.add_argument("--python", default=os.environ.get("PYTHON", sys.executable))
    args = ap.parse_args(argv)

    if args.measure:
        print(json.dumps(measure(args.design, digest_only=args.digest)))
        return 0
    if not args.design:
        if args.gate_only:
            return survey(args.python)
        ap.error("--design is required, except with --gate-only")

    d = design_mod.load(args.design)
    if d.harness_class != "compute":
        print(f"ndf2programs: '{d.name}' is class '{d.harness_class or '(none)'}'; the "
              f"{ROLE} role belongs to the compute class. A dataflow harness is "
              f"scripts/ndf2harness.py's.", file=sys.stderr)
        return 2
    if not d.tests or not (REPO / d.ndf).is_dir():
        print(f"ndf2programs: '{d.name}' needs a test root and an NDF tree", file=sys.stderr)
        return 2

    board = loop.Board(d, args.rounds, live=not args.no_live, prog=GENERATOR)
    gates = gates_for(d, args.python)
    if args.dry_run:
        print(build_brief(d, gates, 1))
        print("\n" + "=" * 78 + "\nThe gate that ends the loop:\n")
        print(loop.gate_table(gates))
        return 0

    board.gates = gates
    board.refresh()
    refresh = lambda g: setattr(board, "gates", g) or board.refresh()  # noqa: E731
    gates, d = run_all_gates(d.name, args.python, on_change=refresh)
    board.gates = gates
    if args.gate_only:
        board.settle()
        print(loop.gate_table(gates))
        for g in gates:
            if g.status == "fail":
                print(f"\n{c.red}{g.key} failed{c.reset} — {g.explain}\n")
                print("\n".join(g.output.strip().splitlines()[-40:]))
        write_record(d, gates, 0)
        return 0 if green(gates) else 1

    rounds_run = 0
    for n in range(1, args.rounds + 1):
        if green(gates):
            break
        rounds_run = n
        r = loop.Round(number=n, total=args.rounds)
        board.round = r
        board.refresh()
        brief = build_brief(d, gates, n)
        out = REPO / d.build / GENERATOR
        out.mkdir(parents=True, exist_ok=True)
        (out / f"round-{n}.brief.md").write_text(brief)
        rc = loop.run_round(brief, board, r, out / f"round-{n}.jsonl", model=args.model,
                            permission_mode=args.permission_mode,
                            allow=loop.DEFAULT_TOOLS + EXTRA_TOOLS + args.allow,
                            timeout=args.timeout)
        r.activity = "re-running the gate"
        board.refresh()
        gates, d = run_all_gates(d.name, args.python, on_change=refresh)
        board.gates = gates
        passed = sum(1 for g in gates if g.status in ("ok", "na"))
        board.line(f"  {c.dim}round {n}: {r.tools} tool call(s), "
                   f"{loop.hms(time.time() - r.started)}, ${r.cost:.2f} — "
                   f"{passed}/{len(gates)} gate(s) green{c.reset}")
        if rc != 0 and not any(g.status == "ok" for g in gates):
            board.line(f"  {c.red}agent exited {rc} and nothing passed — stopping{c.reset}")
            break

    board.round = None
    board.settle()
    print(loop.gate_table(gates))
    tsv = write_record(d, gates, rounds_run)
    print(f"\n  record   {tsv.relative_to(REPO)}")
    if green(gates):
        print(f"  {c.green}every gate green{c.reset} after {rounds_run} round(s) — "
              f"{d.name} has a program corpus that meets its floor.")
        return 0
    print(f"  {c.yellow}not finished{c.reset} after {rounds_run} round(s): "
          f"{', '.join(g.key for g in gates if g.status == 'fail')} still failing.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
