#!/usr/bin/env python3
"""Hand-written RTL for the pipelining routes to a 250 ps period (TODO #124a).

    gen.py <route>          > <route>.v     the probe, a drop-in fir6_top
    gen.py --info <route>                   latency=<L> mask=<M> form=<t|d> ...
    gen.py --routes                         every route name, one per line

Every probe is a `fir6_top` with the eight ports of IO-SIG-001, the same
coefficient chain (IO-COEF-001), the same synchronous reset to zero
(ARCH-RESET-001) and the same arithmetic as the emitted RTL — exact over the
integers, carried in carry-save form, modulo 2^W where FIR-RANGE-001 proves
the value fits (D-0014). What differs is WHERE the registers are, and so the
latency `L`: `y_valid` is `x_valid` delayed `L` cycles and `y_data` is the
emitted RTL's `y_data` delayed `L-1` cycles, which `tb.v` checks cycle by cycle.
The pipeline free-runs with a valid bit beside the data; the chain's state
still changes exactly once per accepted sample, on the delayed valid — the
reading TODO #124 gives of FIR-ADV-001 under a latency other than one.

A route is a set of five orthogonal choices over one generator:

    form    t  transposed, the chain of D-0001 — six cells, partial sums
               travelling cell 5 -> cell 0, one broadcast net (the design as it is)
            d  direct — a tap delay line in place of the broadcast net, six
               products in parallel into ONE compressor tree, no recurrence
    sched   the compressor tree in stages: a list of 3:2 layer counts, one per
            register cut. Transposed: the cuts are over the product rows only,
            and the upstream pair joins at the LAST stage, so every cell gets
            the same cut (D-0009 (a): uniform, so the recurrence is undisturbed
            and the whole chain costs +len(sched) cycles, not per cell).
            Direct: the first count is per tap, the rest over the global tree.
    ireg    x_data / x_valid / c_in / c_shift registered on arrival       (+1)
    oreg    y_data / y_valid registered on departure                       (+1)
    adder   ripple  the output adder written `s + k`, as the design has it
                    (ORFS maps it to a carry chain of OA21/AO21 cells)
            pfx     an 18-bit Sklansky prefix adder written out as gates,
                    log2(W) levels deep, no cycle

The cell's tree, for the record: 8 Baugh-Wooley rows + 1 constant + the
upstream pair = 11 rows, five 3:2 layers to two. The pair is appended last and
enters at layer 3, so the partial-sum path crosses three layers and the sample
path five. `sched=[2]` cuts after the second layer: 4 product rows registered,
then 4 + 2 -> 2 in three layers. `sched=[2,2]` cuts twice: 4 rows, then 2,
then 2 + 2 -> 2 in two layers.

Probe RTL, not the design's: nothing in the flow reads this file, and
`mac_cell.py` / `fir6_top.py` are untouched. The route that is taken is
written into them by TODO #124c, after #124b has moved the clauses.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hw"))
from fir_params import ACC_W_MIN, COEF_W, N_TAPS, RESULT_W, SAMPLE_W  # noqa: E402

assert (N_TAPS, COEF_W, SAMPLE_W) == (6, 8, 8), "this generator is written for 6 taps of int8"
W = ACC_W_MIN                                       # 18: PRM-ACCW-001's default since D-0014

# name -> (form, sched, ireg, oreg, adder). The table run.sh and the README read.
ROUTES: dict[str, dict] = {
    "cs":   dict(form="t", sched=[],        ireg=0, oreg=0, adder="ripple"),
    "p":    dict(form="t", sched=[],        ireg=0, oreg=0, adder="pfx"),
    "o":    dict(form="t", sched=[],        ireg=0, oreg=1, adder="ripple"),
    "io":   dict(form="t", sched=[],        ireg=1, oreg=1, adder="ripple"),
    "s2":   dict(form="t", sched=[2],       ireg=0, oreg=0, adder="ripple"),
    "s2p":  dict(form="t", sched=[2],       ireg=0, oreg=0, adder="pfx"),
    "s2o":  dict(form="t", sched=[2],       ireg=0, oreg=1, adder="ripple"),
    "s2io": dict(form="t", sched=[2],       ireg=1, oreg=1, adder="ripple"),
    "s3o":  dict(form="t", sched=[2, 2],    ireg=0, oreg=1, adder="ripple"),
    "s3io": dict(form="t", sched=[2, 2],    ireg=1, oreg=1, adder="ripple"),
    "d":    dict(form="d", sched=[2, 3, 2, 2], ireg=0, oreg=1, adder="ripple"),
    "dp":   dict(form="d", sched=[2, 3, 2, 2], ireg=0, oreg=1, adder="pfx"),
}

# Samples whose result the bench must NOT compare after a coefficient shift,
# direct form only. The transposed chain keeps old-coefficient products in the
# partial sums already in flight, so after a shift the next five results mix
# old and new coefficients; the direct form applies the new coefficients to the
# whole history at once. Equal again from the sixth sample on. This is a
# behavioural difference of the direct form (IO-COEF-002/003 would move with
# it), and the bench masks exactly those five results so the arithmetic under
# them is still checked.
DIRECT_MASK = N_TAPS - 1


def latency(route: dict) -> int:
    if route["form"] == "t":
        return route["ireg"] + len(route["sched"]) + 1 + route["oreg"]
    # direct: the tap line is one register, each tree stage one more; a ripple
    # adder takes a stage of its own before the output register, a prefix adder
    # shares the last tree stage with it
    return 1 + len(route["sched"]) + (1 if route["adder"] == "ripple" else 0)


class Gen:
    def __init__(self) -> None:
        self.out: list[str] = []
        self.n = 0

    def p(self, s: str) -> None:
        self.out.append(s)

    def wire(self, width: int, expr: str) -> str:
        self.n += 1
        self.p(f"wire [{width-1}:0] t{self.n} = {expr};")
        return f"t{self.n}"

    def dreg(self, width: int, expr: str) -> str:
        """A data register: no reset, no enable, the cheapest flop there is.
        Everything it holds is consumed only under a valid bit that IS reset."""
        self.n += 1
        self.p(f"reg [{width-1}:0] q{self.n}; always @(posedge clk) q{self.n} <= {expr};")
        return f"q{self.n}"

    def vreg(self, src: str) -> str:
        """A valid bit: reset low, so nothing in flight survives a reset."""
        self.n += 1
        self.p(f"reg v{self.n}; always @(posedge clk) if (rst) v{self.n} <= 1'b0; else v{self.n} <= {src};")
        return f"v{self.n}"

    # ── arithmetic ───────────────────────────────────────────────────
    @staticmethod
    def bit_at(width: int, bit: str, pos: int) -> str:
        # Concatenation, not `{W{1'b0}} | bit`: in a W-bit context Verilog widens a
        # 1-bit operand BEFORE applying `~`, which turns ~x into W-1 ones on top.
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

    def cut(self, rows: list[str]) -> list[str]:
        return [self.dreg(W, r) for r in rows]

    def add(self, a: str, b: str, kind: str) -> str:
        if kind == "ripple":
            return self.wire(W, f"{a} + {b}")
        # Sklansky: generate/propagate, log2(W) prefix levels, carry-in zero
        g = [self.wire(1, f"{a}[{i}] & {b}[{i}]") for i in range(W)]
        pp = [self.wire(1, f"{a}[{i}] ^ {b}[{i}]") for i in range(W)]
        p0 = list(pp)
        span = 1
        while span < W:
            for i in range(W):
                if i & span:
                    j = (i & ~(span - 1)) - 1          # the block ending just below i's block
                    g[i] = self.wire(1, f"{g[i]} | ({pp[i]} & {g[j]})")
                    pp[i] = self.wire(1, f"{pp[i]} & {pp[j]}")
            span <<= 1
        bits = [p0[0]] + [self.wire(1, f"{p0[i]} ^ {g[i-1]}") for i in range(1, W)]
        return self.wire(W, "{" + ", ".join(reversed(bits)) + "}")


def emit(name: str) -> str:
    r = ROUTES[name]
    g = Gen()
    p = g.p
    L = latency(r)
    p(f"// fir6_top, probe `{name}` — designs/fir10ghz/experiments/pipeline-routes/gen.py")
    p(f"// form={r['form']} sched={r['sched']} ireg={r['ireg']} oreg={r['oreg']} "
      f"adder={r['adder']} latency={L}")
    p("module fir6_top(input clk, input rst, input x_valid, input [7:0] x_data,")
    p(f"                input c_shift, input [7:0] c_in, output y_valid, output [{RESULT_W-1}:0] y_data);")

    # ── the input side ───────────────────────────────────────────────
    if r["ireg"]:
        xv = g.vreg("x_valid")
        xd = g.dreg(SAMPLE_W, "x_data")
        cs = g.vreg("c_shift")
        ci = g.dreg(COEF_W, "c_in")
    else:
        xv, xd, cs, ci = "x_valid", "x_data", "c_shift", "c_in"

    # ── the coefficient chain, IO-COEF-001: c[5] <- c_in, c[k] <- c[k+1] ──
    for k in range(N_TAPS):
        src = ci if k == N_TAPS - 1 else f"c{k+1}"
        p(f"reg [7:0] c{k}; always @(posedge clk) if (rst) c{k} <= 8'd0; else if ({cs}) c{k} <= {src};")

    if r["form"] == "t":
        # valid pipeline: v[0] is the (possibly registered) x_valid, one more
        # per cut; the state updates on the last one
        v = [xv]
        for _ in r["sched"]:
            v.append(g.vreg(v[-1]))
        for k in range(N_TAPS):
            p(f"reg [{W-1}:0] s{k}, k{k};")
        for k in range(N_TAPS):
            rows = g.bw_rows(f"c{k}", xd)
            for layers in r["sched"]:
                rows = g.cut(g.reduce(rows, layers))
            if k < N_TAPS - 1:                      # MAC-REC-001: cell 5's upstream is zero
                rows += [f"s{k+1}", f"k{k+1}"]
            rows = g.reduce(rows, None)
            assert len(rows) == 2
            p(f"always @(posedge clk) if (rst) begin s{k} <= 0; k{k} <= 0; end"
              f" else if ({v[-1]}) begin s{k} <= {rows[0]}; k{k} <= {rows[1]}; end")
        y18 = g.add("s0", "k0", r["adder"])
        yv = g.vreg(v[-1])                          # the cycle after the state moved
        if r["oreg"]:
            y18 = g.dreg(W, y18)
            yv = g.vreg(yv)
    else:
        # the tap line: x0 is the sample just accepted, x5 the one five samples
        # back; advances only on x_valid, so idle cycles leave it alone
        # (FIR-ADV-001), and resets to zero history (FIR-RESET-001)
        for k in range(N_TAPS):
            src = xd if k == 0 else f"x{k-1}"
            p(f"reg [7:0] x{k}; always @(posedge clk) if (rst) x{k} <= 8'd0; else if ({xv}) x{k} <= {src};")
        v = [g.vreg(xv)]                            # the sample is in the line
        per_tap, *glob = r["sched"]
        rows = []
        for k in range(N_TAPS):
            rows += g.reduce(g.bw_rows(f"c{k}", f"x{k}"), per_tap)
        rows = g.cut(rows)
        v.append(g.vreg(v[-1]))
        for i, layers in enumerate(glob):
            last = i == len(glob) - 1
            rows = g.reduce(rows, layers)
            if last:
                assert len(rows) == 2, f"{name}: the schedule leaves {len(rows)} rows"
                if r["adder"] == "pfx":
                    break                            # the adder shares this stage
            rows = g.cut(rows)
            v.append(g.vreg(v[-1]))
        y18 = g.dreg(W, g.add(rows[0], rows[1], r["adder"]))
        yv = g.vreg(v[-1])
    p(f"assign y_valid = {yv};")
    p(f"assign y_data = {{{{{RESULT_W - W}{{{y18}[{W-1}]}}}}, {y18}}};")   # IO-RES-001, D-0004
    p("endmodule")
    return "\n".join(g.out) + "\n"


def info(name: str) -> str:
    r = ROUTES[name]
    mask = DIRECT_MASK if r["form"] == "d" else 0
    return (f"latency={latency(r)} mask={mask} form={r['form']} sched={','.join(map(str, r['sched'])) or '-'} "
            f"ireg={r['ireg']} oreg={r['oreg']} adder={r['adder']}")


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
