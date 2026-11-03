#!/usr/bin/env python3
"""Drive a design's L2 mechanism clauses to its performance model's code, agentically, until a gate says it is done.

    scripts/ndf2perfsim.py --design <d>              # write the model, round by round
    scripts/ndf2perfsim.py --design <d> --gate-only  # just run the acceptance gate and report
    scripts/ndf2perfsim.py --design <d> --dry-run    # print the brief and the gate, run nothing
    scripts/ndf2perfsim.py --design <d> --rounds 3   # more attempts (default 3)

`ndf2perfsim` in `harness.yaml` (TODO #154, the harness tree's MAN-GEN-006). A
design's performance model is two things: the NUMBERS it simulates with, which
`scripts/ndf2model.py` writes from the clauses that state them (`perf-params`),
and the CODE that simulates — the pipeline, the rename, the queues and the
engines as the L2 clauses describe them (`perf-model`). This writes the second.

WHAT THIS IS, PRECISELY. `ndf2harness.py`'s shape, for its reason: a loop around
a gate, not a code generator. Each round hands the agent the design's NDF, the
address the model lives at, the contract it must keep with the flow, and the
output of whatever gate is failing; then THIS SCRIPT re-runs the gate and
decides. An agent cannot be relied on to say whether its own model is finished.

WHO GATES THE MODEL-WRITER. A performance model exists to be a second,
independent description of the microarchitecture — the `perf` stage holds its
cycle counts against the RTL's. So:

  * the `independent` gate is measured HERE, over every source file at the
    model's address: no include, import or path that reaches the design's RTL
    root or the RTL's outputs in the build tree. A model that reads the RTL
    agrees with it by construction.
  * the `params` gate is `ndf2model`'s, run against the model just built: its
    parameter dump must carry every parameter the design's model surface map
    names, the generated configuration must load, and what the model then
    reports it runs with must agree with every clause row. The numbers half and
    the code half meet here; neither can drift from the clauses alone.
  * the `replay` gate replays the design's whole trace corpus (`program-corpus`)
    through the stage's own command. A model that builds, loads its numbers and
    loses a kernel has not modelled the design.

THE GATE, in order, each depending on the one before (a gate after a failing
one is *blocked*, not failed):

    bound        `perf-model` resolves to an address, and so does the corpus
                 it replays. `perf-params` may be unbound — `params` then reads
                 the clauses afresh, which it does anyway
    independent  no source file under the model's address reaches the RTL root
                 or the RTL's build outputs, outside a comment or docstring
    build        the model's own CLI builds its binary into this generator's
                 tree, not the `esl` stage's
    params       the built model's parameter dump, then `scripts/ndf2model.py`
                 over it: extract, consistent, known, accepted, agrees
    replay       the model's corpus command over the `program-corpus` traces,
                 exit 0 (every trace replayed); the totals are recorded

The model's CLI is the one the `esl` and `model` stages already call —
`designs/<name>/model/scripts/cycle_model.py`, `cycle-model build-shim | config |
corpus` — and is part of the contract, not the agent's to rename.

Stdlib only, with the loop machinery imported from `scripts/ndf2rtl.py` and the
role resolution from `scripts/harness.py`. Transcripts and evidence land in
`<the design's build root>/ndf2perfsim/`: `round-N.brief.md`, `round-N.jsonl`,
`gates.tsv` plus `<gate>.log`, and the gates' own build and replay trees.
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as harness_mod                                   # noqa: E402
import ndf2rtl as loop                                          # noqa: E402

design_mod = harness_mod.DM
REPO = Path(__file__).resolve().parent.parent
GENERATOR = "ndf2perfsim"
MODEL_CLI_REL = "model/scripts/cycle_model.py"     # the esl/model stages' own entry point
MAP_REL = "model/tests/data/ndf_model_surface.yaml"

# Build-tree subdirectories the model may name: what the model's own stages and
# generators write. Everything else under the build root is the RTL's — the
# emitted Verilog and MLIR, synth, the RTL simulator — and is off limits.
MODEL_BUILD_DIRS = ("esl", "model", "ndf2model", GENERATOR, "perf", "cycle", "ptoas")

SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl",
                   ".py", ".cmake", ".txt", ".sh", ".toml", ".json", ".yaml", ".yml"}
SKIP_DIRS = {"tests", "docs", "build", "__pycache__", ".git"}

c = loop.c
Gate = loop.Gate


# ---------------------------------------------------------------- resolution

def resolve(manifest: dict, d, name: str) -> dict:
    r = harness_mod.resolve(d, name, manifest["roles"][name])
    r["optional"] = harness_mod.is_optional(manifest["roles"][name])
    return r


def model_dir(manifest: dict, d) -> Path | None:
    r = resolve(manifest, d, "perf-model")
    return REPO / r["path"] if r["path"] else None


def out_dir(d) -> Path:
    return REPO / d.build / GENERATOR


# ---------------------------------------------------------------- the gate

def gates_for(d, python: str) -> list[Gate]:
    manifest = harness_mod.load()
    where = model_dir(manifest, d)
    rel = where.relative_to(REPO) if where else "<unbound>"
    out = out_dir(d).relative_to(REPO)
    return [
        Gate("bound", "harness.py: perf-model and program-corpus resolve",
             ["python-internal:bound"],
             "the model, or the corpus it replays, has no address — bind it in the design's "
             "own design.yaml `harness:` block (an NDF `perf-model=` binding is a clause edit "
             "and needs the change-log approval)"),
        Gate("independent", f"sources under {rel} vs {d.rtl_root or '<no rtl root>'} and "
                            f"{d.build}'s RTL outputs",
             ["python-internal:independent"],
             "the model reads the thing its cycle counts are compared against — an include, "
             "import or path that reaches the design's RTL root or the RTL's build outputs; "
             "a model that reads the RTL agrees with it by construction"),
        Gate("build", f"{MODEL_CLI_REL} cycle-model build-shim --build-dir {out}/build",
             ["python-internal:build"],
             "the model does not build through its own CLI — the command the esl stage runs "
             "before it replays anything"),
        Gate("params", f"cycle-model config, then scripts/ndf2model.py --params <that dump>",
             ["python-internal:params"],
             "the model's parameters do not meet the clauses: a parameter the surface map "
             "names is missing from the dump, the generated configuration does not load, or "
             "what the model then runs with disagrees with a clause row"),
        Gate("replay", f"{MODEL_CLI_REL} cycle-model corpus --traces <program-corpus>",
             ["python-internal:replay"],
             "a trace in the design's corpus does not replay — the model has not modelled "
             "what the design runs"),
    ]


def _gate_bound(gate: Gate, d) -> None:
    manifest = harness_mod.load()
    rows, bad = [], []
    for name in ("perf-model", "program-corpus", "perf-params"):
        r = resolve(manifest, d, name)
        if r["detail"] == harness_mod.NOT_OWED:
            rows.append(f"{name:<16} optional, unbound")
            if name != "perf-params":
                bad.append(name)
            continue
        rows.append(f"{name:<16} {r['verdict']:<8} {r['path'] or r['detail']}")
        if r["verdict"] in (harness_mod.UNBOUND, harness_mod.NA) and name != "perf-params":
            bad.append(name)
        if r["conflicts"]:
            bad.append(name)
            rows.append(f"{'':<16} CONFLICT also bound to {', '.join(r['conflicts'])}")
    corpus = resolve(manifest, d, "program-corpus")
    if corpus["path"] and not (REPO / corpus["path"]).is_dir():
        bad.append("program-corpus")
        rows.append(f"{'':<16} {corpus['path']} is not a directory of traces")
    gate.output = "\n".join(rows)
    if bad:
        gate.output += "\n\nnot bound: " + ", ".join(sorted(set(bad)))
    gate.status = "fail" if bad else "ok"


# -- independent ---------------------------------------------------------------

_C_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_HASH_COMMENT = re.compile(r"(?m)(^|\s)#(?!include|pragma|define|if|endif|else|elif|undef)[^\n]*")
_INCLUDE = re.compile(r'(?m)^\s*#\s*include\s*[<"]([^>"]+)[>"]')
_REL_PATH = re.compile(r"(?:\.\./)+[\w.\-/]*")


def _code_text(path: Path, src: str) -> str:
    """The file with its comments removed, so prose ABOUT independence passes."""
    if path.suffix in {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl"}:
        return _C_COMMENT.sub(" ", src)
    if path.suffix in {".cmake", ".txt", ".sh", ".toml", ".yaml", ".yml"} or path.name == "CMakeLists.txt":
        return _HASH_COMMENT.sub(r"\1", src)
    return src


def _python_problems(path: Path, src: str, rel: str, d, needles) -> list[str]:
    try:
        tree = ast.parse(src)
    except SyntaxError as err:
        return [f"{rel}: does not parse: {err}"]
    out = []
    rtl_root = REPO / d.rtl_root if d.rtl_root else None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module] if node.module and node.level == 0 else []
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if rtl_root is not None and ((rtl_root / f"{top}.py").is_file()
                                         or (rtl_root / top / "__init__.py").is_file()):
                out.append(f"{rel}:{node.lineno}: imports {name!r}, which resolves under "
                           f"{d.rtl_root}/")
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                docstrings.add(id(body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docstrings:
            for hit in _needle_hits(node.value, needles):
                out.append(f"{rel}:{node.lineno}: the string {node.value[:80]!r} names {hit}")
    return out


def _needle_hits(text: str, needles) -> list[str]:
    hits = []
    for pattern, what in needles:
        if pattern.search(text):
            hits.append(what)
    return hits


def rtl_needles(d) -> list[tuple[re.Pattern, str]]:
    """What the model must not name: the RTL root, and the build tree outside the model's dirs."""
    needles = []
    if d.rtl_root:
        needles.append((re.compile(re.escape(d.rtl_root.rstrip("/")) + r"(/|\b)"),
                        f"the RTL root {d.rtl_root}"))
    if d.build:
        allowed = "|".join(MODEL_BUILD_DIRS)
        needles.append((re.compile(re.escape(d.build.rstrip("/")) + rf"/(?!(?:{allowed})(?:/|\b))"),
                        f"the RTL's outputs under {d.build}"))
    return needles


