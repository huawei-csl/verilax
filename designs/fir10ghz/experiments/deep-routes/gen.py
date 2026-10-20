#!/usr/bin/env python3
"""Hand-written RTL for the deeper pipelines toward a 100 ps period (TODO #130d1).

    gen.py <route>          > <route>.v     the probe, a drop-in fir6_top
    gen.py --info <route>                   latency=<L> sched=... pcpa=... ostg=... rst=...
    gen.py --routes                         every route name, one per line

`pipeline-routes/gen.py` (TODO #124a) with three more choices, all of them
register-to-register: what fir10ghz's I0 binds on at 250 ps is cell 0's pair
through the output adder's carry chain, and at 200 ps the output adder, the
recurrence stage and the sample stage bind within 18 ps of each other
(pipeline-routes § 2). At 100 ps every one of them is too long, so the probes
here cut all of them, in different amounts, and say which binds next.

Every probe is a `fir6_top` with the eight ports of IO-SIG-001, the same
coefficient chain (IO-COEF-001), the same arithmetic — exact over the
integers, carried in carry-save form, modulo 2^W (D-0014) — and the same
transposed recurrence (MAC-REC-001, D-0001): six cells, partial sums
travelling cell 5 -> cell 0, the sample broadcast to all six in the cycle it
is accepted, the coefficient read in that cycle and never again. What differs
is where the registers are, so the latency `L`: `y_valid` is `x_valid` delayed
`L` cycles, and `y_data` is the emitted RTL's (`L` = 3) delayed `L - 3`, which
`tb.v` checks cycle by cycle (`-DREFLAT=3`).

A route is a set of choices over one generator:

    sched   the product's compressor tree in stages: a list of 3:2 layer
            counts over the product's nine rows, a register after each. Every
            cell takes the same cut, so the chain costs one cycle per cut and
            not one per cell (D-0009 (a), D-0015).
    pcpa    0: the product reaches the accumulate stage as however many rows
            `sched` left, and the upstream pair joins them there.
            n > 0: `sched` must leave two rows, and a carry-propagate adder
            resolves them into ONE row over n register stages (a split adder,
            the carry between chunks registered), so the accumulate stage is
            ONE 3:2 layer: (p, s[k+1], k[k+1]) -> (s[k], k[k]). That is the
            floor of the recurrence: the loop through the pair cannot be
            shorter than one compressor, a mux (the enable) and the reset.
    ostg    the output adder `s[0] + k[0]` over `ostg` stages, split into
            `ostg` near-equal chunks with the carry between them registered and
            the chunks not yet added delayed beside it; the last stage writes
            the output register. 1 is I0's adder.
    rst     all    every register clears on the synchronous reset — what
                   pyCircuit's `pyc_reg` emits, so what the design can be
                   written as today (#124e: the AND2 on every D pin)
            state  only the valid bits, the coefficients and the pairs clear;
                   the pipeline's data registers carry no reset (what is in
                   flight is consumed only under a valid bit that IS reset).
                   Not expressible in pyCircuit today; here to price the reset

The output register (`oreg`) is on in every route: at 100 ps no port path can
close as CON-TIME-001 is written (#130c), so the port side is not what this
experiment measures, and the output adder is not allowed to reach the port.

Probe RTL, not the design's: nothing in the flow reads this file, and
`mac_cell.py` / `fir6_top.py` are untouched by it. The route that is taken is
written into them by the step that keeps it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hw"))
from fir_params import ACC_W_MIN, COEF_W, N_TAPS, RESULT_W, SAMPLE_W  # noqa: E402

assert (N_TAPS, COEF_W, SAMPLE_W) == (6, 8, 8), "this generator is written for 6 taps of int8"
W = ACC_W_MIN                                       # 18: PRM-ACCW-001's default since D-0014

# name -> choices. The table run.sh and the README read.
ROUTES: dict[str, dict] = {
    # I0 itself, through this generator: the 100 ps baseline
    "s2o":      dict(sched=[2],          pcpa=0, ostg=1, rst="all"),
    # the output adder alone in two / three stages
    "s2o_a2":   dict(sched=[2],          pcpa=0, ostg=2, rst="all"),
    "s2o_a3":   dict(sched=[2],          pcpa=0, ostg=3, rst="all"),
    # the tree cut twice (s3o's), the pair + two rows in a 4:2 (two layers)
    "s3o_a2":   dict(sched=[2, 2],       pcpa=0, ostg=2, rst="all"),
    "s3o_a3":   dict(sched=[2, 2],       pcpa=0, ostg=3, rst="all"),
    "s3o_a4":   dict(sched=[2, 2],       pcpa=0, ostg=4, rst="all"),
    # one 3:2 layer per product stage, the pair + two rows in a 4:2
    "l4_a3":    dict(sched=[1, 1, 1, 1], pcpa=0, ostg=3, rst="all"),
    "l4_a6":    dict(sched=[1, 1, 1, 1], pcpa=0, ostg=6, rst="all"),
    # one layer per stage, the product resolved to one row: a one-layer loop
    "l4c2_a3":  dict(sched=[1, 1, 1, 1], pcpa=2, ostg=3, rst="all"),
    "l4c3_a4":  dict(sched=[1, 1, 1, 1], pcpa=3, ostg=4, rst="all"),
    # the same with the data registers' reset dropped, to price it
    "l4c2_a3n": dict(sched=[1, 1, 1, 1], pcpa=2, ostg=3, rst="state"),
    "l4c3_a4n": dict(sched=[1, 1, 1, 1], pcpa=3, ostg=4, rst="state"),
    # #130d2: s3o_a2 (I2, D-0017) with the accumulator enable distributed --
    # `ecopy` registered copies of v2, each loaded from v1 in its own `(* keep *)`
    # always block so synthesis cannot merge them back into one flop: 6 is one
    # per cell, 12 one per cell and half of the pair (s, k)
    "s3o_a2e6":  dict(sched=[2, 2],      pcpa=0, ostg=2, rst="all", ecopy=6),
    "s3o_a2e12": dict(sched=[2, 2],      pcpa=0, ostg=2, rst="all", ecopy=12),
    # the same with the first product stage at one 3:2 layer (sched 1,1,2: three cuts)
    "s3o_a3e6":  dict(sched=[2, 2],      pcpa=0, ostg=3, rst="all", ecopy=6),
    "s4o_a2e12": dict(sched=[1, 1, 2],   pcpa=0, ostg=2, rst="all", ecopy=12),
    "s4o_a2":    dict(sched=[1, 1, 2],   pcpa=0, ostg=2, rst="all"),
}

REF_LATENCY = 5                                     # the emitted RTL's, FIR-LAT-001 (D-0017; 3 under D-0015)


def pre_cuts(route: dict) -> int:
    """Registers between the accepted sample and the pair: the cycles every
    product is late by, the same in every cell."""
    return len(route["sched"]) + route["pcpa"]


def latency(route: dict) -> int:
    # pre-state cuts, the pair itself, the adder's inner cuts, the output register
    return pre_cuts(route) + 1 + (route["ostg"] - 1) + 1


def chunks(width: int, n: int) -> list[tuple[int, int]]:
    """`n` near-equal (lsb, width) chunks of a `width`-bit word, low first."""
    base, extra = divmod(width, n)
    out, lo = [], 0
    for i in range(n):
        w = base + (1 if i < extra else 0)
        out.append((lo, w))
        lo += w
    return out


class Gen:
    def __init__(self, rst: str) -> None:
        self.out: list[str] = []
        self.n = 0
        self.rst = rst

    def p(self, s: str) -> None:
        self.out.append(s)

    def wire(self, width: int, expr: str) -> str:
        self.n += 1
        self.p(f"wire [{width-1}:0] t{self.n} = {expr};")
        return f"t{self.n}"

    def dreg(self, width: int, expr: str, tag: str) -> str:
        """A data register: no enable. Reset to zero under `rst=all`, as
        pyc_reg does it; none under `rst=state`. Named `<tag>_<n>`, the tag
        saying which stage it ends, so ends.py can class every endpoint."""
        self.n += 1
        q = f"{tag}_q{self.n}"
        if self.rst == "all":
            self.p(f"reg [{width-1}:0] {q}; always @(posedge clk) "
                   f"if (rst) {q} <= {width}'d0; else {q} <= {expr};")
        else:
            self.p(f"reg [{width-1}:0] {q}; always @(posedge clk) {q} <= {expr};")
        return q

    def vreg(self, src: str) -> str:
        """A valid bit: reset low, so nothing in flight survives a reset."""
        self.n += 1
        self.p(f"reg v{self.n}; always @(posedge clk) if (rst) v{self.n} <= 1'b0; else v{self.n} <= {src};")
        return f"v{self.n}"

    # ── arithmetic ───────────────────────────────────────────────────
    @staticmethod
    def bit_at(width: int, bit: str, pos: int) -> str:
        return f"({{{{{width-1}{{1'b0}}}}, {bit}}} << {pos})"

    def bw_rows(self, a: str, b: str) -> list[str]:
        """Modified Baugh-Wooley rows of a*b, both int8, plus the constant row —
        the same nine rows, in the same order, as mac_cell.py builds."""
        rows = []
        for j in range(7):
            terms = [self.bit_at(W, f"({a}[{i}]&{b}[{j}])", i + j) for i in range(7)]
            terms.append(self.bit_at(W, f"~({a}[7]&{b}[{j}])", j + 7))
            rows.append(self.wire(W, " | ".join(terms)))
        terms = [self.bit_at(W, f"~({a}[{i}]&{b}[7])", i + 7) for i in range(7)]
        terms.append(self.bit_at(W, f"({a}[7]&{b}[7])", 14))
        rows.append(self.wire(W, " | ".join(terms)))
        rows.append(f"{W}'d{((1 << 8) - (1 << 15)) % (1 << W)}")
        return rows

    def reduce(self, rows: list[str], layers: int | None) -> list[str]:
        """Up to `layers` word-level 3:2 layers (all the way to two rows when
        None), in mac_cell.py's order: leftovers go AFTER the new rows."""
        done = 0
        while len(rows) > 2 and (layers is None or done < layers):
            nxt = []
            while len(rows) >= 3:
                x, y, z = rows[:3]
                rows = rows[3:]
                nxt.append(self.wire(W, f"{x} ^ {y} ^ {z}"))
                nxt.append(self.wire(W, f"(({x} & {y}) | ({x} & {z}) | ({y} & {z})) << 1"))
            rows = nxt + rows
            done += 1
        return rows

    def cut(self, rows: list[str], tag: str) -> list[str]:
        return [self.dreg(W, r, tag) for r in rows]

    def split_add(self, a: str, b: str, n: int, last_reg: bool, tag: str) -> str:
        """`a + b` mod 2^W over `n` stages, a register after each stage but the
        last unless `last_reg`. Stage i adds chunk i and the carry stage i-1
        registered; the chunks already added and those not yet added ride
        along in registers. Returns the W-bit sum (a wire, or a register when
        `last_reg`)."""
        parts = chunks(W, n)
        done: list[tuple[int, int, str]] = []        # (lsb, width, signal) of resolved chunks
        carry = "1'b0"
        for i, (lo, w) in enumerate(parts):
            s = self.wire(w + 1, f"{{1'b0, {a}[{lo + w - 1}:{lo}]}} + {{1'b0, {b}[{lo + w - 1}:{lo}]}} + {carry}")
            done.append((lo, w, f"{s}[{w-1}:0]"))
            carry = f"{s}[{w}]"
            last = i == n - 1
            if last and not last_reg:
                break
            # register everything this stage hands on: resolved chunks, the
            # carry, and the operands' higher chunks
            t = f"{tag}{i + 1}"
            done = [(l, ww, self.dreg(ww, sig, t)) for (l, ww, sig) in done]
            if not last:
                carry = self.dreg(1, carry, t)
                hi_lo = lo + w
                a = self.dreg(W - hi_lo, f"{a}[{W-1}:{hi_lo}]", t)
                b = self.dreg(W - hi_lo, f"{b}[{W-1}:{hi_lo}]", t)
                # re-base the operands so their bit `hi_lo` is bit 0 of the register
                a = self.wire(W, f"{{{a}, {hi_lo}'d0}}")
                b = self.wire(W, f"{{{b}, {hi_lo}'d0}}")
        return self.wire(W, "{" + ", ".join(sig for (_, _, sig) in reversed(done)) + "}")


