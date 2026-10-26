"""VER-GOLD-001 — golden-model equivalence.

    "A test MUST compare the block against an integer golden model of
     FIR-TF-001 ... and every result MUST match bit for bit, with no tolerance
     and no discarded prologue."

The clause names four things the comparison must cover, and there is one test
below for each: 10^6 random streams under random coefficient sets, every stream
length from 1 to 12, the corner coefficient sets, and the single-tap sets whose
response localises a wiring error to one cell.

The 10^6-stream comparison runs inside the Verilator harness, because the
interpreter these flows use has no numpy and 6.5 million convolutions of
stimulus construction in pure Python is minutes rather than seconds. That moves
the golden model into C++, so `test_bulk_engine_agrees_with_the_python_model`
comes first: it re-derives the harness's own streams here, drives them through
the plain `run` path, and checks the Python `fir6` against them. Only then is
the harness's verdict on the bulk worth anything.
"""

from __future__ import annotations

import pytest

from fir6_drive import drive_stream, drive_streams
from fir6_model import (
    COEF_MAX,
    COEF_MIN,
    N_TAPS,
    SAMPLE_MAX,
    SAMPLE_MIN,
    SplitMix64,
    fir6,
)
from fir6_sim import env_scale

# VER-GOLD-001: "at least 10^6 uniformly random sample streams under random
# coefficient sets; every stream length from 1 to 12 samples".
GOLDEN_STREAMS = 1_000_000
MIN_LEN, MAX_LEN = 1, 12

# Any seed; fixed so a failure is reproducible from the report alone
# (VER-STIM-002: random stimulus is reproducible from the test source).
SEED = 0x6F16C0FFEE

# VER-PIN-001's two floors. The transcription's verdict is inadmissible until
# both have run, in this same session and before the bulk result is read.
PIN_GENERATOR_STREAMS = 2_000
PIN_ORACLE_STREAMS = 400


def test_bulk_engine_agrees_with_the_python_model(sim):
    """VER-PIN-001 — the second transcription, pinned before its verdict counts.

    Without this the 10^6-stream verdict below would be the C++ golden checking
    the C++ golden over stimulus it also chose. Both halves are pinned at the
    sizes the clause states: the generator over `PIN_GENERATOR_STREAMS` streams
    value for value against the transcription of VER-PRNG-001 in `fir6_model`,
    and the oracle over `PIN_ORACLE_STREAMS` of them driven through the ordinary
    per-cycle path and compared against `fir6` — the model CHR-SCOPE-002 defines
    conformance against (VER-MODEL-001).

    It runs before `test_million_random_streams` because the clause requires the
    pin in the same run and ahead of the verdict it qualifies; `test_model.py`
    asserts these two sizes have not drifted below VER-PIN-001's floors.
    """
    streams = PIN_GENERATOR_STREAMS
    from_cpp = sim.stimulus(SEED, streams, MIN_LEN, MAX_LEN)
    rng = SplitMix64(SEED)
    for i, (coefs, xs) in enumerate(from_cpp):
        want_coefs, want_xs = rng.next_stream(MIN_LEN, MAX_LEN)
        assert (coefs, xs) == (want_coefs, want_xs), (
            f"stream {i}: the harness's PRNG and fir6_model.SplitMix64 disagree")

    checked = from_cpp[:PIN_ORACLE_STREAMS]
    for i, (got, (coefs, xs)) in enumerate(zip(drive_streams(sim, checked), checked)):
        assert got == fir6(coefs, xs), f"stream {i}: coefs={coefs} xs={xs}"


def test_million_random_streams(sim):
    """10^6 uniformly random streams, random coefficient sets, exact equality.

    Lengths are drawn from 1..12 inclusive, which is where the zero-padded
    start-up and the six-deep history are both visible (VER-GOLD-001) — a run
    of only steady-state samples would check MAC-EQV-001's corollary and leave
    its `n = -1` base case unchecked.
    """
    streams = env_scale("FIR_GOLDEN_STREAMS", GOLDEN_STREAMS)
    report = sim.random_golden(SEED, streams, MIN_LEN, MAX_LEN)

    assert report["streams"] == streams
    if report["mismatches"] or report["valid_errors"]:
        bad = report["failing"]
        coefs, xs, got = bad["coefs"], bad["xs"], bad["got"]
        want = fir6(coefs, xs)
        first = next(i for i, (g, w) in enumerate(zip(got, want)) if g != w)
        pytest.fail(
            f"{report['mismatches']} mismatch(es) and {report['valid_errors']} "
            f"y_valid error(s) over {report['results']} results.\n"
            f"first failing stream {bad['stream']}: coefs={coefs} xs={xs}\n"
            f"  y[{first}] = {got[first]}, golden says {want[first]}")
    assert report["results"] >= streams, "every stream must produce a result per sample"


