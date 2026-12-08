#!/usr/bin/env python3
"""Where a group's global-route overflow sits, by floorplan region (TODO #148e, D-0012).

Reads one `congestion-*.rpt` that global route writes (its markers carry
`overflow:N` and a gcell bbox) and sums the overflow over the regions of the
group floorplan in `config.mk`: the left strip, the channels between tile
columns and between tile rows, the central channel, the margins, and the area
over the tiles (where only M8-M9 are free). It also prints the overflow on a
100 um grid and the worst gcell.

The report stops at 20 000 markers, so on a congested run the totals are a
floor and the per-region shares are what to read. D-0012 rests on this view:
the inter-tile channels held ~4 % of job 6544366's overflow.

    congestion-regions.py congestion-25.rpt [--tile 319.4 319.4] [--chan 90] ...
"""
import argparse
import collections
import re
import sys

MARKER = re.compile(
    r"violation type: (\w+) congestion.*?overflow:(\d+)\s*\n\s*"
    r"bbox = \(([\d.]+), ([\d.]+)\)", re.S)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report")
    ap.add_argument("--tile", nargs=2, type=float, default=(319.4, 319.4),
                    metavar=("W", "H"), help="tile macro size, um (mp_tile.lef SIZE)")
    # config.mk's MP_* (D-0011's values by default)
    ap.add_argument("--left", type=float, default=120)
    ap.add_argument("--chan", type=float, default=90)
    ap.add_argument("--center", type=float, default=200)
    ap.add_argument("--edge", type=float, default=10)
    ap.add_argument("--io", type=float, default=80)
    ap.add_argument("--bin", type=float, default=100, help="heat-map bin, um")
    a = ap.parse_args()

    tw, th = a.tile
    xs = [a.left + c * (tw + a.chan) for c in range(4)]
    ys = [a.edge, a.edge + th + a.chan,
          a.edge + 2 * th + a.chan + a.center,
          a.edge + 3 * th + 2 * a.chan + a.center]
    die_w = a.left + 4 * tw + 3 * a.chan + a.io
    die_h = a.edge + 4 * th + 2 * a.chan + a.center + a.io

    def region(x, y):
        if x < a.left:
            return "left strip"
        if x >= xs[3] + tw:
            return "right I/O margin"
        if y >= ys[3] + th:
            return "top I/O margin"
        if y < a.edge:
            return "bottom margin"
        in_x = any(b <= x < b + tw for b in xs)
        in_y = any(b <= y < b + th for b in ys)
        if in_x and in_y:
            return "over the tiles (M8-M9)"
        if ys[1] + th <= y < ys[2]:
            return "central channel"
        if not in_x and not in_y:
            return "channel crossings"
        return "channels between columns" if not in_x else "channels between rows"

    markers = [(d, int(o), float(x), float(y))
               for d, o, x, y in MARKER.findall(open(a.report).read())]
    if not markers:
        sys.exit(f"{a.report}: no congestion markers")
    total = sum(o for _, o, _, _ in markers)
    by = collections.defaultdict(lambda: [0, 0, 0, 0])  # markers, overflow, H, V
    heat = collections.Counter()
    for d, o, x, y in markers:
        r = by[region(x, y)]
        r[0] += 1
        r[1] += o
        r[2 if d == "Horizontal" else 3] += o
        heat[(int(x // a.bin), int(y // a.bin))] += o

    print(f"{a.report}: {len(markers)} markers, overflow {total}, "
          f"worst gcell {max(o for _, o, _, _ in markers)}; die {die_w:.1f} x {die_h:.1f} um")
    print(f"  {'region':28s} {'markers':>8s} {'overflow':>9s} {'share':>6s} {'H':>7s} {'V':>7s}")
    for name, (n, o, h, v) in sorted(by.items(), key=lambda kv: -kv[1][1]):
        print(f"  {name:28s} {n:8d} {o:9d} {100 * o / total:5.1f}% {h:7d} {v:7d}")
    nx, ny = int(die_w // a.bin) + 1, int(die_h // a.bin) + 1
    print(f"overflow per {a.bin:g} um bin, y up:")
    for j in range(ny - 1, -1, -1):
        cells = " ".join(f"{heat[(i, j)]:5d}" if heat[(i, j)] else "    ." for i in range(nx))
        print(f"{j * a.bin:6.0f} {cells}")


if __name__ == "__main__":
    main()
