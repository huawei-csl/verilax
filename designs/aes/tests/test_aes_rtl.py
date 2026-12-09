"""The hardware against the oracle — VER-GOLD-001, VER-STREAM-001, VER-RESET-001
and the round-state half of VER-RES-001.

Every test here drives the artifact under test (the `sim` fixture, so each is
`needs_sim`): the emitted Verilog in the rtl leg, the mapped and the routed
netlist in the gate legs (`hdl/scripts/conform.sh`). Each program's trace is
judged twice, for two reasons:

* **cycle for cycle against `aes_cycle.CycleRef`** — every port, every cycle,
  `ct` included, so a round state that is wrong in the fourth busy cycle fails
  in that cycle rather than as a wrong ciphertext eight cycles later;
* **against the clauses by `aes_cycle.check_stream`** — latency, the
  `in_ready` equation, rate, holding under back-pressure, and each result equal
  to `golden(key, pt)` of the request it answers, in order, once.

Nothing is skipped for a missing tool: no verilator is a HarnessError, and the
leg reports it as blocked rather than green.
"""
from __future__ import annotations

import pytest

import aes_cycle as cyc
import aes_model
import aes_sim
import aes_stimulus as stim


def _judge(trace, ref):
    diffs = aes_sim.compare(trace, ref)
    rep = cyc.check_stream(trace)
    aes_sim.TALLY["results"] += rep.results_checked
    assert not diffs, "the block disagrees with the cycle reference:\n  " + "\n  ".join(diffs)
    assert not rep.violations, "the trace breaks VER-STREAM-001:\n  " + "\n  ".join(rep.violations)
    return rep


@pytest.fixture(scope="module")
def gold():
    return stim.gold_requests()


def test_golden_equivalence_over_the_whole_stimulus_set(sim, gold):
    """VER-GOLD-001: ct in its out_valid cycle equals golden(key, pt) for every
    request in the set — the KATs, the corners, both one-hot sets and the
    seeded random requests — driven back to back, `out_ready` high, so this is
    also VER-STREAM-001 items 1 and 3 over 10 000+ requests."""
    prog = stim.program_back_to_back(gold)
    (trace,) = sim.run([prog])
    rep = _judge(trace, cyc.simulate(prog))
    assert rep.results_checked == len(gold)
    gaps = {b[0] - a[0] for a, b in zip(rep.accepted, rep.accepted[1:])}
    assert gaps == {cyc.LATENCY}, "CON-RATE-001: one acceptance every eleven cycles"


def test_round_states_are_the_standards(sim):
    """VER-RES-001, second half: `state` (which is `ct`) holds the oracle's
    round state j after the j-th edge from acceptance, for every vector of
    VER-KAT-001 — what tells one round per clock from any other mechanism
    with the same ports and latency."""
    import aes_kat
    vectors = aes_kat.every()
    prog = stim.program_back_to_back(
        [stim.Request("kat", v.key, v.pt) for v in vectors])
    (trace,) = sim.run([prog])
    rep = cyc.check_stream(trace)
    assert len(rep.accepted) == len(vectors)
    for (t0, key, pt), v in zip(rep.accepted, vectors):
        seen = [trace[t0 + 1 + j][1].ct for j in range(cyc.LATENCY)]
        assert seen == aes_model.round_states(key, pt), v.name


def test_random_in_valid_leaves_no_trace(sim):
    """VER-STREAM-001 item 4: in_valid pseudo-random, a fresh key and pt every
    cycle — busy cycles included — and every result the golden result of the
    request that was accepted."""
    prog = stim.program_random_valid()
    (trace,) = sim.run([prog])
    rep = _judge(trace, cyc.simulate(prog))
    assert rep.results_checked >= stim.N_STREAM


def test_back_pressure_holds_the_result(sim):
    """VER-STREAM-001 item 5 (D-0004): out_ready pseudo-random and independent
    of out_valid, and held low for LONG_STALL cycles over a result; out_valid
    and ct hold, nothing is accepted while a result waits, and the results
    taken are the golden ones, each once, in order."""
    prog = stim.program_random_ready()
    (trace,) = sim.run([prog])
    rep = _judge(trace, cyc.simulate(prog))
    assert rep.results_checked >= stim.N_STREAM
    assert rep.longest_wait >= 100


def test_reset_in_each_cycle_of_a_block(sim):
    """VER-RESET-001: reset in each of the eleven cycles after an acceptance, in
    separate runs; out_valid low and in_ready high after it, and the first
    result after it the golden result of the first request accepted after it."""
    runs = stim.programs_reset()
    traces = sim.run([p for _, p in runs])
    for (k, prog), trace in zip(runs, traces):
        rep = _judge(trace, cyc.simulate(prog))
        assert rep.results_checked == 1, k
