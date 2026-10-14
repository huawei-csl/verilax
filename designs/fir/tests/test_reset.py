"""VER-RESET-001 — reset state and the first outputs.

    "A test MUST confirm that one cycle of `rst` leaves all six coefficients and
     all six accumulators at zero, from any reachable prior state, and that
     samples accepted after reset but before any coefficient load produce
     `y = 0` rather than an undefined value."

    "It MUST then load a coefficient set and confirm that the very first results
     are already exact ... A test that begins comparing at sample 6 would pass on
     an implementation whose accumulators come out of reset with arbitrary
     values, and would therefore verify nothing about FIR-RESET-001."

Both halves are observable at `y_data` without a port IO-SIG-001 does not have.
Zero coefficients alone would make `y = 0` from the first result, but *stale
accumulators* would still surface: `r[0][n] = c[0]*x[n] + r[1][n-1]`, so a
partial sum left in cell `k` reaches the output `k` samples later. Six accepted
samples of `y = 0` after a reset therefore say both things at once — the
coefficients are zero and so is every accumulator.
"""

from __future__ import annotations

import pytest

from fir6_drive import stream_cycles
from fir6_model import (
    LATENCY,
    N_TAPS,
    Cycle,
    SplitMix64,
    fir6,
    idle_cycles,
    load_cycles,
    partial_load_cycles,
    reset_cycle,
    sample_cycles,
    simulate_reference,
)


def reachable_prior_states():
    """Named cycle prefixes that leave the block in genuinely different states.

    "from any reachable prior state" cannot be exhaustive, so this covers the
    kinds of state the block can be in: mid-stream with partial sums in flight,
    mid-load with a rotated coefficient mixture, at the arithmetic extremes,
    idling with state held, and freshly reset already.
    """
    rng = SplitMix64(0x5747E_0000)
    coefs = [rng.next_i8() or 3 for _ in range(N_TAPS)]

    return {
        "untouched since power-on": [],
        "mid-stream, partial sums in flight":
            [reset_cycle()] + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 5 for _ in range(9)]),
        "mid-load, rotated coefficient mixture":
            [reset_cycle()] + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 7 for _ in range(4)])
            + partial_load_cycles([11, -22, 33]),
        "at the arithmetic extremes":
            [reset_cycle()] + load_cycles([-128] * N_TAPS)
            + sample_cycles([-128] * 12),
        "idling with state held":
            [reset_cycle()] + load_cycles(coefs)
            + sample_cycles([rng.next_i8() or 9 for _ in range(6)])
            + idle_cycles(17, x_data=-73),
        "already reset": [reset_cycle(), reset_cycle()],
    }


@pytest.mark.parametrize("name,prefix", sorted(reachable_prior_states().items()))
def test_one_reset_cycle_clears_everything(sim, name, prefix):
    """One cycle of `rst`, then six accepted samples, and every result is zero.

    ARCH-RESET-001: one cycle is sufficient, there is no reset sequence and no
    reset counter. Six samples is the number that matters — a partial sum left
    in cell 5 needs five more accepted samples to reach cell 0, so a run of five
    would miss it.
    """
    xs = [107, -113, 61, -29, 89, -127, 31, 23]
    cycles = list(prefix) + [reset_cycle()] + sample_cycles(xs) + idle_cycles(LATENCY)
    results = sim.run(cycles).results()

    # The prefix's own samples produce their own results first — those
    # accepted `L` or more cycles before the reset, the last of them in the
    # reset cycle itself, since outputs are what the block presents during a
    # cycle and reset acts at the end of it. The ones still in flight are
    # discarded (FIR-RESET-001, D-0015); the reference counts which.
    before = sum(simulate_reference(list(prefix) + [reset_cycle()])[0])
    got = results[before:]

    assert got == [0] * len(xs), (
        f"after {name}, one reset cycle did not leave the block the exact zero "
        f"filter over an all-zero history: {got}")


def test_samples_before_any_load_produce_defined_zeros(sim):
    """"a defined result rather than an undefined one" — FIR-RESET-001, D-0005.

    D-0005 chose to clear the coefficient registers precisely so a stream that
    starts before the first coefficient load produces zeros instead of arbitrary
    values. The alternative it rejected — un-reset coefficients — would put
    power-on state on `y_data` here.
    """
    xs = [-128, 127, 0, 64, -1, 99, -55, 12]
    cycles = [reset_cycle()] + sample_cycles(xs) + idle_cycles(LATENCY)
    trace = sim.run(cycles)

    assert trace.results() == [0] * len(xs)
    assert trace.results() == fir6([0] * N_TAPS, xs), (
        "the post-reset block is the exact zero filter, so the golden model "
        "with an all-zero coefficient set predicts it")


