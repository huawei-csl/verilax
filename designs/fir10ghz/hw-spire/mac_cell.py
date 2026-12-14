"""One stage of the systolic chain in Spire HDL — the multiply-accumulate cell, MAC-CELL-001.

The same cell as `designs/fir10ghz/hw/mac_cell.py`, register for register
(D-0014 … D-0031): the cell's own register of the sample, a Booth-encoded
coefficient register, five Booth rows registered as they are, one 3:2 layer a
stage (5 -> 4 -> 3 -> 2), the accumulate cut in two (stage A: the first layer
with the upstream `s`, the upstream `k` beside it; stage B: the second, into
the pair), the pair in four quarter registers, and four copies of the enable,
one per quarter:

    x[k]          <- x_data                        every cycle    (D-0021, D-0031)
    c[k]          <- c_in                          when c_shift   (IO-COEF-001)
    r[0..4]       <- booth(c[k], x[k])                    every cycle (D-0023, D-0031)
    p[0..3]       <- one 3:2 layer of r                   every cycle
    o[0..2]       <- one 3:2 layer of p                   every cycle
    q[0..1]       <- one 3:2 layer of o                   every cycle
    (a0, a1), kd  <- 3:2 of (q0, q1, s_up), k_up          every cycle
    en, en1..3    <- acc_v                                every cycle (D-0019, D-0031)
    (s[k], k[k])  <- 3:2 of (a0, a1, kd)          by quarters, when en, en1, en2, en3

`mac_cell.py`'s docstring says why each choice is what it is; this file says
only how Spire spells it.

**A cell is a function, not a module.** Spire emits one flat module, so the
six cells are six calls of `mac_cell()` and every register is named
`cell<k>_<name>` after the state variable `mac_cell.py` declares
(`designs/fir10ghz/tests/fir6_netlist.py` reads them by that prefix).

**What the hierarchy did, Spire says per register.** pyCircuit keeps the
enable copies, the sample register and the coefficient-shift copies apart by
putting each in a module of its own (`AccEnReg`, `SampleReg`, `BitReg`) whose
hierarchy `pnr/config.mk` keeps, because registers with one input are one
register to synthesis. A flat module has no hierarchy to keep, so those
registers are `keep=True`: Spire writes each in a `(* keep *)` always block of
its own and Yosys does not merge it (TODO #168g).

**No reset, as in pyCircuit.** Only the enables have a reset (D-0028,
D-0029): every other register here is `reset=False`, emitted in a clock-only
always block with no reset gate in front of it — the ~12 ps D-0028 took off
every accumulate path.
"""

from __future__ import annotations

from spire import Bool, UInt
from spire.expr import Const, Register, cat, mux

# The values fir_params.py states with their clauses, repeated for the reason
# `mac_cell.py` repeats them: this source runs under Spire's own interpreter,
# and tests/test_params.py checks the emitted netlist against fir_params.py,
# which is what holds the copies together.
COEF_W = 8          # PRM-WIDTH-001: Wc
SAMPLE_W = 8        # PRM-WIDTH-001: Wx
ACC_W = 18          # PRM-ACCW-001: W, the minimum (ACC_W_MIN)
LO_W = 9            # D-0031: each half of the pair in a low and a high register: W // 2
HI_W = 9            # ... and W - W // 2
CODE_W = 15         # D-0023, D-0027: four Booth digits of 3 bits, then three sign parities
BOOTH_CONST = 240384  # -(2^8 + 2^10 + 2^12 + 2^14) mod 2^W (mac_cell.py)


def register(typ, d, *, name, en=None, reset=False, keep=False):
    """A register loading `d` (when `en`, if given). `reset=True` clears it to zero
    at the reset `rtl-spire.reset` names; by default it has none (D-0028)."""
    q = Register(typ, init=0 if reset else None, name=name, reset=reset, keep=keep)
    q <<= d if en is None else mux(en, d, q)
    return q


def zeros(n):
    return Const(0, UInt(n))


def zext(x, width):
    """`x` zero-extended to `width` bits — pyCircuit's `bits[width]` of a narrower value."""
    w = x.typ.width
    return x if w == width else cat(x, zeros(width - w))


def shl(x, n, width):
    """`x << n` within `width` bits (the bits shifted past the top are dropped)."""
    return cat(zeros(n), zext(x, width)[0:width - n])


def booth_digit(hi, mid, lo):
    """Digit `d = -2 hi + mid + lo` as (neg, one, two), neg in bit 0 (D-0023)."""
    one = mid ^ lo
    two = (hi & ~mid & ~lo) | (~hi & mid & lo)
    return cat(hi, one, two)


