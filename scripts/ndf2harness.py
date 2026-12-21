#!/usr/bin/env python3
"""Drive a design's NDF to its verification harness, agentically, until a gate says it is done.

    scripts/ndf2harness.py --design fir              # write the harness, round by round
    scripts/ndf2harness.py --design fir --gate-only  # just run the acceptance gate and report
    scripts/ndf2harness.py --design fir --dry-run    # print the brief and the gate, run nothing
    scripts/ndf2harness.py --design fir --rounds 8   # more attempts (default 5)

`scripts/ndf2rtl.py` closes the `impl` stage by writing a design and measuring
it against an oracle. Nothing wrote the ORACLE, so the gate that decides
`ndf2rtl` was itself hand-made per design — the load-bearing gap in "hand me an
NDF and the flow runs" (TODO #88, the hole `harness.yaml` exists to name). This
closes the dataflow half of it: the roles the `ndf2harness` generator owns in
that manifest — the golden model, the cycle reference, the stimulus vocabulary,
the seeded generator, the simulator harness, the optional bulk engine and the
model self-check — written from `designs/<name>/ndf/50-verification/` alone.

WHAT THIS IS, PRECISELY. A loop around a gate, not a code generator —
`ndf2rtl.py`'s shape, for `ndf2rtl.py`'s reason: the one thing an agent cannot
be relied on to report accurately is whether its own work is finished. Each
round hands the agent the design's NDF, the resolved address of every role it
owes, and the output of whatever is currently failing; then THIS SCRIPT re-runs
the gate and decides.

WHO GATES THE GATE-WRITER. The harness this writes is what `ndf2rtl.py`
measures implementations against, so "the agent wrote a plausible oracle" is
exactly the verdict that cannot be trusted here. Three things anchor it:

  * the NDF. A dataflow tree must specify the oracle, the cycle reference and
    the stimulus vocabulary normatively enough to re-implement from
    (`harness.yaml` classes.dataflow.ndf-must-specify; `fir`'s
    `50-verification/model.md` is the class's worked example), and its VER-SELF
    clause states what the model must establish about itself.
  * the `independent` gate, measured HERE on the model module's own AST. An
    oracle that imports the implementation, or names a path into the rtl root
    or the build tree outside a docstring, fails without any agent-written test
    being consulted — a number the oracle takes from the design is a number it
    cannot disagree about.
  * the `selfcheck` gate: the model's own test file, which the VER-SELF
    criteria require to establish the model's properties WITHOUT the device
    under test.

THE GATE, in order, each depending on the one before:

    bound        every role this generator owns resolves to an address —
                 `model=` on the owning clause, the manifest's `harness:`
                 block, or a derived path. `unbound` fails: nothing could
                 write, and no gate could find, an artifact nothing names.
    model        the module at the oracle's address imports, with only the
                 design's test root added to the path
    independent  the model module's imports and non-docstring strings, against
                 the design's rtl root and build tree — checked by this
                 script, not by a test the same agent wrote
    selfcheck    pytest on the model-selfcheck file — the model's own
                 contract, established without the DUT
    dut          pytest over the design's whole test root, when the design has
                 an implementation. Without one it is `n/a` WITH that reason:
                 a fresh NDF runs ndf2harness first and ndf2rtl second, and
                 this suite is then the second one's golden gate.

A gate after a failing one is *blocked*, not failed: reporting five red lines
when the first one is the cause tells the next round to fix five things.

Stdlib only, with the loop machinery — the board, the round runner, the Gate
record — imported from `scripts/ndf2rtl.py`, and the role resolution imported
from `scripts/harness.py`: one copy of each contract, not two that drift.
Transcripts land in `<the design's build root>/ndf2harness/` — `round-N.brief.md`
is what was asked, `round-N.jsonl` the whole event stream, `gates.tsv` plus
`<gate>.log` the verdict it was measured against.
"""
from __future__ import annotations

import argparse
import ast
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as harness_mod                                   # noqa: E402
import ndf2rtl as loop                                          # noqa: E402

