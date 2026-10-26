"""Driving patterns the VER-* tests share.

One place for "reset, load a set, feed samples, read the results", so the tests
below are about their clauses rather than about where `y_valid` lands.
"""

from __future__ import annotations

from typing import Sequence

from fir6_model import (
    LATENCY,
    N_TAPS,
    Cycle,
    drain_cycles,
    idle_cycles,
    load_cycles,
    reset_cycles,
    sample_cycles,
)


def stream_cycles(coefs: Sequence[int], xs: Sequence[int],
                  *, drain: bool = False) -> list[Cycle]:
    """Reset, load, drain, samples, tail — one self-contained stream.

    The drain after the load is FIR-RESET-001's since D-0028: reset leaves the
    accumulators undefined, and the five accepted zero samples of DEF-DRAIN-001
    are what give the stream the zero history its first results are computed
    over. Their five results are the stream's prologue, and `drive_streams`
    drops them. The tail is the `L` idle cycles in which the last results
    appear (FIR-LAT-001, VER-BULK-001). With `drain=True` a second drain
    follows the samples, which walks `r[1] … r[5]` out through cell 0 and makes
    the propagating accumulators observable at `y_data` without adding a port
    IO-SIG-001 does not have.
    """
    tail = idle_cycles(LATENCY)
    if drain:
        tail = drain_cycles() + tail
    return (reset_cycles() + load_cycles(coefs) + drain_cycles()
            + sample_cycles(xs) + tail)


def split_results(results: Sequence[int], lengths: Sequence[int]) -> list[list[int]]:
    """Cut a concatenated result sequence back into per-stream pieces."""
    out, at = [], 0
    for length in lengths:
        out.append(list(results[at:at + length]))
        at += length
    assert at == len(results), (
        f"{len(results)} results for {at} accepted samples — IO-RES-001 makes "
        "the correspondence one-to-one and order-preserving")
    return out


def drive_streams(sim, streams: Sequence[tuple], *, drain: bool = False) -> list[list[int]]:
    """Drive several independent streams in one run.

    Each segment starts with its own reset and drain, which is what makes them
    independent: the reset clears the coefficients and `y_valid`
    (ARCH-RESET-001), and the drain zeroes the accumulators the reset leaves
    as they were (D-0028), so the previous segment's partial sums cannot reach
    this one's results — concatenating streams costs nothing and saves a
    process launch per stream.
    """
    cycles: list[Cycle] = []
    for coefs, xs in streams:
        cycles += stream_cycles(coefs, xs, drain=drain)
    results = sim.run(cycles).results()
    prologue = N_TAPS - 1
    lengths = [prologue + len(xs) + (N_TAPS - 1 if drain else 0) for _, xs in streams]
    return [piece[prologue:] for piece in split_results(results, lengths)]


def drive_stream(sim, coefs: Sequence[int], xs: Sequence[int],
                 *, drain: bool = False) -> list[int]:
    """One stream. See `drive_streams`."""
    return drive_streams(sim, [(coefs, xs)], drain=drain)[0]


def measure_latency(sim, *, coefs: Sequence[int] = (1, 0, 0, 0, 0, 0),
                    x: int = 1, settle: int = 16) -> int:
    """Cycles from an accepted sample to its result — FIR-LAT-001, MEASURED.

    The clause says three, and `test_stream.py` asserts it by predicting
    `y_valid[t] == x_valid[t-L]` for a whole trace. That is the right check and
    it is not a measurement: it encodes the answer in what it expects, so a block
    whose latency changed fails the assertion without ever saying what the
    latency became.

    This drives one sample into an otherwise idle block and counts the cycles
    until the result appears, so the number comes out of the hardware. It is the
    figure the flow reports beside area, timing and power, and the one that
    moved — visibly, in the report, rather than only as a red test — when the
    tree was pipelined: 1 until 2026-10-14, 3 since (D-0015).

    `coefs` defaults to the unit impulse `c[0] = 1`, so the expected result is
    `x` itself and the measurement does not depend on the arithmetic being right:
    what is timed is when `y_valid` rises, not what rode with it. `settle` bounds
    the search — a block that never answers is a failure, not a hang.

    Returns the latency in cycles. Raises if no result appears within `settle`.
    """
    cycles = reset_cycles() + load_cycles(coefs)
    at = len(cycles)                      # the cycle the sample is presented in
    cycles += sample_cycles([x]) + idle_cycles(settle)
    trace = sim.run(cycles)

    for offset, valid in enumerate(trace.y_valid[at:], start=0):
        if valid:
            return offset
    raise AssertionError(
        f"no result within {settle} cycles of an accepted sample — FIR-LAT-001 "
        f"requires one, and a block that never answers has no latency to report")
