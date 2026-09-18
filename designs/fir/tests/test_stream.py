"""VER-STREAM-001 — full rate and one-cycle latency.

    "With `x_valid` held high for 10^6 consecutive cycles, a test MUST confirm
     that every cycle accepts a sample, that `y_valid` is high in every cycle
     from the second onward, and that the count of `y_valid` cycles equals the
     count of `x_valid` cycles exactly. It MUST confirm that `y_data` in cycle
     `t+1` is the result of the sample accepted in cycle `t`, for every `t`."

    "The negative half MUST also be shown: no stall condition exists ... the
     failure mode to look for is a dropped or duplicated result rather than a
     de-asserted handshake."

The whole of the positive half reduces to one equality, `y_valid[t] ==
x_valid[t-1]` for every `t`, plus the result sequence matching the golden model.
Together those say: nothing is refused, nothing is deferred, nothing extra
appears, and every result is exactly one cycle behind its sample. Counting
`y_valid` cycles is a consequence rather than a separate check, and it is
asserted too because the clause asks for it by name.
"""

from __future__ import annotations

import pytest

from fir6_drive import drive_stream, measure_latency
from fir6_model import (
    N_TAPS,
    SplitMix64,
    fir6,
    idle_cycles,
    load_cycles,
    reset_cycle,
    sample_cycles,
    simulate_reference,
)
from fir6_sim import env_scale, record_fact

# VER-STREAM-001: "x_valid held high for 10^6 consecutive cycles".
BURST = 1_000_000


def assert_valid_is_x_valid_delayed(cycles, trace):
    """`y_valid[t] == x_valid[t-1]` for every `t` — FIR-LAT-001, IO-RES-001.

    "`y_valid` is `x_valid` delayed by one cycle, nothing more". A stall would
    show up here as a `y_valid` that failed to follow its sample; a duplicated
    result as one that appeared without one.
    """
    want, prev = [], 0
    for cycle in cycles:
        want.append(prev)
        # A reset cycle clears the y_valid register at that same edge, so the
        # cycle after one presents no result whatever preceded it
        # (ARCH-RESET-001) — and no sample is accepted in it either.
        prev = 0 if cycle.rst else cycle.x_valid
    assert trace.y_valid == want, "y_valid is not x_valid delayed by exactly one cycle"


def test_million_cycle_burst(sim):
    """10^6 consecutive accepted samples: no bubble, no gap, no exception.

    CON-RATE-001 makes throughput one sample per cycle sustained indefinitely
    with no dependence on the data or the coefficient set, and ARCH-BLOCK-001
    says why it is unconditional — there is no control path that could stall.
    A stall anywhere in the run would show up as a `y_valid` count below the
    `x_valid` count, or as a result out of step with its sample.
    """
    burst = env_scale("FIR_STREAM_BURST", BURST)
    rng = SplitMix64(0x57BEA_0000)
    coefs = [rng.next_i8() for _ in range(N_TAPS)]

    raw = bytes((rng.next_u64() & 0xFF) for _ in range(burst))
    xs = [b - 256 if b > 127 else b for b in raw]

    # 1 reset + 6 load + `burst` samples + 1 tail, packed directly: a million
    # `Cycle` tuples would be a hundred megabytes of Python for a five-megabyte
    # stimulus.
    head = 1 + N_TAPS
    n = head + burst + 1
    rec = bytearray(5 * n)
    rec[0] = 1                                              # rst
    for i, c in enumerate(coefs):                           # IO-COEF-001
        rec[5 * (1 + i) + 3] = 1
        rec[5 * (1 + i) + 4] = c & 0xFF
    base = 5 * head
    rec[base + 1:base + 5 * burst:5] = b"\x01" * burst       # x_valid
    rec[base + 2:base + 5 * burst:5] = raw                   # x_data

    trace = sim.run_packed(bytes(rec))

    assert sum(trace.y_valid) == burst, (
        f"{sum(trace.y_valid)} results for {burst} accepted samples — the count "
        "of y_valid cycles must equal the count of x_valid cycles exactly")
    assert trace.y_valid[:head + 1] == [0] * (head + 1), (
        "no result is due before the second cycle of the burst")
    assert trace.y_valid[head + 1:] == [1] * burst, (
        "y_valid must be high in every cycle from the second onward")

    assert trace.results() == fir6(coefs, xs), (
        "y_data in cycle t+1 is not the result of the sample accepted in cycle t")


def test_latency_is_one_cycle_with_no_variation(sim):
    """Every result lands exactly one cycle after its sample, from the first.

    FIR-LAT-001 admits no warm-up: `y[0]` is due in the cycle after `x[0]` is
    accepted, not after the pipeline has filled, because the cleared
    accumulators are the mathematical initial condition (FIR-RESET-001).
    """
    rng = SplitMix64(0x1A7E_0000)
    coefs = [rng.next_i8() for _ in range(N_TAPS)]
    xs = [rng.next_i8() for _ in range(40)]

    cycles = ([reset_cycle()] + load_cycles(coefs)
              + sample_cycles(xs) + idle_cycles(4))
    trace = sim.run(cycles)
    assert_valid_is_x_valid_delayed(cycles, trace)

    first_sample = 1 + N_TAPS
    want = fir6(coefs, xs)
    for n in range(len(xs)):
        assert trace.y_valid[first_sample + n + 1] == 1
        assert trace.y_data[first_sample + n + 1] == want[n], (
            f"sample {n} accepted in cycle {first_sample + n} must have its "
            f"result in cycle {first_sample + n + 1}")