def _show(path: Path) -> str:
    return str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)


def independence_problems(where: Path, d) -> list[str]:
    needles = rtl_needles(d)
    rtl_root = (REPO / d.rtl_root).resolve() if d.rtl_root else None
    rtl_build = (REPO / d.build).resolve() if d.build else None
    problems: list[str] = []

    def reaches_rtl(target: Path) -> str:
        t = target.resolve()
        if rtl_root and (t == rtl_root or rtl_root in t.parents):
            return f"the RTL root {d.rtl_root}"
        if rtl_build and rtl_build in t.parents:
            first = t.relative_to(rtl_build).parts[0]
            if first not in MODEL_BUILD_DIRS:
                return f"the RTL's outputs under {d.build} ({first})"
        return ""

    for path in sorted(where.rglob("*")):
        rel_parts = path.relative_to(where).parts
        if not path.is_file() or any(p in SKIP_DIRS for p in rel_parts[:-1]):
            continue
        if path.suffix not in SOURCE_SUFFIXES and path.name != "CMakeLists.txt":
            continue
        rel = _show(path)
        try:
            src = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if path.suffix == ".py":
            problems += _python_problems(path, src, rel, d, needles)
            continue
        code = _code_text(path, src)
        for lineno, line in enumerate(code.splitlines(), 1):
            for hit in _needle_hits(line, needles):
                problems.append(f"{rel}:{lineno}: names {hit}: {line.strip()[:100]}")
            for m in _INCLUDE.finditer(line):
                hit = reaches_rtl(path.parent / m.group(1))
                if hit:
                    problems.append(f"{rel}:{lineno}: #include {m.group(1)!r} resolves into {hit}")
            for m in _REL_PATH.finditer(line):
                hit = reaches_rtl(path.parent / m.group(0))
                if hit:
                    problems.append(f"{rel}:{lineno}: the path {m.group(0)!r} reaches {hit}")
    return sorted(set(problems))


