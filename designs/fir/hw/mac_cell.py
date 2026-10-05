"""One stage of the transposed chain — the multiply-accumulate cell, MAC-CELL-001.

Four elements and nothing else: a coefficient register, one multiply-add
compressor tree, and an accumulator register *pair* holding the cell's partial
sum in carry-save form (D-0014). Six of these, and the one adder that forms
`y_data` from cell 0's pair, make the whole datapath (ARCH-BLOCK-001).

    c[k]          <- c_in                          when c_shift   (IO-COEF-001)
    (s', k')       = compress( pp(c[k], x_data), s_up, k_up )     mod 2^W
    (s[k], k[k])  <- (s', k')                      when x_valid   (FIR-ADV-001)

with `s' + k' = c[k]*x_data + s_up + k_up (mod 2^W)`. The partial sum MAC-REC-001
calls `r[k]` is never a wire here: it is the value `s[k] + k[k]` read as a W-bit
signed number, and only cell 0's is ever resolved — by the output adder in
`fir6_top`, after the registers, so FIR-LAT-001's one cycle is untouched.

`s_up`/`k_up` are the upstream neighbour's pair, `(s[k+1], k[k+1])`; `c_in` is
the upstream neighbour's coefficient register, `c[k+1]`. Both come from cell
`k+1`, which is D-0003's point — the coefficient chain reuses the adjacency the
datapath already has, so a cell's only non-local connection is the broadcast
sample net.

**Why the multiplier is spelled out bit by bit.** `pyc.mul` is same-width and
truncating, so pyCircuit has no spelling for "the partial products of an 8x8
signed multiply, fed into a tree shared with two more operands". The rows below
are the modified Baugh-Wooley array, and the tree is word-level 3:2 compressors
in the order `designs/fir/experiments/arith-routes/gen.py cs` writes them —
that probe is the oracle this file is held to (TODO #118). Modified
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
that script's five-gate acceptance test (TODO #63), and rewritten by hand for
the carry-save cell (TODO #118, D-0014). Committed source, not a build
artifact: nothing in the flow regenerates this file, `designs/fir/build/` is
where generated files go, and `scripts/flow.sh --design fir impl-gate` is the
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

from fir_params import ACC_W_MIN, COEF_W, SAMPLE_W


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


def compress(m, domain, rows: list, width: int) -> tuple:
    """Reduce `rows` to two whose sum is theirs, modulo `2^width`, with 3:2 layers.

    Word-level carry-save adders: each takes three rows to a sum row and a
    carry row shifted up one place, so the tree's depth is logarithmic in the
    row count and no carry propagates further than one bit anywhere in it.
    Leftover rows are carried to the next layer *after* the new ones, which is
    what puts the upstream pair — appended last — high in the tree, on the
    short side of the partial-sum path.
    """
    zero = cas(domain, m.const(0, width=1), cycle=0)
    while len(rows) > 2:
        nxt = []
        while len(rows) >= 3:
            x, y, z = rows[:3]
            rows = rows[3:]
            nxt.append(x ^ y ^ z)
            maj = (x & y) | (x & z) | (y & z)
            nxt.append(cat(maj.slice(lsb=0, width=width - 1), zero))
        rows = nxt + rows
    return rows[0], rows[1]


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
    x_valid = _in(inputs, "x_valid", m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_w)
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    s_up    = _in(inputs, "s_up",    m, domain, prefix, acc_w)
    k_up    = _in(inputs, "k_up",    m, domain, prefix, acc_w)

    # ── State ────────────────────────────────────────────────────────
    # All three reset to zero at one clock edge (ARCH-RESET-001, D-0005): a
    # cleared pair is r[k] = 0 + 0 = 0, the `n = -1` base case of MAC-EQV-001 —
    # which is why FIR-RESET-001 can promise an exact `y[0]` with no fill
    # transient.
    coef  = domain.signal(width=coef_w, reset_value=0, name=f"{prefix}_c")
    acc_s = domain.signal(width=acc_w,  reset_value=0, name=f"{prefix}_s")
    acc_k = domain.signal(width=acc_w,  reset_value=0, name=f"{prefix}_k")

    # ── Multiply-add, exactly, in carry-save form ────────────────────
    # MAC-REC-001: r[k][n] = c[k]*x[n] + r[k+1][n-1], with r = s + k. The
    # product's rows and the upstream pair go into one tree; nothing in it
    # propagates a carry, which is the whole of what D-0014 bought.
    rows = baugh_wooley_rows(m, domain, coef, x_data, acc_w, a_w=coef_w, b_w=sample_w)
    rows += [s_up, k_up]
    s_next, k_next = compress(m, domain, rows, acc_w)

    outs = {"s": acc_s, "k": acc_k, "c": coef}

    if inputs is None:
        for key, v in outs.items():
            m.output(f"{prefix}_{key}", wire_of(v))

    # ── Register writes ──────────────────────────────────────────────
    # One guarded write per register, so each is a single driver. `x_valid`
    # advances the datapath state exactly once per accepted sample and at no
    # other time (FIR-ADV-001, DEF-SAMPLE-001), `c_shift` moves the coefficient
    # chain one place (IO-COEF-001). An idle cycle asserts neither and changes
    # nothing.
    coef.assign(c_in, when=c_shift)
    acc_s.assign(s_next, when=x_valid)
    acc_k.assign(k_next, when=x_valid)

    return outs


mac_cell.__pycircuit_name__ = "mac_cell"


if __name__ == "__main__":
    print(compile_cycle_aware(mac_cell, name="mac_cell", eager=True,
                              acc_w=ACC_W_MIN, coef_w=COEF_W,
                              sample_w=SAMPLE_W).emit_mlir())
