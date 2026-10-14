"""VER-COEF-001 — the coefficient shift chain.

    "A test MUST confirm that six `c_shift` cycles presenting `c[0] … c[5]` in
     that order place `c[k]` in cell `k`, observed through the filter's response
     to an impulse rather than through internal state."

    "A test MUST also confirm the partial-load behaviour that clause defines:
     after three shifts of a new set, the cells hold a rotated mixture, and the
     impulse response MUST show exactly that mixture. Asserting `c_shift`
     together with `x_valid` is a protocol violation (IO-COEF-003) and MUST be
     flagged by an interface assertion rather than given a defined result."

The impulse response is the readback: a single `+1` followed by five zeros gives
`y = c[0], c[1], …, c[5]` in successive results, because tap `k` multiplies the
sample delayed by `k` and every other product in that window is zero. It reads
the cells out in cell order without a port to read them through, which is what
IO-SIG-001 leaves room for and nothing more.
"""

from __future__ import annotations

import pytest

from fir6_model import (
    LATENCY,
    N_TAPS,
    Cycle,
    SplitMix64,
    fir6,
    idle_cycles,
    impulse_cycles,
    load_cycles,
    partial_load_cycles,
    reset_cycle,
    rotate_coefficients,
    sample_cycles,
)
from fir6_sim import HarnessError


def impulse_response(sim, prefix_cycles):
    """Drive `prefix_cycles`, then an impulse, and return the six results.

    The impulse is issued from a drained chain in every use below, so the six
    results are the coefficient set in cell order and nothing else.
    """
    cycles = list(prefix_cycles) + impulse_cycles() + idle_cycles(LATENCY)
    return sim.run(cycles).results()[-N_TAPS:]


def test_six_shifts_place_ck_in_cell_k(sim):
    """Tap 0 first, tap 5 last — IO-COEF-001.

    "the tap that multiplies the newest sample enters the chain first and
    travels furthest". If the chain shifted the other way, or if the load
    presented `c[5]` first, the impulse response would come back reversed.
    """
    rng = SplitMix64(0xC0EF_0000)
    for _ in range(50):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        got = impulse_response(sim, [reset_cycle()] + load_cycles(coefs))
        assert got == coefs, "the impulse response is the coefficient set in cell order"


def test_the_impulse_response_is_not_reversed(sim):
    """A set that is its own reverse would hide a reversed chain, so use one that is not."""
    coefs = [1, 2, 4, 8, 16, 32]
    got = impulse_response(sim, [reset_cycle()] + load_cycles(coefs))
    assert got == coefs
    assert got != list(reversed(coefs))


@pytest.mark.parametrize("shifts", range(1, N_TAPS))
def test_a_partial_load_leaves_the_rotated_mixture(sim, shifts):
    """"A shorter burst leaves a rotated mixture of old and new coefficients."

    IO-COEF-001 calls that "a legal hardware state and a meaningless filter",
    and requires the six-shift rule precisely so a coefficient set is atomic.
    The mixture is exactly `c[k] <- c[k+1]` applied `shifts` times, with the new
    values entering at cell 5 — which is what `rotate_coefficients` computes and
    what the impulse response must show.
    """
    old = [10, 20, 30, 40, 50, 60]
    new = [-1, -2, -3, -4, -5, -6]

    cycles = ([reset_cycle()] + load_cycles(old)
              + partial_load_cycles(new[:shifts]))
    got = impulse_response(sim, cycles)

    want = rotate_coefficients(old, new[:shifts])
    assert got == want, f"after {shifts} shift(s) the cells should hold {want}"
    if shifts < N_TAPS:
        assert got != new, "a short burst must not replace the whole set"


def test_three_shifts_is_the_clauses_own_example(sim):
    """The `shifts = 3` case VER-COEF-001 names, written out.

    Three shifts move the old `c[3] c[4] c[5]` down into cells 0, 1 and 2 and
    put the three new values into cells 3, 4 and 5. The old `c[0] c[1] c[2]` are
    discarded, one per shift.
    """
    old = [10, 20, 30, 40, 50, 60]
    new = [-1, -2, -3]
    cycles = [reset_cycle()] + load_cycles(old) + partial_load_cycles(new)
    assert impulse_response(sim, cycles) == [40, 50, 60, -1, -2, -3]


