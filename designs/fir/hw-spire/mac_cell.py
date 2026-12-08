"""One stage of the transposed chain in Spire HDL — the multiply-accumulate cell, MAC-CELL-001.

The same cell as `designs/fir/hw/mac_cell.py`, bit for bit (D-0014, D-0015):

    c[k]          <- c_in                          when c_shift   (IO-COEF-001)
    p[0..3]       <- two 3:2 layers of pp(c[k], x_data)   every cycle
    (s', k')       = three 3:2 layers of ( p[0..3], s_up, k_up )  mod 2^W
    (s[k], k[k])  <- (s', k')                      when acc_en    (FIR-ADV-001)

with the modified Baugh-Wooley rows in the same order, the cut after the
product rows' second layer, and a row left over from a layer carried after
that layer's new rows. `mac_cell.py`'s docstring says why each choice is what
it is; this file only says how Spire spells it.

**What differs is the language, not the circuit.** pyCircuit captures its
source and never runs it, so `mac_cell.py` writes the array and the tree out
row by row. Spire elaborates by running Python, so the rows and the layers are
built by loops here, in the order the pyCircuit file writes them out.

**A cell is a function, not a module.** Spire 0.4.0 emits one flat module: a
sub-`Component` is inlined into its parent. So the six cells are six calls of
`mac_cell()`, and the emitted Verilog has no `mac_cell` module for a structural
test to count (designs/fir/tests/fir6_netlist.py says what that costs).

Every register clears to zero at the reset `rtl-spire.reset` in
`designs/fir/design.yaml` names (ARCH-RESET-001, D-0005): a cleared pair is
r[k] = 0 + 0 = 0, the `n = -1` base case of MAC-EQV-001.
"""

from __future__ import annotations

from spire import UInt
from spire.expr import Const, Register, cat, mux

# The values fir_params.py states with their clauses, repeated for the reason
# `mac_cell.py` repeats them: this source runs under Spire's own interpreter,
# and tests/test_params.py checks the emitted netlist against fir_params.py,
# which is what holds the copies together.
COEF_W = 8          # PRM-WIDTH-001: Wc
SAMPLE_W = 8        # PRM-WIDTH-001: Wx
ACC_W = 18          # PRM-ACCW-001: W, the minimum (ACC_W_MIN)


def register(typ, d, *, en=None, name):
    """A register that clears to zero at reset and loads `d` (when `en`, if given)."""
    q = Register(typ, init=0, name=name)
    q <<= d if en is None else mux(en, d, q)
    return q


def _word(bits: dict, width: int):
    """`width` bits, `bits[pos]` at each pos and zero elsewhere (`cat` is LSB first)."""
    zero = Const(0, UInt(1))
    return cat(*(bits.get(p, zero) for p in range(width)))


def baugh_wooley_rows(a, b, width, *, a_w, b_w):
    """The b_w + 1 rows whose sum is a*b mod 2^width, both signed — `bw_row`
    for j < b_w-1, `bw_sign_row` for j = b_w-1, then the correction row."""
    ia, ib = a_w - 1, b_w - 1
    rows = []
    for j in range(ib):
        bits = {i + j: a[i] & b[j] for i in range(ia)}
        bits[ia + j] = ~(a[ia] & b[j])
        rows.append(_word({p: v for p, v in bits.items() if p < width}, width))
    bits = {i + ib: ~(a[i] & b[ib]) for i in range(ia)}
    bits[ia + ib] = a[ia] & b[ib]
    rows.append(_word({p: v for p, v in bits.items() if p < width}, width))
    # 2^(Wc-1) + 2^(Wx-1) - 2^(Wc+Wx-1) mod 2^W: 229632 at the defaults, the
    # constant mac_cell.py states as BW_CORRECTION.
    corr = ((1 << ia) + (1 << ib) - (1 << (a_w + b_w - 1))) % (1 << width)
    rows.append(Const(corr, UInt(width)))
    return rows


def compress(rows, width, layers=None):
    """Word-level 3:2 layers until two rows are left (or `layers` are done).

    Each layer takes the rows three at a time into a sum row `x^y^z` and a
    carry row `maj(x,y,z) << 1` — `csa_sum`/`csa_carry` — and carries what is
    left over AFTER the new rows. The carry out of bit W-1 is no part of the
    value mod 2^W (FIR-EXACT-001 as D-0014 restated it).
    """
    zero = Const(0, UInt(1))
    done = 0
    while len(rows) > 2 and (layers is None or done < layers):
        nxt = []
        while len(rows) >= 3:
            x, y, z = rows[:3]
            rows = rows[3:]
            nxt.append((x ^ y ^ z)[0:width])
            maj = (x & y) | (x & z) | (y & z)
            nxt.append(cat(zero, maj[0:width - 1]))
        rows = nxt + rows
        done += 1
    return rows


def mac_cell(k, *, x_data, acc_en, c_in, c_shift, s_up, k_up):
    """Cell `k`: returns `(s[k], k[k], c[k])`, with `s_up`/`k_up`/`c_in` from cell k+1."""
    word = UInt(ACC_W)
    coef = register(UInt(COEF_W), c_in, en=c_shift, name=f"cell{k}_coef")

    # Product stage: nine rows, two 3:2 layers, four rows registered every
    # cycle — with the coefficient as it stands in the cycle the sample is
    # accepted (IO-COEF-002/003).
    rows = baugh_wooley_rows(coef, x_data, ACC_W, a_w=COEF_W, b_w=SAMPLE_W)
    rows = compress(rows, ACC_W, layers=2)
    assert len(rows) == 4, "MAC-CELL-001: the cut leaves four rows"
    p = [register(word, r, name=f"cell{k}_p{i}") for i, r in enumerate(rows)]

    # Accumulate stage: the four registered rows and the upstream pair, three
    # layers to two, the pair appended last so it enters the tree late.
    acc_s_next, acc_k_next = compress(p + [s_up, k_up], ACC_W)
    acc_s = register(word, acc_s_next, en=acc_en, name=f"cell{k}_acc_s")
    acc_k = register(word, acc_k_next, en=acc_en, name=f"cell{k}_acc_k")
    return acc_s, acc_k, coef