def booth_encode(c):
    """A signed coefficient as four radix-4 Booth digits and three sign parities
    (D-0023, D-0027), `mac_cell.py`'s `booth_encode` bit for bit."""
    zero = zeros(1)
    d0 = booth_digit(c[1], c[0], zero)
    d1 = booth_digit(c[3], c[2], c[1])
    d2 = booth_digit(c[5], c[4], c[3])
    d3 = booth_digit(c[7], c[6], c[5])
    par01 = d0[0] ^ d1[0]
    par012 = (d0[0] ^ d1[0]) ^ d2[0]
    par12 = d1[0] ^ d2[0]
    return cat(d0, d1, d2, d3, par01, par012, par12)


def booth_sel(x, one, two):
    """Row j's select before its sign: `|d| x` as Wx + 1 bits."""
    sx = cat(x, x[SAMPLE_W - 1])               # 9 bits, sign-extended
    dx = shl(sx, 1, SAMPLE_W + 1)
    z = zeros(SAMPLE_W + 1)
    return mux(one, sx, z) | mux(two, dx, z)


def booth_row(sel, neg):
    """Row j before its shift by 2j: the select, inverted when `neg`, its sign
    bit (bit Wx) inverted once more (BOOTH_CONST folds the rest)."""
    w = SAMPLE_W + 1
    negs = mux(neg, Const((1 << w) - 1, UInt(w)), zeros(w))
    return (sel ^ negs) ^ Const(1 << SAMPLE_W, UInt(w))


def csa_sum(x, y, z):
    """A word-level 3:2 compressor's sum row."""
    return (x ^ y ^ z)[0:ACC_W]


def csa_carry(x, y, z):
    """Its carry row, shifted up one place; the carry out of bit W-1 is no part
    of the value mod 2^W (FIR-EXACT-001 as D-0014 restated it)."""
    return shl(((x & y) | (x & z) | (y & z))[0:ACC_W], 1, ACC_W)


def mac_cell(k, *, x_data, acc_v, c_in, c_shift, s_up, k_up):
    """Cell `k`: returns `(s[k], k[k], c[k], x[k], en[k])`, each input from cell k+1."""
    word = UInt(ACC_W)
    n = f"cell{k}_"

    # The four copies of the enable (D-0019, D-0031): reset-low, so a sample in
    # flight at a reset is never accumulated (FIR-RESET-001), and kept apart.
    en, en1, en2, en3 = (register(Bool(), acc_v, name=n + e, reset=True, keep=True)
                         for e in ("en", "en1", "en2", "en3"))
    # The cell's own register of the sample (D-0021), the next cell's sample.
    x = register(UInt(SAMPLE_W), x_data, name=n + "x", keep=True)
    # The coefficient, Booth-encoded, shifted under this cell's copy of c_shift.
    coef = register(UInt(CODE_W), c_in, en=c_shift, name=n + "coef")

    # The five Booth rows, as they are, at weight 4^j; row 4 the negs and the
    # sign-extension constant (D-0023, D-0031).
    def row(j):
        sel = booth_sel(x, coef[3 * j + 1], coef[3 * j + 2])
        return shl(booth_row(sel, coef[3 * j]), 2 * j, ACC_W)

    z = zeros(1)
    negs = zext(cat(coef[0], z, coef[3], z, coef[6], z, coef[9]), ACC_W)
    rows = [row(j) for j in range(4)] + [negs | Const(BOOTH_CONST, word)]
    r = [register(word, v, name=f"{n}r{i}") for i, v in enumerate(rows)]

    # One 3:2 layer a stage, a row left over carried after the new ones.
    p = [register(word, v, name=f"{n}p{i}") for i, v in
         enumerate([csa_sum(*r[0:3]), csa_carry(*r[0:3]), r[3], r[4]])]
    o = [register(word, v, name=f"{n}o{i}") for i, v in
         enumerate([csa_sum(*p[0:3]), csa_carry(*p[0:3]), p[3]])]
    q = [register(word, v, name=f"{n}q{i}") for i, v in
         enumerate([csa_sum(*o), csa_carry(*o)])]

    # Accumulate stage A: the first layer with the upstream `s`, and the
    # upstream `k` beside it — both r[k+1] of the same sample.
    a0 = register(word, csa_sum(q[0], q[1], s_up), name=n + "a0")
    a1 = register(word, csa_carry(q[0], q[1], s_up), name=n + "a1")
    kd = register(word, k_up, name=n + "kd")

    # Stage B: the second layer, into the pair, a quarter under each enable.
    s_next = csa_sum(a0, a1, kd)
    k_next = csa_carry(a0, a1, kd)
    s_lo = register(UInt(LO_W), s_next[0:LO_W], en=en, name=n + "s_lo")
    s_hi = register(UInt(HI_W), s_next[LO_W:ACC_W], en=en1, name=n + "s_hi")
    k_lo = register(UInt(LO_W), k_next[0:LO_W], en=en2, name=n + "k_lo")
    k_hi = register(UInt(HI_W), k_next[LO_W:ACC_W], en=en3, name=n + "k_hi")
    return cat(s_lo, s_hi), cat(k_lo, k_hi), coef, x, en
