"""A relaxed `pnr` is not signed off (Q-004, D-0022).

`--relax-clock` finds a clock the design closes at and routes a GDS there. The
user decided on 2026-11-04 that `signoff` and `power` still wait for a layout
that closes at the design's own target: the relax search returns 2 whenever it
settles on a slower clock, `pnr` records that PARTIAL, and `needs-stage: pnr`
lets only `ok` (or `reused`, `n/a`, `unserved`) through. Only `conform-pnr`,
which has no `needs-stage`, measures the relaxed winner.

The search's message used to promise that `signoff` measures the winner. This
file holds the four facts that make that untrue, and the message to the truth,
so that a change to any one of them has to come back through Q-004's readings
instead of quietly reopening it. The shell is read from `scripts/flow.sh`
rather than retyped, for the reason `test_freshness.py` gives.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
HARNESS_PY = REPO_ROOT / "scripts" / "harness.py"

SPEC = importlib.util.spec_from_file_location("harness_relax_gate", HARNESS_PY)
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM
SPEC.loader.exec_module(HM)

STAGES = HM.stages(HM.load())
SRC = FLOW_SH.read_text()


def _relax_body() -> str:
    start = SRC.index("pnr_relax() {")
    return SRC[start:SRC.index("\n}\n", start)]


def test_signoff_and_power_wait_on_pnr_and_conform_pnr_does_not() -> None:
    assert STAGES["pnr"].get("on-exit-2") == "partial"
    for name in ("signoff", "power"):
        assert STAGES[name].get("needs-stage") == "pnr", name
    assert "needs-stage" not in STAGES["conform-pnr"]


def test_the_gate_admits_no_partial() -> None:
    gate = SRC[SRC.index('need_var="FLOW_AFTER_${s//-/_}"'):]
    gate = gate[:gate.index('head1 "$s" "not-run"')]
    admitted = set(re.findall(r'!= "?([a-z/-]+)"? \]', gate))
    assert admitted == {"ok", "reused", "n/a", "unserved"}, admitted


def test_a_relaxed_winner_returns_2() -> None:
    body = _relax_body()
    relaxed = body[body.index("\\trelaxed\\n"):]
    assert relaxed.split("\n", 2)[1].strip() == "return 2", relaxed[:200]


def test_the_message_says_signoff_does_not_run() -> None:
    body = _relax_body()
    assert "signoff and conform-pnr measure IT" not in body
    assert "conform-pnr measures IT; signoff and power wait for a layout" in body
    assert "so they are not-run" in body