def _gate_independent(gate: Gate, d) -> None:
    where = model_dir(harness_mod.load(), d)
    if not (where and where.is_dir()):
        gate.status = "fail"
        gate.output = f"no model directory at {where} — write the model there"
        return
    problems = independence_problems(where, d)
    n = sum(1 for p in where.rglob("*") if p.is_file() and p.suffix in SOURCE_SUFFIXES
            and not any(x in SKIP_DIRS for x in p.relative_to(where).parts[:-1]))
    gate.output = "\n".join(problems) if problems else (
        f"{n} source file(s) under {where.relative_to(REPO)}: none reaches "
        f"{d.rtl_root or '—'}/ or the RTL's outputs under {d.build}")
    gate.status = "fail" if problems else "ok"


# -- build, params, replay -----------------------------------------------------

def _run(cmd: list[str], env: dict, log: list[str]) -> int:
    log.append("$ " + " ".join(str(x) for x in cmd))
    proc = subprocess.run([str(x) for x in cmd], cwd=REPO, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.append(loop.strip_ansi(proc.stdout).rstrip())
    log.append(f"[exit {proc.returncode}]")
    return proc.returncode


def _binary(d) -> Path | None:
    found = [p for p in (out_dir(d) / "build").rglob("gfsim") if p.is_file() and os.access(p, os.X_OK)]
    return found[0] if found else None


def _gate_build(gate: Gate, d, python: str, env: dict) -> None:
    cli = REPO / "designs" / d.name / MODEL_CLI_REL
    log: list[str] = []
    if not cli.is_file():
        gate.status, gate.output = "fail", f"no model CLI at {cli.relative_to(REPO)}"
        return
    rc = _run([python, cli, "cycle-model", "build-shim", "--build-dir", out_dir(d) / "build"],
              env, log)
    binary = _binary(d)
    if rc == 0 and binary is None:
        log.append("build-shim exited 0 and left no executable `gfsim` under the build dir")
    gate.output = "\n".join(log)
    gate.status = "ok" if rc == 0 and binary else "fail"


def _gate_params(gate: Gate, d, python: str, env: dict) -> None:
    cli = REPO / "designs" / d.name / MODEL_CLI_REL
    out = out_dir(d)
    dump = out / "params.json"
    log: list[str] = []
    rc = _run([python, cli, "cycle-model", "config", "--out", dump, "--binary", _binary(d)],
              env, log)
    if rc == 0:
        rc = _run([python, REPO / "scripts" / "ndf2model.py", "--design", d.name,
                   "--out", out / "ndf2model", "--params", dump,
                   "--build-dir", out / "build", "--python", python], env, log)
    gate.output = "\n".join(log)
    gate.status = "ok" if rc == 0 else "fail"


def _gate_replay(gate: Gate, d, python: str, env: dict) -> None:
    manifest = harness_mod.load()
    corpus = REPO / resolve(manifest, d, "program-corpus")["path"]
    cli = REPO / "designs" / d.name / MODEL_CLI_REL
    replay = out_dir(d) / "replay"
    log: list[str] = []
    rc = _run([python, cli, "cycle-model", "corpus", "--out-dir", replay, "--traces", corpus,
               "--binary", _binary(d)], env, log)
    index = replay / "corpus.tsv"
    if index.is_file():
        rows = [ln for ln in index.read_text().splitlines() if ln and not ln.startswith("#")]
        log.append(f"\n{index.relative_to(REPO)}: {max(len(rows) - 1, 0)} trace row(s)")
        log += rows[:3] + (["…"] if len(rows) > 3 else [])
    gate.output = "\n".join(log)
    gate.status = "ok" if rc == 0 else "fail"


INTERNAL = {"python-internal:bound": lambda g, d, p, e: _gate_bound(g, d),
            "python-internal:independent": lambda g, d, p, e: _gate_independent(g, d),
            "python-internal:build": _gate_build,
            "python-internal:params": _gate_params,
            "python-internal:replay": _gate_replay}


def run_gate(gate: Gate, d, python: str, env: dict) -> Gate:
    t0 = time.time()
    INTERNAL[gate.cmd[0]](gate, d, python, env)
    gate.seconds = time.time() - t0
    return gate


def run_all_gates(name: str, python: str, on_change=None) -> tuple[list[Gate], object]:
    """Every gate in order; one after a failure is blocked. The design is reloaded,
    because a round that binds a role does it by editing design.yaml."""
    d = design_mod.load(name)
    env = dict(os.environ, PYTHON=python)
    out_dir(d).mkdir(parents=True, exist_ok=True)
    gates = gates_for(d, python)
    failed = False
    for gate in gates:
        if failed:
            gate.status, gate.output = "blocked", "not run — an earlier gate failed"
        else:
            gate.status = "running"
            if on_change:
                on_change(gates)
            run_gate(gate, d, python, env)
            failed = gate.status == "fail"
        if on_change:
            on_change(gates)
    return gates, d


def green(gates: list[Gate]) -> bool:
    return all(g.status == "ok" for g in gates)


# ---------------------------------------------------------------- the brief

def build_brief(d, gates: list[Gate], round_no: int) -> str:
    manifest = harness_mod.load()
    where = model_dir(manifest, d)
    rel = where.relative_to(REPO) if where else "<unbound>"
    corpus = resolve(manifest, d, "program-corpus")["path"] or "<unbound>"
    mechanism = [str(p.relative_to(REPO)) for sub in ("10-architecture", "20-behavior")
                 for p in sorted((REPO / d.ndf / sub).glob("*.md"))]
    role = manifest["roles"]["perf-model"]
    gen = manifest["generators"][GENERATOR]
    esl = manifest["stages"]["esl"]["owner"].strip()
    model_stage = manifest["stages"]["model"]["owner"].strip()
    gate_list = "\n".join(f"  {i + 1}. **{g.key}** — `{g.what}`\n     a failure means: {g.explain}"
                          for i, g in enumerate(gates))
    present = sorted(str(p.relative_to(REPO)) for p in where.rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts
                     and "fixtures" not in p.parts)[:80] if where and where.is_dir() else []
    present_block = "\n".join(f"  - `{p}`" for p in present) or "  (nothing yet)"

    head = f"""# Write the performance model for `{d.name}`, from its NDF

You are writing the PERFORMANCE MODEL for **{d.title}**: the trace-driven
simulator that says roughly when things happen — the pipeline, the rename, the
queues, the engines and the memory path as the L2 mechanism clauses describe
them. It is the `esl` rung of the model ladder, and the `perf` stage holds its
cycle counts against the RTL's. That comparison means something only if the two
were written independently, so you MUST NOT read the design's implementation
(`{d.rtl_root}/`) or the RTL's outputs in `{d.build}/`; the `independent` gate
fails any source file that reaches them.

## The role

**perf-model** — {role.get('title', '')}

{role.get('why', '').strip()}

**What this generator owes** (`harness.yaml` generators.{GENERATOR}):

{gen.get('note', '').strip()}

## Where it lives, and the contract it keeps

The model lives at `{rel}/` and nowhere else. These are there now:

{present_block}

Whatever is there is your starting point; the gate decides what is missing. Some
of it is contract rather than model, and is not yours to change:

- **The CLI.** `{rel}/scripts/cycle_model.py` is what the flow calls. The
  stages run, verbatim:

      esl:   {esl}
      model: {model_stage.replace(chr(10), chr(10) + '             ')}

  `cycle-model build-shim | config | corpus` must keep working with those
  arguments, and the built binary must be called `gfsim`.
- **The parameter dump.** `cycle-model config --out F [--config T]` writes the
  parameters the model runs with as JSON. Its sections and keys are fixed by
  the design's model surface map, `designs/{d.name}/{MAP_REL}`: every symbol
  it names must be in the dump (flattened `SECTION_KEY` in upper case), and a
  `--config` TOML in the same sections must be loaded and reflected. Read the
  map: its `facts` rows say which clause states which parameter.
- **The trace corpus**, `{corpus}/` (`program-corpus`): the traces the model
  replays. Their format is the trace frontend's; every one must replay.
- **The tests** under `{rel}/tests/` are the `model` stage's. Run them; where
  one pins a behaviour of the old model that no clause states, say so in your
  final message rather than bending the model to it or deleting the test.

## The NDF is the authority

The mechanism clauses are in `{d.ndf}/10-architecture/` and `20-behavior/`
({len(mechanism)} files). Read them all, and the rest of the tree they refine
and depend on. Query with `scripts/ndf.py --design {d.name} check` and
`scripts/ndf.py --design {d.name} trace <ID>`.

- Every mechanism the model implements cites the clause it transcribes, in a
  comment at the point it is used, so the model stays checkable against the tree.
- Parameters (widths, depths, latencies) are not hard-coded: they are fields of
  the model's configuration with the defaults the clauses state, because
  `scripts/ndf2model.py` writes them from the clauses and the `params` gate
  checks that the model takes them.
- Never diverge from a clause silently. Where the NDF does not state what you
  need, model the simplest thing consistent with it, and record the gap as an
  open question under `{d.ndf}/open/` — then name it in your final message.
- Write only under `{rel}/` (and `{d.ndf}/open/` for questions). Do not run
  git. Never delete `{out_dir(d).relative_to(REPO)}/` — it is this wrapper's
  transcript of the round you are in.

## What "done" means — the acceptance gate

`scripts/ndf2perfsim.py --design {d.name}` re-runs this after your turn ends,
and its verdict is the one that counts. Run it yourself as you go:

```sh
scripts/ndf2perfsim.py --design {d.name} --gate-only
```

{gate_list}
"""
    if round_no == 1:
        return head + """
## This round

Read the mechanism clauses first and list, for each part of the model, the
clauses that own it. Make the model build and dump its parameters before
anything else — `params` is the gate every later one depends on — then make
every trace replay, iterating with `--gate-only` until the gate is green.
"""
    body = [f"\n## This round — round {round_no}\n"]
    passing = [g.key for g in gates if g.status == "ok"]
    if passing:
        body.append("Passing, do not break these: " + ", ".join(f"`{k}`" for k in passing) + ".\n")
    for g in gates:
        if g.status == "fail":
            tail = "\n".join(g.output.strip().splitlines()[-60:])
            body.append(f"\n### `{g.key}` FAILS — `{g.what}`\n\n{g.explain}\n\n```text\n{tail}\n```\n")
    blocked = [g.key for g in gates if g.status == "blocked"]
    if blocked:
        body.append("\nNot reached yet: " + ", ".join(f"`{k}`" for k in blocked) + ".\n")
    body.append("\nFix the cause against the clause that owns the behaviour, not the error "
                "message alone.\n")
    return head + "".join(body)


# ---------------------------------------------------------------- reporting

def write_record(d, gates: list[Gate], rounds: int) -> Path:
    out = out_dir(d)
    out.mkdir(parents=True, exist_ok=True)
    tsv = out / "gates.tsv"
    with tsv.open("w") as fh:
        fh.write(f"# scripts/ndf2perfsim.py --design {d.name} — {rounds} round(s), "
                 f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        fh.write("# gate\tverdict\tseconds\tcommand\n")
        for g in gates:
            fh.write(f"{g.key}\t{g.status}\t{g.seconds:.1f}\t{g.what}\n")
    for g in gates:
        (out / f"{g.key}.log").write_text(g.output or "")
    return tsv


# The model's build and its tests need cmake, a C++ compiler and pytest; the
# loop's own allowlist (ndf2rtl.DEFAULT_TOOLS) already carries those.
EXTRA_TOOLS = [
    "Bash(scripts/ndf2perfsim.py:*)",
    "Bash(scripts/ndf2model.py:*)",
    "Bash(scripts/ndf_surface.py:*)",
    "Bash(scripts/harness.py:*)",
    "Bash(ninja:*)", "Bash(clang++:*)", "Bash(c++:*)",
]


def denied_paths(d) -> list[Path]:
    """What the round's file tools may not open: the RTL root, and — when this
    runs in a worktree, as a proof run does — the main checkout's copy of the
    design, which still holds the model being regenerated and the RTL."""
    out = [REPO / d.rtl_root] if d.rtl_root else []
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            cwd=REPO, text=True, capture_output=True).stdout.strip()
    main = Path(common).parent if common else REPO
    if main.resolve() != REPO.resolve():
        out.append(main / "designs" / d.name)
    return out


def deny_rules(paths: list[Path]) -> list[str]:
    return [f"{tool}(/{p.resolve()}/**)" for p in paths
            for tool in ("Read", "Grep", "Glob", "Edit", "Write")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ndf2perfsim.py", description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", required=True, help="design under designs/")
    ap.add_argument("--rounds", type=int, default=3, help="maximum agent rounds (default: 3)")
    ap.add_argument("--gate-only", action="store_true", help="run the gate; spawn no agent")
    ap.add_argument("--dry-run", action="store_true", help="print the brief and the gate")
    ap.add_argument("--model", default=None, help="model for the agent (default: the CLI's)")
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--allow", action="append", default=[], help="an extra --allowedTools entry")
    ap.add_argument("--deny", action="append", default=[],
                    help="an extra --disallowedTools entry (the RTL root is always denied)")
    ap.add_argument("--timeout", type=int, default=3 * 3600,
                    help="per-round wall-clock cap in seconds (default: 10800, 0 for none)")
    ap.add_argument("--no-live", action="store_true", help="plain lines, no redrawn board")
    ap.add_argument("--python", default=os.environ.get("PYTHON", sys.executable))
    args = ap.parse_args(argv)

    d = design_mod.load(args.design)
    if not (REPO / d.ndf).is_dir():
        print(f"ndf2perfsim: no NDF tree at {d.ndf}", file=sys.stderr)
        return 2
    gates = gates_for(d, args.python)
    if args.dry_run:
        print(build_brief(d, gates, 1))
        print("\n" + "=" * 78 + "\nThe gate that ends the loop:\n")
        print(loop.gate_table(gates))
        print("\nDenied to the round's file tools:\n  "
              + "\n  ".join(deny_rules(denied_paths(d)) + args.deny))
        return 0

    board = loop.Board(d, args.rounds, live=not args.no_live, prog=GENERATOR)
    board.gates = gates
    board.refresh()
    on_change = lambda g: setattr(board, "gates", g) or board.refresh()  # noqa: E731
    gates, d = run_all_gates(d.name, args.python, on_change=on_change)
    board.gates = gates

    rounds_run = 0
    if not args.gate_only:
        for n in range(1, args.rounds + 1):
            if green(gates):
                break
            rounds_run = n
            r = loop.Round(number=n, total=args.rounds)
            board.round = r
            board.refresh()
            brief = build_brief(d, gates, n)
            out = out_dir(d)
            (out / f"round-{n}.brief.md").write_text(brief)
            rc = loop.run_round(brief, board, r, out / f"round-{n}.jsonl", model=args.model,
                                permission_mode=args.permission_mode,
                                allow=loop.DEFAULT_TOOLS + EXTRA_TOOLS + args.allow,
                                timeout=args.timeout,
                                disallow=deny_rules(denied_paths(d)) + args.deny)
            r.activity = "re-running the gate"
            board.refresh()
            gates, d = run_all_gates(d.name, args.python, on_change=on_change)
            board.gates = gates
            passed = sum(1 for g in gates if g.status == "ok")
            board.line(f"  {c.dim}round {n}: {r.tools} tool call(s), "
                       f"{loop.hms(time.time() - r.started)}, ${r.cost:.2f} — "
                       f"{passed}/{len(gates)} gate(s) green"
                       f"{'  ' + c.red + r.error + c.reset if r.error else ''}{c.reset}")
            if rc != 0 and not passed:
                board.line(f"  {c.red}agent exited {rc} and nothing passed — stopping{c.reset}")
                break
        board.round = None
    board.settle()

    print(loop.gate_table(gates))
    tsv = write_record(d, gates, rounds_run)
    print(f"\n  record   {tsv.relative_to(REPO)}")
    if green(gates):
        print(f"  {c.green}every gate green{c.reset}"
              + (f" after {rounds_run} round(s)" if rounds_run else ""))
        return 0
    for g in gates:
        if g.status == "fail":
            print(f"\n  {c.red}{g.key}{c.reset} — {g.explain}")
            print("\n".join("    " + ln for ln in g.output.strip().splitlines()[-25:]))
    return 1


if __name__ == "__main__":
    sys.exit(main())
