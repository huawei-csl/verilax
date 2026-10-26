"""VER-IDLE-001 — idle cycles do not advance the chain.

    "A test MUST run one random sample stream twice — once back-to-back, once
     with `x_valid` gaps of random length inserted at random positions and
     random garbage driven on `x_data` during the gaps — and confirm the two `y`
     sequences are identical value for value."

    "The test MUST include a gap longer than six samples' worth of cycles placed
     in the middle of the stream, which is the case that distinguishes a chain
     that idles from one that leaks."

FIR-ADV-001 states this as an equivalence over the *sequence of accepted
samples*, so the comparison is between two `y` sequences and not between two
cycle traces: the gapped run is longer in cycles and identical in results.
"""

from __future__ import annotations

import pytest

from fir6_drive import drive_stream
from fir6_model import (
    LATENCY,
    N_TAPS,
    PROLOGUE,
    SplitMix64,
    fir6,
    fresh_cycles,
    idle_cycles,
    sample_cycles,
)


def gapped_cycles(coefs, xs, gaps):
    """The same stream, with `gaps[i]` idle cycles before sample `i`.

    Garbage is driven on `x_data` during every gap: IO-SIG-001 says `x_data` MAY
    hold any value when `x_valid` is low, and FIR-ADV-001 says the value is
    ignored entirely. Driving zero there would let a chain that advanced on idle
    cycles pass, because it would be advancing on a zero sample — which is a
    drain, and drains are hard to tell from doing nothing.
    """
    cycles = fresh_cycles(coefs)                      # FIR-RESET-001, D-0028
    rng = SplitMix64(0x6A9_0000 + len(xs))
    for gap, x in zip(gaps, xs):
        cycles += idle_cycles(gap, x_data=rng.next_i8())
        cycles += sample_cycles([x])
    return cycles + idle_cycles(LATENCY)


def test_gaps_change_nothing_about_the_results(sim):
    """Back-to-back and gapped runs of one stream give identical `y` sequences.

    "This is the whole of the data-driven property: the output depends on the
    sequence of accepted samples and on nothing about the cycles between them."
    """
    rng = SplitMix64(0x1D1E_0000)
    for _ in range(40):
        coefs = [rng.next_i8() for _ in range(N_TAPS)]
        xs = [rng.next_i8() for _ in range(24)]
        gaps = [rng.next_u64() % 5 for _ in xs]

        back_to_back = drive_stream(sim, coefs, xs)
        gapped = sim.run(gapped_cycles(coefs, xs, gaps)).results()[PROLOGUE:]

        assert back_to_back == gapped, f"gaps changed the results: gaps={gaps}"
        assert gapped == fir6(coefs, xs)


@pytest.mark.parametrize("gap", [7, 13, 40, 500])
def test_a_long_mid_stream_gap_does_not_leak(sim, gap):
    """A gap longer than six samples' worth of cycles, in the middle.

    "a chain that advanced on idle cycles would have flushed itself with the
    stale `x_data` and would produce different results after the gap". Six idle
    cycles is more than enough to walk every partial sum out of a six-cell chain
    (DEF-DRAIN-001), so this is the case that separates a chain that idles from
    one that leaks — and the stale value left on `x_data` is deliberately not
    zero, so a leaking chain corrupts rather than drains.
    """
    rng = SplitMix64(0x10_0000 + gap)
    coefs = [rng.next_i8() for _ in range(N_TAPS)]
    xs = [rng.next_i8() for _ in range(20)]
    middle = len(xs) // 2

    cycles = (fresh_cycles(coefs)
              + sample_cycles(xs[:middle])
              + idle_cycles(gap, x_data=-97)          # stale, and not a drain
              + sample_cycles(xs[middle:])
              + idle_cycles(LATENCY))

    assert sim.run(cycles).results()[PROLOGUE:] == fir6(coefs, xs)


def test_waiting_does_not_drain_the_chain(sim):
    """The converse consequence — FIR-ADV-001, DEF-DRAIN-001.

    "because idling does not advance the chain, waiting does not empty it".
    After a long idle interval the chain still holds the partial sums it held
    before, so the next results still depend on the samples that preceded the
    gap. A block that emptied itself while waiting would produce the *new*
    filter's zero-padded start-up here instead.
    """
    rng = SplitMix64(0x77A17_0000)
    coefs = [rng.next_i8() or 1 for _ in range(N_TAPS)]
    before = [rng.next_i8() or 1 for _ in range(N_TAPS)]
    after = [rng.next_i8() or 1 for _ in range(N_TAPS)]

    cycles = (fresh_cycles(coefs)
              + sample_cycles(before) + idle_cycles(200, x_data=61)
              + sample_cycles(after) + idle_cycles(LATENCY))
    got = sim.run(cycles).results()[PROLOGUE:]

    assert got == fir6(coefs, before + after)

    # And it is genuinely different from a chain that had been drained: the
    # first five results after the gap must still carry terms from `before`.
    as_if_drained = fir6(coefs, after)
    assert got[len(before):] != as_if_drained, (
        "the chain emptied itself during the gap — that is a leak, not an idle")
