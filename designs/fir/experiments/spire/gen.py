#!/usr/bin/env python3
"""`fir6_top` in Spire HDL — the same block as `designs/fir/hw/`, a second front end (TODO #158).

    hdl/scripts/spire-toolchain.sh python designs/fir/experiments/spire/gen.py <variant> -o fir6_top.v [--cache-dir DIR]
    hdl/scripts/spire-toolchain.sh python designs/fir/experiments/spire/gen.py --variants

Runs under Spire's own venv (toolchains/README.md § spire), never the shared
`.venv`: Spire needs Python >= 3.12 and pins pyosys and aigverse.

**Same block.** Every number below is quoted from the clause that owns it, as
`designs/fir/hw/fir_params.py` quotes it; this file does not import that one,
because it runs in a different interpreter and the point is a second,
independent description of the same specification.

    ports        IO-SIG-001     clk, rst, x_valid, x_data[8], c_shift, c_in[8],
                                y_valid, y_data[32]
    taps         PRM-TAPS-001   N  = 6
    widths       PRM-WIDTH-001  Wx = Wc = 8
    accumulator  PRM-ACCW-001   W  = 18 (minimum: the per-cell bound at cell 0)
    result       IO-SIG-001     y_data 32 bits, the W-bit result sign-extended (D-0004)
    latency      FIR-LAT-001    L  = 3: v1 -> v2 -> y_valid
    reset        ARCH-RESET-001 synchronous, active high, one cycle; zero into
                                every register (the clause requires it of the
                                coefficients, the accumulators and the valid
                                pipeline; pyCircuit clears the rest too, and so
                                does this, so the two carry the same flops)
    coefficients IO-COEF-001    c[k] <- c[k+1] when c_shift, c[5] <- c_in

Cycle by cycle, as in `fir6_top.py`: a sample accepted in cycle t has its
product (or its product rows) registered at the end of t, enters the
accumulators at t+1 under v1, is resolved into the output register at t+2, and
is on `y_data` with `y_valid` high in t+3.

**Reset is written out.** Spire emits `always @(posedge clk or posedge rst)`
for every Register — an asynchronous reset, which IO-SIG-001 and
ARCH-RESET-001 forbid — and it has no synchronous one. It also reserves the
names `clk` and `rst` and refuses an input called either. So the design is
emitted with `with_reset=False`, its reset is an ordinary input `sync_rst`, each
register's next state is `sync_rst ? 0 : (en ? d : q)` — what pyCircuit's
`pyc_reg` is — and `main()` renames that one port to `rst` in the emitted text,
the only edit made outside Spire.

**The variants** (`--variants` lists them):

    plain   the textbook cell: p[k] <- c[k]*x (16 b) every cycle; the
            accumulator a[k] <- a[k+1] + p[k] (18 b) under v1; the output
            register y_q <- a[0]. `*` and `+` as plain operators, no optimiser.
    arith   plain, with the product and the accumulate as functions under
            Spire's @arithmetic_optimized(objective=delay): its topology-chosen
            multiplier and prefix adder in place of yosys's.
    abc     arith, with @abc_optimized (ABC_RECIPES["balanced"]) stacked on the
            product — a register-bounded, six-times-replicated block, which is
            the scope Spire's own guide says the decorator pays on.
    cs      the carry-save cell of `designs/fir/hw/mac_cell.py` (D-0014,
            D-0015), bit for bit: the modified Baugh-Wooley rows, two 3:2
            layers, four 18-bit stage registers, three layers with the
            upstream pair, a (sum, carry) accumulator pair, and the one adder
            s[0] + k[0] into the output register.

The plain cell carries 273 flip-flops to pyCircuit's 717: one 16-bit product
instead of four 18-bit rows, one 18-bit accumulator instead of a pair. Its
output register holds a[0] with no adder in front — kept, because FIR-LAT-001
fixes the latency at three.
"""

