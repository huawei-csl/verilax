"""VER-OUT-001 and VER-DLK-001's one-die half, on the artifact under test.

Closed-loop request/response traffic: every requester keeps at most `Kout`
requests outstanding (IO-OUT-001, `ringnoc_params.KOUT`), every responder answers
each request, every agent drains within `Tdrain` (IO-NI-001), and every delivery
is judged by VER-MODEL-001's multiset scoreboard. At the end the requesters stop
and the network must empty.

These are the suite's short runs, sized for the gate-level legs as well. The
clause's full campaign — 8 runs of 10^7 cycles at each drain, and the control —
is `designs/ringnoc/experiments/ver-out-001/`, run against the RTL.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hw"))
import ringnoc_params as P  # noqa: E402

CYCLES = 50_000


@pytest.mark.parametrize("tdrain", [0, 16])
@pytest.mark.parametrize("seed", [1, 2])
def test_kout_outstanding_never_stalls_and_the_board_ends_empty(sim, seed, tdrain):
    c = sim.campaign(seed, CYCLES, P.KOUT, tdrain)
    assert c.errors == 0
    assert c.stall == -1, f"an accepted flit waited 50 000 cycles (stall at cycle {c.stall})"
    assert c.in_flight == 0 and c.accepted == c.delivered
    assert c.delivered > CYCLES // 2   # traffic every cycle, even at the slow drain


def test_twelve_outstanding_stalls_as_the_control_says(sim):
    """The control: at 12 outstanding the campaign SHOULD find the Fig. 9 cycle
    at an RBRG-L1, which shows it can (VER-OUT-001, VER-DLK-001, D-0006)."""
    stalls = [sim.campaign(seed, 1_000_000, 12, 0).stall for seed in (1, 2)]
    assert all(s >= 0 for s in stalls), stalls
