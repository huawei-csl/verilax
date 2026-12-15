#!/usr/bin/env python3
"""Drive a design's NDF to a pyCircuit implementation, agentically, until a gate says it is done.

    scripts/ndf2rtl.py --design fir            # write the implementation, round by round
    scripts/ndf2rtl.py --design fir --gate-only   # just run the acceptance gate and report
    scripts/ndf2rtl.py --design fir --dry-run     # print the brief and the gate, run nothing
    scripts/ndf2rtl.py --design fir --rounds 8    # more attempts (default 5)
    scripts/ndf2rtl.py --design aes --note clean-room.md --deny 'Read(/x/**)'
                                                  # a regeneration under extra rules

`designs/<name>/ndf/` is a complete normative description of a design and
`designs/<name>/design.yaml` says where its implementation belongs. For three of
the four designs in this repository nothing stands between the two, so
`scripts/flow.sh --design fir` stops at `impl` (TODO #62). This closes that
stage the only way it can be closed for a specification this size: by writing
the pyCircuit source, and checking the result rather than trusting it.

WHAT THIS IS, PRECISELY. It is a loop around a gate, not a code generator. Each
round hands the agent the design's NDF, the house style, the target paths and
the output of whatever is currently failing; then THIS SCRIPT re-runs the gate
and decides. "The agent said it was done" is not a result — `gen-rtl.sh --check`
elaborating under yosys and the golden model matching bit for bit is a result,
and it is the only thing that ends the loop. The distinction matters because the
one thing an agent cannot be relied on to report accurately is whether its own
work is finished.

THE GATE, in order, each depending on the one before:

    source    the manifest's rtl.entry exists and the source root has Python in it
    ir        hdl/scripts/gen-rtl.sh --design <d> --link-only   (pyCircuit 4: --mlir-only)
    verilog   hdl/scripts/gen-rtl.sh --design <d> --reuse-final (pyCircuit 4: --reuse-mlir)
              — which includes the per-module single-driver gate, so a netlist
                that does not implement the design fails here rather than
                downstream where it would look plausible
    elab      yosys -s <build>/<top>.elab.ys      (hierarchy -check)
    golden    pytest <the design's test root>
              — for `fir` this is VER-GOLD-001: an equality against a six-line
                integer convolution, no tolerance, no discarded prologue

A gate after a failing one is *blocked*, not failed: reporting five red lines
when the first one is the cause tells the next round to fix five things.

PERMISSIONS. The agent runs under `acceptEdits` with a curated Bash allowlist —
the repository's own generator, the interpreter and pytest — so it can iterate
without a human at the keyboard and cannot reach past this repository. It may
run the gate itself; the verdict that counts is still the one measured here,
after the round ends. `--permission-mode` and `--allow` override both.

Stdlib only. The transcript of every round lands in
`<the design's build root>/ndf2rtl/` (`flow.sh --build`'s root when it gives
one), which is that design's own directory and no other's — `round-N.brief.md` is what was asked, `round-N.jsonl` is the whole
event stream, and `gates.tsv` plus `<gate>.log` are the verdict it was measured
against.

For scale: `fir` — 53 clauses, a 6-tap datapath, seven `VER-*` criteria — took
one round, 195 tool calls and 36 minutes to reach five green gates. Budget by
the size of the NDF, not by the size of the RTL: most of that round was reading.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design as design_mod                                    # noqa: E402

REPO = Path(__file__).resolve().parent.parent

# What a file this script is responsible for has to name. One spelling, shared by
# the `source` gate that checks for it and the brief that asks for it, because two
# spellings of one rule is the rule not holding.
SELF = "scripts/ndf2rtl.py"

# ---------------------------------------------------------------- presentation

class C:
    """ANSI, switched off in one place when the output is not a terminal."""
    on = sys.stdout.isatty()

    def __getattr__(self, name):
        codes = {
            "reset": "0", "dim": "2", "bold": "1",
            "red": "31", "green": "32", "yellow": "33",
            "blue": "34", "magenta": "35", "cyan": "36", "grey": "90",
        }
        return f"\x1b[{codes[name]}m" if C.on else ""


c = C()
TICK, CROSS, DOT, RUN = "✔", "✘", "·", "▸"


def hms(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m:d}:{s:02d}" if m < 60 else f"{m // 60}:{m % 60:02d}:{s:02d}"


def ellipsis(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 1] + "…"


# ---------------------------------------------------------------- the gate

@dataclass
class Gate:
    key: str
    what: str                      # the command, as a reader would name it
    cmd: list[str]
    explain: str                   # what a failure here means
    status: str = "pending"        # pending | ok | fail | blocked | na
    seconds: float = 0.0
    output: str = ""

    @property
    def mark(self) -> str:
        # "na" is scripts/ndf2harness.py's: a gate whose claim the design does
        # not owe yet, reported with its reason rather than skipped silently.
        return {"ok": f"{c.green}{TICK}{c.reset}", "fail": f"{c.red}{CROSS}{c.reset}",
                "blocked": f"{c.grey}{DOT}{c.reset}", "running": f"{c.cyan}{RUN}{c.reset}",
                "pending": f"{c.grey}{DOT}{c.reset}", "na": f"{c.grey}–{c.reset}"}[self.status]


def _ir_gates(d: design_mod.Design) -> list[Gate]:
    """`ir` and `verilog`: pyCircuit links the source closure into `<top>.ac`,
    then emits it as physical RTL."""
    return [
        Gate("ir", f"gen-rtl.sh --design {d.name} --link-only",
             ["bash", "hdl/scripts/gen-rtl.sh", "--design", d.name, "--link-only"],
             "pyCircuit rejects the source — capture, a unit's compile, or linking the "
             "closure at rtl.module; its diagnostic names the file and line"),
        Gate("verilog", f"gen-rtl.sh --design {d.name} --reuse-final",
             ["bash", "hdl/scripts/gen-rtl.sh", "--design", d.name, "--reuse-final"],
             "the linked design will not emit as physical RTL, or a net has more than one "
             "driver — a multiply-driven netlist elaborates and synthesises while not "
             "implementing the design"),
    ]


def gates_for(d: design_mod.Design, python: str) -> list[Gate]:
    build = REPO / d.build
    return [
        Gate("source", f"{d.entry} exists",
             ["python-internal:source"],
             f"there is no pyCircuit source for this design at all, or a file under "
             f"{d.rtl_root} does not name {SELF} as what wrote it"),
        *_ir_gates(d),
        Gate("elab", f"yosys -s {d.build}/{d.top}.elab.ys",
             ["yosys", "-s", str(build / f"{d.top}.elab.ys")],
             "the emitted Verilog does not elaborate: a missing module, a width mismatch, "
             "an undriven port"),
        Gate("golden", f"pytest {d.tests}",
             [python, "-m", "pytest", d.tests, "-q"],
             "the hardware does not compute what the NDF says it computes"),
    ]


def run_gate(gate: Gate, d: design_mod.Design, env: dict) -> Gate:
    """Run one gate. `source` is answered here rather than by a subprocess."""
    t0 = time.time()
    if gate.cmd == ["python-internal:source"]:
        entry = REPO / d.entry if d.entry else None
        files = sorted((REPO / d.rtl_root).rglob("*.py")) if d.rtl_root else []
        # Every file this script is responsible for says so, in its own header.
        # The source root is where HAND-CRAFTED source lives -- a design's `hw/`,
        # beside `sw/` and `fw/`, with `build/` for what a stage generates -- so
        # a reader opening one of these cannot otherwise tell that an agent wrote
        # it against a gate rather than a person writing it against the clauses.
        # The brief asks for the line and this is what makes the ask hold: a
        # regenerated file that omits it fails here, before anything is lowered.
        unmarked = [f for f in files if SELF not in f.read_text(errors="replace")]
        ok = bool(entry and entry.is_file()) and bool(files) and not unmarked
        gate.output = (f"{len(files)} .py under {d.rtl_root}, entry "
                       f"{'present' if entry and entry.is_file() else 'MISSING'}"
                       f", {len(files) - len(unmarked)}/{len(files)} naming {SELF}")
        if unmarked:
            gate.output += ("\n  no provenance header, so a reader cannot tell who wrote it:\n"
                            + "\n".join(f"    {f.relative_to(REPO)}" for f in unmarked))
        gate.status = "ok" if ok else "fail"
        gate.seconds = time.time() - t0
        return gate

    if not shutil.which(gate.cmd[0]) and not Path(gate.cmd[0]).exists():
        gate.status = "fail"
        gate.output = f"{gate.cmd[0]} is not on PATH — this gate cannot run on this host"
        gate.seconds = time.time() - t0
        return gate

    proc = subprocess.run(gate.cmd, cwd=REPO, env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    gate.seconds = time.time() - t0
    gate.output = strip_ansi(proc.stdout)
    gate.status = "ok" if proc.returncode == 0 else "fail"
    return gate


ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def run_all_gates(d: design_mod.Design, python: str, on_change=None) -> list[Gate]:
    """Every gate in order; a gate after a failure is blocked, not failed.

    Reporting five red lines when the first is the cause is how a round gets
    told to fix five things, four of which are one thing.
    """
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
        run_gate(gate, d, env)
        failed = gate.status != "ok"
        if on_change:
            on_change(gates)
    return gates


# ---------------------------------------------------------------- the brief

# The files an agent should read before writing pyCircuit, and what each one is
# there to show. Every path is filtered against the disk below, so a run that
# regenerates the design these files belong to prints the section it has earned
# and no more — which is the state of a from-scratch proof run.
HOUSE_STYLE = [
    ("designs/fir/hw/mac_cell.py", "the smallest complete module: Module-scope annotated "
                                    "state (`coef: ac.u8 = 0`), `@ac.rule`s that update it, "
                                    "typed pure helper `def`s, and an arithmetic tree written "
                                    "out statement by statement because capture runs no Python"),
    ("designs/fir/hw/fir6_top.py", "composition and the root: named instance handles "
                                    "(`cell5 = MacCell(...)`, unpacked after), a literal `0` "
                                    "for a tied-off input, and a Struct result whose fields "
                                    "become the top's output ports"),
    ("designs/fir/hw/fir_params.py", "every constant naming the clause that owns it, which is "
                                      "the citation rule below in its finished form — host "
                                      "Python the tests import, never captured"),
]


def build_brief(d: design_mod.Design, gates: list[Gate], round_no: int, python: str) -> str:
    """The task, or — after round 1 — the task plus what is still failing.

    The NDF is not pasted in. It is 53 clauses across nine files with a linter
    and a query CLI over it, and an agent that reads it itself can follow a
    `[[ref]]` where a flattened dump cannot.
    """
    ndf_files = sorted(str(p.relative_to(REPO)) for p in (REPO / d.ndf).rglob("*.md"))
    on_disk = [(p, why) for p, why in HOUSE_STYLE if (REPO / p).is_file()]
    style = "\n".join(f"  - `{p}` — {why}" for p, why in on_disk)
    # Every house-style file this repository has belongs to one design, so a run
    # that regenerates that design from nothing has none of them to read. Saying
    # so beats a heading over an empty list, which reads like a lost file.
    if on_disk:
        style_head = (f"pyCircuit 6's source language is not obvious from its exports. "
                      f"{'This file shows' if len(on_disk) == 1 else 'These files show'} "
                      f"the constructs this repository uses:\n\n{style}")
    else:
        style_head = ("pyCircuit 6's source language is not obvious from its exports, and this "
                      "repository has no other pyCircuit source for you to read from — the "
                      "language reference below is the reference.")
    other = ", ".join(f"`designs/{n}/`" for n in design_mod.known_designs()
                      if n != d.name)
    gate_list = "\n".join(
        f"  {i + 1}. **{g.key}** — `{g.what}`\n     a failure means: {g.explain}"
        for i, g in enumerate(gates))

    head = f"""# Implement `{d.name}` in pyCircuit, from its NDF