from __future__ import annotations

import argparse
import re
import sys
import time

from spire import Component, IORecord, Input, Output, Bool, UInt, SInt
from spire.expr import Const, Register, cat, mux

N_TAPS = 6          # PRM-TAPS-001
SAMPLE_W = 8        # PRM-WIDTH-001: Wx
COEF_W = 8          # PRM-WIDTH-001: Wc
ACC_W = 18          # PRM-ACCW-001: W, minimum — the per-cell bound at cell 0
RESULT_W = 32       # IO-SIG-001, D-0004
LATENCY = 3         # FIR-LAT-001, D-0015

VARIANTS = {
    "plain": "c*x registered, a[k] <- a[k+1] + p[k]; plain operators",
    "arith": "plain, with @arithmetic_optimized(objective=delay) on * and +",
    "abc":   "arith, with @abc_optimized (balanced) stacked on the product",
    "cs":    "mac_cell.py's carry-save cell, bit for bit (D-0014, D-0015)",
}


def _ff(rst, typ, d, en=None, name=None):
    """A register with ARCH-RESET-001's synchronous clear: `rst ? 0 : en ? d : q`."""
    q = Register(typ, name=name) if name else Register(typ)
    nxt = d if en is None else mux(en, d, q)
    q <<= mux(rst, Const(0, typ), nxt)
    return q


# ── the plain cell's two operations, as functions so they can be decorated ──
def _mul(c, x):
    return c * x                                    # SInt(8) * SInt(8) -> SInt(16)


def _acc(a_up, p):
    return a_up + p                                 # SInt(18) + SInt(16) -> SInt(19)


def _ops(variant):
    if variant == "plain":
        return _mul, _acc
    from spire.optimize import ABC_RECIPES, abc_optimized, arithmetic_optimized
    mul = arithmetic_optimized(objective="delay")(_mul)
    acc = arithmetic_optimized(objective="delay")(_acc)
    if variant == "abc":
        mul = abc_optimized(abc_script=ABC_RECIPES["balanced"])(mul)
    return mul, acc


# ── the carry-save cell, mac_cell.py's construction ─────────────────────────
def _word(bits: dict, width: int):
    """`width` bits, `bits[pos]` at each pos and zero elsewhere (cat is LSB first)."""
    zero = Const(0, UInt(1))
    return cat(*(bits.get(p, zero) for p in range(width)))


def baugh_wooley_rows(a, b, width, *, a_w, b_w):
    """The b_w + 1 rows whose sum is a*b mod 2^width, both signed — mac_cell.py's order."""
    ia, ib = a_w - 1, b_w - 1
    rows = []
    for j in range(ib):
        bits = {i + j: a[i] & b[j] for i in range(ia)}
        bits[ia + j] = ~(a[ia] & b[j])
        rows.append(_word({p: v for p, v in bits.items() if p < width}, width))
    bits = {i + ib: ~(a[i] & b[ib]) for i in range(ia)}
    bits[ia + ib] = a[ia] & b[ib]
    rows.append(_word({p: v for p, v in bits.items() if p < width}, width))
    corr = ((1 << ia) + (1 << ib) - (1 << (a_w + b_w - 1))) % (1 << width)
    rows.append(Const(corr, UInt(width)))
    return rows


def compress(rows, width, layers=None):
    """Word-level 3:2 layers, leftovers after the new rows — mac_cell.py's `compress`."""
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


