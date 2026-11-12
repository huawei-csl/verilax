"""One stage of the transposed chain — the multiply-accumulate cell, MAC-CELL-001.

Eight elements and nothing else: the cell's own register of the sample
(D-0021), a coefficient register, the product stage of
a multiply-add compressor tree, two stage registers cutting the tree, its
accumulate stage, an accumulator register *pair* holding the cell's partial
sum in carry-save form (D-0014, D-0015, D-0017), and the cell's own copy of
the accumulator enable (D-0019). Six of these, the valid
pipeline, the two-stage adder that resolves cell 0's pair and the output
register behind it make the whole datapath (ARCH-BLOCK-001).

    x[k]          <- x_data                        every cycle    (D-0021)
    c[k]          <- c_in                          when c_shift   (IO-COEF-001)
    p[0..3]       <- one 3:2 layer of booth(c[k], x[k])   every cycle (D-0023)
    q[0..1]       <- two 3:2 layers of p[0..3]            every cycle
    (s', k')       = two 3:2 layers of ( q[0..1], s_up, k_up )  mod 2^W
    acc_en        <- acc_v                         every cycle    (D-0019)
    (s[k], k[k])  <- (s', k')                      when acc_en    (FIR-ADV-001)

with `s' + k' = c[k]*x + s_up + k_up (mod 2^W)`, `c[k]` and `x` as they stood
two cycles before. `acc_v` is `x_valid` delayed one cycle — the top level's
`v1` — and `acc_en`, the cell's own register of it, is `x_valid` delayed two,
equal to the top level's `v2`; so the pair loads two cycles after a sample is
accepted, when that sample's rows are in the second stage register
(MAC-CELL-001).

**Why the cell keeps its own copy of the enable** (D-0019). One `v2` driving
all 199 enable muxes of the six pairs was the net that bound I2 below 182 ps
(`designs/fir10ghz/ITERATIONS.md`, `experiments/deep-routes`). Six copies,
one per cell, each drive one cell's 36. Six registers with the same input are
one register to synthesis, which merges them, so the copy is a module of its
own, `AccEnReg`, and `pnr/config.mk` keeps its hierarchy
(`SYNTH_KEEP_MODULES`) so that each instance survives as its own flip-flop. The partial sum
MAC-REC-001 calls `r[k]` is never a wire here: it is the value `s[k] + k[k]`
read as a W-bit signed number, and only cell 0's is ever resolved — by the
output adder in `fir6_top`.

**Why the cuts are here, and the same in every cell.** At 250 ps the uncut
tree from a register is 322 ps (TODO #124a, `o`), so D-0015 cut it after the
product rows' second layer. At 100 ps the remaining three layers from the
upstream pair were the recurrence's 158 ps (I1), so D-0017 cuts again after
two more layers: two product rows registered, and the partial-sum path crosses
a 4:2 — two layers — and no register. Every stage of the tree is now two 3:2
layers. The cuts are identical in all six cells, so every product is late by
the same two cycles and meets the partial sums MAC-REC-001 says it meets
(D-0009 (a), D-0015, D-0017).

`s_up`/`k_up` are the upstream neighbour's pair, `(s[k+1], k[k+1])`; `c_in` is
the upstream neighbour's coefficient register, `c[k+1]`. Both come from cell
`k+1`, which is D-0003's point — the coefficient chain reuses the adjacency the
datapath already has, so a cell's only non-local connection is the broadcast
sample net.

**Why the product is Booth rows since D-0023.** With the sample registered in
the cell (D-0021) the first product stage — a partial-product gate and two 3:2
layers behind the sample register — bound the block at 166–167 ps (I5). Radix-4
Booth over the coefficient halves the rows, nine to five, so one layer leaves
the four the stage register holds; the coefficient is encoded once where it
enters the chain (`booth_encode`, in `fir6_top`) and shifts encoded, so the
encoder is on no register-to-register path. The Baugh-Wooley rows the cell
used until then, and that the probes were held to, are the ones the
docstring's formula below states; the port to pyCircuit 6 dropped the unused
helper that still built them.

**Why the multiplier is spelled out row by row.** pyCircuit's `*` is
same-width and wrapping, so it has no spelling for "the partial products of an 8x8
signed multiply, fed into a tree shared with two more operands". The rows below
are the modified Baugh-Wooley array, and the tree is word-level 3:2 compressors
in the order `designs/fir10ghz/experiments/arith-routes/gen.py cs` writes them —
that probe is the oracle this file is held to (TODO #118) — cut where
`designs/fir10ghz/experiments/deep-routes/gen.py s3o_a2` cuts it (TODO #130d1). Modified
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

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/` in one round against
that script's five-gate acceptance test (TODO #63), and rewritten by hand for
the carry-save cell (TODO #118, D-0014), its stage register (TODO #124c,
D-0015) and its second (TODO #130d1, D-0017), and ported to pyCircuit 6's
source language, where nothing in this file runs as Python: the compiler
captures it, so the rows and the tree are written out rather than built by a
loop over a list of rows (TODO #159b). Committed source, not a build
artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/` is
where generated files go, and `scripts/flow.sh --design fir10ghz impl-gate` is the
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
LO_W = 9            # D-0031: the pair's halves, each in a low and a high register: W // 2
HI_W = 9            # ... and W - W // 2

# The coefficient register (D-0023, D-0027): (Wc + 1) // 2 = 4 radix-4 Booth
# digits of three bits, (neg, one, two) at bits 3j, 3j+1, 3j+2, then the three
# sign parities of SIGN_SETS = ((0, 1), (0, 1, 2), (1, 2)) at bits 12, 13, 14.
# Since D-0031 the product registers the five Booth rows as they are, so no
# path reads the parities; they are kept so the coefficient register is the one
# CON-RES-001 counts.
CODE_W = 15

# The constant folded out of the four Booth rows' sign extensions,
# -(2^8 + 2^10 + 2^12 + 2^14) mod 2^W: every bit of it lies at or above bit
# Wx = 8, where no digit's `neg` bit lies.
BOOTH_CONST = 240384


def booth_digit(hi: ac.u1, mid: ac.u1, lo: ac.u1) -> ac.bits[3]:
    """Digit `d = -2 hi + mid + lo` as (neg, one, two), neg in bit 0 (D-0023)."""
    one = mid ^ lo
    two = (hi & ~mid & ~lo) | (~hi & mid & lo)
    return ac.concat(two, one, hi)


def booth_encode(c: ac.u8) -> ac.bits[CODE_W]:
    """A signed coefficient as radix-4 Booth digits, three bits each (D-0023).

    Digit `j` is `d = -2 b[2j+1] + b[2j] + b[2j-1]` (`b[-1] = 0`), in
    `{-2, -1, 0, 1, 2}`, held as (neg, one, two) at bits 3j, 3j+1, 3j+2:
    `one` = |d| is 1, `two` = |d| is 2, `neg` = b[2j+1]. Zero encodes as all
    zeros, so a cleared coefficient register is the coefficient 0. Done once,
    where a coefficient enters the chain (`fir6_top`, ahead of cell 5's c_in),
    and shifted encoded from cell to cell (IO-COEF-001), so no cell's product
    path carries the encoder.

    D-0027: above the digits, the XOR of the signs of each set of rows the
    first 3:2 layer meets at one bit position — SIGN_SETS (0, 1), (0, 1, 2)
    and (1, 2), at bits 12, 13 and 14.
    """
    b_m1: ac.u1 = 0
    d0 = booth_digit(c[1:2], c[0:1], b_m1)
    d1 = booth_digit(c[3:4], c[2:3], c[1:2])
    d2 = booth_digit(c[5:6], c[4:5], c[3:4])
    d3 = booth_digit(c[7:8], c[6:7], c[5:6])
    par01 = d0[0:1] ^ d1[0:1]
    par012 = (d0[0:1] ^ d1[0:1]) ^ d2[0:1]
    par12 = d1[0:1] ^ d2[0:1]
    return ac.concat(par12, par012, par01, d3, d2, d1, d0)


def booth_sel(x: ac.u8, one: ac.u1, two: ac.u1) -> ac.bits[9]:
    """Row j's select before its sign: `|d| x` as Wx + 1 bits, x itself or x
    shifted up one — at bit i, `(one & X(i)) | (two & X(i-1))` with
    `X(i) = x[min(i, Wx-1)]` and `X(-1) = 0`."""
    sx: ac.bits[9] = ac.concat(x[7:8], x)
    dx = sx << 1
    sel: ac.bits[9] = (sx if one else 0) | (dx if two else 0)
    return sel


def booth_row(sel: ac.bits[9], neg: ac.u1) -> ac.bits[9]:
    """Row j of the five Booth rows (D-0023), before its shift by 2j: the select,
    inverted when `neg`, its sign bit (bit Wx) inverted once more — the
    sign-extension trick whose `-2^(Wx + 2j)` is folded into BOOTH_CONST."""
    negs: ac.bits[9] = 511 if neg else 0
    return (sel ^ negs) ^ 256


def csa_sum(x: ac.bits[ACC_W], y: ac.bits[ACC_W], z: ac.bits[ACC_W]) -> ac.bits[ACC_W]:
    """A word-level 3:2 compressor's sum row."""
    return x ^ y ^ z


def csa_carry(x: ac.bits[ACC_W], y: ac.bits[ACC_W], z: ac.bits[ACC_W]) -> ac.bits[ACC_W]:
    """Its carry row, shifted up one place; the carry out of bit W-1 is no part
    of the value mod 2^W (FIR-EXACT-001 as D-0014 restated it)."""
    return ((x & y) | (x & z) | (y & z)) << 1


@ac.module
def AccEnReg(d: ac.u1) -> ac.u1:
    """One flip-flop: `q <- d` every cycle, reset to zero (D-0019).

    A module and not a register in `MacCell`'s body for one reason: registers
    with one input are one register to synthesis. Each `MacCell` holds four
    instances (D-0031), and `pnr/config.mk` keeps this module's hierarchy, so
    every quarter of a cell's pair enables is driven by a flip-flop of its own.
    """
    q: ac.u1 = 0

    @ac.rule
    def load() -> None:
        q = d

    return q


@ac.module
def SampleReg(d: ac.u8) -> ac.u8:
    """The cell's own register of the sample: `q <- d` every cycle (D-0021).

    `SAMPLE_W` bits, without reset since D-0028 (the value is read only under a
    valid bit, which is what reset clears). A module for `AccEnReg`'s reason:
    registers with one input are one register to synthesis. Since D-0031 each
    one is also the next cell's sample, so the chain carries the sample one cell
    a cycle. `pnr/config.mk` keeps its hierarchy.
    """
    q: ac.u8  # no initializer: no reset (D-0028)

    @ac.rule
    def load() -> None:
        q = d

    return q


@ac.module
def BitReg(d: ac.u1) -> ac.u1:
    """One flip-flop without reset: `q <- d` every cycle (D-0031).

    A copy of a bit some other register also holds, kept a module of its own
    for `AccEnReg`'s reason, so that the copies are not merged back into one.
    `Fir6Top` holds the output register's sign bit in three of them, each
    driving a third of `y_data`'s sign extension (D-0004).
    """
    q: ac.u1  # no initializer: no reset (D-0031)

    @ac.rule
    def load() -> None:
        q = d

    return q


@ac.module
def MacCell(x_data: ac.u8, acc_v: ac.u1, c_in: ac.bits[CODE_W], c_shift: ac.u1,
            s_up: ac.bits[ACC_W], k_up: ac.bits[ACC_W],
            ) -> tuple[ac.bits[ACC_W], ac.bits[ACC_W], ac.bits[CODE_W], ac.u8, ac.u1]:
    """One cell: `(s[k], k[k], c[k], x[k], en[k])`, each input from cell k+1.

    `W` is the width of both halves of the pair — PRM-ACCW-001. Every cell takes
    the same `W`, so the netlist carries ONE `MacCell` module instantiated six
    times — MAC-CELL-001's "identical", held structurally rather than by
    inspection. `c_in` is the coefficient Booth-encoded (D-0023, D-0027). Since
    D-0031 `x_data` and `acc_v` are the upstream cell's sample register and
    enable (cell 5's are the port and the top level's last valid bit), and the
    cell hands its own on as `x` and `en`.
    """
    # ── State ────────────────────────────────────────────────────────
    # Neither the coefficient (D-0029) nor the pair (D-0028) has a reset. A
    # reset gate in front of the pair was ~12 ps of every accumulate path, and
    # what a reset left in the pair reaches only the first TAPS - 1 results
    # after it, which FIR-RESET-001 leaves undefined; a drain (DEF-DRAIN-001) is
    # the `n = -1` base case of MAC-EQV-001 instead. The coefficient's gate sat
    # on `c_shift`'s path to its enable, the one that bound 153.8 ps; a load
    # after every reset (IO-COEF-001) defines it, zeros for the zero filter
    # D-0005's reset used to give.
    coef: ac.bits[CODE_W]  # no initializer: no reset (D-0029)
    # Each half of the pair in two registers, low and high, so that each loads
    # under its own copy of the enable (D-0031); `s` and `k` are their
    # concatenations, the same W-bit values as before.
    s_lo: ac.bits[LO_W]  # no initializer: no reset (D-0028)
    s_hi: ac.bits[HI_W]  # no initializer: no reset (D-0028)
    k_lo: ac.bits[LO_W]  # no initializer: no reset (D-0028)
    k_hi: ac.bits[HI_W]  # no initializer: no reset (D-0028)
    # The product's stage registers (D-0031): the five Booth rows, then one 3:2
    # layer a stage, 5 -> 4 -> 3 -> 2. Each loads every cycle and is read only
    # under the enable, so none has a reset (D-0028).
    r0: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    r1: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    r2: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    r3: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    r4: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    p0: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    p1: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    p2: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    p3: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    o0: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    o1: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    o2: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    q0: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    q1: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    # Stage A of the accumulate (D-0031): the first 3:2 layer's two rows and
    # the upstream `k` beside them.
    a0: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    a1: ac.bits[ACC_W]  # no initializer: no reset (D-0028)
    kd: ac.bits[ACC_W]  # no initializer: no reset (D-0028)

    # The cell's own copies of the accumulator enable (D-0019): registers of
    # `acc_v` in modules of their own, so that the copies are not merged back
    # into one. Since D-0031 `acc_v` is the upstream cell's enable (cell 5's is
    # the top level's `v4`), so each cell's enable is its upstream's one cycle
    # later -- the skew of the systolic chain, carried by the registers the
    # copies already were. And four copies, so each drives one half of one half
    # of the pair (9 enables at W = 18): one flip-flop driving all 36 bound the
    # pair at 125 ps on its buffer tree, two still needed one at 115 ps. `en`
    # itself is also the next cell's `acc_v`. Reset-low, so a sample in flight
    # at a reset is never accumulated (FIR-RESET-001).
    en = AccEnReg(acc_v)
    en1 = AccEnReg(acc_v)
    en2 = AccEnReg(acc_v)
    en3 = AccEnReg(acc_v)

    # The cell's own register of the sample (D-0021), in a module of its own
    # like the enable. Since D-0031 the sample is not broadcast: `x_data` is the
    # upstream cell's sample register (cell 5's is the port), so cell k
    # multiplies a sample one cycle after cell k+1 does, in step with the
    # enable above.
    x = SampleReg(x_data)

    # ── Multiply-add, exactly, in carry-save form ────────────────────
    # MAC-REC-001: r[k][n] = c[k]*x[n] + r[k+1][n-1], with r = s + k. The
    # product's rows and the upstream pair go into one tree; nothing in it
    # propagates a carry, which is the whole of what D-0014 bought.
    #
    # D-0031: one level of arithmetic a stage. The five Booth rows as they are
    # (the select and the sign), registered with the coefficient in place in the
    # cycle the sample reaches the cell -- which is why a shift in the next
    # cycle reaches no sample already taken (IO-COEF-002/003) -- then one 3:2
    # layer a stage. Row j is `booth_row` at weight 4^j; row 4 holds each
    # digit's `neg` at bit 2j (the +1 of the two's complement) and the
    # sign-extension constant above bit Wx-1.
    # One 3:2 layer a stage. A row left over from a layer is carried AFTER that
    # layer's new rows, the order the probes' trees use.
    #
    # Accumulate, in two stages since D-0031: the 4:2 of D-0017 cut between its
    # two 3:2 layers, so the hop from one cell's pair to the next takes two
    # cycles. Stage A sums the two product rows with the upstream `s` and
    # registers that with the upstream `k` beside it -- both read at the same
    # edge, so both are r[k+1] of the same sample. Stage A loads every cycle and
    # is read once, by stage B in the next; it is not the chain's state
    # (FIR-ADV-001). Stage B, the second layer, loads the pair under the
    # enables, each quarter of the pair under its own copy; they advance the
    # datapath state exactly once per accepted sample and at no other time
    # (FIR-ADV-001, DEF-SAMPLE-001). This is correct only because cell k runs
    # one cycle behind cell k+1 (the sample and the enable above): stage A of
    # cell k loads at the edge where cell k+1's pair loads the same sample, so
    # it reads cell k+1's pair as it stood for the previous sample, as
    # MAC-REC-001 asks.
    #
    # One Rule for the whole tree: pyCircuit 6's source checks spend a fixed
    # analysis budget on the whole hierarchy, and every Rule costs it more than
    # the writes it holds.
    @ac.rule
    def cell() -> None:
        # Oldest stage first, so each reads the register before it as it stands.
        s_next = csa_sum(a0, a1, kd)
        k_next = csa_carry(a0, a1, kd)
        if en:
            s_lo = s_next[0:9]
        if en1:
            s_hi = s_next[9:18]
        if en2:
            k_lo = k_next[0:9]
        if en3:
            k_hi = k_next[9:18]
        a0 = csa_sum(q0, q1, s_up)
        a1 = csa_carry(q0, q1, s_up)
        kd = k_up
        q0 = csa_sum(o0, o1, o2)
        q1 = csa_carry(o0, o1, o2)
        o0 = csa_sum(p0, p1, p2)
        o1 = csa_carry(p0, p1, p2)
        o2 = p3
        p0 = csa_sum(r0, r1, r2)
        p1 = csa_carry(r0, r1, r2)
        p2 = r3
        p3 = r4
        w0: ac.bits[ACC_W] = booth_row(booth_sel(x, coef[1:2], coef[2:3]), coef[0:1])
        w1: ac.bits[ACC_W] = booth_row(booth_sel(x, coef[4:5], coef[5:6]), coef[3:4])
        w2: ac.bits[ACC_W] = booth_row(booth_sel(x, coef[7:8], coef[8:9]), coef[6:7])
        w3: ac.bits[ACC_W] = booth_row(booth_sel(x, coef[10:11], coef[11:12]), coef[9:10])
        z: ac.u1 = 0
        negs: ac.bits[ACC_W] = ac.concat(coef[9:10], z, coef[6:7], z, coef[3:4], z, coef[0:1])
        r0 = w0
        r1 = w1 << 2
        r2 = w2 << 4
        r3 = w3 << 6
        r4 = negs | BOOTH_CONST
        # `c_shift` moves the coefficient chain one place (IO-COEF-001).
        if c_shift:
            coef = c_in

    return ac.concat(s_hi, s_lo), ac.concat(k_hi, k_lo), coef, x, en