You are writing the RTL generator for **{d.title}**. The complete normative
description already exists and is the authority for every fact you need:

  `{d.ndf}/` — {len(ndf_files)} files. Read them. Start with `README.md`, then
  `00-charter/`, `10-architecture/`, `20-behavior/`, `30-interfaces/`,
  `40-constraints/`, `50-verification/`, then `decisions/` and `open/`.

  Query it with `scripts/ndf.py --design {d.name} check` (the linter),
  `scripts/ndf.py --design {d.name} trace <ID>` (the refinement subtree) and
  `scripts/ndf.py --design {d.name} options` (the `kind=option` parameters and
  their defaults).

## Where the work goes — and nowhere else

  source root   `{d.rtl_root}/`      (a Python package root, on PYTHONPATH)
  root module   `{d.entry}`, `@ac.module` `{d.module}` (emitted as `{d.top}`)
  tests         `{d.tests}/`
  build output  `{d.build}/`         (generated; never edit, never commit)

This repository holds more than one design. **Write only under the two roots
above.** Do not touch {other}, or another design's build tree — mixing files
between designs is the exact defect `designs/<name>/design.yaml` exists to
prevent.

## The one hard interface contract

The source is pyCircuit 6 (`toolchains/pycircuit6`), and the manifest names its
root: `rtl.module: {d.module or '<the root module>'}` in `{d.dir}/design.yaml`.