def test_reference_recurrence_agrees_with_the_transfer_function():
    """MAC-EQV-001, checked rather than assumed.

    `simulate_reference` plays MAC-REC-001's recurrence; `fir6` evaluates
    FIR-TF-001's convolution. The clause proves they are the same thing by
    induction, and the tests that use the reference to predict `y_valid` on
    arbitrary traces are only trustworthy if that proof holds here too — most
    of all at `n = 0`, which is the base case and not a steady-state sample.
    """
    rng = SplitMix64(0xE0FF_0000)
    for _ in range(200):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        xs = [rng.next_i8() for _ in range(1 + rng.next_u64() % 16)]
        cycles = ([reset_cycle()] + load_cycles(coefs)
                  + sample_cycles(xs) + idle_cycles(1))
        y_valid, y_data = simulate_reference(cycles)
        got = [d for v, d in zip(y_valid, y_data) if v]
        assert got == fir6(coefs, xs)


def test_no_input_sequence_refuses_a_sample(sim):
    """The negative half: search for a stall and find none.

    The search covers what VER-STREAM-001 names — input sequence, coefficient
    set and internal state — by randomising all three: arbitrary `x_valid`
    patterns including long runs and long gaps, coefficient sets drawn from the
    extremes as well as at random, six-shift loads dropped in mid-stream, and
    resets at arbitrary points. The failure mode looked for is a dropped or
    duplicated result, since there is no handshake to de-assert (D-0002).
    """
    rng = SplitMix64(0x57A11_0000)
    extremes = [[-128] * N_TAPS, [127] * N_TAPS, [0] * N_TAPS,
                [-128, 127, -128, 127, -128, 127]]

    for trial in range(60):
        cycles = [reset_cycle()]
        cycles += load_cycles(extremes[trial % len(extremes)] if trial % 3 == 0
                              else [rng.next_i8() for _ in range(N_TAPS)])
        for _ in range(300):
            roll = rng.next_u64() % 100
            if roll < 60:                       # a run of accepted samples
                cycles += sample_cycles([rng.next_i8()
                                         for _ in range(1 + rng.next_u64() % 8)])
            elif roll < 85:                     # an idle gap, garbage on x_data
                cycles += idle_cycles(1 + rng.next_u64() % 10, x_data=rng.next_i8())
            elif roll < 95:                     # a coefficient load mid-stream
                cycles += load_cycles([rng.next_i8() for _ in range(N_TAPS)])
            else:                               # a reset mid-stream
                cycles.append(reset_cycle())
        cycles += idle_cycles(1)

        trace = sim.run(cycles)
        assert_valid_is_x_valid_delayed(cycles, trace)

        want_valid, want_data = simulate_reference(cycles)
        assert trace.y_valid == want_valid
        got = [d for v, d in zip(trace.y_valid, trace.y_data) if v]
        exp = [d for v, d in zip(want_valid, want_data) if v]
        assert got == exp, f"trial {trial}: a result was dropped or duplicated"


def test_no_coefficient_set_or_state_defers_a_sample(sim):
    """Rate is independent of the data and of the coefficient set — CON-RATE-001.

    A run at the arithmetic extremes, where an implementation that clamped or
    that took a second cycle on a wide carry would be most likely to falter.
    """
    for coefs in ([-128] * N_TAPS, [127] * N_TAPS,
                  [-128, 127, -128, 127, -128, 127]):
        for value in (-128, 127, 0):
            xs = [value] * 64
            got = drive_stream(sim, coefs, xs)
            assert len(got) == len(xs), "a sample was refused or deferred"
            assert got == fir6(coefs, xs)


@pytest.mark.needs_rtl
def test_no_back_pressure_signal_exists():
    """IO-NOBP-001: the interface carries no `ready` in either direction.

    D-0002 rejected one because it would carry the constant 1 for the lifetime
    of the design, and an interface signal with one reachable value is an
    untested path rather than a feature. That is a property of the port list,
    so it is checked there: `test_params.py::test_port_list_is_exactly_io_sig_001`.

    `needs_rtl`, not `needs_sim`: it reads `fir6_top.v` and drives nothing, so
    it belongs to the RTL leg alone — a gate netlist has no port list of this
    design's making for it to look at (conftest.py, MARKERS).
    """
    from fir6_netlist import verilog_ports
    ports = verilog_ports("fir6_top")
    assert not [p for p in ports if "ready" in p or "stall" in p or "back" in p]


def test_latency_is_one_cycle_measured_not_predicted(sim):
    """FIR-LAT-001's one cycle, read out of the block rather than assumed.

    `assert_valid_is_x_valid_delayed` above already holds the clause over whole
    traces, and it does so by predicting where `y_valid` lands. This asks the
    block instead: one sample into an idle chain, count the cycles until the
    result appears. The two are not redundant — the prediction is the stronger
    check and this is the one that produces a NUMBER.

    The number is recorded for the flow report, which states it beside area,
    timing and power. That matters for a change nobody has made yet: D-0009
    rejected pipelining the multiplier because it would cost this clause its
    one cycle, and left the route open. If it is ever taken, the latency moves
    and the report says what it moved to, instead of a failing assertion being
    the only evidence.
    """
    measured = measure_latency(sim)
    assert measured == 1, (
        f"FIR-LAT-001 requires the result in the cycle after the sample is "
        f"accepted; this block answered {measured} cycle(s) later")
    record_fact("latency_cycles", measured)
