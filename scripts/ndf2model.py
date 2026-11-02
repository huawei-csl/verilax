#!/usr/bin/env python3
"""Write the performance model's parameters from the L2 clauses, and gate them.

    scripts/ndf2model.py --design <d>                 # write, then run every gate
    scripts/ndf2model.py --design <d> --out DIR       # somewhere other than <build>/ndf2model
    scripts/ndf2model.py --design <d> --write-only    # write; gate only what needs no model run

`ndf2model` in `harness.yaml` (TODO #151, the harness tree's D-0017). A design's
performance model is two things: the code that simulates the microarchitecture,
and the numbers it simulates it with — widths, depths, latencies, bandwidths.
The user chose to generate the second now and the first later. This writes the
numbers; the model's code stays the design's own, hand-written (`perf-model`).

WHERE THE NUMBERS COME FROM. The design's model surface map
(`designs/<d>/model/tests/data/ndf_model_surface.yaml`, TODO #150) already says,
for each parameter the NDF states, which clause states it and how to read it
out. This reads the clause through that extraction — `ndf_surface.extract`, the
same function the `model` stage's check uses, so the two cannot read one clause
two ways — and writes the value as the model's own configuration: a TOML in the
sections and keys of the model's parameter dump (`<build>/model/params.json`,
which `cycle_model.py cycle-model config` writes). The dump is how the flat
constant a map row names (`FRONTEND_WIDTH_FETCH_WIDTH`) finds its section and
key again (`[frontend_width] fetch_width`); flattening alone cannot be undone.

What a row's relation makes of the value:

  eq       the clause's value
  le, ge   the model's own value when it already satisfies the bound, the
           bound otherwise — a clause that states a ceiling does not state a
           number, and moving a parameter it does not fix is not its call
  within   the same, with the range's low end as the fallback

A parameter the map buckets `unowned` is one no clause states, and is NOT
written: the model's compiled-in default stays. The record counts them — they
are the list of what the NDF would have to state for every number to be the
tree's.

THE GATES, in order; each one needs the one before it (`gates.tsv`):

  extract     every fact row reads a number out of its clause — a `⟨TBD⟩` or a
              moved clause is the tree not deciding, and nothing is written for it
  consistent  no parameter is asked for two different values by two rows. A
              model with one issue-queue depth where the tree states three (as
              the first one had, until TODO #153) cannot express the tree, and
              the parameter is left out of the TOML rather than given one row's
              value
  known       every parameter written is one the model has (in its dump)
  accepted    the model loads the TOML: its own config command, run with it,
              exits 0. A model that refuses a value — a ROB that must be a
              power of two, until TODO #153 — fails here, in the model's words
  agrees      the surface check over what the model reports it runs with: every
              fact row `agrees`. Not the map's recorded verdicts: those describe
              the defaults, and this is the generated configuration

`--write-only` stops after `known`, which needs no model run, and exits 0 once
the TOML is written. It is the `reproduce:` command: run twice, it writes the
same bytes.

Independence from the RTL holds by construction rather than by a gate: the only
inputs are the NDF tree, the map and the model's dump, and nothing here opens a
path under the design's `hw/` or the RTL build.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ndf_surface as NS  # noqa: E402

MAP_REL = "model/tests/data/ndf_model_surface.yaml"
MODEL_CLI_REL = "model/scripts/cycle_model.py"
NUMERIC = ("eq", "le", "ge", "within")
PASS, FAIL, SKIP = "pass", "fail", "skip"


def _design_module():
    spec = importlib.util.spec_from_file_location("design_manifest", REPO_ROOT / "scripts" / "design.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------- the model's names

def unflatten_index(dump: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """`FRONTEND_WIDTH_FETCH_WIDTH` → `("frontend_width", "fetch_width")`.

    The inverse of `ndf_surface.load_json_constants`' flattening, built from the
    dump itself because the flattening loses where one key ends and the next
    begins. Only numbers, as that function keeps only numbers.
    """
    index: dict[str, tuple[str, ...]] = {}

    def walk(path: tuple[str, ...], value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                walk(path + (str(key),), inner)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            flat = re.sub(r"[^A-Z0-9_]", "_", "_".join(path).upper())
            index[flat] = path

    walk((), dump)
    return index


def lookup(dump: dict[str, Any], path: tuple[str, ...]) -> Any:
    value: Any = dump
    for key in path:
        value = value[key]
    return value


def toml_value(value: Any) -> str:
    return NS._num(value) if isinstance(value, (int, float)) else json.dumps(value)


# ------------------------------------------------------------------ the writing

@dataclass
class Param:
    symbol: str
    value: Any
    rows: list[str]
    clauses: list[str]
    how: str                     # "clause" | "bound kept" | "bound"


@dataclass
class Gate:
    name: str
    verdict: str = SKIP
    detail: str = ""


@dataclass
class Plan:
    params: dict[str, Param] = field(default_factory=dict)
    gates: list[Gate] = field(default_factory=list)
    unowned: list[str] = field(default_factory=list)
    left_out: list[str] = field(default_factory=list)

    def gate(self, name: str) -> Gate:
        return next(g for g in self.gates if g.name == name)


def target(row: dict[str, Any], ndf_value: Any, current: Any) -> tuple[Any, str]:
    relation = row["relation"]
    if relation == "eq":
        return ndf_value, "clause"
    if current is not NS.MISSING and NS.compare(ndf_value, relation, current) == NS.AGREES:
        return current, "bound kept"
    if relation == "within":
        return ndf_value.lo, "bound"
    return ndf_value, "bound"


def plan(surface: dict[str, Any], clauses: dict[str, NS.Clause],
         dump: dict[str, Any]) -> Plan:
    out = Plan(gates=[Gate(n) for n in ("extract", "consistent", "known", "accepted", "agrees")])
    index = unflatten_index(dump)
    flat = {sym: lookup(dump, path) for sym, path in index.items()}
    module = NS.json_module(surface) or ""

    wanted: dict[str, list[tuple[str, str, Any, str]]] = {}
    bad: list[str] = []
    for row in surface["facts"]:
        if row["relation"] not in NUMERIC or "symbol" not in row["code"]:
            continue                       # a probe or an expression names no one parameter
        clause = clauses.get(row["clause"])
        if clause is None:
            bad.append(f"{row['id']}: no clause {row['clause']}")
            continue
        try:
            value = NS.extract(clause, row["ndf"])
        except NS.SurfaceError as error:
            bad.append(f"{row['id']}: {error}")
            continue
        if value == "TBD" or isinstance(value, str):
            bad.append(f"{row['id']}: {row['clause']} states {value!r}, not a number")
            continue
        symbol = row["code"]["symbol"]
        chosen, how = target(row, value, flat.get(symbol, NS.MISSING))
        wanted.setdefault(symbol, []).append((row["id"], row["clause"], chosen, how))
    ex = out.gate("extract")
    ex.verdict = FAIL if bad else PASS
    ex.detail = "; ".join(bad) if bad else f"{sum(map(len, wanted.values()))} rows read"

    conflicts: list[str] = []
    for symbol, asks in sorted(wanted.items()):
        values = sorted({NS._num(v) for _, _, v, _ in asks})
        if len(values) > 1:
            conflicts.append(f"{symbol} asked for {'/'.join(values)} by "
                             f"{', '.join(r for r, *_ in asks)}")
            out.left_out.append(symbol)
            continue
        out.params[symbol] = Param(
            symbol, asks[0][2], [r for r, *_ in asks],
            sorted({c for _, c, _, _ in asks}),
            "clause" if any(h == "clause" for *_, h in asks) else asks[0][3])
    co = out.gate("consistent")
    co.verdict = FAIL if conflicts else PASS
    co.detail = "; ".join(conflicts) if conflicts else f"{len(out.params)} parameters, one value each"

    unknown = sorted(s for s in out.params if s not in index)
    for symbol in unknown:
        out.left_out.append(symbol)
        del out.params[symbol]
    kn = out.gate("known")
    kn.verdict = FAIL if unknown else PASS
    kn.detail = (f"not in the model's dump: {', '.join(unknown)}" if unknown
                 else f"{len(out.params)} parameters the model has")

    buckets = (surface.get("code_symbols") or {}).get(module, {})
    out.unowned = sorted(s for s, b in buckets.items() if b == "unowned")
    return out


def render_toml(params: dict[str, Param], index: dict[str, tuple[str, ...]],
                design: str, plan_: Plan) -> str:
    sections: dict[tuple[str, ...], list[tuple[str, Param]]] = {}
    for symbol, param in params.items():
        path = index[symbol]
        sections.setdefault(path[:-1], []).append((path[-1], param))
    lines = [
        f"# The performance model's parameters for `{design}`, written from its NDF",
        "# by scripts/ndf2model.py (verilax TODO #151). Do not edit: change the clause,",
        "# then re-run the generator. Each value names the clause it was read from.",
        "#",
        f"# {len(params)} parameters written; the model's own defaults stand for the",
        f"# rest: {len(plan_.unowned)} that no clause states (`unowned` in the map),",
        f"# and {len(plan_.left_out)} the gates left out ({', '.join(sorted(plan_.left_out)) or 'none'}).",
    ]
    for section in sorted(sections):
        lines += ["", f"[{'.'.join(section)}]"]
        for key, param in sorted(sections[section], key=lambda kv: kv[0]):
            note = ", ".join(param.clauses)
            if param.how != "clause":
                note += f" ({param.how})"
            lines.append(f"{key} = {toml_value(param.value)}  # {note}")
    return "\n".join(lines) + "\n"


# -------------------------------------------------------------------- the model

def accept(model_cli: Path, toml: Path, out: Path, build_dir: Path, python: str) -> tuple[bool, str]:
    done = subprocess.run(
        [python, str(model_cli), "cycle-model", "config", "--config", str(toml),
         "--out", str(out), "--build-dir", str(build_dir)],
        capture_output=True, text=True)
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip().splitlines()
        return False, model_words(tail[-1] if tail else "") or f"exit {done.returncode}"
    return True, ""


CALLED = re.compile(r"CalledProcessError: Command '(\[.*?\])' returned non-zero")


def model_words(last: str) -> str:
    """The refusal in the model's own words, not its wrapper's traceback.

    The model's CLI captures the binary's stderr and lets the exception say only
    that it failed. When that is the last line, the command it names is run again
    here, and what the binary itself said is the gate's detail — "rob.entries must
    be a power of two" is the finding; "exit status 1" is not.
    """
    match = CALLED.search(last)
    if not match:
        return last
    import ast
    try:
        command = ast.literal_eval(match.group(1))
        again = subprocess.run(command, capture_output=True, text=True)
    except (ValueError, SyntaxError, OSError):
        return last
    said = (again.stderr or again.stdout).strip().splitlines()
    return said[-1] if said else last


def agreement(surface: dict[str, Any], clauses: dict[str, NS.Clause],
              accepted: Path) -> tuple[bool, str]:
    NS.load_json_constants(NS.json_module(surface), accepted)
    results = NS.evaluate(surface, clauses)
    off = [f"{r.id} ({r.ndf_text()} vs {r.code_text()})" for r in results if r.verdict != NS.AGREES]
    if off:
        return False, f"{len(results) - len(off)}/{len(results)} agree; not: {', '.join(off)}"
    return True, f"{len(results)}/{len(results)} agree"


def write_record(out: Path, plan_: Plan) -> Path:
    path = out / "gates.tsv"
    rows = ["gate\tverdict\tdetail"] + [f"{g.name}\t{g.verdict}\t{g.detail}" for g in plan_.gates]
    path.write_text("\n".join(rows) + "\n")
    return path


# ---------------------------------------------------------------------- the CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--design", required=True)
    parser.add_argument("--out", type=Path, help="default: <build>/ndf2model")
    parser.add_argument("--map", type=Path, help=f"default: designs/<d>/{MAP_REL}")
    parser.add_argument("--ndf", type=Path, help="default: the design's ndf: in design.yaml")
    parser.add_argument("--params", type=Path,
                        help="the model's parameter dump (default: <build>/model/params.json, "
                             "which the `model` stage writes)")
    parser.add_argument("--write-only", action="store_true",
                        help="write the TOML and stop before running the model; exit 0 once written")
    parser.add_argument("--build-dir", type=Path,
                        help="where the model is built for `accepted` (default: <build>/esl/gfsim-build, "
                             "the esl stage's own; scripts/ndf2perfsim.py points it at its own tree)")
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)

    DM = _design_module()
    d = DM.load(args.design)
    root = REPO_ROOT / "designs" / args.design
    build = Path(d.build) if Path(d.build).is_absolute() else REPO_ROOT / d.build
    out = (args.out or build / "ndf2model").resolve()
    surface_path = args.map or root / MAP_REL
    ndf = args.ndf or REPO_ROOT / d.ndf
    params_path = args.params or build / "model" / "params.json"

    if not surface_path.is_file():
        print(f"ndf2model: {args.design} has no model surface map at {surface_path} — "
              f"the map is what says which clause states which parameter", file=sys.stderr)
        return 2
    if not params_path.is_file():
        print(f"ndf2model: no parameter dump at {params_path} — run the `model` stage, or "
              f"`{MODEL_CLI_REL} cycle-model config --out {params_path}`", file=sys.stderr)
        return 2
    surface = NS.load_map(surface_path)
    if NS.json_module(surface) is None:
        print(f"ndf2model: {surface_path} measures a module, not a model's JSON dump",
              file=sys.stderr)
        return 2
    clauses = NS.load_clauses(ndf)
    dump = json.loads(params_path.read_text())

    result = plan(surface, clauses, dump)
    out.mkdir(parents=True, exist_ok=True)
    toml = out / "perf-model.toml"
    toml.write_text(render_toml(result.params, unflatten_index(dump), args.design, result))

    upstream_ok = all(result.gate(n).verdict == PASS for n in ("extract", "consistent", "known"))
    if args.write_only:
        for name in ("accepted", "agrees"):
            result.gate(name).detail = "--write-only"
    elif not upstream_ok:
        for name in ("accepted", "agrees"):
            result.gate(name).detail = "a gate before it failed"
    else:
        cli = root / MODEL_CLI_REL
        accepted = out / "accepted.json"
        ok, why = accept(cli, toml, accepted, args.build_dir or build / "esl" / "gfsim-build",
                          args.python)
        result.gate("accepted").verdict = PASS if ok else FAIL
        result.gate("accepted").detail = why or "the model loads it"
        if not ok:
            result.gate("agrees").detail = "a gate before it failed"
        else:
            ok, why = agreement(surface, clauses, accepted)
            result.gate("agrees").verdict = PASS if ok else FAIL
            result.gate("agrees").detail = why
    record = write_record(out, result)

    print(f"ndf2model: {args.design}: {len(result.params)} parameters written to {toml}")
    for g in result.gates:
        print(f"  {g.name:<11} {g.verdict:<5} {g.detail}")
    print(f"  {len(result.unowned)} parameters no clause states keep the model's defaults")
    print(f"  record: {record}")
    if args.write_only:
        return 0
    return 0 if all(g.verdict == PASS for g in result.gates) else 1


if __name__ == "__main__":
    raise SystemExit(main())