`{d.entry}` defines the `@ac.module` named `{d.module}`, the root of the
design. `hdl/scripts/gen-rtl.sh` compiles it and every file under
`{d.rtl_root}/` it imports — capture parses them and runs none of them, so
nothing executes at build time and there is no `__main__` — links the closure
at `{d.module}`, and wraps the result in a Verilog module named `{d.top}`
whose ports are the root's inputs, `clk`/`rst` (pyCircuit owns the clock and
reset; never declare them) and, when the root returns a Struct, one port per
field. The NDF's signal list is therefore the root's parameter list plus its
result Struct's fields. A tuple result is refused at the root: its ports would
be named `result_<n>`.

## The house style — read these before writing anything

{style_head}

The language is defined by `toolchains/pycircuit6/docs/reference/language.md`
and `toolchains/pycircuit6/docs/development/agent-frontend-guide.md`; read the
"Rule authoring contract" there. Arithmetic on `ac.bits[W]` is unsigned and
wraps at W, so signed values are widened explicitly (a sign-fill `ac.concat`),
and a Module that owns state takes no static parameter.

## What "done" means — the acceptance gate

`scripts/ndf2rtl.py` re-runs this after your turn ends, and its verdict is the
one that counts. Run it yourself as you go:

```sh
scripts/ndf2rtl.py --design {d.name} --gate-only
```

