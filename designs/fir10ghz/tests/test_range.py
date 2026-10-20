"""VER-RANGE-001 — overflow freedom.

    "A test MUST drive the extremal cases FIR-RANGE-001 names and confirm the
     exact values ... Both MUST be produced without saturation, wrap or clamp
     anywhere in the block."

    "... the per-cell bounds of PRM-ACCW-001 SHOULD be discharged by an
     assertion on every accumulator rather than by sampling: assert
     `-m*16256 <= r[k] <= m*16384` with `m = 6-k`, and let a random stream of
     any length attempt to violate it."

IO-SIG-001 gives the block eight signals and no others, so there is no port to
read `r[k]` through — and adding one would put the design out of conformance.
What the specification does provide is a way to walk the accumulators out
through the one port there is. From MAC-REC-001, `r[i][m] = c[i]*x[m] +
r[i+1][m-1]`, so an accepted sample of zero makes `r[i][m] = r[i+1][m-1]`: each
zero sample shifts every partial sum one cell towards the output without adding
anything to it. After the `k` accepted zero samples that follow sample `n`,

    y[n+k] = r[0][n+k] = r[k][n]

which is DEF-DRAIN-001's drain read as an observation rather than as a reset.
Five zero samples therefore expose `r[1] … r[5]` at the sample the stream ended
on, and `y[n]` is `r[0][n]` by definition — so one run per stream observes all
six accumulators, with no visibility the interface does not already have.
"""

from __future__ import annotations

import pytest

from fir6_drive import drive_stream, drive_streams
from fir6_model import N_TAPS, SplitMix64, fir6
from fir_params import acc_bounds

# FIR-RANGE-001's two extremal cases, quoted:
#   all six c[k] = -128 with six samples of -128  ->  y = +98304
#   the same coefficients with six samples of +127 ->  y = -97536
EXTREME_MAX = 98304
EXTREME_MIN = -97536


def accumulators(results, length):
    """Split a drained run into `(r0_over_time, [r[1] … r[5]] at the last sample)`."""
    return list(results[:length]), list(results[length:])


def test_extremal_result_is_exactly_plus_98304(sim):
    """All six coefficients -128, six samples of -128, `y = +98304`.

    `(-128) * (-128) = +16384 = 2^14` is the attainable positive extreme of one
    product, and six of them is `98304`. It is produced without saturation,
    wrap or clamp: an implementation that clamped would give something smaller,
    one that wrapped a 17-bit accumulator would give `98304 - 131072 = -32768`.
    """
    coefs = [-128] * N_TAPS
    xs = [-128] * 6
    got = drive_stream(sim, coefs, xs)
    assert got[-1] == EXTREME_MAX
    assert got == fir6(coefs, xs)


def test_extremal_result_is_exactly_minus_97536(sim):
    """All six coefficients -128, six samples of +127, `y = -97536`.

    `(-128) * (+127) = -16256` is the attainable negative extreme, and six of
    them is `-97536`. Note it is *not* `-98304`: two's complement is asymmetric
    and the negative side falls short, which is exactly the asymmetry
    PRM-ACCW-001's width formula turns on.
    """
    coefs = [-128] * N_TAPS
    xs = [127] * 6
    got = drive_stream(sim, coefs, xs)
    assert got[-1] == EXTREME_MIN
    assert got == fir6(coefs, xs)


def test_every_accumulator_attains_its_upper_bound(sim):
    """`r[k]` reaches exactly `m * 16384`, `m = 6-k`, on the extremal input.

    This is the case PRM-ACCW-001 warns about at `m = 1`: cell 5's single
    product reaches `+16384` on the one input pair `c[5] = x[n] = -128`, which
    is where the familiar `ceil(log2(m * 2^14)) + 1` shorthand sizes the cell
    one bit short. Checking that the *bound is attained*, not merely respected,
    is what stops this test passing on a chain that is quietly narrower than it
    should be.
    """
    coefs = [-128] * N_TAPS
    xs = [-128] * 8
    results = drive_stream(sim, coefs, xs, drain=True)
    r0, upper = accumulators(results, len(xs))

    assert r0[-1] == acc_bounds(0)[1] == EXTREME_MAX
    for k in range(1, N_TAPS):
        assert upper[k - 1] == acc_bounds(k)[1], (
            f"r[{k}] should reach {acc_bounds(k)[1]} on the all -128 input")


def test_every_accumulator_attains_its_lower_bound(sim):
    """`r[k]` reaches exactly `-m * 16256` on the other extremal input."""
    coefs = [-128] * N_TAPS
    xs = [127] * 8
    results = drive_stream(sim, coefs, xs, drain=True)
    r0, lower = accumulators(results, len(xs))

    assert r0[-1] == acc_bounds(0)[0] == EXTREME_MIN
    for k in range(1, N_TAPS):
        assert lower[k - 1] == acc_bounds(k)[0], (
            f"r[{k}] should reach {acc_bounds(k)[0]} on the all +127 input")


@pytest.mark.parametrize("k", range(N_TAPS))
def test_per_cell_bounds_are_the_clause_arithmetic(k):
    """`acc_bounds` is PRM-ACCW-001's own arithmetic, not a table copied from it.

    `m = 6-k` products, each in `[-16256, +16384]` (FIR-RANGE-001), so the
    accumulator lies in `[-m*16256, m*16384]`. The tests above assert against
    these values, so they are worth pinning to the literals the clause prints.
    """
    m = N_TAPS - k
    assert acc_bounds(k) == (-m * 16256, m * 16384)


def test_random_streams_never_leave_the_per_cell_bounds(sim):
    """"let a random stream of any length attempt to violate it".

    Every `y[n]` is `r[0][n]`, and each stream's drain tail exposes `r[1] … r[5]`
    at the sample it ended on, so one run checks all six accumulators. Lengths
    are drawn across the whole start-up window and well past it, so the bound is
    attempted while the chain is filling as well as in steady state.
    """
    rng = SplitMix64(0xB0117_0000)
    streams = []
    for _ in range(2_000):
        length = 1 + rng.next_u64() % 24
        streams.append(([rng.next_i8() for _ in range(N_TAPS)],
                        [rng.next_i8() for _ in range(length)]))

    seen_min = [0] * N_TAPS
    seen_max = [0] * N_TAPS
    for results, (_, xs) in zip(drive_streams(sim, streams, drain=True), streams):
        r0, rest = accumulators(results, len(xs))
        for value in r0:
            lo, hi = acc_bounds(0)
            assert lo <= value <= hi, f"r[0] = {value} outside [{lo}, {hi}]"
            seen_min[0] = min(seen_min[0], value)
            seen_max[0] = max(seen_max[0], value)
        for k in range(1, N_TAPS):
            value = rest[k - 1]
            lo, hi = acc_bounds(k)
            assert lo <= value <= hi, f"r[{k}] = {value} outside [{lo}, {hi}]"
            seen_min[k] = min(seen_min[k], value)
            seen_max[k] = max(seen_max[k], value)

    # Every accumulator must have been driven a long way in both directions, or
    # the assertions above are checking nothing: a chain stuck at zero, or one
    # whose upper cells never see a partial sum at all, satisfies every one of
    # them. Uniform random input does not reach the extremes — the two tests
    # above do that deliberately — so the threshold here is a quarter of the
    # bound, which a sum of `m` random products passes comfortably.
    for k in range(N_TAPS):
        lo, hi = acc_bounds(k)
        assert seen_max[k] > hi // 4, f"r[{k}] never got near {hi}"
        assert seen_min[k] < lo // 4, f"r[{k}] never got near {lo}"