class Fir6Top(Component):
    def __init__(self, variant: str):
        if variant not in VARIANTS:
            raise SystemExit(f"unknown variant {variant!r}; one of {', '.join(VARIANTS)}")
        self.variant = variant
        self.io = IORecord(
            sync_rst=Input(Bool()),     # renamed `rst` on emission; see the docstring
            x_valid=Input(Bool()),
            x_data=Input(SInt(SAMPLE_W)),
            c_shift=Input(Bool()),
            c_in=Input(SInt(COEF_W)),
            y_valid=Output(Bool()),
            y_data=Output(SInt(RESULT_W)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        rst = io.sync_rst

        # The valid pipeline, FIR-LAT-001: v1 is every accumulator's enable.
        v1 = _ff(rst, Bool(), io.x_valid, name="v1")
        v2 = _ff(rst, Bool(), v1, name="v2")
        y_valid = _ff(rst, Bool(), v2, name="y_valid_q")
        assert LATENCY == 3

        # The coefficient chain, IO-COEF-001: c[5] <- c_in, c[k] <- c[k+1].
        coef = [None] * N_TAPS
        c_up = io.c_in
        for k in reversed(range(N_TAPS)):
            coef[k] = _ff(rst, SInt(COEF_W), c_up, en=io.c_shift, name=f"c{k}")
            c_up = coef[k]

        if self.variant == "cs":
            y_q = self._carry_save(rst, coef, v1)
        else:
            y_q = self._plain(rst, coef, v1)

        io.y_valid <<= y_valid
        # D-0004: y_data is the W-bit result sign-extended to 32 bits.
        io.y_data <<= cat(y_q, *([y_q[ACC_W - 1]] * (RESULT_W - ACC_W)))

    def _plain(self, rst, coef, v1):
        mul, acc = _ops(self.variant)
        a_up = Const(0, SInt(ACC_W))                # cell 5's upstream: MAC-REC-001 line 1
        for k in reversed(range(N_TAPS)):
            p = _ff(rst, SInt(COEF_W + SAMPLE_W), mul(coef[k], self.io.x_data), name=f"p{k}")
            a = _ff(rst, SInt(ACC_W), acc(a_up, p), en=v1, name=f"a{k}")
            a_up = a
        return _ff(rst, SInt(ACC_W), a_up, name="y_q")

    def _carry_save(self, rst, coef, v1):
        s_up = k_up = Const(0, UInt(ACC_W))
        for k in reversed(range(N_TAPS)):
            rows = baugh_wooley_rows(coef[k], self.io.x_data, ACC_W, a_w=COEF_W, b_w=SAMPLE_W)
            rows = compress(rows, ACC_W, layers=2)
            assert len(rows) == 4
            staged = [_ff(rst, UInt(ACC_W), r, name=f"cell{k}_p{i}") for i, r in enumerate(rows)]
            s_next, k_next = compress(staged + [s_up, k_up], ACC_W)
            s_up = _ff(rst, UInt(ACC_W), s_next, en=v1, name=f"cell{k}_s")
            k_up = _ff(rst, UInt(ACC_W), k_next, en=v1, name=f"cell{k}_k")
        return _ff(rst, UInt(ACC_W), (s_up + k_up)[0:ACC_W], name="y_q")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("variant", nargs="?")
    ap.add_argument("-o", "--out", default="fir6_top.v")
    ap.add_argument("--cache-dir", help="Spire's optimisation cache (default: none on disk)")
    ap.add_argument("--variants", action="store_true", help="list the variants and exit")
    args = ap.parse_args(argv)
    if args.variants or not args.variant:
        for k, v in VARIANTS.items():
            print(f"{k}\t{v}")
        return 0
    from spire.optimize import set_cache_dir
    set_cache_dir(args.cache_dir)
    t0 = time.monotonic()
    text = Fir6Top(args.variant).to_verilog(name="fir6_top", with_clock=True, with_reset=False)
    if re.search(r"\brst\b", text):
        raise SystemExit("gen: the emitted Verilog already names `rst`; the rename would merge two nets")
    text, n = re.subn(r"\bsync_rst\b", "rst", text)
    assert n >= 2, "gen: sync_rst not found in the port list"
    with open(args.out, "w") as f:
        f.write(text)
    print(f"gen: {args.variant} -> {args.out} in {time.monotonic() - t0:.1f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
