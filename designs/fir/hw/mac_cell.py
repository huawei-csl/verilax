"""One stage of the transposed chain — the multiply-accumulate cell, MAC-CELL-001.

Five elements and nothing else: a coefficient register, the product stage of
a multiply-add compressor tree, a stage register cutting the tree, its
accumulate stage, and an accumulator register *pair* holding the cell's partial
sum in carry-save form (D-0014, D-0015). Six of these, the valid pipeline, the
one adder that resolves cell 0's pair and the output register behind it make
the whole datapath (ARCH-BLOCK-001).

    c[k]          <- c_in                          when c_shift   (IO-COEF-001)
    p[0..3]       <- two 3:2 layers of pp(c[k], x_data)   every cycle
    (s', k')       = three 3:2 layers of ( p[0..3], s_up, k_up )  mod 2^W
    (s[k], k[k])  <- (s', k')                      when acc_en    (FIR-ADV-001)

with `s' + k' = c[k]*x + s_up + k_up (mod 2^W)`, `c[k]` and `x` as they stood
in the cycle before. `acc_en` is `x_valid` delayed one cycle — the top level's
`v1` — so the pair loads in the cycle after a sample is accepted, when that
sample's rows are in the stage register (MAC-CELL-001). The partial sum
MAC-REC-001 calls `r[k]` is never a wire here: it is the value `s[k] + k[k]`
read as a W-bit signed number, and only cell 0's is ever resolved — by the
output adder in `fir6_top`.

**Why the cut is here, and the same in every cell.** At 250 ps the uncut tree
from a register is 322 ps (TODO #124a, `o`). Cutting after the product rows'
second layer leaves the sample path two layers deep and puts the upstream pair
after the cut, where the partial-sum path crosses three layers and no register.
The cut is identical in all six cells, so every product is late by the same one
cycle and meets the partial sums MAC-REC-001 says it meets (D-0009 (a), D-0015).

`s_up`/`k_up` are the upstream neighbour's pair, `(s[k+1], k[k+1])`; `c_in` is
the upstream neighbour's coefficient register, `c[k+1]`. Both come from cell
`k+1`, which is D-0003's point — the coefficient chain reuses the adjacency the
datapath already has, so a cell's only non-local connection is the broadcast
sample net.

**Why the multiplier is spelled out row by row.** pyCircuit's `*` is
same-width and wrapping, so it has no spelling for "the partial products of an
8x8 signed multiply, fed into a tree shared with two more operands". The rows
below are the modified Baugh-Wooley array, one `bw_row` per sample bit, and the
tree is word-level 3:2 compressors in the order
`designs/fir/experiments/arith-routes/gen.py cs` writes them —
that probe is the oracle this file is held to (TODO #118) — cut where
`designs/fir/experiments/pipeline-routes/gen.py s2o` cuts it (TODO #124). Modified
Baugh-Wooley, `a` = coefficient (Wc bits), `b` = sample (Wx bits):

    a*b = SUM_{i<Wc-1, j<Wx-1} a_i b_j 2^(i+j)  +  a_{Wc-1} b_{Wx-1} 2^(Wc+Wx-2)
        + SUM_{j<Wx-1} ~(a_{Wc-1} b_j) 2^(Wc-1+j)
        + SUM_{i<Wc-1} ~(a_i b_{Wx-1}) 2^(i+Wx-1)
        + 2^(Wc-1) + 2^(Wx-1) - 2^(Wc+Wx-1)                    (mod 2^W)

**Why arithmetic modulo 2^W is exact.** Every value the pair represents is a
partial sum `r[k]` that FIR-RANGE-001 and PRM-ACCW-001 bound inside W signed
bits, so reducing modulo 2^W loses nothing: the carries a compressor drops
above bit W-1 carry no value of the sum, only of the halves. This is
FIR-EXACT-001 as D-0014 restated it — exact in value — and it is also why the
widths cannot taper: the halves of a pair are not individually bounded, so
neither half can be sign-extended into a wider neighbour.

Written by `scripts/ndf2rtl.py` from `designs/fir/ndf/` in one round against
that script's five-gate acceptance test (TODO #63), rewritten by hand for
the carry-save cell (TODO #118, D-0014) and its stage register (TODO #124c,
D-0015), and ported to pyCircuit 6's source language, where nothing in this
file runs as Python: the compiler captures it, so the array and the tree are
written out rather than built by a loop over a list of rows. Committed source, not a build
artifact: nothing in the flow regenerates this file, `designs/fir/build/` is
where generated files go, and `scripts/flow.sh --design fir impl-gate` is the
stage that re-measures it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

# The values fir_params.py states with their clauses. Capture admits only
# literal constants here, so they are repeated rather than imported, and
# tests/test_params.py checks the netlist against fir_params.py — which is
# what holds the two copies together.
COEF_W = 8          # PRM-WIDTH-001: Wc
SAMPLE_W = 8        # PRM-WIDTH-001: Wx
ACC_W = 18          # PRM-ACCW-001: W, the minimum (ACC_W_MIN)

# The Baugh-Wooley correction row, 2^(Wc-1) + 2^(Wx-1) - 2^(Wc+Wx-1) mod 2^W.
BW_CORRECTION = 229632


def bw_row(a: ac.u8, bj: ac.u1) -> ac.bits[ACC_W]:
    """Row j of the array before its shift by j: `a_i b_j` for i < Wc-1, and
    `~(a_{Wc-1} b_j)` above them."""
    row: ac.bits[ACC_W] = ac.concat(~(a[7:8] & bj), a[0:7] if bj else 0)
    return row


def bw_sign_row(a: ac.u8, bj: ac.u1) -> ac.bits[ACC_W]:
    """The sample's sign row, j = Wx-1: `~(a_i b_{Wx-1})` for i < Wc-1, and
    the two sign bits' product above them."""
    row: ac.bits[ACC_W] = ac.concat(a[7:8] & bj, ~(a[0:7] if bj else 0))
    return row


