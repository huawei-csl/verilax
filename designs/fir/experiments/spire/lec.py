#!/usr/bin/env python3
"""Sequential equivalence of a Spire `fir6_top` against the pyCircuit one (TODO #158b).

    lec.py <variant> <spire.v> <pycircuit.v> <pycircuit-include-dir> <out-dir>

Prints one line, `<variant>\\t<verdict>\\t<method>\\t<seconds>`, and leaves the
yosys scripts, logs and AIGs in <out-dir> so a verdict is reproducible by hand.
Verdicts: PROVEN, FAILED (a counterexample), UNDECIDED, ERROR.

**Why sequential.** Combinational LEC (`hdl/scripts/lec.sh`) needs the two
sides' registers to correspond one to one, and only `cs` has that. The plain
cells keep different state from pyCircuit's: one 16-bit product where it keeps
four 18-bit rows, one 18-bit accumulator where it keeps a (sum, carry) pair.
So the question is the one `lec.sh`'s SEC fallback asks (TODO #69): the two
machines, both from their reset state — every register zero, on both sides,
because both clear every register in one `rst` cycle — produce the same
`y_valid` and `y_data` in every cycle, for every input sequence.

**cs** — `miter -equiv` of the two flattened designs, AIGER out, ABC `dprove`.
The registers do correspond, so ABC's signal correspondence finds the
invariant on its own; it proves in well under a second.

**plain, arith, abc** — `dprove` comes back UNDECIDED (measured: 60 s per
frame, frame 6), because the invariant that makes the two equal is
arithmetic, not a register correspondence:

    for every cell k:  p0[k] + p1[k] + p2[k] + p3[k] == sext18(p[k])   (mod 2^18)
                       s[k] + k[k]                    == a[k]          (mod 2^18)
    and                c[k], v1, v2, y_valid, y_q     equal

So this states it. Both designs are flattened without optimisation (so the
register names survive), their registers are renamed and exposed as ports, a
wrapper asserts the invariant together with output equality, and ABC proves
the strengthened property by induction: `bmc3 -F 2` for the base (it holds in
the all-zero reset state) and `ind -F 2` for the step (if it holds in one
cycle, it holds in the next, for any state and input). Output equality is part
of the property, so a proof of it is a proof of equivalence. Measured on
`plain`: the step proves in ~110 s.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

TAPS = 6
W = 18
SEQ = ("plain", "arith", "abc")
STRUCT = ("cs",)

YOSYS = os.environ.get("YOSYS_EXE", "yosys")
ABC = os.environ.get("ABC_EXE") or str(Path(YOSYS).with_name("yosys-abc"))
if not Path(ABC).exists():
    ABC = "yosys-abc"
TIMEOUT = int(os.environ.get("LEC_TIMEOUT", "3600"))

WRAP_RESET = """\
// after-reset SEC wrapper, as hdl/scripts/lec.sh writes it (TODO #69)
module sec_top(input clk, input rst, output bad);
  wire trig;
  reg first = 1'b1;
  always @(posedge clk) first <= 1'b0;
  miter u_miter (.in_clk(clk), .in_rst(rst | first), .trigger(trig));
  assign bad = trig & ~first;
endmodule
"""

# Registers by role, gold (pyCircuit, flattened without opt) and gate (Spire).
GOLD_TOP = {"yq": "core.dut.pyc_instance_y_q.q", "v1": "core.dut.pyc_instance_v1.q",
            "v2": "core.dut.pyc_instance_v2.q"}
GOLD_CELL = {"r0": "p0", "r1": "p1", "r2": "p2", "r3": "p3",
             "s": "acc_s", "k": "acc_k", "c": "coef"}
GATE_TOP = {"yq": "y_q", "v1": "v1", "v2": "v2"}
GATE_CELL = {"p": "p{k}", "a": "a{k}", "c": "c{k}"}


def run(cmd, log: Path, cwd: Path) -> int:
    with open(log, "w") as f:
        try:
            return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=cwd,
                                  timeout=TIMEOUT).returncode
        except subprocess.TimeoutExpired:
            return 124


def struct_sec(out: Path, spire: Path, gold: Path, inc: str) -> tuple[str, str]:
    (out / "sec_wrap.v").write_text(WRAP_RESET)
    aig = out / "sec.aig"
    (out / "sec.ys").write_text(f"""\