def test_the_first_six_results_are_already_exact(sim):
    """`y[0] = c[0]*x[0]`, `y[1] = c[0]*x[1] + c[1]*x[0]`, and so on through `y[5]`.

    FIR-RESET-001: there is no fill transient and no prologue to discard,
    because the cleared accumulators are the mathematical initial condition —
    the `n = -1` base case of MAC-EQV-001 — and not a pipeline that has had time
    to fill. Each of the first six results is written out term by term here
    rather than deferred to the golden model, since the clause names them.
    """
    coefs = [3, -5, 7, -11, 13, -17]
    xs = [10, -20, 30, -40, 50, -60, 70, -80]
    got = sim.run(stream_cycles(coefs, xs)).results()

    c = coefs
    assert got[0] == c[0] * xs[0]
    assert got[1] == c[0] * xs[1] + c[1] * xs[0]
    assert got[2] == c[0] * xs[2] + c[1] * xs[1] + c[2] * xs[0]
    assert got[3] == c[0] * xs[3] + c[1] * xs[2] + c[2] * xs[1] + c[3] * xs[0]
    assert got[4] == (c[0] * xs[4] + c[1] * xs[3] + c[2] * xs[2]
                      + c[3] * xs[1] + c[4] * xs[0])
    assert got[5] == (c[0] * xs[5] + c[1] * xs[4] + c[2] * xs[3]
                      + c[3] * xs[2] + c[4] * xs[1] + c[5] * xs[0])
    assert got == fir6(coefs, xs), "no leading result may be discarded"


def test_no_leading_result_may_be_discarded(sim):
    """The zero padding is visible in the first six results, and is correct.

    "The first six results are the correct convolution of a zero-padded stream,
    and they differ from the steady-state results only in that the padding is
    visible in them." Checked by comparing a short stream against the tail of a
    longer one that begins with six explicit zeros: prepending zeros to the
    input must reproduce the same results shifted by six.
    """
    rng = SplitMix64(0x0FAD_0000)
    for _ in range(50):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        xs = [rng.next_i8() for _ in range(10)]

        direct = sim.run(stream_cycles(coefs, xs)).results()
        padded = sim.run(stream_cycles(coefs, [0] * N_TAPS + list(xs))).results()

        assert padded[:N_TAPS] == [0] * N_TAPS
        assert padded[N_TAPS:] == direct, (
            "explicit zero padding and the reset state must be the same "
            "initial condition")


def test_reset_takes_effect_at_the_same_edge(sim):
    """Reset is synchronous and one cycle wide — IO-SIG-001, ARCH-RESET-001.

    The sample presented in the reset cycle itself is not accepted: reset loads
    zero into every register at that edge, so it wins. The cycle after reset is
    already a normal cycle, with no reset sequence to wait out.
    """
    coefs = [9, -8, 7, -6, 5, -4]
    xs = [40, -50, 60]
    cycles = ([reset_cycle()] + load_cycles(coefs) + sample_cycles([99, 98])
              # Let both results out before the reset (FIR-LAT-001); the
              # discarding of samples still in flight is the next test's.
              + idle_cycles(LATENCY - 1)
              # A reset presented together with a sample: the sample is refused
              # and the state clears, so what follows is a fresh filter.
              + [Cycle(rst=1, x_valid=1, x_data=77)]
              + load_cycles(coefs) + sample_cycles(xs) + idle_cycles(LATENCY))
    got = sim.run(cycles).results()

    assert got[:2] == fir6(coefs, [99, 98])
    assert got[2:] == fir6(coefs, xs), (
        "the cycle after a one-cycle reset is already a normal cycle")


def test_reset_discards_the_samples_in_flight(sim):
    """FIR-RESET-001: a sample accepted in the `L - 1` cycles before a reset
    never presents a result; one accepted `L` or more cycles before it has.

    D-0015's reading of reset with a pipeline in it. Reset clears the valid
    pipeline with the state, so nothing in flight reaches the port — and the
    result that was due in the reset cycle itself is still presented, because
    reset acts at the end of the cycle.
    """
    coefs = [1, 0, 0, 0, 0, 0]
    for gap in range(LATENCY + 1):
        cycles = ([reset_cycle()] + load_cycles(coefs) + sample_cycles([5])
                  + idle_cycles(gap) + [reset_cycle()] + idle_cycles(LATENCY + 1))
        trace = sim.run(cycles)
        want, _ = simulate_reference(cycles)
        assert trace.y_valid == want
        # the reset lands `gap + 1` cycles after the sample was accepted
        assert trace.results() == ([5] if gap + 1 >= LATENCY else []), (
            f"a sample accepted {gap + 1} cycle(s) before a reset")