def csa_sum(x: ac.bits[ACC_W], y: ac.bits[ACC_W], z: ac.bits[ACC_W]) -> ac.bits[ACC_W]:
    """A word-level 3:2 compressor's sum row."""
    return x ^ y ^ z


def csa_carry(x: ac.bits[ACC_W], y: ac.bits[ACC_W], z: ac.bits[ACC_W]) -> ac.bits[ACC_W]:
    """Its carry row, shifted up one place; the carry out of bit W-1 is no part
    of the value mod 2^W (FIR-EXACT-001 as D-0014 restated it)."""
    return ((x & y) | (x & z) | (y & z)) << 1


@ac.module
def MacCell(x_data: ac.u8, acc_en: ac.u1, c_in: ac.u8, c_shift: ac.u1,
            s_up: ac.bits[ACC_W],
            k_up: ac.bits[ACC_W]) -> tuple[ac.bits[ACC_W], ac.bits[ACC_W], ac.u8]:
    """One cell: `(s[k], k[k], c[k])`, with `s_up`/`k_up`/`c_in` from cell k+1.

    Every cell takes the same `W`, so the netlist carries ONE `MacCell` module
    instantiated six times — MAC-CELL-001's "identical", held structurally
    rather than by inspection.
    """
    # ── State ────────────────────────────────────────────────────────
    # All reset to zero at one clock edge (ARCH-RESET-001, D-0005): a cleared
    # pair is r[k] = 0 + 0 = 0, the `n = -1` base case of MAC-EQV-001 — which
    # is why FIR-RESET-001 can promise an exact `y[0]` with no fill transient.
    # The four stage registers clear with the rest; ARCH-RESET-001 allows that
    # and does not ask it.
    coef: ac.u8 = 0
    acc_s: ac.bits[ACC_W] = 0
    acc_k: ac.bits[ACC_W] = 0
    p0: ac.bits[ACC_W] = 0
    p1: ac.bits[ACC_W] = 0
    p2: ac.bits[ACC_W] = 0
    p3: ac.bits[ACC_W] = 0

    # `c_shift` moves the coefficient chain one place (IO-COEF-001).
    @ac.rule
    def shift_coefficient() -> None:
        if c_shift:
            coef = c_in

    # ── Product stage ────────────────────────────────────────────────
    # MAC-REC-001: r[k][n] = c[k]*x[n] + r[k+1][n-1], with r = s + k. The nine
    # rows, two 3:2 layers, four rows registered in the cycle the sample is
    # accepted — with the coefficient in place then, which is why a shift in the
    # next cycle reaches no sample already taken (IO-COEF-002/003). The stage
    # registers load every cycle; what they hold in a cycle that carried no
    # sample is never read, because `acc_en` is low in the cycle after (D-0015).
    @ac.rule
    def product() -> None:
        r0 = bw_row(coef, x_data[0:1])
        r1 = bw_row(coef, x_data[1:2]) << 1
        r2 = bw_row(coef, x_data[2:3]) << 2
        r3 = bw_row(coef, x_data[3:4]) << 3
        r4 = bw_row(coef, x_data[4:5]) << 4
        r5 = bw_row(coef, x_data[5:6]) << 5
        r6 = bw_row(coef, x_data[6:7]) << 6
        r7 = bw_sign_row(coef, x_data[7:8]) << 7
        r8: ac.bits[ACC_W] = BW_CORRECTION
        # Layer 1: three compressors, nine rows to six.
        l1_s0 = csa_sum(r0, r1, r2)
        l1_c0 = csa_carry(r0, r1, r2)
        l1_s1 = csa_sum(r3, r4, r5)
        l1_c1 = csa_carry(r3, r4, r5)
        l1_s2 = csa_sum(r6, r7, r8)
        l1_c2 = csa_carry(r6, r7, r8)
        # Layer 2: two compressors, six rows to the four MAC-CELL-001 registers.
        p0 = csa_sum(l1_s0, l1_c0, l1_s1)
        p1 = csa_carry(l1_s0, l1_c0, l1_s1)
        p2 = csa_sum(l1_c1, l1_s2, l1_c2)
        p3 = csa_carry(l1_c1, l1_s2, l1_c2)

    # ── Accumulate stage ─────────────────────────────────────────────
    # The four registered rows and the upstream pair, three layers to two. The
    # pair is appended last, so it enters the tree late and the partial-sum path
    # stays short; a row left over from a layer is carried AFTER that layer's new
    # rows, the order the probe's tree uses. `acc_en` — `x_valid` one cycle late —
    # advances the datapath state exactly once per accepted sample and at no
    # other time (FIR-ADV-001, DEF-SAMPLE-001).
    @ac.rule
    def accumulate() -> None:
        if acc_en:
            l3_s0 = csa_sum(p0, p1, p2)
            l3_c0 = csa_carry(p0, p1, p2)
            l3_s1 = csa_sum(p3, s_up, k_up)
            l3_c1 = csa_carry(p3, s_up, k_up)
            l4_s0 = csa_sum(l3_s0, l3_c0, l3_s1)
            l4_c0 = csa_carry(l3_s0, l3_c0, l3_s1)
            acc_s = csa_sum(l4_s0, l4_c0, l3_c1)
            acc_k = csa_carry(l4_s0, l4_c0, l3_c1)

    return acc_s, acc_k, coef