{gate_list}

Write the tests under `{d.tests}/` yourself: the NDF's `50-verification/`
clauses say what they must check, and they are normative. A test that passes by
checking less than its clause asks for is worse than no test, because the gate
then reports green over a hole.

## Ground rules from this repository

- `designs/{d.name}/ndf/` is ground truth. Quote parameters from the clause that
  owns them and **cite the clause ID in a comment** where a number appears in the
  code, so the value stays checkable. `.agents/rules/repository.md` requires this.
- **Every file you write under `{d.rtl_root}` names `{SELF}` in its module
  docstring**, and says that the file is committed source rather than a build
  artifact. That root holds a design's hand-crafted hardware source — `build/` is
  where generated files go — so nothing else tells a reader that an agent wrote
  it against a gate. The `source` gate checks for it, which means a file without
  it fails before anything is lowered.
- Never diverge from a clause silently. If the NDF does not state a fact you
  need, or states two that conflict, record it — an open question under
  `designs/{d.name}/ndf/open/` or a decision under `decisions/` — and say so in
  your final message. Guessing and moving on is the one failure this whole
  format exists to prevent.
- Generated files (`*.ac`, `*.v`, `*.pyc/`, `__pycache__/`) are git-ignored and stay
  under `{d.build}/`. Do not commit anything; do not run git. Clearing that
  directory to prove a build works from scratch is fine **except for
  `{d.build}/ndf2rtl/`**, which is this wrapper's own transcript of the round you
  are in — deleting it destroys the record of how the work was done.