@pytest.mark.parametrize("length", range(MIN_LEN, MAX_LEN + 1))
def test_every_stream_length_one_to_twelve(sim, length):
    """Each length 1..12 in its own right, against the Python model.

    At length 1 the whole result is `c[0]*x[0]` — five of the six taps multiply
    the zero padding — and at length 12 the six-deep history is saturated twice
    over. After the drain FIR-RESET-001 forbids discarding a leading result,
    so `y[0]` is compared like any other.
    """
    rng = SplitMix64(0xA5A5_0000 + length)
    streams = [([rng.next_i8() for _ in range(N_TAPS)],
                [rng.next_i8() for _ in range(length)]) for _ in range(256)]
    for got, (coefs, xs) in zip(drive_streams(sim, streams), streams):
        assert len(got) == length, "one result per accepted sample (FIR-TF-001)"
        assert got == fir6(coefs, xs), f"coefs={coefs} xs={xs}"


def corner_coefficient_sets():
    """The corner sets VER-GOLD-001 names.

    "alternating ±128" is spelled here as alternating between the two extremes
    of the signed 8-bit alphabet, `-128` and `+127`, in both phases: `+128` is
    not a representable coefficient under PRM-WIDTH-001's `Wc = 8`, and
    FIR-RANGE-001 states the alphabet as `-128 <= c[k] <= 127`. That reading is
    recorded as Q-006 rather than assumed silently.
    """
    assert (COEF_MIN, COEF_MAX) == (-128, 127), "PRM-WIDTH-001: Wc = 8"
    sets = {
        "all zero":  [0] * N_TAPS,
        "all -128":  [COEF_MIN] * N_TAPS,
        "all +127":  [COEF_MAX] * N_TAPS,
        "alt -128/+127": [COEF_MIN if k % 2 == 0 else COEF_MAX for k in range(N_TAPS)],
        "alt +127/-128": [COEF_MAX if k % 2 == 0 else COEF_MIN for k in range(N_TAPS)],
    }
    for k in range(N_TAPS):
        for gain in (1, COEF_MIN, COEF_MAX):
            single = [0] * N_TAPS
            single[k] = gain
            sets[f"single tap {k} = {gain}"] = single
    return sets


@pytest.mark.parametrize("name,coefs", sorted(corner_coefficient_sets().items()))
def test_corner_coefficient_sets(sim, name, coefs):
    """Every corner set against the golden model, over corner sample streams too.

    The sample streams are the ones that make the coefficient extremes bite:
    all `-128`, all `+127`, alternating, and a random stream for the rest.
    """
    rng = SplitMix64(0xC0DE_0000 + sum(c % 251 for c in coefs))
    sample_streams = [
        [SAMPLE_MIN] * 12,
        [SAMPLE_MAX] * 12,
        [SAMPLE_MIN if n % 2 else SAMPLE_MAX for n in range(12)],
        [0] * 12,
        [rng.next_i8() for _ in range(12)],
        [rng.next_i8() for _ in range(7)],
        [rng.next_i8()],
    ]
    streams = [(coefs, xs) for xs in sample_streams]
    for got, (_, xs) in zip(drive_streams(sim, streams), streams):
        assert got == fir6(coefs, xs), f"{name}: xs={xs}"


@pytest.mark.parametrize("k", range(N_TAPS))
def test_single_tap_is_a_delay_and_a_gain(sim, k):
    """VER-GOLD-001: a single-tap set at `k` reproduces the input delayed by `k`.

    "which localises a wiring error to one cell" — if cell `k` were fed the
    wrong neighbour's partial sum, or the coefficient chain shifted the other
    way, the delay observed here would not be `k`. This is the check stated
    directly rather than through the golden model, so it fails on the structure
    rather than on an arithmetic difference.
    """
    gain = -7
    coefs = [0] * N_TAPS
    coefs[k] = gain
    rng = SplitMix64(0x5EED_0000 + k)
    xs = [rng.next_i8() for _ in range(20)]

    got = drive_stream(sim, coefs, xs)
    want = [gain * xs[n - k] if n - k >= 0 else 0 for n in range(len(xs))]
    assert got == want, f"tap {k} should delay by {k} and scale by {gain}"
