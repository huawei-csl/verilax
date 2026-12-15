#!/usr/bin/env python3
"""Say where a density probe's global-route overflow lies (TODO #141f).

Reads the two files probe-grt.tcl writes (the overflow binned from GRT's gcell
grid, and every block's bounding box) and prints one row per region of the
group's floorplan (pnr/group/config.mk, CON-FLOOR-001):

  tiles      over one of the sixteen tile macros
  sram       over the RO cache's SRAM
  left       the strip on the left edge (MP_LEFT) for the AXI tree, RO cache, DMA
  io         the margins on the right and top edges (MP_IO) where remote ports leave
  channels   everything else: the channels between tiles, the central area,
             the bottom margin

A bin is counted where its centre lies. With --tsv it appends one summary row
(the probe's name, its total and the shares) to a table, header first if new.

    probe-summary.py REPORTS_DIR [--name pd500] [--left 120] [--io 80] [--tsv FILE]
"""
import argparse
import csv
import os
import sys
from collections import defaultdict

REGIONS = ("tiles", "sram", "left", "io", "channels")


def read_tsv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("reports")
    ap.add_argument("--name", default="")
    ap.add_argument("--left", type=float, default=float(os.environ.get("MP_LEFT", 120)))
    ap.add_argument("--io", type=float, default=float(os.environ.get("MP_IO", 80)))
    ap.add_argument("--tsv")
    ap.add_argument("--top", type=int, default=10, help="hottest bins to list")
    a = ap.parse_args()

    bins = read_tsv(os.path.join(a.reports, "probe-grt-gcells.tsv"))
    macros = read_tsv(os.path.join(a.reports, "probe-grt-macros.tsv"))
    die = next(m for m in macros if m["inst"] == "DIE")
    W, H = float(die["x1_um"]), float(die["y1_um"])
    boxes = [(m["inst"], m["master"], *(float(m[k]) for k in ("x0_um", "y0_um", "x1_um", "y1_um")))
             for m in macros if m["inst"] != "DIE"]

    def region(x, y):
        for inst, master, x0, y0, x1, y1 in boxes:
            if x0 <= x < x1 and y0 <= y < y1:
                return ("tiles", inst) if "tile" in master else ("sram", inst)
        if x < a.left:
            return ("left", None)
        if x >= W - a.io or y >= H - a.io:
            return ("io", None)
        return ("channels", None)

    tot = {"h": 0.0, "v": 0.0}
    cap = {"h": 0.0, "v": 0.0}
    use = {"h": 0.0, "v": 0.0}
    by_region = defaultdict(lambda: {"h": 0.0, "v": 0.0, "cap": 0.0, "use": 0.0})
    by_tile = defaultdict(float)
    per_bin = defaultdict(float)
    for b in bins:
        x0, y0, s = float(b["x0_um"]), float(b["y0_um"]), float(b["bin_um"])
        d, o = b["dir"], float(b["overflow"])
        r, inst = region(x0 + s / 2, y0 + s / 2)
        tot[d] += o
        cap[d] += float(b["capacity"])
        use[d] += float(b["usage"])
        by_region[r][d] += o
        by_region[r]["cap"] += float(b["capacity"])
        by_region[r]["use"] += float(b["usage"])
        if inst and r == "tiles":
            by_tile[inst] += o
        per_bin[(x0, y0, s)] += o

    total = tot["h"] + tot["v"]
    print(f"probe {a.name or a.reports}: overflow {total:.0f} "
          f"(horizontal {tot['h']:.0f}, vertical {tot['v']:.0f}); "
          f"usage {100 * (use['h'] + use['v']) / max(cap['h'] + cap['v'], 1):.1f} % of capacity")
    print(f"{'region':<10} {'overflow':>10} {'share':>7} {'horiz':>9} {'vert':>9} {'usage':>7}")
    for r in REGIONS:
        g = by_region[r]
        o = g["h"] + g["v"]
        print(f"{r:<10} {o:>10.0f} {100 * o / max(total, 1):>6.1f}% {g['h']:>9.0f} {g['v']:>9.0f} "
              f"{100 * g['use'] / max(g['cap'], 1):>6.1f}%")
    if by_tile:
        worst = sorted(by_tile.items(), key=lambda kv: -kv[1])[:4]
        print("worst tiles: " + ", ".join(f"{k} {v:.0f}" for k, v in worst))
    print(f"hottest {a.top} bins (x0, y0 um: overflow):")
    for (x0, y0, s), o in sorted(per_bin.items(), key=lambda kv: -kv[1])[:a.top]:
        print(f"  {x0:7.1f} {y0:7.1f}  {o:8.0f}  {region(x0 + s / 2, y0 + s / 2)[0]}")

    if a.tsv:
        new = not os.path.exists(a.tsv) or os.path.getsize(a.tsv) == 0
        with open(a.tsv, "a") as f:
            if new:
                f.write("probe\toverflow\thoriz\tvert\t" + "\t".join(f"{r}_pct" for r in REGIONS) + "\n")
            shares = [100 * (by_region[r]["h"] + by_region[r]["v"]) / max(total, 1) for r in REGIONS]
            f.write(f"{a.name}\t{total:.0f}\t{tot['h']:.0f}\t{tot['v']:.0f}\t"
                    + "\t".join(f"{s:.1f}" for s in shares) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