read_verilog -sv -I {inc} {gold}
prep -top fir6_top -flatten
rename fir6_top gold
design -stash gold
read_verilog -sv {spire}
prep -top fir6_top -flatten
rename fir6_top gate
design -stash gate
design -copy-from gold -as gold gold
design -copy-from gate -as gate gate
miter -equiv -flatten gold gate miter
read_verilog {out / 'sec_wrap.v'}
hierarchy -top sec_top
proc
flatten
async2sync
dffunmap
techmap
opt_expr
opt_clean
setundef -undriven -anyseq
aigmap
write_aiger {aig}
""")
    if run([YOSYS, "-q", "-s", "sec.ys"], out / "sec.yosys.log", out) != 0:
        return "ERROR", "sec (yosys)"
    run([ABC, "-c", f"read_aiger {aig.name}; zero; strash; print_stats; dprove"], out / "sec.abc.log", out)
    text = (out / "sec.abc.log").read_text()
    if "Networks are equivalent" in text:
        return "PROVEN", "sec-dprove"
    if "Networks are not equivalent" in text:
        return "FAILED", "sec-dprove"
    return "UNDECIDED", "sec-dprove"


def invariant_wrapper() -> str:
    L = ["// the strengthened property: the invariant AND the outputs equal — lec.py writes this",
         "module inv_top(input clk, input rst, input x_valid, input [7:0] x_data,",
         "               input c_shift, input [7:0] c_in, output bad);",
         "  wire gv, tv; wire [31:0] gy, ty;",
         f"  wire [{W-1}:0] g_yq, t_yq; wire g_v1, t_v1, g_v2, t_v2;"]
    gconn, tconn, terms = [], [], ["(gv != tv)", "(gy != ty)", "(g_yq != t_yq)",
                                    "(g_v1 != t_v1)", "(g_v2 != t_v2)"]
    for k in range(TAPS):
        L.append(f"  wire [{W-1}:0] g_r0_{k}, g_r1_{k}, g_r2_{k}, g_r3_{k}, g_s_{k}, g_k_{k}, t_a_{k};")
        L.append(f"  wire [7:0] g_c_{k}, t_c_{k}; wire [15:0] t_p_{k};")
        gconn += [f".g_{r}_{k}(g_{r}_{k})" for r in GOLD_CELL]
        tconn += [f".t_{r}_{k}(t_{r}_{k})" for r in GATE_CELL]
        terms += [f"(g_c_{k} != t_c_{k})",
                  f"({W}'(g_r0_{k} + g_r1_{k} + g_r2_{k} + g_r3_{k}) != {{{{2{{t_p_{k}[15]}}}}, t_p_{k}}})",
                  f"({W}'(g_s_{k} + g_k_{k}) != t_a_{k})"]
    io = ".clk(clk), .rst(rst), .x_valid(x_valid), .x_data(x_data), .c_shift(c_shift), .c_in(c_in)"
    top = ".g_yq(g_yq), .g_v1(g_v1), .g_v2(g_v2)"
    L.append(f"  gold g({io}, .y_valid(gv), .y_data(gy), {top}, {', '.join(gconn)});")
    L.append(f"  gate t({io}, .y_valid(tv), .y_data(ty), {top.replace('g_', 't_')}, {', '.join(tconn)});")
    L.append("  assign bad = " + "\n    | ".join(terms) + ";")
    L.append("endmodule")
    return "\n".join(L) + "\n"


def inductive(out: Path, spire: Path, gold: Path, inc: str) -> tuple[str, str]:
    (out / "inv.v").write_text(invariant_wrapper())
    ys = [f"read_verilog -sv -I {inc} {gold}", "hierarchy -top fir6_top", "proc", "flatten", "cd fir6_top"]
    ys += [f"rename {n} g_{r}" for r, n in GOLD_TOP.items()]
    for k in range(TAPS):
        ys += [f"rename core.dut.pyc_instance_cell{k}.pyc_instance_{n}.q g_{r}_{k}" for r, n in GOLD_CELL.items()]
    ys += ["expose w:g_*", "cd ..", "rename fir6_top gold", "design -stash gold",
           f"read_verilog -sv {spire}", "hierarchy -top fir6_top", "proc", "flatten", "cd fir6_top"]
    ys += [f"rename {n} t_{r}" for r, n in GATE_TOP.items()]
    for k in range(TAPS):
        ys += [f"rename {n.format(k=k)} t_{r}_{k}" for r, n in GATE_CELL.items()]
    ys += ["expose w:t_*", "cd ..", "rename fir6_top gate", "design -stash gate",
           "design -copy-from gold -as gold gold", "design -copy-from gate -as gate gate",
           f"read_verilog -sv {out / 'inv.v'}", "hierarchy -top inv_top",
           "proc", "flatten", "async2sync", "dffunmap", "techmap", "opt_expr", "opt_clean",
           "setundef -undriven -anyseq", "aigmap", "write_aiger inv.aig"]
    (out / "inv.ys").write_text("\n".join(ys) + "\n")
    if run([YOSYS, "-q", "-s", "inv.ys"], out / "inv.yosys.log", out) != 0:
        return "ERROR", "invariant (yosys)"
    run([ABC, "-c", "read_aiger inv.aig; zero; strash; print_stats; bmc3 -F 2 -v"], out / "base.abc.log", out)
    base = (out / "base.abc.log").read_text()
    if re.search(r"Output \d+ of miter .* was asserted", base) or "asserted in frame" in base:
        return "FAILED", "invariant base (bmc3 -F 2)"
    if "No output asserted in 2 frames" not in base:
        return "UNDECIDED", "invariant base (bmc3 -F 2)"
    run([ABC, "-c", "read_aiger inv.aig; zero; strash; ind -v -F 2 -C 0"], out / "step.abc.log", out)
    step = (out / "step.abc.log").read_text()
    if "Networks are equivalent" in step:
        return "PROVEN", "invariant induction (bmc3 -F 2 + ind -F 2)"
    return "UNDECIDED", "invariant induction (bmc3 -F 2 + ind -F 2)"


def main() -> int:
    variant, spire, gold, inc, out = sys.argv[1:6]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    if variant in STRUCT:
        verdict, method = struct_sec(out, Path(spire).resolve(), Path(gold).resolve(), inc)
    elif variant in SEQ:
        verdict, method = inductive(out, Path(spire).resolve(), Path(gold).resolve(), inc)
    else:
        raise SystemExit(f"lec.py: no method for variant {variant!r}")
    print(f"{variant}\t{verdict}\t{method}\t{time.monotonic() - t0:.0f}")
    return 0 if verdict == "PROVEN" else 1


if __name__ == "__main__":
    sys.exit(main())
