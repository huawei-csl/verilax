"""The code decoders of hw-spire/codes.py, proven and simulated.

Run under Spire's interpreter (test_codes.py does). For each decoder:

- CoeffToken, TotalZeros, RunBefore: a reference circuit is written straight
  from the clause's table (h264_ndf) — one casez arm per code, every output 0
  where no code starts — and yosys proves the Spire module equal to it for
  every input (`miter -equiv`, `sat -prove`). That is a proof against the
  tree, not a test.
- ExpGolomb and Level: random and structured windows, the Spire simulator
  against the golden model's own functions (Bits.ue, read_level).

    codes_check.py <yosys> <workdir>     exit 1 on any failure
"""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))

import h264_model as M                       # noqa: E402
import h264_ndf as N                         # noqa: E402
import codes                                 # noqa: E402
from spire.simulator import Simulator        # noqa: E402

FAIL = []


def emit(cls, name, out: Path) -> Path:
    path = out / f"{name}.v"
    path.write_text(cls().to_verilog(name=name, with_clock=False, with_reset=False))
    return path


def casez_ref(name, ports, sel_bits, win_w, arms, outs) -> str:
    """A reference module: `arms` are (select expression, code, {out: value})."""
    lines = [f"module {name}({', '.join(ports)});"]
    lines += [f"  input [{win_w - 1}:0] win;"] + [f"  {d};" for d in sel_bits]
    lines += [f"  output reg [{w - 1}:0] {o};" for o, w in outs]
    lines += ["  always @* begin"] + [f"    {o} = 0;" for o, _ in outs]
    for sel, code, vals in arms:
        mask = "1" * len(code) + "0" * (win_w - len(code))
        value = code + "0" * (win_w - len(code))
        assigns = " ".join(f"{o} = {v};" for o, v in vals.items())
        lines.append(f"    if (({sel}) && (win & {win_w}'b{mask}) == {win_w}'b{value}) begin {assigns} end")
    lines += ["  end", "endmodule"]
    return "\n".join(lines) + "\n"


def prove(yosys, dut: Path, ref_text: str, name: str, out: Path):
    ref = out / f"{name}_ref.v"
    ref.write_text(ref_text.replace(f"module {name}(", f"module {name}_ref("))
    ys = (f"read_verilog {dut}\nread_verilog -sv {ref}\nproc\n"
          f"miter -equiv -flatten -make_assert {name}_ref {name} miter\n"
          f"hierarchy -top miter\nflatten\nsat -verify -prove-asserts -show-ports miter\n")
    (out / f"{name}.ys").write_text(ys)
    done = subprocess.run([yosys, "-q", "-s", str(out / f"{name}.ys")], capture_output=True, text=True)
    ok = done.returncode == 0
    print(f"{name}: {'PROVEN equal to the table of its clause' if ok else 'NOT PROVEN'}")
    if not ok:
        FAIL.append(name)
        print(done.stdout[-2000:], done.stderr[-2000:])


def check_tables(yosys, out):
    ct = N.coeff_token()
    arms = []
    for c, col in enumerate(codes.CoeffToken.COLS):
        for code, (t1, tc) in ct[col].items():
            arms.append((f"col == 3'd{c}", code, {"t1": t1, "tc": tc, "length": len(code), "valid": 1}))
    prove(yosys, emit(codes.CoeffToken, "h264_coeff_token", out),
          casez_ref("h264_coeff_token", ["win", "col", "t1", "tc", "length", "valid"], ["input [2:0] col"],
                    16, arms, [("t1", 2), ("tc", 5), ("length", 5), ("valid", 1)]), "h264_coeff_token", out)
    tz = N.total_zeros()
    arms = [(f"tc == 4'd{tc} && dc == 1'b{int(n == 4)}", code, {"value": v, "length": len(code), "valid": 1})
            for (n, tc), table in tz.items() for code, v in table.items()]
    prove(yosys, emit(codes.TotalZeros, "h264_total_zeros", out),
          casez_ref("h264_total_zeros", ["win", "tc", "dc", "value", "length", "valid"],
                    ["input [3:0] tc", "input dc"], 9, arms,
                    [("value", 4), ("length", 4), ("valid", 1)]), "h264_total_zeros", out)
    rb = N.run_before()
    arms = [(f"zeros_left == 4'd{zl}", code, {"value": v, "length": len(code), "valid": 1})
            for zl, table in rb.items() for code, v in table.items()]
    prove(yosys, emit(codes.RunBefore, "h264_run_before", out),
          casez_ref("h264_run_before", ["win", "zeros_left", "value", "length", "valid"],
                    ["input [3:0] zeros_left"], 11, arms,
                    [("value", 4), ("length", 4), ("valid", 1)]), "h264_run_before", out)


def windows(width, rnd, n):
    """Random windows, skewed to leading zeros: every count of them appears."""
    out = []
    for i in range(n):
        z = i % (width + 1)
        v = rnd.getrandbits(width) >> z
        out.append(v | (0 if z >= width else 1 << (width - 1 - z)) if rnd.random() < 0.9 else v)
    return out


def check_expg():
    sim = Simulator(codes.ExpGolomb(), with_reset=False)
    rnd = random.Random(11)
    bad = 0
    for w in windows(64, rnd, 4000):
        sim.set("win", w)
        b = M.Bits(w.to_bytes(8, "big") + b"\xff\x80")
        try:
            want, length, long_ = b.ue(), b.pos, False
        except M.Refused:
            want, length, long_ = None, None, True
        got_long = bool(sim.get("too_long"))
        if got_long != long_ or (not long_ and (sim.get("value"), sim.get("length")) != (want, length)):
            bad += 1
    print(f"h264_expg: 4000 windows against the model's ue(v), {bad} differ")
    if bad:
        FAIL.append("h264_expg")


def check_level():
    sim = Simulator(codes.Level(), with_reset=False)
    rnd = random.Random(12)
    bad = n = 0
    for w in windows(32, rnd, 1200):
        for suffix in range(7):
            for plus2 in (False, True):
                n += 1
                sim.set("win", w); sim.set("suffix", suffix); sim.set("plus2", int(plus2))
                b = M.Bits(w.to_bytes(4, "big") + b"\xff\x80")
                try:
                    want = M.read_level(b, suffix, plus2)
                    length = b.pos
                except M.Refused:
                    want = None
                if want is None:
                    bad += not sim.get("too_long")
                    continue
                lv = sim.get("level")
                lv = lv - (1 << 17) if lv >> 16 else lv
                if sim.get("too_long") or (lv, sim.get("suffix_next"), sim.get("length")) != (want[0], want[1], length):
                    bad += 1
    print(f"h264_level: {n} (window, suffixLength, +2) cases against the model's read_level, {bad} differ")
    if bad:
        FAIL.append("h264_level")


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    check_tables(sys.argv[1], out)
    check_expg()
    check_level()
    sys.exit(1 if FAIL else 0)