design_mod = harness_mod.DM        # ONE design.py instance, harness.py's own
REPO = Path(__file__).resolve().parent.parent
GENERATOR = "ndf2harness"

c = loop.c
Gate = loop.Gate


# ---------------------------------------------------------------- resolution

def owned_roles(manifest: dict) -> list[str]:
    """The roles this generator owes, read from harness.yaml — never restated."""
    return manifest["generators"][GENERATOR].get("writes", [])


def resolve_roles(manifest: dict, design) -> list[dict]:
    out = []
    for name in owned_roles(manifest):
        role = manifest["roles"][name]
        r = harness_mod.resolve(design, name, role)
        r["optional"] = harness_mod.is_optional(role)
        r["title"] = role.get("title", "")
        r["why"] = role.get("why", "")
        out.append(r)
    return out


def role_path(manifest: dict, design, name: str) -> str:
    for r in resolve_roles(manifest, design):
        if r["role"] == name:
            return r["path"]
    return ""


def has_impl(d) -> bool:
    """ndf2rtl's `source` gate, as a question: does an implementation exist?"""
    entry = REPO / d.entry if d.entry else None
    files = list((REPO / d.rtl_root).rglob("*.py")) if d.rtl_root else []
    return bool(entry and entry.is_file()) and bool(files)


# ---------------------------------------------------------------- the gate

def gates_for(d, python: str) -> list[Gate]:
    manifest = harness_mod.load()
    res = {r["role"]: r for r in resolve_roles(manifest, d)}
    oracle = res.get("oracle", {}).get("path", "") or "<unbound>"
    selfcheck = res.get("model-selfcheck", {}).get("path", "") or "<unbound>"
    return [
        Gate("bound", f"harness.py: the {len(res)} roles {GENERATOR} owns resolve",
             ["python-internal:bound"],
             "a role nothing names cannot be written and no gate could find it — bind it in "
             "the design's own design.yaml `harness:` block (an NDF `model=` binding is a "
             "clause edit and needs the change-log approval)"),
        Gate("model", f"import {oracle}",
             ["python-internal:model"],
             "there is no module at the address the oracle resolves to, or it does not import "
             "with only the design's test root on the path"),
        Gate("independent", f"AST of {oracle} vs {d.rtl_root or '<no rtl root>'} and {d.build}",
             ["python-internal:independent"],
             "the model reads the thing it exists to judge — an import under the design's rtl "
             "root, or a non-docstring mention of the rtl root or build tree; an oracle that "
             "reads the implementation agrees with it by construction"),
        Gate("selfcheck", f"pytest {selfcheck}",
             [python, "-m", "pytest", selfcheck, "-q"],
             "the model does not establish its own contract — the design's VER-SELF criteria, "
             "checked without the device under test"),
        Gate("dut", f"pytest {d.tests}",
             [python, "-m", "pytest", d.tests, "-q"],
             "the harness does not hold against the design's implementation — this is the "
             "same suite ndf2rtl.py measures as its golden gate"),
    ]


def _gate_bound(gate: Gate, d) -> None:
    manifest = harness_mod.load()
    rows, bad = [], []
    for r in resolve_roles(manifest, d):
        if r["detail"] == harness_mod.NOT_OWED:
            rows.append(f"{r['role']:<22} optional, unbound — not owed until something binds it")
            continue
        rows.append(f"{r['role']:<22} {r['verdict']:<8} {r['path'] or r['detail']}")
        if r["verdict"] == harness_mod.UNBOUND:
            bad.append(r["role"])
        if r["conflicts"]:
            bad.append(r["role"])
            rows.append(f"{'':<22} CONFLICT also bound to {', '.join(r['conflicts'])} — "
                        "two addresses for one artifact")
    gate.output = "\n".join(rows)
    if bad:
        gate.output += ("\n\nMISSING is fine here — an address whose file is not written yet is "
                        "exactly the state before generation. unbound and CONFLICT are not.")
    gate.status = "fail" if bad else "ok"