def emit(name: str) -> str:
    r = ROUTES[name]
    g = Gen(r["rst"])
    p = g.p
    L = latency(r)
    p(f"// fir6_top, probe `{name}` — designs/fir10ghz/experiments/deep-routes/gen.py")
    p(f"// sched={r['sched']} pcpa={r['pcpa']} ostg={r['ostg']} rst={r['rst']} latency={L}")
    p("module fir6_top(input clk, input rst, input x_valid, input [7:0] x_data,")
    p(f"                input c_shift, input [7:0] c_in, output y_valid, output [{RESULT_W-1}:0] y_data);")

    # ── the coefficient chain, IO-COEF-001: c[5] <- c_in, c[k] <- c[k+1] ──
    for k in range(N_TAPS):
        src = "c_in" if k == N_TAPS - 1 else f"c{k+1}"
        p(f"reg [7:0] c{k}; always @(posedge clk) if (rst) c{k} <= 8'd0; else if (c_shift) c{k} <= {src};")

    # valid pipeline: v[0] is x_valid, one more per pre-state cut; the pairs
    # update on the last one
    v = ["x_valid"]
    for _ in range(pre_cuts(r)):
        v.append(g.vreg(v[-1]))
    ne = r.get("ecopy", 0)
    if ne:
        assert len(v) >= 3 and ne in (N_TAPS, 2 * N_TAPS)
        for j in range(ne):
            p(f"reg e{j}; (* keep *) always @(posedge clk) if (rst) e{j} <= 1'b0; else e{j} <= {v[-2]};")
    for k in range(N_TAPS):
        p(f"reg [{W-1}:0] s{k}, k{k};")
    for k in range(N_TAPS):
        rows = g.bw_rows(f"c{k}", "x_data")
        for i, layers in enumerate(r["sched"]):
            rows = g.cut(g.reduce(rows, layers), f"p{i + 1}c{k}")
        if r["pcpa"]:
            assert len(rows) == 2, f"{name}: pcpa needs sched to leave two rows, it leaves {len(rows)}"
            prod = g.split_add(rows[0], rows[1], r["pcpa"], last_reg=True, tag=f"pa{k}s")
            rows = [prod]
        if k < N_TAPS - 1:                      # MAC-REC-001: cell 5's upstream is zero
            rows += [f"s{k+1}", f"k{k+1}"]
        if len(rows) == 1:                      # cell 5 with a resolved product
            rows = [rows[0], f"{W}'d0"]
        rows = g.reduce(rows, None)
        assert len(rows) == 2
        if ne:
            es, ek = (f"e{k}", f"e{k}") if ne == N_TAPS else (f"e{2*k}", f"e{2*k+1}")
            p(f"always @(posedge clk) if (rst) s{k} <= 0; else if ({es}) s{k} <= {rows[0]};")
            p(f"always @(posedge clk) if (rst) k{k} <= 0; else if ({ek}) k{k} <= {rows[1]};")
        else:
            p(f"always @(posedge clk) if (rst) begin s{k} <= 0; k{k} <= 0; end"
              f" else if ({v[-1]}) begin s{k} <= {rows[0]}; k{k} <= {rows[1]}; end")
    yv = g.vreg(v[-1])                          # the cycle after the state moved
    for _ in range(r["ostg"] - 1):
        yv = g.vreg(yv)
    y18 = g.split_add("s0", "k0", r["ostg"], last_reg=False, tag="oa")
    y18 = g.dreg(W, y18, "yq")                  # the output register
    yv = g.vreg(yv)
    p(f"assign y_valid = {yv};")
    p(f"assign y_data = {{{{{RESULT_W - W}{{{y18}[{W-1}]}}}}, {y18}}};")   # IO-RES-001, D-0004
    p("endmodule")
    return "\n".join(g.out) + "\n"


def info(name: str) -> str:
    r = ROUTES[name]
    return (f"latency={latency(r)} mask=0 sched={','.join(map(str, r['sched'])) or '-'} "
            f"pcpa={r['pcpa']} ostg={r['ostg']} rst={r['rst']} ecopy={r.get('ecopy', 0)} reflat={REF_LATENCY}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--routes"]:
        print("\n".join(ROUTES))
    elif len(args) == 2 and args[0] == "--info" and args[1] in ROUTES:
        print(info(args[1]))
    elif len(args) == 1 and args[0] in ROUTES:
        sys.stdout.write(emit(args[0]))
    else:
        raise SystemExit(f"usage: gen.py <route> | --info <route> | --routes   (routes: {' '.join(ROUTES)})")