- Comment density and naming: match the files in the house-style list.
"""

    if round_no == 1:
        return head + f"""
## This round

Nothing has been written yet. Read the NDF, then design before you type: how
many modules, what each one is, and which clause each parameter comes from.
Then write the source and the tests, and iterate against the gate until it is
green.
"""

    failing = [g for g in gates if g.status == "fail"]
    blocked = [g for g in gates if g.status == "blocked"]
    passing = [g for g in gates if g.status == "ok"]
    body = [f"\n## This round — round {round_no}\n",
            "The implementation exists and the gate is not green yet.\n"]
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
        "the behaviour rather than against the error message alone. If the failure is "
        "pyCircuit's rather than the design's, say so plainly instead of working around it "
        "with something the NDF does not describe.\n")
    return head + "".join(body)


# ---------------------------------------------------------------- the board

@dataclass
class Round:
    number: int
    total: int
    model: str = "?"
    session: str = ""
    tools: int = 0
    cost: float = 0.0
    activity: str = "starting…"
    said: str = ""
    thinking: int = 0
    started: float = field(default_factory=time.time)
    finished: bool = False
    error: str = ""


class Board:
    """A live status board, redrawn in place; plain lines when not a terminal.

    The point of drawing it is that this loop is slow and mostly silent — a
    round is minutes of an agent reading clauses — and a wrapper that prints
    nothing until it finishes is indistinguishable from one that has hung.
    """

    def __init__(self, d: design_mod.Design, rounds: int, live: bool,
                 prog: str = "ndf2rtl"):
        # `prog` because scripts/ndf2harness.py runs this same board over its
        # own gate — one copy of the loop machinery, not two that drift.
        self.d = d
        self.prog = prog
        self.rounds = rounds
        self.live = live and sys.stdout.isatty()
        self.lines = 0
        self.started = time.time()
        self.round: Round | None = None
        self.gates: list[Gate] = []

    # ---------------------------------------------------------------- output
    def _emit(self, text: str) -> None:
        if self.live and self.lines:
            sys.stdout.write(f"\x1b[{self.lines}A\x1b[J")
        sys.stdout.write(text)
        sys.stdout.flush()
        self.lines = text.count("\n")

    def _render(self) -> str:
        d, r = self.d, self.round
        width = min(shutil.get_terminal_size((100, 24)).columns, 110)
        rule = "─" * width
        out = [f"{c.cyan}{rule}{c.reset}",
               f"{c.bold}{self.prog}{c.reset} {c.dim}·{c.reset} {c.bold}{d.name}{c.reset}"
               f" {c.dim}—{c.reset} {d.title}"]
        if r:
            bits = [f"round {c.bold}{r.number}{c.reset}/{r.total}",
                    hms(time.time() - r.started),
                    r.model]
            if r.tools:
                bits.append(f"{r.tools} tool call{'s' if r.tools != 1 else ''}")
            if r.thinking:
                bits.append(f"{r.thinking // 1000}k thinking")
            if r.cost:
                bits.append(f"${r.cost:.2f}")
            out.append(f"  {c.dim}" + f" {c.reset}{c.dim}·{c.reset} {c.dim}".join(bits) + c.reset)
        out.append("")
        out.append(f"  {c.dim}gate — this wrapper's verdict, measured after the round"
                   f"{c.reset}")
        for g in self.gates:
            secs = f"{g.seconds:5.1f}s" if g.seconds else "      "
            colour = {"ok": c.green, "fail": c.red}.get(g.status, c.grey)
            out.append(f"   {g.mark} {colour}{g.key:<9}{c.reset} "
                       f"{c.dim}{ellipsis(g.what, width - 26):<{max(1, width - 26)}}{c.reset}"
                       f"{c.dim}{secs}{c.reset}")
        if r:
            out.append("")
            out.append(f"  {c.dim}doing{c.reset}  {ellipsis(r.activity, width - 10)}")
            if r.said:
                out.append(f"  {c.dim}said {c.reset}  {c.dim}"
                           f"{ellipsis(r.said, width - 10)}{c.reset}")
            if r.error:
                out.append(f"  {c.red}error{c.reset}  {ellipsis(r.error, width - 10)}")
        out.append(f"{c.cyan}{rule}{c.reset}")
        return "\n".join(out) + "\n"

    def refresh(self) -> None:
        if self.live:
            self._emit(self._render())

    def line(self, text: str) -> None:
        """A permanent line: printed above the board, which then redraws below."""
        if self.live:
            self._emit("")
            self.lines = 0
        print(text)
        self.refresh()

    def settle(self) -> None:
        """Stop redrawing; leave the last frame on screen."""
        if self.live:
            self.lines = 0
        print()


# ---------------------------------------------------------------- the agent

DEFAULT_TOOLS = [
    "Read", "Write", "Edit", "Glob", "Grep", "TodoWrite", "NotebookEdit",
    # The repository's own commands, and the two interpreters that run them.
    # Wide enough to iterate, narrow enough that a runaway round cannot reach
    # past this checkout.
    "Bash(scripts/ndf2rtl.py:*)",
    "Bash(scripts/ndf.py:*)",
    "Bash(scripts/design.py:*)",
    "Bash(hdl/scripts/gen-rtl.sh:*)",
    "Bash(bash hdl/scripts/gen-rtl.sh:*)",
    "Bash(python3:*)",
    "Bash(python:*)",
    "Bash(.venv/bin/python:*)",
    "Bash(.venv/bin/python3:*)",
    "Bash(pytest:*)",
    # The tools a golden-model harness needs: the design's own tests verilate
    # the emitted Verilog and compile a driver against it. Denying these makes
    # the agent work around a gate it is supposed to be closing — the first
    # `fir` round hit fifteen denials here before they were added.
    "Bash(yosys:*)", "Bash(verilator:*)", "Bash(g++:*)", "Bash(gcc:*)",
    "Bash(make:*)", "Bash(cmake:*)",
    "Bash(ls:*)", "Bash(cat:*)", "Bash(find:*)", "Bash(grep:*)", "Bash(sed:*)",
    "Bash(awk:*)", "Bash(diff:*)", "Bash(sort:*)", "Bash(uniq:*)", "Bash(cut:*)",
    "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(mkdir:*)", "Bash(cp:*)",
    "Bash(echo:*)", "Bash(printf:*)", "Bash(env:*)", "Bash(which:*)",
    "Bash(command:*)", "Bash(test:*)", "Bash(true:*)", "Bash(cd:*)",
]


def summarise_tool(name: str, payload: dict) -> str:
    """One line naming what the agent is doing — a path, not a JSON blob."""
    inp = payload or {}
    if name == "Bash":
        return f"Bash  {ellipsis(str(inp.get('command', '')), 80)}"
    for key in ("file_path", "path", "notebook_path", "pattern"):
        if key in inp:
            value = str(inp[key])
            if value.startswith(str(REPO)):
                value = value[len(str(REPO)) + 1:]
            return f"{name}  {value}"
    return name


def run_round(brief: str, board: Board, r: Round, log: Path, *,
              model: str | None, permission_mode: str, allow: list[str],
              timeout: int, disallow: list[str] | None = None) -> int:
    """One `agent -p` turn, streamed onto the board. Returns the exit status.

    `disallow` is passed as `--disallowedTools`: deny rules, which win over the
    allowlist — `scripts/ndf2perfsim.py` uses them to keep the round's file tools
    out of the RTL it must be independent of (TODO #154).
    """
    cmd = [os.environ.get("AGENT_CMD", "agent"), "-p", brief,
           "--output-format", "stream-json", "--verbose",
           "--permission-mode", permission_mode,
           "--allowedTools", *allow]
    if disallow:
        cmd += ["--disallowedTools", *disallow]
    if model:
        cmd += ["--model", model]

    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with log.open("w") as fh:
        proc = subprocess.Popen(cmd, cwd=REPO, text=True, bufsize=1,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdout is not None
        for raw in proc.stdout:
            fh.write(raw)
            if timeout and time.time() - started > timeout:
                proc.kill()
                r.error = f"round exceeded --timeout {timeout}s and was stopped"
                break
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                r.model = event.get("model", r.model)
                r.session = event.get("session_id", "")
            elif kind == "system" and event.get("subtype") == "thinking_tokens":
                # A long planning pass emits no tool call and no text, so without
                # this the board freezes on the last tool for minutes and looks
                # hung. Thinking IS what is happening; say so.
                n = int(event.get("estimated_tokens", 0))
                r.thinking = n
                r.activity = f"thinking… {n:,} tokens"
            elif kind == "assistant":
                for block in event.get("message", {}).get("content", []):
                    if block.get("type") == "text" and block.get("text", "").strip():
                        r.said = block["text"].strip().splitlines()[0]
                    elif block.get("type") == "tool_use":
                        r.tools += 1
                        r.activity = summarise_tool(block.get("name", "?"),
                                                    block.get("input", {}))
            elif kind == "result":
                r.cost = event.get("total_cost_usd", 0.0) or 0.0
                if event.get("is_error"):
                    r.error = str(event.get("result", "the agent turn failed"))[:200]
                denials = event.get("permission_denials") or []
                if denials:
                    names = ", ".join(sorted({str(x.get("tool_name", "?")) for x in denials}))
                    r.error = (f"{len(denials)} permission denial(s) — {names}. "
                               "Widen --allow or use --permission-mode.")
                r.activity = "turn finished"
            board.refresh()
    rc = proc.wait()
    r.finished = True
    return rc


# ---------------------------------------------------------------- reporting

def gate_table(gates: list[Gate]) -> str:
    rows = ["  gate       verdict   seconds  what",
            "  ---------  --------  -------  " + "-" * 46]
    for g in gates:
        rows.append(f"  {g.key:<9}  {g.status:<8}  {g.seconds:7.1f}  {ellipsis(g.what, 46)}")
    return "\n".join(rows)


def write_record(d: design_mod.Design, gates: list[Gate], rounds: int) -> Path:
    out = REPO / d.build / "ndf2rtl"
    out.mkdir(parents=True, exist_ok=True)
    tsv = out / "gates.tsv"
    with tsv.open("w") as fh:
        fh.write(f"# scripts/ndf2rtl.py --design {d.name} — {rounds} round(s), "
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
        prog="ndf2rtl.py", description=__doc__.splitlines()[0],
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
    ap.add_argument("--note", default=None, metavar="FILE",
                    help="markdown appended to every round's brief: the extra rules of "
                         "one run, such as a clean-room regeneration's (what it may not read)")
    ap.add_argument("--deny", action="append", default=[], metavar="RULE",
                    help="a --disallowedTools entry; repeatable. Deny rules win over the "
                         "allowlist, so a regeneration's file tools stay out of the source "
                         "it must be independent of")
    ap.add_argument("--timeout", type=int, default=3600,
                    help="per-round wall-clock cap in seconds (default: 3600, 0 for none)")
    ap.add_argument("--no-live", action="store_true", help="plain lines, no redrawn board")
    ap.add_argument("--python", default=os.environ.get("PYTHON", sys.executable),
                    help="interpreter for the generator and the tests")
    args = ap.parse_args(argv)

    d = design_mod.load(args.design)
    # This run's build root, not the manifest's: under `flow.sh --build` the
    # gates, the brief and the transcript all follow it, as `gen-rtl.sh` does
    # (P-0019 -- the `elab` gate read the design's own root and FAILed).
    d.build = design_mod.run_build(d)
    if not d.rtl_root or not d.entry:
        print(f"ndf2rtl: design '{d.name}' declares no rtl.root/rtl.entry in "
              f"{d.dir}/design.yaml.\n"
              f"  It is a specification, not something this repository generates —\n"
              f"  see its manifest for why. scripts/design.py show {d.name}",
              file=sys.stderr)
        return 2
    if not (REPO / d.ndf).is_dir():
        print(f"ndf2rtl: no NDF tree at {d.ndf}", file=sys.stderr)
        return 2

    note = ""
    if args.note:
        note = "\n" + Path(args.note).read_text().strip() + "\n"

    board = Board(d, args.rounds, live=not args.no_live)
    gates = gates_for(d, args.python)

    if args.dry_run:
        print(build_brief(d, gates, 1, args.python) + note)
        print("\n" + "=" * 78 + "\nThe gate that ends the loop:\n")
        print(gate_table(gates))
        return 0

    # ------------------------------------------------------------ gate first
    # An implementation may already be finished, or half-finished from an
    # earlier run. Measuring before spawning anything is what makes a re-run
    # cheap and what makes `--gate-only` the same code path as the loop's.
    board.gates = gates
    board.refresh()
    gates = run_all_gates(d, args.python, on_change=lambda g: setattr(board, "gates", g)
                          or board.refresh())
    board.gates = gates

    if args.gate_only:
        board.settle()
        print(gate_table(gates))
        failing = [g for g in gates if g.status == "fail"]
        for g in failing:
            print(f"\n{c.red}{g.key} failed{c.reset} — {g.explain}\n")
            print("\n".join(g.output.strip().splitlines()[-40:]))
        write_record(d, gates, 0)
        return 0 if not failing else 1

    rounds_run = 0
    for n in range(1, args.rounds + 1):
        if all(g.status == "ok" for g in gates):
            break
        rounds_run = n
        r = Round(number=n, total=args.rounds)
        board.round = r
        board.refresh()

        brief = build_brief(d, gates, n, args.python) + note
        log = REPO / d.build / "ndf2rtl" / f"round-{n}.jsonl"
        (REPO / d.build / "ndf2rtl").mkdir(parents=True, exist_ok=True)
        (REPO / d.build / "ndf2rtl" / f"round-{n}.brief.md").write_text(brief)

        rc = run_round(brief, board, r, log, model=args.model,
                       permission_mode=args.permission_mode,
                       allow=DEFAULT_TOOLS + args.allow, timeout=args.timeout,
                       disallow=args.deny or None)

        r.activity = "re-running the gate"
        board.refresh()
        gates = run_all_gates(d, args.python,
                              on_change=lambda g: setattr(board, "gates", g) or board.refresh())
        board.gates = gates

        passed = sum(1 for g in gates if g.status == "ok")
        board.line(f"  {c.dim}round {n}: {r.tools} tool call(s), {hms(time.time() - r.started)}, "
                   f"${r.cost:.2f} — {passed}/{len(gates)} gate(s) green"
                   f"{'  ' + c.red + r.error + c.reset if r.error else ''}{c.reset}")
        if rc != 0 and not any(g.status == "ok" for g in gates):
            board.line(f"  {c.red}agent exited {rc} and nothing passed — stopping{c.reset}")
            break

    board.round = None
    board.settle()

    green = all(g.status == "ok" for g in gates)
    print(gate_table(gates))
    print()
    tsv = write_record(d, gates, rounds_run)
    print(f"  record   {tsv.relative_to(REPO)}")
    if green:
        print(f"  {c.green}every gate green{c.reset} after {rounds_run} round(s) — "
              f"{d.name} has an implementation.")
        print(f"  next     scripts/flow.sh --design {d.name}")
        return 0

    failing = [g for g in gates if g.status == "fail"]
    print(f"  {c.yellow}not finished{c.reset} after {rounds_run} round(s): "
          f"{', '.join(g.key for g in failing)} still failing.")
    for g in failing:
        print(f"\n  {c.red}{g.key}{c.reset} — {g.explain}")
        print("\n".join("    " + l for l in g.output.strip().splitlines()[-25:]))
    print(f"\n  Continue with more rounds:  scripts/ndf2rtl.py --design {d.name} "
          f"--rounds {args.rounds}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
