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
own, `acc_en_reg`, and `pnr/config.mk` keeps its hierarchy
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
encoder is on no register-to-register path. `baugh_wooley_rows` is kept below
as the rows the cell used until then, and as what the probes were held to.

**Why the multiplier is spelled out bit by bit.** `pyc.mul` is same-width and
truncating, so pyCircuit has no spelling for "the partial products of an 8x8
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
D-0015) and its second (TODO #130d1, D-0017). Committed source, not a build
artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/` is
where generated files go, and `scripts/flow.sh --design fir10ghz impl-gate` is the
stage that re-measures it.
"""

from __future__ import annotations

from pycircuit import (
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    cat,
    compile_cycle_aware,
    wire_of,
)

from fir_params import ACC_W_MIN, COEF_W, PRODUCT_STAGES, SAMPLE_W


def _in(io, key, m, domain, prefix, width):
    if io is not None and key in io:
        return io[key]
    return cas(domain, m.input(f"{prefix}_{key}", width=width), cycle=0)


def _word(m, domain, width: int, bits: dict[int, object]):
    """A `width`-bit word holding `bits[pos]` at each `pos` and zero elsewhere."""
    zero = cas(domain, m.const(0, width=1), cycle=0)
    return cat(*(bits.get(pos, zero) for pos in reversed(range(width))))


def baugh_wooley_rows(m, domain, a, b, width: int, *, a_w: int, b_w: int) -> list:
    """The `b_w + 1` rows whose sum is `a * b` modulo `2^width`, both signed.

    One row per sample bit, the last one carrying the two sign bits' cross
    terms, and a constant correction row. Row order is gen.py's, so the tree
    built over them is the probe's tree.
    """
    ia, ib = a_w - 1, b_w - 1                       # the sign bits
    rows = []
    for j in range(ib):
        bits = {i + j: a[i] & b[j] for i in range(ia)}
        bits[ia + j] = ~(a[ia] & b[j])
        rows.append(_word(m, domain, width, {p: v for p, v in bits.items() if p < width}))
    bits = {i + ib: ~(a[i] & b[ib]) for i in range(ia)}
    bits[ia + ib] = a[ia] & b[ib]
    rows.append(_word(m, domain, width, {p: v for p, v in bits.items() if p < width}))
    correction = ((1 << ia) + (1 << ib) - (1 << (a_w + b_w - 1))) % (1 << width)
    rows.append(cas(domain, m.const(correction, width=width), cycle=0))
    return rows


def booth_digits(coef_w: int = COEF_W) -> int:
    """Radix-4 Booth digits of a `coef_w`-bit coefficient (D-0023): 4 at 8 bits."""
    return (coef_w + 1) // 2


# The signs' parities held with the coefficient (D-0027): the first product
# stage's 3:2 layer sums rows 0, 1 and 2, and at each bit position the rows that
# reach it are one of these sets. Their signs' XOR is static while samples
# stream, so it is computed once, where the coefficient is encoded, and shifts
# with it; sets of one row use that row's own `neg`.
SIGN_SETS = ((0, 1), (0, 1, 2), (1, 2))


def coef_bits(coef_w: int = COEF_W) -> int:
    """Width of the coefficient register: three bits a digit, one a sign set (D-0023, D-0027)."""
    return 3 * booth_digits(coef_w) + len(SIGN_SETS)


def booth_encode(m, domain, c, coef_w: int = COEF_W):
    """A signed coefficient as radix-4 Booth digits, three bits each (D-0023).

    Digit `j` is `d = -2 b[2j+1] + b[2j] + b[2j-1]` (`b[-1] = 0`), in
    `{-2, -1, 0, 1, 2}`, held as (neg, one, two) at bits 3j, 3j+1, 3j+2:
    `one` = |d| is 1, `two` = |d| is 2, `neg` = b[2j+1]. Zero encodes as all
    zeros, so a cleared coefficient register is the coefficient 0. Done once,
    where a coefficient enters the chain (`fir6_top`, ahead of cell 5's c_in),
    and shifted encoded from cell to cell (IO-COEF-001), so no cell's product
    path carries the encoder.
    """
    zero = cas(domain, m.const(0, width=1), cycle=0)
    b = lambda i: zero if i < 0 else c[i]                    # noqa: E731
    bits = {}
    nd = booth_digits(coef_w)
    for j in range(nd):
        hi, mid, lo = b(2 * j + 1), b(2 * j), b(2 * j - 1)
        bits[3 * j] = hi
        bits[3 * j + 1] = mid ^ lo
        bits[3 * j + 2] = (hi & ~mid & ~lo) | (~hi & mid & lo)
    # D-0027: the XOR of the signs of each set of rows the first 3:2 layer meets
    # at one bit position, above the digits.
    for s, rows in enumerate(SIGN_SETS):
        parity = bits[3 * rows[0]]
        for j in rows[1:]:
            parity = parity ^ bits[3 * j]
        bits[3 * nd + s] = parity
    return _word(m, domain, coef_bits(coef_w), bits)


def booth_rows(m, domain, e, x, width: int, *, coef_w: int, x_w: int) -> list:
    """The rows whose sum is `c * x` modulo `2^width`, `c` Booth-encoded in `e` (D-0023).

    One row per digit `j`, at weight `4^j`: the `x_w + 1`-bit signed multiple
    `|d| x` (x itself, or x shifted up one), inverted when `neg`, its sign bit
    inverted once more — the sign-extension trick, whose `-2^(x_w + 2j)` per row
    is folded into a constant — and a last row holding each digit's `neg` at
    bit `2j` (the +1 of the two's complement) and that constant above bit
    `x_w - 1`, where no `neg` bit lies. Five rows at 8 x 8 where Baugh-Wooley
    has nine. Checked exhaustively against `c * x` over every pair of int8
    operands before it was written here (TODO #133b3).
    """
    zero = cas(domain, m.const(0, width=1), cycle=0)
    one = cas(domain, m.const(1, width=1), cycle=0)
    X = lambda i: zero if i < 0 else x[min(i, x_w - 1)]      # noqa: E731
    nd = booth_digits(coef_w)
    rows, last = [], {}
    const = 0
    for j in range(nd):
        neg, d1, d2 = e[3 * j], e[3 * j + 1], e[3 * j + 2]
        bits = {}
        for i in range(x_w + 1):
            r = ((d1 & X(i)) | (d2 & X(i - 1))) ^ neg
            bits[2 * j + i] = ~r if i == x_w else r
        rows.append(_word(m, domain, width, {p: v for p, v in bits.items() if p < width}))
        last[2 * j] = neg
        const -= 1 << (2 * j + x_w)
    const %= 1 << width
    assert all(p < x_w for p in last), "the neg bits sit below the constant"
    assert const % (1 << x_w) == 0
    for p in range(x_w, width):
        if (const >> p) & 1:
            last[p] = one
    rows.append(_word(m, domain, width, last))
    return rows


def booth_first_layer(m, domain, e, x, width: int, *, coef_w: int, x_w: int) -> list:
    """`booth_rows` after one 3:2 layer, with the signs folded out of the sum (D-0027).

    The same four rows `compress(booth_rows(...), layers=1)` gives — the sum and
    the carry of rows 0, 1 and 2, then rows 3 and 4 as they are — bit for bit.
    What differs is the shape of the sum. Row `j`'s bit is `sel_j ^ neg_j` (and
    inverted once more at its sign position), so the 3:2 sum at a position is
    `sel_0 ^ sel_1 ^ sel_2` XOR the parity of the signs that reach it — a value
    the coefficient register already holds (`SIGN_SETS`, `booth_encode`). Written
    as `(sel_0 ^ sel_1) ^ (sel_2 ^ parity)` it is two XOR levels behind the
    select where `compress` puts three: the sign's inversion, then the sum's
    two. The carry is the majority of the inverted rows, as before; it is one
    level shorter than the sum to begin with.
    """
    zero = cas(domain, m.const(0, width=1), cycle=0)
    X = lambda i: zero if i < 0 else x[min(i, x_w - 1)]      # noqa: E731
    nd = booth_digits(coef_w)
    full = booth_rows(m, domain, e, x, width, coef_w=coef_w, x_w=x_w)
    parity_of = {rows: e[3 * nd + s] for s, rows in enumerate(SIGN_SETS)}

    def sel(j, p):
        """Row j's select at position p, before its sign: None where the row has no bit."""
        i = p - 2 * j
        if not 0 <= i <= x_w:
            return None
        d1, d2 = e[3 * j + 1], e[3 * j + 2]
        return (d1 & X(i)) | (d2 & X(i - 1)), i == x_w

    sums, carries = {}, {}
    for p in range(width):
        here = [(j, sel(j, p)) for j in range(3) if sel(j, p) is not None]
        if not here:
            continue
        rows = tuple(j for j, _ in here)
        flips = sum(1 for _, (_, top) in here if top) % 2     # the sign positions' extra inversion
        sign = e[3 * rows[0]] if len(rows) == 1 else parity_of[rows]
        s = [v for _, (v, _) in here]
        if len(s) == 3:
            total = (s[0] ^ s[1]) ^ (s[2] ^ sign)
        elif len(s) == 2:
            total = s[0] ^ (s[1] ^ sign)
        else:
            total = s[0] ^ sign
        sums[p] = ~total if flips else total
        # the carry: the majority of the rows as booth_rows writes them
        r = []
        for j, (v, top) in here:
            bit = v ^ e[3 * j]
            r.append(~bit if top else bit)
        if len(r) == 3:
            carries[p + 1] = (r[0] & r[1]) | (r[0] & r[2]) | (r[1] & r[2])
        elif len(r) == 2:
            carries[p + 1] = r[0] & r[1]
    sum_row = _word(m, domain, width, sums)
    carry_row = _word(m, domain, width, {p: v for p, v in carries.items() if p < width})
    return [sum_row, carry_row, full[3], full[4]]


def compress(m, domain, rows: list, width: int, layers: int | None = None) -> list:
    """Reduce `rows` towards two whose sum is theirs, modulo `2^width`, by 3:2 layers.

    At most `layers` layers when given, all the way to two rows otherwise.

    Word-level carry-save adders: each takes three rows to a sum row and a
    carry row shifted up one place, so the tree's depth is logarithmic in the
    row count and no carry propagates further than one bit anywhere in it.
    Leftover rows are carried to the next layer *after* the new ones, which is
    what puts the upstream pair — appended last — high in the tree, on the
    short side of the partial-sum path.
    """
    zero = cas(domain, m.const(0, width=1), cycle=0)
    done = 0
    while len(rows) > 2 and (layers is None or done < layers):
        nxt = []
        while len(rows) >= 3:
            x, y, z = rows[:3]
            rows = rows[3:]
            nxt.append(x ^ y ^ z)
            maj = (x & y) | (x & z) | (y & z)
            nxt.append(cat(maj.slice(lsb=0, width=width - 1), zero))
        rows = nxt + rows
        done += 1
    return rows


def acc_en_reg(m: CycleAwareCircuit, domain: CycleAwareDomain, *,
               inputs: dict | None = None, prefix: str = "acc_en_reg") -> dict:
    """One flip-flop: `q <- d` every cycle, reset to zero (D-0019).

    A module and not a register in `mac_cell`'s body for one reason: six
    registers with one input are one register to synthesis. Each `mac_cell`
    holds an instance, and `pnr/config.mk` keeps this module's hierarchy, so
    every cell's pair enables are driven by a flip-flop of their own.
    """
    d = _in(inputs, "d", m, domain, prefix, 1)
    q = domain.signal(width=1, reset_value=0, name=f"{prefix}_q")
    q <<= d
    outs = {"q": q}
    if inputs is None:
        m.output(f"{prefix}_q", wire_of(q))
    return outs


acc_en_reg.__pycircuit_name__ = "acc_en_reg"


def sample_reg(m: CycleAwareCircuit, domain: CycleAwareDomain, *,
               inputs: dict | None = None, prefix: str = "sample_reg") -> dict:
    """The cell's own register of the sample: `q <- d` every cycle (D-0021).

    `SAMPLE_W` bits, without reset since D-0028 (the value is read only under a
    valid bit, which is what reset clears). A module for `acc_en_reg`'s reason: six
    registers with one input are one register to synthesis, and one register
    driving all six cells' partial products is the broadcast the copies exist
    to keep off a register-to-register path. `pnr/config.mk` keeps its
    hierarchy.
    """
    d = _in(inputs, "d", m, domain, prefix, SAMPLE_W)
    q = domain.signal(width=SAMPLE_W, no_reset=True, name=f"{prefix}_q")
    q <<= d
    outs = {"q": q}
    if inputs is None:
        m.output(f"{prefix}_q", wire_of(q))
    return outs


sample_reg.__pycircuit_name__ = "sample_reg"


def bit_reg(m: CycleAwareCircuit, domain: CycleAwareDomain, *,
            inputs: dict | None = None, prefix: str = "bit_reg") -> dict:
    """One flip-flop without reset: `q <- d` every cycle (D-0031).

    A copy of a bit some other register also holds, kept a module of its own
    for `acc_en_reg`'s reason, so that the copies are not merged back into one.
    `fir6_top` holds the output register's sign bit in three of them, each
    driving a third of `y_data`'s sign extension (D-0004).
    """
    d = _in(inputs, "d", m, domain, prefix, 1)
    q = domain.signal(width=1, no_reset=True, name=f"{prefix}_q")
    q <<= d
    outs = {"q": q}
    if inputs is None:
        m.output(f"{prefix}_q", wire_of(q))
    return outs


bit_reg.__pycircuit_name__ = "bit_reg"


def mac_cell(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    inputs: dict | None = None,
    acc_w: int = ACC_W_MIN,
    coef_w: int = COEF_W,
    sample_w: int = SAMPLE_W,
    prefix: str = "mac_cell",
) -> dict:
    """One cell. `acc_w` is `W`, the width of both halves of the pair — PRM-ACCW-001.

    Every cell takes the same `W`, so `fir6_top` asks for one specialisation
    and the netlist carries ONE `mac_cell` module instantiated six times —
    MAC-CELL-001's "identical", held structurally rather than by inspection.
    """
    x_data  = _in(inputs, "x_data",  m, domain, prefix, sample_w)
    acc_v   = _in(inputs, "acc_v",   m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_bits(coef_w))   # encoded, D-0023, D-0027
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    s_up    = _in(inputs, "s_up",    m, domain, prefix, acc_w)
    k_up    = _in(inputs, "k_up",    m, domain, prefix, acc_w)

    # ── State ────────────────────────────────────────────────────────
    # Neither the coefficient (D-0029) nor the pair (D-0028) has a reset. A
    # reset gate in front of the pair was ~12 ps of every accumulate path, and
    # what a reset left in the pair reaches only the first TAPS - 1 results
    # after it, which FIR-RESET-001 leaves undefined; a drain (DEF-DRAIN-001) is
    # the `n = -1` base case of MAC-EQV-001 instead. The coefficient's gate sat
    # on `c_shift`'s path to its enable, the one that bound 153.8 ps; a load
    # after every reset (IO-COEF-001) defines it, zeros for the zero filter
    # D-0005's reset used to give.
    coef  = domain.signal(width=coef_bits(coef_w), no_reset=True, name=f"{prefix}_c")
    # Each half of the pair in two registers, low and high, so that each loads
    # under its own copy of the enable (D-0031); `s` and `k` are their
    # concatenations, the same W-bit values as before.
    lo_w = acc_w // 2
    acc_s_lo = domain.signal(width=lo_w, no_reset=True, name=f"{prefix}_s_lo")
    acc_s_hi = domain.signal(width=acc_w - lo_w, no_reset=True, name=f"{prefix}_s_hi")
    acc_k_lo = domain.signal(width=lo_w, no_reset=True, name=f"{prefix}_k_lo")
    acc_k_hi = domain.signal(width=acc_w - lo_w, no_reset=True, name=f"{prefix}_k_hi")
    acc_s = cat(acc_s_hi, acc_s_lo)
    acc_k = cat(acc_k_hi, acc_k_lo)

    # The cell's own copy of the accumulator enable (D-0019): a register of
    # `acc_v` in a module of its own, so that the six copies are not merged back
    # into one. Since D-0031 `acc_v` is the upstream cell's enable (cell 5's is
    # the top level's `v2`), so each cell's enable is its upstream's one cycle
    # later -- the skew of the systolic chain, carried by the registers the
    # copies already were. Reset-low, so a sample in flight at a reset is never
    # accumulated (FIR-RESET-001).
    acc_en = domain.call(acc_en_reg, inputs={"d": acc_v}, prefix=f"{prefix}_en")["q"]
    # D-0031: and three more copies, so each of the four drives one half of one
    # half of the pair (9 enables at W = 18). One flip-flop driving all 36 bound
    # the pair at 125 ps on its buffer tree, two still needed one at 115 ps.
    # `acc_en` itself is also the next cell's `acc_v` and drives the low half of `s`.
    en_copies = [acc_en] + [
        domain.call(acc_en_reg, inputs={"d": acc_v}, prefix=f"{prefix}_en{i}")["q"]
        for i in (1, 2, 3)]

    # The cell's own register of the sample (D-0021): the port's `x_data`,
    # one cycle late, in a module of its own like the enable. Since D-0020 the
    # input delay leaves no insertion credit for the broadcast and two 3:2
    # layers behind the port; one register in the top level driving all six
    # cells' partial products bound the first product stage instead (I4b), so
    # the broadcast ends at six registers, one per cell, and each drives only
    # its own cell's rows.
    # Since D-0031 the sample is not broadcast: `x_data` is the upstream cell's
    # sample register (cell 5's is the port), so cell k multiplies a sample one
    # cycle after cell k+1 does, in step with the enable above.
    assert sample_w == SAMPLE_W, "sample_reg is SAMPLE_W bits"
    x_data = domain.call(sample_reg, inputs={"d": x_data}, prefix=f"{prefix}_x")["q"]
    x_out = x_data

    # ── Multiply-add, exactly, in carry-save form, in two stages ─────
    # MAC-REC-001: r[k][n] = c[k]*x[n] + r[k+1][n-1], with r = s + k. The
    # product's rows and the upstream pair go into one tree; nothing in it
    # propagates a carry, which is the whole of what D-0014 bought.
    #
    # Product stage: the nine rows, two 3:2 layers, four rows registered in
    # the cycle the sample is accepted — with the coefficient in place then,
    # which is why a shift in the next cycle reaches no sample already taken
    # (IO-COEF-002/003). The stage register loads every cycle; what it holds
    # in a cycle that carried no sample is never read, because `acc_en` is low
    # two cycles after (D-0015, D-0017). So it has no reset (D-0028, pyCircuit's
    # `no_reset`): ARCH-RESET-001 never asked for one, and until D-0028 pyCircuit
    # could not leave it out.
    # Since D-0023 the coefficient is held Booth-encoded and the product is
    # five rows, one 3:2 layer to the same four: the select and its inversion
    # where a partial-product gate and a second layer were.
    # Since D-0027 the layer is written out with the rows' signs folded out of
    # its sum: the same four rows, one XOR level shorter (booth_first_layer).
    def _stage(rows, tag):
        out = []
        for i, row in enumerate(rows):
            reg = domain.signal(width=acc_w, no_reset=True, name=f"{prefix}_{tag}{i}")
            reg <<= row
            out.append(reg)
        return out

    if PRODUCT_STAGES == 2:
        rows = booth_first_layer(m, domain, coef, x_data, acc_w, coef_w=coef_w, x_w=sample_w)
        assert len(rows) == 4, "MAC-CELL-001: one layer leaves four product rows of five"
        staged = _stage(rows, "p")
        # Second product stage (D-0017): the four registered rows, two more 3:2
        # layers to two, registered again. Like the first, this register loads every
        # cycle and is read only under `acc_en`.
        rows = compress(m, domain, staged, acc_w, layers=2)
        assert len(rows) == 2, "MAC-CELL-001: two more layers leave two product rows"
        staged = _stage(rows, "q")
    else:
        # D-0031: one level of arithmetic a stage. The five Booth rows as they
        # are (the select and the sign), then one 3:2 layer a stage, 5 -> 4 ->
        # 3 -> 2. Each stage loads every cycle and is read only under `acc_en`.
        assert PRODUCT_STAGES == 4, "the product is 2 stages (D-0017) or 4 (D-0031)"
        rows = booth_rows(m, domain, coef, x_data, acc_w, coef_w=coef_w, x_w=sample_w)
        assert len(rows) == 5, "MAC-CELL-001: five Booth rows at 8 x 8"
        staged = _stage(rows, "r")
        for tag, want in (("p", 4), ("o", 3), ("q", 2)):
            rows = compress(m, domain, staged, acc_w, layers=1)
            assert len(rows) == want, f"MAC-CELL-001: one layer leaves {want} rows"
            staged = _stage(rows, tag)

    # Accumulate, in two stages since D-0031: the 4:2 of D-0017 cut between its
    # two 3:2 layers, so the hop from one cell's pair to the next takes two
    # cycles. Stage A sums the two product rows with the upstream `s` and
    # registers that with the upstream `k` beside it -- both read at the same
    # edge, so both are r[k+1] of the same sample. Stage A loads every cycle and
    # is read once, by stage B in the next; it is not the chain's state
    # (FIR-ADV-001). Stage B, the second layer, loads the pair under `acc_en`.
    # This is correct only because cell k runs one cycle behind cell k+1 (the
    # sample and the enable above): stage A of cell k loads at the edge where
    # cell k+1's pair loads the same sample, so it reads cell k+1's pair as it
    # stood for the previous sample, as MAC-REC-001 asks.
    a_s, a_c = compress(m, domain, staged + [s_up], acc_w, layers=1)
    stage_a = []
    for name, row in (("a0", a_s), ("a1", a_c), ("kd", k_up)):
        reg = domain.signal(width=acc_w, no_reset=True, name=f"{prefix}_{name}")
        reg <<= row
        stage_a.append(reg)
    s_next, k_next = compress(m, domain, stage_a, acc_w, layers=1)

    outs = {"s": acc_s, "k": acc_k, "c": coef, "x": x_out, "en": acc_en}

    if inputs is None:
        for key, v in outs.items():
            m.output(f"{prefix}_{key}", wire_of(v))

    # ── Register writes ──────────────────────────────────────────────
    # One guarded write per register, so each is a single driver. `acc_en` —
    # `x_valid` two cycles late, the cell's own copy — advances the datapath state exactly once per
    # accepted sample and at no other time (FIR-ADV-001, DEF-SAMPLE-001),
    # `c_shift` moves the coefficient chain one place (IO-COEF-001).
    coef.assign(c_in, when=c_shift)
    for reg, nxt, lsb, w, en in (
            (acc_s_lo, s_next, 0, lo_w, en_copies[0]),
            (acc_s_hi, s_next, lo_w, acc_w - lo_w, en_copies[1]),
            (acc_k_lo, k_next, 0, lo_w, en_copies[2]),
            (acc_k_hi, k_next, lo_w, acc_w - lo_w, en_copies[3])):
        reg.assign(nxt.slice(lsb=lsb, width=w), when=en)

    return outs


mac_cell.__pycircuit_name__ = "mac_cell"


if __name__ == "__main__":
    print(compile_cycle_aware(mac_cell, name="mac_cell", eager=True,
                              acc_w=ACC_W_MIN, coef_w=COEF_W,
                              sample_w=SAMPLE_W).emit_mlir())