def test_a_full_load_is_atomic_across_two_bursts(sim):
    """Six shifts replace the set however they are split across cycles.

    IO-COEF-001 requires exactly six shifts, not that they be contiguous: idle
    cycles between them change nothing, because the coefficient chain advances
    on `c_shift` alone (FIR-ADV-001).
    """
    old = [10, 20, 30, 40, 50, 60]
    new = [-7, 14, -21, 28, -35, 42]
    cycles = ([reset_cycle()] + load_cycles(old)
              + partial_load_cycles(new[:2]) + idle_cycles(9, x_data=-99)
              + partial_load_cycles(new[2:]))
    assert impulse_response(sim, cycles) == new


def test_shifting_with_x_valid_high_is_flagged(sim):
    """IO-COEF-003: `c_shift` and `x_valid` MUST NOT be high in the same cycle.

    "a cell that shifts and multiplies at the same edge has no defined
    coefficient for that product", so the clause requires the case be *flagged*
    rather than given a defined result. The interface assertion lives in the
    harness — `Fir6Sim.run` refuses a trace that violates the protocol — so
    every other test in this directory trips over it, and this one has to say
    explicitly that it means to.

    Nothing is asserted about `y_data` in or after the offending cycle. There is
    no correct value to assert: the clause declines to define one.
    """
    offending = [reset_cycle(), Cycle(x_valid=1, x_data=42, c_shift=1, c_in=-9)]

    with pytest.raises(HarnessError, match="IO-COEF-003"):
        sim.run(offending)

    trace = sim.run(offending, allow_protocol_violation=True)
    assert trace.protocol_violations == 1


def test_a_legal_trace_never_trips_the_interface_assertion(sim):
    """The assertion above must not be vacuous — a legal load must pass it.

    IO-COEF-003 puts the obligation on the producer: "The producer therefore
    lowers `x_valid` for the six cycles of a load." A trace that does that is
    legal however the loads and streams are interleaved.
    """
    rng = SplitMix64(0x1E9A1_0000)
    cycles = [reset_cycle()]
    for _ in range(30):
        cycles += load_cycles([rng.next_i8() for _ in range(N_TAPS)])
        cycles += sample_cycles([rng.next_i8() for _ in range(1 + rng.next_u64() % 6)])
        cycles += idle_cycles(rng.next_u64() % 4, x_data=rng.next_i8())
    trace = sim.run(cycles)
    assert trace.protocol_violations == 0


def test_a_load_costs_six_sample_slots_and_drains_nothing(sim):
    """"That costs six sample slots and, by FIR-ADV-001, drains nothing."

    The six load cycles have `x_valid` low, so they consume no sample index and
    leave every accumulator as it was. The partial sums formed with the old set
    are therefore still in the chain when the stream resumes — which is what
    makes IO-COEF-002's mixed window exist at all.
    """
    old = [2, 3, 5, 7, 11, 13]
    new = [0] * N_TAPS
    xs = [4, -6, 8, -10, 12, -14]

    cycles = ([reset_cycle()] + load_cycles(old) + sample_cycles(xs)
              + load_cycles(new)                      # every new coefficient is 0
              + sample_cycles([0] * N_TAPS) + idle_cycles(LATENCY))
    got = sim.run(cycles).results()

    assert got[:len(xs)] == fir6(old, xs)
    # With all-zero new coefficients every new term is zero, so what remains in
    # the window is exactly the old partial sums walking out of the chain. A
    # block that drained during the load would give six zeros here.
    tail = got[len(xs):]
    assert tail[:N_TAPS - 1] != [0] * (N_TAPS - 1), (
        "the load drained the chain — FIR-ADV-001 says only accepted samples can")
    assert tail[N_TAPS - 1] == 0, "after five more accepted samples the chain is drained"
