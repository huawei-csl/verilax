"""`lec.sh` exits 0 only when the top is proven transitively.

Every per-module row can be PROVEN while the claim the stage exists for --
mapped(TOP) implements RTL(TOP) -- is still open: the top was not among the
modules checked (a module list, `--skip`), or a module in its subtree never
ran. The script printed that in yellow and then exited 0, so `flow.sh` read a
green stage over an unanswered question. It now exits 2 (PARTIAL), the code a
timeout gets; exit 1 stays reserved for a disproof.

The tail of the script, from `subtree()` to the exit, is lifted verbatim and
run against hand-set verdicts.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = (REPO_ROOT / "hdl" / "scripts" / "lec.sh").read_text()


def _tail() -> str:
    i = SRC.index("subtree() {")
    j = SRC.index("\n}; exit", i)
    return SRC[i:j + 1]


def _run(verdicts: dict[str, str], kids: dict[str, str], *, timeout: int = 0) -> int:
    lines = [
        f'. "{REPO_ROOT / "hdl" / "scripts" / "verdict.sh"}"',
        'warn() { :; }',
        'declare -A VERDICT KIDS',
        'TOP=top; TIMEOUT=1',
        f'targets="{" ".join(verdicts)}"',
        f'n_proven={sum(v == "PROVEN" for v in verdicts.values())}; n_unproven=0; n_error=0; n_timeout={timeout}',
    ]
    lines += [f'VERDICT[{m}]={v}' for m, v in verdicts.items()]
    lines += [f'KIDS[{m}]="{k}"' for m, k in kids.items()]
    lines.append(_tail())
    lines.append("exit 0")
    r = subprocess.run(["bash", "-euc", "\n".join(lines)], capture_output=True, text=True)
    return r.returncode


def test_top_proven_transitively_exits_0() -> None:
    assert _run({"leaf": "PROVEN", "top": "PROVEN"}, {"top": "leaf"}) == 0


def test_top_not_checked_is_partial() -> None:
    assert _run({"leaf": "PROVEN"}, {}) == 2


def test_child_not_run_is_partial() -> None:
    assert _run({"top": "PROVEN"}, {"top": "leaf"}) == 2


def test_timeout_still_partial() -> None:
    assert _run({"leaf": "TIMEOUT", "top": "PROVEN"}, {"top": "leaf"}, timeout=1) == 2
