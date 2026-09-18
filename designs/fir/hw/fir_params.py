"""Parameters of the 6-tap fixed-point systolic FIR, each quoted from its clause.

`designs/fir/ndf/` is ground truth (`.agents/rules/repository.md`, Design Ground
Truth). Every number below names the clause that owns it, so a reader can check
the value against the NDF without reading the generator, and a clause that moves
leaves exactly one place to follow it to.

Three of these are `kind=option` parameters rather than settled facts —
PRM-TAPS-001, PRM-WIDTH-001 and PRM-ACCW-001 describe a design space. The values
here are their stated defaults; `acc_widths()` carries the second point of
PRM-ACCW-001's space as well, because that clause is `level=tbd` and [[Q-005]]
says what would close it is one synthesis point with *both* options built.

Written by `scripts/ndf2rtl.py` from `designs/fir/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

N_TAPS = 6          # PRM-TAPS-001: tap count N, default=6
SAMPLE_W = 8        # PRM-WIDTH-001: sample width Wx, default=8
COEF_W = 8          # PRM-WIDTH-001: coefficient width Wc, default=8

# MAC-CELL-001: the multiplier is `8x8 -> 16b signed`, i.e. Wc + Wx wide, and
# FIR-EXACT-001 requires the full product with never a discarded bit.
PRODUCT_W = COEF_W + SAMPLE_W

# IO-SIG-001: `y_data out 32`. D-0004 is why 32 and not the 18 FIR-RANGE-001
# proves sufficient — the surplus bits are sign extension, not information.
RESULT_W = 32

# PRM-ACCW-001: accumulator width W(k), default=tapered, explore=32.
#
# The default moved from uniform to tapered on 2026-09-18, when Q-005 closed on
# the measurement it had asked for since the tree was written: tapered is 1.53x
# faster on the critical path, 0.63x the flip-flops and 0.79x the mapped area,
# and CON-TIME-001's 500 ps is a period the uniform option misses by 239 ps.
# D-0009 is the decision and names what it cost. ACC_W_DEFAULT is the width of
# the *uniform* option, which is now the explore point rather than the default,
# and it stays because mac_cell still needs a width when called with no chain
# around it.
ACC_W_DEFAULT = 32
ACC_UNIFORM = "uniform"
ACC_TAPERED = "tapered"
ACC_MODE_DEFAULT = ACC_TAPERED


def acc_widths(mode: str = ACC_MODE_DEFAULT, *, taps: int = N_TAPS,
               sample_w: int = SAMPLE_W, coef_w: int = COEF_W) -> list[int]:
    """Accumulator width `W(k)` for `k = 0 .. taps-1`, per PRM-ACCW-001.

    `uniform` is the clause's explore point: one width for every cell, so the
    six cells are identical down to the width and not only in composition
    (MAC-CELL-001). It is what this tree specified until 2026-09-18 and every
    measurement taken before that date is against it.

    `tapered` is the default, and it is the clause's own formula rather than a
    table copied from it:

        W(k) = ceil( log2( m * 2^(Wc+Wx-2) + 1 ) ) + 1,   m = N - k

    because cell `k` accumulates only the `m = N-k` taps that have reached it
    (MAC-EQV-001). The `+1` inside the log is the part PRM-ACCW-001 warns about:
    the familiar `ceil(log2(m * 2^14)) + 1` shorthand is one bit short at
    `m = 1, 2, 4`, and a cell 5 sized at 15 bits overflows on the single input
    pair `c[5] = x[n] = -128`. `(v - 1).bit_length()` is `ceil(log2(v))` exactly,
    with no float rounding to distrust at those three powers of two.

    At the defaults this returns `[18, 18, 18, 17, 17, 16]` for k = 0..5, which
    is PRM-ACCW-001's table read bottom-up; `tests/test_params.py` checks it
    against the clause literally.
    """
    if mode == ACC_UNIFORM:
        return [ACC_W_DEFAULT] * taps
    if mode != ACC_TAPERED:
        raise ValueError(f"accumulator width mode must be "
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