def _gate_model(gate: Gate, d, python: str, env: dict) -> None:
    manifest = harness_mod.load()
    path = role_path(manifest, d, "oracle")
    if not path:
        gate.status = "fail"
        gate.output = "the oracle is unbound — the `bound` gate says how to fix that"
        return
    file = REPO / path
    if not file.is_file():
        gate.status = "fail"
        gate.output = f"{path} is bound and not written — write the model module there"
        return
    prog = (
        "import importlib.util, sys\n"
        f"sys.path.insert(0, {str(REPO / d.tests)!r})\n"
        f"spec = importlib.util.spec_from_file_location({file.stem!r}, {str(file)!r})\n"
        "m = importlib.util.module_from_spec(spec)\n"
        f"sys.modules[{file.stem!r}] = m\n"
        "spec.loader.exec_module(m)\n"
        f"print('imported', {path!r})\n"
    )
    proc = subprocess.run([python, "-c", prog], cwd=REPO, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    gate.output = loop.strip_ansi(proc.stdout)
    gate.status = "ok" if proc.returncode == 0 else "fail"


def _docstring_nodes(tree: ast.Module) -> set[int]:
    """The ids of every docstring Constant, so prose ABOUT the rule passes it.

    fir's own oracle says "this module imports nothing from designs/fir/hw/"
    in its docstring; a textual scan would fail the worked example on the
    sentence that states its independence.
    """
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def independence_problems(file: Path, d) -> list[str]:
    """What in a harness module reads the implementation: an import that resolves
    under the design's rtl root, or a non-docstring string naming the rtl root or
    the build tree. Shared with `scripts/ndf2programs.py`, whose corpus answers
    the same question."""
    path = str(file.relative_to(REPO)) if file.is_relative_to(REPO) else str(file)
    if not file.is_file():
        return [f"{path}: no module to check — the gates before this one say why"]
    try:
        tree = ast.parse(file.read_text())
    except SyntaxError as err:
        return [f"{path} does not parse: {err}"]

    problems: list[str] = []
    rtl_root = REPO / d.rtl_root if d.rtl_root else None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # A relative import stays inside the model's own directory; the
            # rtl root is a different tree, so only absolute ones can reach it.
            names = [node.module] if node.module and node.level == 0 else []
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            in_rtl = rtl_root is not None and (
                (rtl_root / f"{top}.py").is_file()
                or (rtl_root / top / "__init__.py").is_file()
                or name.replace(".", "/").startswith(d.rtl_root))
            if in_rtl:
                problems.append(f"line {node.lineno}: imports {name!r}, which resolves "
                                f"under {d.rtl_root}/")

    docstrings = _docstring_nodes(tree)
    needles = [(d.rtl_root, "the implementation source"),
               (d.build, "the design's build tree — the generated Verilog lives there")]
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docstrings:
            for needle, what in needles:
                if needle and needle in node.value:
                    problems.append(f"line {node.lineno}: the string {node.value!r} names "
                                    f"{what}")
    return problems


def _gate_independent(gate: Gate, d) -> None:
    manifest = harness_mod.load()
    path = role_path(manifest, d, "oracle")
    if not path:
        gate.status = "fail"
        gate.output = "no model module to check — the gates before this one say why"
        return
    problems = independence_problems(REPO / path, d)
    gate.output = "\n".join(problems) if problems else (
        f"{path}: no import resolves under {d.rtl_root or '—'}/, and no non-docstring "
        f"string names {d.rtl_root or '—'} or {d.build}")
    gate.status = "fail" if problems else "ok"


def run_gate(gate: Gate, d, python: str, env: dict) -> Gate:
    t0 = time.time()
    if gate.cmd == ["python-internal:bound"]:
        _gate_bound(gate, d)
    elif gate.cmd == ["python-internal:model"]:
        _gate_model(gate, d, python, env)
    elif gate.cmd == ["python-internal:independent"]:
        _gate_independent(gate, d)
    elif gate.key == "dut" and not has_impl(d):
        gate.status = "na"
        gate.output = (f"{d.name} has no implementation yet ({d.entry or 'no rtl.entry'}), so "
                       "there is no hardware for the harness to drive. This is the claim the "
                       "skip makes: the suite this gate would run IS scripts/ndf2rtl.py's "
                       "golden gate, and it runs when that loop does.")
    else:
        loop.run_gate(gate, d, env)
        return gate
    gate.seconds = time.time() - t0
    return gate


def run_all_gates(name: str, python: str, on_change=None) -> tuple[list[Gate], object]:
    """Every gate in order; a gate after a failure is blocked, `na` fails nothing.

    The design is RELOADED here rather than passed in: binding a role is done by
    editing `design.yaml`'s `harness:` block, so a round that fixed `bound` must
    be measured against the manifest it edited, not against a stale load.
    """
    d = design_mod.load(name)
    env = dict(os.environ, PYTHON=python)
    gates = gates_for(d, python)
    failed = False
    for gate in gates:
        if failed:
            gate.status = "blocked"
            gate.output = "not run — an earlier gate failed"
            if on_change:
                on_change(gates)
            continue
        gate.status = "running"
        if on_change:
            on_change(gates)
        run_gate(gate, d, python, env)
        failed = gate.status == "fail"
        if on_change:
            on_change(gates)
    return gates, d


def green(gates: list[Gate]) -> bool:
    return all(g.status in ("ok", "na") for g in gates)


# ---------------------------------------------------------------- the brief

# The class's worked example, shown to the agent for any OTHER design. When the
# target is fir itself these are the files being written, and pointing at them
# would invite copying the previous answer instead of transcribing the clauses
# — the NDF is written to be re-implemented from, and this loop is what tests
# that sentence.
WORKED_EXAMPLE = [
    ("designs/fir/tests/fir6_model.py", "one module carrying oracle, mixed oracle, cycle "
                                        "reference, vocabulary and PRNG, every rule citing "
                                        "the clause it transcribes"),
    ("designs/fir/tests/test_model.py", "the self-check: every VER-SELF criterion, "
                                        "established without the DUT"),
    ("designs/fir/tests/fir6_sim.py", "the Verilator harness — builds the artifact once, "
                                      "drives Cycle records, FAILS (never skips) when a "
                                      "tool is missing"),
    ("designs/fir/tests/sim/fir6_sim.cpp", "the optional bulk engine, admissible only "
                                           "because the suite pins it first"),
    ("designs/fir/tests/conftest.py", "the test-root bootstrap: sys.path from the file's "
                                      "own tree, the sim fixture, the needs_sim marker "
                                      "derived rather than hand-written"),
]


def build_brief(d, gates: list[Gate], round_no: int, python: str) -> str:
    manifest = harness_mod.load()
    ndf_files = sorted(str(p.relative_to(REPO)) for p in (REPO / d.ndf).rglob("*.md"))

    roles = []
    for r in resolve_roles(manifest, d):
        opt = " *(optional)*" if r["optional"] else ""
        if r["detail"] == harness_mod.NOT_OWED:
            where = ("no address — write it only if the clause counts need it, and bind it "
                     "in the manifest when you do")
        elif r["verdict"] == harness_mod.UNBOUND:
            where = ("no address yet — bind it with an entry in "
                     f"`designs/{d.name}/design.yaml`'s `harness:` block before writing it")
        elif r["verdict"] == harness_mod.NA:
            where = f"n/a for this design — {r['detail']}"
        else:
            where = f"`{r['path']}` ({r['verdict']}, bound by {r['via']})"
        why = "\n".join(f"    {line}" for line in r["why"].splitlines())
        roles.append(f"- **{r['role']}**{opt} — {r['title']}\n  {where}\n{why}")
    role_block = "\n".join(roles)

    example = "\n".join(f"  - `{p}` — {why}" for p, why in WORKED_EXAMPLE
                        if (REPO / p).is_file() and not p.startswith(f"designs/{d.name}/"))
    if example:
        example = ("The class's worked example is `fir`'s harness. Read these for shape and "
                   "rigour — then transcribe YOUR design's clauses, not fir's:\n\n" + example)
    else:
        example = ("This design's own harness is the class's worked example, and it is what "
                   "you are writing. There is nothing to copy from: the NDF's "
                   "`50-verification/` is written to be re-implemented from, and this loop "
                   "exists to prove that sentence.")

    gate_list = "\n".join(
        f"  {i + 1}. **{g.key}** — `{g.what}`\n     a failure means: {g.explain}"
        for i, g in enumerate(gates))

    head = f"""# Write the verification harness for `{d.name}`, from its NDF

You are writing the VERIFICATION HARNESS for **{d.title}** — the oracle and its
satellites, the fixed gate `scripts/ndf2rtl.py` measures implementations
against. You are NOT implementing the design, and you MUST NOT read its
implementation: an oracle that reads the thing it judges cannot disagree with
it, and the `independent` gate below fails that structurally, on the module's
own AST.

The complete normative description already exists and is the authority for
every fact you need:

  `{d.ndf}/` — {len(ndf_files)} files. `50-verification/` owns this task: it
  specifies the oracle, the cycle reference and the stimulus vocabulary
  normatively enough to re-implement from. Read the whole tree — the
  verification clauses refine and depend on the rest.

  Query it with `scripts/ndf.py --design {d.name} check` (the linter),
  `scripts/ndf.py --design {d.name} trace <ID>` (the refinement subtree).
  `scripts/harness.py show {d.name}` prints every role resolved;
  `scripts/harness.py classes` prints what conformance means for this class.

## The roles, and where each one goes — and nowhere else

Every artifact below lives under `{d.tests}/`. Write each one at its resolved
address — the address is the contract that lets a gate find it:

{role_block}

Binding a role that has no address is done in `designs/{d.name}/design.yaml`'s
`harness:` block. Do NOT edit an NDF clause to bind one (`model=` is a clause
edit and needs the approval `NDF_changes.md` requires) — if the NDF ought to
carry a binding it does not, record an open question under `{d.ndf}/open/`
instead and bind it in the manifest for now.

## What "done" means — the acceptance gate

`scripts/ndf2harness.py --design {d.name}` re-runs this after your turn ends,
and its verdict is the one that counts. Run it yourself as you go:

```sh
scripts/ndf2harness.py --design {d.name} --gate-only
```

{gate_list}

## Ground rules from this repository

- `{d.ndf}/` is ground truth. Every rule in the model is a transcription of a
  clause: **cite the clause ID in a comment at the point it is used**, so the
  value stays checkable. `.agents/rules/repository.md` requires this.
- Never diverge from a clause silently. If the NDF does not state a fact you
  need, or states two that conflict, record it — an open question under
  `{d.ndf}/open/` or a decision under `decisions/` — and say so in your final
  message. Guessing and moving on is the one failure this whole format exists
  to prevent.
- This repository holds four designs. Write only under `{d.tests}/` (plus the
  `harness:` block of this design's own `design.yaml` if a role needs binding).
  Do not touch another design's tree or build root.
- A conformance harness that cannot run must FAIL, never skip: a missing
  simulator, a count configured below a clause's stated floor, an unbuilt
  artifact — each is an error that says what is missing, not a green test.
- Generated files stay under `{d.build}/` and are git-ignored. Do not commit
  anything; do not run git. **Never delete `{d.build}/ndf2harness/`** — it is
  this wrapper's transcript of the round you are in.
- Comment density and naming: match the worked example below.

## The worked example

{example}
"""

    if round_no == 1:
        return head + f"""
## This round

Nothing has been measured green yet. Read `50-verification/` first and list,
for each role, the clauses that own it. Then write the model module and its
self-check before anything else — they are the gate every later artifact is
measured against — and iterate with `--gate-only` until the gate is green.
"""

    failing = [g for g in gates if g.status == "fail"]
    blocked = [g for g in gates if g.status == "blocked"]
    passing = [g for g in gates if g.status in ("ok", "na")]
    body = [f"\n## This round — round {round_no}\n",
            "The harness exists and the gate is not green yet.\n"]
    if passing:
        body.append("Passing, do not break these: "
                    + ", ".join(f"`{g.key}`" for g in passing) + ".\n")
    for g in failing:
        tail = "\n".join(g.output.strip().splitlines()[-60:])
        body.append(f"\n### `{g.key}` FAILS — `{g.what}`\n")
        body.append(f"{g.explain}\n")
        body.append("```text\n" + tail + "\n```\n")
    if blocked:
        body.append("\nNot reached yet, because the gate above stops first: "
                    + ", ".join(f"`{g.key}`" for g in blocked) + ".\n")
    body.append(
        "\nFix the cause, not the symptom, and re-check against the NDF clause that owns "
        "the behaviour rather than against the error message alone. A harness weakened "
        "until it passes is worse than a red gate: every later implementation is measured "
        "against it.\n")
    return head + "".join(body)


# ---------------------------------------------------------------- reporting

def write_record(d, gates: list[Gate], rounds: int) -> Path:
    out = REPO / d.build / GENERATOR
    out.mkdir(parents=True, exist_ok=True)
    tsv = out / "gates.tsv"
    with tsv.open("w") as fh:
        fh.write(f"# scripts/ndf2harness.py --design {d.name} — {rounds} round(s), "
                 f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("# gate\tverdict\tseconds\tcommand\n")
        for g in gates:
            fh.write(f"{g.key}\t{g.status}\t{g.seconds:.1f}\t{g.what}\n")
    for g in gates:
        (out / f"{g.key}.log").write_text(g.output or "")
    return tsv


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="ndf2harness.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", default="fir", help="design under designs/ (default: fir)")
    ap.add_argument("--rounds", type=int, default=5, help="maximum agent rounds (default: 5)")
    ap.add_argument("--gate-only", action="store_true",
                    help="run the acceptance gate and report; spawn no agent")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the brief and the gate, run nothing")
    ap.add_argument("--model", default=None, help="model for the agent (default: the CLI's)")
    ap.add_argument("--permission-mode", default="acceptEdits",
                    help="passed to agent (default: acceptEdits)")
    ap.add_argument("--allow", action="append", default=[],
                    help="an extra --allowedTools entry; repeatable")
    ap.add_argument("--timeout", type=int, default=3600,
                    help="per-round wall-clock cap in seconds (default: 3600, 0 for none)")
    ap.add_argument("--no-live", action="store_true", help="plain lines, no redrawn board")
    ap.add_argument("--python", default=os.environ.get("PYTHON", sys.executable),
                    help="interpreter for the model import and the test gates")
    args = ap.parse_args(argv)

    d = design_mod.load(args.design)
    manifest = harness_mod.load()

    served = set()
    for name in owned_roles(manifest):
        served.update(harness_mod.role_classes(manifest["roles"][name]))
    if d.harness_class not in served:
        counterpart = {"compute": "ndf2programs"}.get(d.harness_class, "no generator yet")
        print(f"ndf2harness: every role this generator owns belongs to the "
              f"{'/'.join(sorted(served))} class, and '{d.name}' is class "
              f"'{d.harness_class or '(none declared)'}'.\n"
              f"  Its harness is a different shape — programs plus expected event streams,\n"
              f"  not a golden model — and its generator is {counterpart} (harness.yaml).",
              file=sys.stderr)
        return 2
    if not d.tests:
        print(f"ndf2harness: design '{d.name}' declares no test root in "
              f"{d.dir}/design.yaml — a harness has nowhere to live.", file=sys.stderr)
        return 2
    if not (REPO / d.ndf).is_dir():
        print(f"ndf2harness: no NDF tree at {d.ndf}", file=sys.stderr)
        return 2

    board = loop.Board(d, args.rounds, live=not args.no_live, prog=GENERATOR)
    gates = gates_for(d, args.python)

    if args.dry_run:
        print(build_brief(d, gates, 1, args.python))
        print("\n" + "=" * 78 + "\nThe gate that ends the loop:\n")
        print(loop.gate_table(gates))
        return 0

    # ------------------------------------------------------------ gate first
    # A harness may already exist — fir's does, hand-written — or be half
    # finished from an earlier run. Measuring before spawning anything is what
    # makes a re-run cheap and `--gate-only` the same code path as the loop's.
    board.gates = gates
    board.refresh()
    gates, d = run_all_gates(d.name, args.python,
                             on_change=lambda g: setattr(board, "gates", g) or board.refresh())
    board.gates = gates

    if args.gate_only:
        board.settle()
        print(loop.gate_table(gates))
        failing = [g for g in gates if g.status == "fail"]
        for g in failing:
            print(f"\n{c.red}{g.key} failed{c.reset} — {g.explain}\n")
            print("\n".join(g.output.strip().splitlines()[-40:]))
        write_record(d, gates, 0)
        return 0 if not failing else 1

    rounds_run = 0
    for n in range(1, args.rounds + 1):
        if green(gates):
            break
        rounds_run = n
        r = loop.Round(number=n, total=args.rounds)
        board.round = r
        board.refresh()

        brief = build_brief(d, gates, n, args.python)
        out = REPO / d.build / GENERATOR
        out.mkdir(parents=True, exist_ok=True)
        (out / f"round-{n}.brief.md").write_text(brief)

        rc = loop.run_round(brief, board, r, out / f"round-{n}.jsonl", model=args.model,
                            permission_mode=args.permission_mode,
                            allow=loop.DEFAULT_TOOLS + EXTRA_TOOLS + args.allow,
                            timeout=args.timeout)

        r.activity = "re-running the gate"
        board.refresh()
        gates, d = run_all_gates(d.name, args.python,
                                 on_change=lambda g: setattr(board, "gates", g)
                                 or board.refresh())
        board.gates = gates

        passed = sum(1 for g in gates if g.status in ("ok", "na"))
        board.line(f"  {c.dim}round {n}: {r.tools} tool call(s), "
                   f"{loop.hms(time.time() - r.started)}, ${r.cost:.2f} — "
                   f"{passed}/{len(gates)} gate(s) green"
                   f"{'  ' + c.red + r.error + c.reset if r.error else ''}{c.reset}")
        if rc != 0 and not any(g.status == "ok" for g in gates):
            board.line(f"  {c.red}agent exited {rc} and nothing passed — stopping{c.reset}")
            break

    board.round = None
    board.settle()

    print(loop.gate_table(gates))
    print()
    tsv = write_record(d, gates, rounds_run)
    print(f"  record   {tsv.relative_to(REPO)}")
    if green(gates):
        na = [g for g in gates if g.status == "na"]
        print(f"  {c.green}every gate green{c.reset} after {rounds_run} round(s) — "
              f"{d.name} has a verification harness.")
        if na:
            print(f"  n/a      {', '.join(g.key for g in na)} — "
                  f"{na[0].output.splitlines()[0]}")
        print(f"  next     scripts/ndf2rtl.py --design {d.name}")
        return 0

    failing = [g for g in gates if g.status == "fail"]
    print(f"  {c.yellow}not finished{c.reset} after {rounds_run} round(s): "
          f"{', '.join(g.key for g in failing)} still failing.")
    for g in failing:
        print(f"\n  {c.red}{g.key}{c.reset} — {g.explain}")
        print("\n".join("    " + line for line in g.output.strip().splitlines()[-25:]))
    print(f"\n  Continue with more rounds:  scripts/ndf2harness.py --design {d.name} "
          f"--rounds {args.rounds}")
    return 1


# The agent may query the two manifests, run this wrapper's own gate, and run
# the conformance driver its sim-harness serves — the fir proof run asked for
# conform.sh three times and was denied three times before this was added. The
# rest of the allowlist is ndf2rtl's, and stays one list on purpose.
EXTRA_TOOLS = [
    "Bash(scripts/ndf2harness.py:*)",
    "Bash(scripts/harness.py:*)",
    "Bash(hdl/scripts/conform.sh:*)",
    "Bash(bash hdl/scripts/conform.sh:*)",
]


if __name__ == "__main__":
    sys.exit(main())
