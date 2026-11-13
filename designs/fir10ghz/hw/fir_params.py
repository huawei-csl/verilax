"""Parameters of the 6-tap fixed-point systolic FIR, each quoted from its clause.

`designs/fir10ghz/ndf/` is ground truth (`.agents/rules/repository.md`, Design Ground
Truth). Every number below names the clause that owns it, so a reader can check
the value against the NDF without reading the generator, and a clause that moves
leaves exactly one place to follow it to.

Three of these are `kind=option` parameters rather than settled facts —
PRM-TAPS-001, PRM-WIDTH-001 and PRM-ACCW-001 describe a design space. The values
here are their stated defaults; `acc_widths()` carries the second point of
PRM-ACCW-001's space as well, because that clause is `level=tbd` and [[Q-005]]
says what would close it is one synthesis point with *both* options built.

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir10ghz impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

N_TAPS = 6          # PRM-TAPS-001: tap count N, default=6
SAMPLE_W = 8        # PRM-WIDTH-001: sample width Wx, default=8
COEF_W = 8          # PRM-WIDTH-001: coefficient width Wc, default=8

# MAC-CELL-001: the multiplier is `8x8 -> 16b signed`, i.e. Wc + Wx wide, and
# FIR-EXACT-001 requires the full product with never a discarded bit.
PRODUCT_W = COEF_W + SAMPLE_W

# FIR-LAT-001: `latency L  6 cycles` — y_valid is x_valid delayed by L. One
# cycle until 2026-10-14; D-0015 cut every cell's tree once and registered the
# output, for a 250 ps period (L = 3); D-0017 cut the tree a second time and
# split the output adder over two stages, toward 100 ps (L = 5); D-0021
# registered the sample input at the boundary, toward 166.7 ps (L = 6). `fir6_top`
# asserts its valid pipeline is this deep, and the tests measure it out of the
# block and compare.
# D-0031: the pipeline's shape, which the latency is the sum of. The product
# is formed over `PRODUCT_STAGES` registered stages between the cell's sample
# register and the accumulate stages (2 until D-0031: the Booth layer, then two
# 3:2 layers; 4 since: the Booth rows, one 3:2 layer, then one 3:2 layer a
# stage); the output adder over `ADDER_STAGES` (2 since D-0017, 3 since D-0031)
# in `ADDER_CHUNKS` conditional-sum chunks (4 since D-0022, 6 since D-0031).
PRODUCT_STAGES = 4
ADDER_CHUNKS = 6
ADDER_STAGES = 4

# 1 (the sample register) + the product stages + 2 (the accumulate stages A and
# B) + taps - 1 (the systolic skew, one cycle a cell) + the adder stages.
LATENCY = 1 + PRODUCT_STAGES + 2 + (N_TAPS - 1) + ADDER_STAGES

# IO-SIG-001: `y_data out 32`. D-0004 is why 32 and not the 18 FIR-RANGE-001
# proves sufficient — the surplus bits are sign extension, not information.
RESULT_W = 32

# PRM-ACCW-001: accumulator width W, default=18, explore=32.
#
# Three eras. Uniform 32 until 2026-09-18; tapered per stage (18,18,18,17,17,16)
# from then, when Q-005 closed and D-0009 took it for the shorter carry chain;
# and since 2026-10-05 one width for every cell again, the narrowest that holds
# cell 0 — 18 — because the carry-save cell of D-0014 registers its partial sum
# as a (sum, carry) pair, and a pair cannot be sign-extended half by half: only
# the SUM of the halves is bounded, so a narrower cell's halves cannot be widened
# into a wider neighbour. The tapered formula survives as what it always was, the
# per-cell bound, and its largest value is the uniform width (ACC_W_MIN).
#
# ACC_W_DEFAULT is the 32-bit explore point's width — named for the era when it
# was the default, and kept under that name because the surface map binds it.
ACC_W_DEFAULT = 32
ACC_UNIFORM = "uniform"
ACC_TAPERED = "tapered"
ACC_MINIMUM = "minimum"
ACC_MODE_DEFAULT = ACC_MINIMUM


def acc_widths(mode: str = ACC_MODE_DEFAULT, *, taps: int = N_TAPS,
               sample_w: int = SAMPLE_W, coef_w: int = COEF_W) -> list[int]:
    """Accumulator width `W(k)` for `k = 0 .. taps-1`, per PRM-ACCW-001.

    `minimum` is the default since 2026-10-05 (D-0014): every cell at the
    largest per-cell bound, 18 bits at the defaults, because a carry-save pair
    cannot taper. `uniform` is the clause's explore point, 32 for every cell —
    what this tree specified until 2026-09-18.

    `tapered` is the per-cell requirement, and was the default from 2026-09-18
    to 2026-10-05 (D-0009). It is no longer a buildable option — `fir6_top`
    refuses it — but it is the clause's own formula, and `minimum` is its
    maximum:

        W(k) = ceil( log2( m * 2^(Wc+Wx-2) + 1 ) ) + 1,   m = N - k

    because cell `k` accumulates only the `m = N-k` taps that have reached it
    (MAC-EQV-001). The `+1` inside the log is the part PRM-ACCW-001 warns about:
    the familiar `ceil(log2(m * 2^14)) + 1` shorthand is one bit short at
    `m = 1, 2, 4`, and a cell 5 sized at 15 bits overflows on the single input
    pair `c[5] = x[n] = -128`. `(v - 1).bit_length()` is `ceil(log2(v))` exactly,
    with no float rounding to distrust at those three powers of two.

    At the defaults `tapered` returns `[18, 18, 18, 17, 17, 16]` for k = 0..5, which
    is PRM-ACCW-001's table read bottom-up; `tests/test_params.py` checks it
    against the clause literally.
    """
    if mode == ACC_UNIFORM:
        return [ACC_W_DEFAULT] * taps
    if mode == ACC_MINIMUM:
        return [max(acc_widths(ACC_TAPERED, taps=taps, sample_w=sample_w,
                               coef_w=coef_w))] * taps
    if mode != ACC_TAPERED:
        raise ValueError(f"accumulator width mode must be {ACC_MINIMUM!r}, "
                         f"{ACC_UNIFORM!r} or {ACC_TAPERED!r} (PRM-ACCW-001), got {mode!r}")
    widths = []
    for k in range(taps):
        m = taps - k
        bound = (m << (coef_w + sample_w - 2)) + 1
        widths.append((bound - 1).bit_length() + 1)
    return widths


def acc_bounds(k: int, *, taps: int = N_TAPS,
               sample_w: int = SAMPLE_W, coef_w: int = COEF_W) -> tuple[int, int]:
    """Exact `(min, max)` of cell `k`'s accumulator `r[k]`, per PRM-ACCW-001.

    `r[k]` holds `m = N-k` products of two signed factors, so the extremes are
    `m` times the extremes of one product (FIR-RANGE-001): `+2^(Wc+Wx-2)` from
    `(-2^(Wc-1)) * (-2^(Wx-1))`, and `-(2^(Wc+Wx-2) - 2^(Wc-1))` from
    `(-2^(Wc-1)) * (+2^(Wx-1) - 1)`. At the defaults that is
    `-m*16256 <= r[k] <= m*16384`, which is the assertion VER-RANGE-001 asks for.
    """
    m = taps - k
    hi = 1 << (coef_w + sample_w - 2)               # 16384 at the defaults
    lo = hi - (1 << (coef_w - 1))                   # 16256 at the defaults
    return -m * lo, m * hi


# The width of both halves of every cell's carry-save pair at the defaults:
# PRM-ACCW-001's per-cell bound at cell 0, the widest (D-0014).
ACC_W_MIN = max(acc_widths(ACC_TAPERED))


def adder_chunks(width: int, n: int = 4) -> list[int]:
    """The output adder's chunk widths, low first (ARCH-BLOCK-001, D-0022).

    `n` near-equal chunks of a `width`-bit word; the bits left over go to the
    two ends first — the low chunk and the high one — because the middle chunks
    are the ones added twice WITH a carry out, and so the ones whose adds are a
    bit longer: 5 / 4 / 4 / 5 at W = 18, 8 / 8 / 8 / 8 at W = 32. Three chunks
    of W // 3 (the high one the rest) from D-0019 until D-0022.
    """
    base, extra = divmod(width, n)
    out = [base] * n
    order = [0, n - 1] + list(range(1, n - 1))
    for i in order[:extra]:
        out[i] += 1
    return out


def adder_cuts(levels: int, stages: int) -> list[int]:
    """How many of the output adder's `levels` select levels each of its last
    `stages` stages takes (D-0031): as even as they go, the extra levels first,
    because the first select stage starts from registers with the most fan-out.
    """
    base, extra = divmod(levels, stages)
    return [base + (1 if i < extra else 0) for i in range(stages)]


def adder_flip_flops(width: int) -> int:
    """The output adder's register bits at `width` (ARCH-BLOCK-001, D-0031).

    Stage 1: the low chunk's sum and carry, every middle chunk's two candidates
    with their carry outs, the high chunk's two. Then at each cut between select
    stages: the bits chosen so far, the carry, and the candidates not yet chosen.
    """
    chunks = adder_chunks(width, ADDER_CHUNKS)
    cands = [2 * (c + 1) for c in chunks[1:-1]] + [2 * chunks[-1]]
    total = chunks[0] + 1 + sum(cands)
    chosen = chunks[0]
    for levels in adder_cuts(len(cands), ADDER_STAGES - 1)[:-1]:
        chosen += sum(chunks[1:][:levels])
        chunks = chunks[:1] + chunks[1 + levels:]
        cands = cands[levels:]
        total += chosen + 1 + sum(cands)
    return total


def sign_copies(width: int) -> int:
    """Flip-flops holding the output register's sign for `y_data`'s extension (D-0031)."""
    ext = RESULT_W - width
    return 0 if ext <= 0 else (ext + 4) // 5


# CON-RES-001's per-cell and top-level counts, as the code builds them (D-0031):
# W-bit rows a cell registers besides its pair -- the five Booth rows, the
# three product stages' 4, 3 and 2, and stage A's 3 -- its enable copies, and the
# valid bits ahead of the chain and behind it.
STAGE_ROWS = 5 + 4 + 3 + 2 + 3 if PRODUCT_STAGES == 4 else 6
ENABLES_PER_CELL = 4
VALID_FLIP_FLOPS = (1 + PRODUCT_STAGES) + (ADDER_STAGES + 1)
ADDER_FLIP_FLOPS_MIN = adder_flip_flops(ACC_W_MIN)
ADDER_FLIP_FLOPS_DEFAULT = adder_flip_flops(ACC_W_DEFAULT)
SIGN_COPIES_MIN = sign_copies(ACC_W_MIN)
SIGN_COPIES_DEFAULT = sign_copies(ACC_W_DEFAULT)
# D-0032: `c_in` registered at the boundary, and one registered copy of
# `c_shift` a cell.
COEF_PORT_FLIP_FLOPS = COEF_W + N_TAPS
