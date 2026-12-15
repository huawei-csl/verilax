"""The RTL against the cycle-level model, cycle for cycle (VER-MODEL-001 and more).

`designs/ringnoc/model/` was written from the clauses before any RTL, and the RTL
implements the same readings of them (D-0007). So the comparison here is the
strictest one the tree admits: for every cycle and every one of the 24 node
interfaces, the network must take exactly the flit the model took and hand over
exactly the flit, bit for bit, that the model delivered — which also holds the
RTL to the model's routes (VER-ROUTE-001), priorities and tags (VER-PRI-001),
since any difference in either moves a delivery by at least a cycle.

Each case is a model trace (`ringnoc_trace.py`) replayed by the harness: see
`sim/ringnoc_sim.cpp`. Order is never compared on its own (FLT-ORD-001): the
model's order is what it is, and the network must reproduce it only because both
implement the same rules.
"""
from __future__ import annotations

import pytest

import ringnoc_trace as rt

# (pattern, cycles, keyword arguments): uniform traffic below and above the
# saturation the model measured (VER-DELIV-001), VER-DLK-001's one-die traffic
# at full rate (which deadlocks, in the model and so in the RTL), closed-loop
# traffic at, below and above Kout (VER-OUT-001), slow drains and hot spots
# (VER-STARVE-001's adversaries).
CASES = [
    ("uniform", 4000, dict(rate=0.1)),
    ("uniform", 4000, dict(rate=0.3)),
    ("uniform", 4000, dict(rate=0.5, tdrain=4)),
    ("fig9", 2000, dict(rate=1.0)),
    ("fig9", 4000, dict(rate=0.25, tdrain=16)),
    ("closed_loop", 10000, dict(outstanding=5)),
    ("closed_loop", 10000, dict(outstanding=5, tdrain=16)),
    ("closed_loop", 10000, dict(outstanding=8)),
    ("closed_loop", 10000, dict(outstanding=12)),
    ("closed_loop", 10000, dict(outstanding=16, local=0.05)),
    ("hot_responder", 4000, dict(tdrain=4)),
]


@pytest.mark.parametrize("pattern,cycles,kw", CASES,
                         ids=[f"{p}-{'-'.join(f'{k}{v}' for k, v in kw.items())}"
                              for p, _, kw in CASES])
@pytest.mark.parametrize("seed", [1, 2])
def test_the_network_does_what_the_model_does(sim, pattern, cycles, kw, seed):
    r = sim.replay(rt.trace(pattern, cycles, seed=seed, **kw))
    assert r.cycles == cycles
    assert r.compared > 0
    assert r.mismatches == 0, "\n".join(r.diffs)


def test_every_pair_one_flit_at_a_time(sim):
    """VER-DELIV-001's first bullet and VER-ROUTE-001: every source to every
    destination it may address, one flit at a time from an idle network. The
    latency of each is the model's, so each route, ring change and direction is."""
    tr, n = rt.trace_pairs()
    assert n == 16 * 8 + 8 * 16 + 8 * 3
    r = sim.replay(tr)
    assert r.mismatches == 0, "\n".join(r.diffs)
    assert tr.count("\nD ") == n


def test_payload_patterns_pass_bit_for_bit(sim):
    """VER-DELIV-001's last bullet: all-zeros, all-ones and both alternating
    patterns, over every pair."""
    tr, n = rt.trace_pairs(rt.PAYLOADS_512)
    r = sim.replay(tr)
    assert r.mismatches == 0, "\n".join(r.diffs)
    assert tr.count("\nD ") == n
