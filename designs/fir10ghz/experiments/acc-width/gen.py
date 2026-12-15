#!/usr/bin/env python3
"""fir6_top's RTL at accumulator width W = 32, derived from `hw/` (TODO #212).

    gen.py --out <dir>        # write <dir>/mac_cell.py and <dir>/fir6_top.py at W = 32
    gen.py --check            # only check that every substitution still applies

PRM-ACCW-001's explore point. pyCircuit's capture admits only literal constants,
so `hw/` spells W = 18 out in its bit fields — the pair's halves, the Booth
constant, the output adder's packed stage registers — and no single constant
moves it. This script makes the W = 32 copy by exact text substitutions on the
design's own two files, each of which must match once: if `hw/` changes under
it, it stops instead of emitting something half-converted.

What changes, and nothing else:

  mac_cell.py   ACC_W 18 -> 32; the pair's halves LO_W = HI_W = 16 and the
                slices of `s_next`/`k_next` that load them; BOOTH_CONST
                -(2^8 + 2^10 + 2^12 + 2^14) mod 2^32 = 4294945536.
  fir6_top.py   the conditional-sum adder over six chunks of 6/5/5/5/5/6 bits
                instead of six of 3 — the same chunk count, the same three
                select levels' cut (2, 2, 1) and so the same latency
                (FIR-LAT-001's 16) — and `y_data` is `y_q` itself: at W = 32
                there is no sign extension, so the three sign copies go.

Every register of the cell's tree (the five Booth rows, the 3:2 stages, stage A
and the pair) is ACC_W wide and so widens with it; the coefficient, sample and
valid registers do not. That is the cost PRM-ACCW-001 says W = 32 buys nothing
for, and the run is what measures it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HW = Path(__file__).resolve().parents[2] / "hw"

MAC_CELL = [
    ("ACC_W = 18          # PRM-ACCW-001: W, the minimum (ACC_W_MIN)",
     "ACC_W = 32          # PRM-ACCW-001: W, the explore point (experiments/acc-width)"),
    ("LO_W = 9            # D-0031", "LO_W = 16           # D-0031"),
    ("HI_W = 9            # ...", "HI_W = 16           # ..."),
    ("BOOTH_CONST = 240384", "BOOTH_CONST = 4294945536"),
    ("s_lo = s_next[0:9]", "s_lo = s_next[0:16]"),
    ("s_hi = s_next[9:18]", "s_hi = s_next[16:32]"),
    ("k_lo = k_next[0:9]", "k_lo = k_next[0:16]"),
    ("k_hi = k_next[9:18]", "k_hi = k_next[16:32]"),
]

# The adder at W = 32. Chunks low first: lo 0-5, m1 6-10, m2 11-15, m3 16-20,
# m4 21-25, h 26-31. Packed stage registers, low first:
#   oa  [67]: lo 0-5, c 6, m1 (two candidates of 6) 7-18, m2 19-30, m3 31-42,
#             m4 43-54, h (two of 6) 55-66;
#   oc0 [53]: lo 0-15, c 16, m3 17-28, m4 29-40, h 41-52;
#   oc1 [39]: lo 0-25, c 26, h 27-38.
TOP = [
    ('''def plus_one4(a: ac.bits[4], b: ac.bits[4]) -> ac.bits[4]:''',
     '''def plus_one6(a: ac.bits[6], b: ac.bits[6]) -> ac.bits[6]:
    """a + b + 1 over 6 bits, the 1 as carry-in (W = 32's chunks, acc-width)."""
    one: ac.u1 = 1
    total = ac.concat(a, one) + ac.concat(b, one)
    return total[1:7]


def plus_one4(a: ac.bits[4], b: ac.bits[4]) -> ac.bits[4]:'''),
    ('''def resolve(c: ac.u1, lo: ac.bits[15], h0: ac.bits[3], h1: ac.bits[3]) -> ac.bits[ACC_W]:''',
     '''def resolve(c: ac.u1, lo: ac.bits[26], h0: ac.bits[6], h1: ac.bits[6]) -> ac.bits[ACC_W]:'''),
    ("    oa: ac.bits[42]  # no initializer", "    oa: ac.bits[67]  # no initializer"),
    ("    oc0: ac.bits[32]  # no initializer", "    oc0: ac.bits[53]  # no initializer"),
    ("    oc1: ac.bits[22]  # no initializer", "    oc1: ac.bits[39]  # no initializer"),
    ('''        m3 = oc0[14:18] if oc0[9:10] else oc0[10:14]
        m4 = oc0[22:26] if m3[3:4] else oc0[18:22]
        oc1 = ac.concat(oc0[26:32], m4[3:4], m4[0:3], m3[0:3], oc0[0:9])
        m1 = oa[8:12] if oa[3:4] else oa[4:8]
        m2 = oa[16:20] if m1[3:4] else oa[12:16]
        oc0 = ac.concat(oa[36:42], oa[20:36], m2[3:4], m2[0:3], m1[0:3], oa[0:3])
        s_lo: ac.bits[4] = s0[0:3]
        k_lo: ac.bits[4] = k0[0:3]
        low = s_lo + k_lo
        s_m1: ac.bits[4] = s0[3:6]
        k_m1: ac.bits[4] = k0[3:6]
        s_m2: ac.bits[4] = s0[6:9]
        k_m2: ac.bits[4] = k0[6:9]
        s_m3: ac.bits[4] = s0[9:12]
        k_m3: ac.bits[4] = k0[9:12]
        s_m4: ac.bits[4] = s0[12:15]
        k_m4: ac.bits[4] = k0[12:15]
        s_h = s0[15:18]
        k_h = k0[15:18]
        oa = ac.concat(plus_one3(s_h, k_h), s_h + k_h,
                       plus_one4(s_m4, k_m4), s_m4 + k_m4,
                       plus_one4(s_m3, k_m3), s_m3 + k_m3,
                       plus_one4(s_m2, k_m2), s_m2 + k_m2,
                       plus_one4(s_m1, k_m1), s_m1 + k_m1,
                       low[3:4], low[0:3])''',
     '''        m3 = oc0[23:29] if oc0[16:17] else oc0[17:23]
        m4 = oc0[35:41] if m3[5:6] else oc0[29:35]
        oc1 = ac.concat(oc0[41:53], m4[5:6], m4[0:5], m3[0:5], oc0[0:16])
        m1 = oa[13:19] if oa[6:7] else oa[7:13]
        m2 = oa[25:31] if m1[5:6] else oa[19:25]
        oc0 = ac.concat(oa[55:67], oa[31:55], m2[5:6], m2[0:5], m1[0:5], oa[0:6])
        s_lo: ac.bits[7] = s0[0:6]
        k_lo: ac.bits[7] = k0[0:6]
        low = s_lo + k_lo
        s_m1: ac.bits[6] = s0[6:11]
        k_m1: ac.bits[6] = k0[6:11]
        s_m2: ac.bits[6] = s0[11:16]
        k_m2: ac.bits[6] = k0[11:16]
        s_m3: ac.bits[6] = s0[16:21]
        k_m3: ac.bits[6] = k0[16:21]
        s_m4: ac.bits[6] = s0[21:26]
        k_m4: ac.bits[6] = k0[21:26]
        s_h = s0[26:32]
        k_h = k0[26:32]
        oa = ac.concat(plus_one6(s_h, k_h), s_h + k_h,
                       plus_one6(s_m4, k_m4), s_m4 + k_m4,
                       plus_one6(s_m3, k_m3), s_m3 + k_m3,
                       plus_one6(s_m2, k_m2), s_m2 + k_m2,
                       plus_one6(s_m1, k_m1), s_m1 + k_m1,
                       low[6:7], low[0:6])'''),
    ("    total = resolve(oc1[15:16], oc1[0:15], oc1[16:19], oc1[19:22])",
     "    total = resolve(oc1[26:27], oc1[0:26], oc1[27:33], oc1[33:39])"),
    ('''    sign = total[17:18]
    ysign0 = BitReg(sign)
    ysign1 = BitReg(sign)
    ysign2 = BitReg(sign)
    y_data = ac.concat(ysign2, ysign2, ysign2, ysign2,
                       ysign1, ysign1, ysign1, ysign1, ysign1,
                       ysign0, ysign0, ysign0, ysign0, ysign0, y_q)''',
     '''    y_data = y_q            # W = 32: no sign extension (acc-width)'''),
]


def convert(text: str, subs: list[tuple[str, str]], name: str) -> str:
    for old, new in subs:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"gen.py: {name}: expected one match, found {n}:\n{old.splitlines()[0]}")
        text = text.replace(old, new)
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, help="directory to write the W = 32 files into")
    ap.add_argument("--check", action="store_true", help="only check the substitutions apply")
    args = ap.parse_args()
    files = {
        "mac_cell.py": convert((HW / "mac_cell.py").read_text(), MAC_CELL, "mac_cell.py"),
        "fir6_top.py": convert((HW / "fir6_top.py").read_text(), TOP, "fir6_top.py"),
    }
    if args.check or args.out is None:
        print("gen.py: every substitution applies to", HW)
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (args.out / name).write_text(text)
    print(f"gen.py: W = 32 written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
