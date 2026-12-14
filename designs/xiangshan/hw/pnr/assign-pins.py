#!/usr/bin/env python3
"""Top-down pin assignment for XSTop's four core blocks (TODO #120o, 2026-12-07).

    designs/xiangshan/hw/pnr/dump-conn.sh                 # -> build/pnr/pins/conn.tsv
    designs/xiangshan/hw/pnr/assign-pins.py               # -> pnr/<Block>/io-pins.tcl,
                                                          #    pnr/XSTop/{block-positions.tcl,die.mk}
    designs/xiangshan/hw/pnr/assign-pins.py --probe-lefs DIR   # also: the current abstracts
                                                          #    with their pins moved

Why. The core blocks were first hardened (`base`) with their pins on all four sides,
packed ~10/um on M4/M5 wherever place_pins put them, many facing away from the block
they connect to. The top's global route then overflowed ~3 M, worst gcell ~700 over,
on those edges: 3.05 M at 60 um channels, 2.54 M at 200 um, 2.66 M at 400 um, so the
channels were not the cause. The pins were the top's question and nobody had asked it.

What. The top floorplan comes first (floorplan() below). Every net between two
facing core blocks gets ONE coordinate, used on both blocks' facing edges, so its
top-level wire runs straight across the channel. A block's other pins (the glue,
the chip ports, clock and reset) are spread over its "glue" edge. The blocks then
take these as fixed pins (IO_CONSTRAINTS, FLOW_VARIANT `facing`): place_pins finds
nothing left to place, and global placement pulls the logic to the pins.

With the current abstracts' pins moved this way (--probe-lefs), the top's grt
(0 extra iterations) dropped from 2.54 M overflow to 129 k, worst gcell 35, and its
wirelength from 27.4 M to 10.5 M um (probe3, 2026-12-07). What was left sat by
the glue blocks (OpenLLC, MemMisc, OpenNCB, OpenNCB_1), which kept their all-sides
pins. Since 2026-12-14 (variant `tied`) their nets to each other are assigned the same
way, within the glue and never between glue and core, so the core blocks' pins stay
as they were: with them, and the glue row moved so that OpenNCB faces OpenLLC, the
top's grt (0 extra iterations) dropped to 13.7 k overflow and 5.67 M um (probe4).

The block origins are on an 8.64 um grid, a common multiple of the rows, the sites
and the M4-M9 pitches, so a pin on a block's track is on the top's track as well.
Re-running this after the blocks are hardened moves their pins: the abstracts
then no longer match. The core positions and the pin files go together.
"""
import argparse, collections, os, re, sys

TRACK = {"M4": (0.012, 0.048), "M5": (0.012, 0.048)}   # offset, pitch: block and top alike
SLOT_TRACKS = 2          # a pin on every 2nd track, as place_pins packs them
GRID = 8.64              # block origins
CORE = ["Frontend", "MemBlock", "Backend", "L2Top"]
GLUE = ["OpenLLC", "MemMisc", "OpenNCB", "OpenNCB_1"]
CORNER = 12.0            # pins stay this far from a block's corners
CHANNEL = 103.68         # between facing core blocks (12 x GRID)
MARGIN = 100.0           # die edge to the nearest block (before the snap)
GLUE_EDGE = {"L2Top": "R", "MemBlock": "T", "Backend": "B", "Frontend": "L",
             # the glue's own "other" edges: OpenLLC toward L2Top and the core, MemMisc
             # toward the die's top edge (its 1433 chip ports), OpenNCB_1 down toward
             # the core, OpenNCB (two such pins) away from MemMisc
             "OpenLLC": "L", "MemMisc": "T", "OpenNCB_1": "B", "OpenNCB": "R"}
# Where on that edge, in block coordinates, if not all of it. OpenLLC's slices_0 bank
# (pnr/OpenLLC/macro-placement.tcl: 531 um square at y 659-1191, 10 um halo) and the
# directory arrays below it fill its left edge up to y ~1201; above that the edge is
# open and faces L2Top, where OpenLLC's CHI port to L2Top lies.
GLUE_SPAN = {"OpenLLC": (1210.0, None)}

def snap(v):
    return round(round(v / GRID) * GRID, 4)

def fmt(v):
    return f"{round(v, 4):.4f}".rstrip("0").rstrip(".") or "0"

def natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]

def lef_size(path):
    for line in open(path):
        s = line.split()
        if s[:1] == ["SIZE"]:
            return float(s[1])
    raise SystemExit(f"no SIZE in {path}")

def floorplan(S):
    """Block origins (lower left, R0) and the die.

                         OpenNCB_1  MemMisc  OpenNCB
    Frontend|MemBlock | L2Top |      OpenLLC
    Frontend|Backend  |       |      OpenLLC
    MemBlock sits on Backend (4995 nets), L2Top beside MemBlock (4153). Frontend's
    right edge straddles the channel between Backend (2081 nets) and MemBlock (1201),
    split in that ratio. OpenLLC to the right. The glue row above (2026-12-14): OpenNCB
    over OpenLLC's left end, its bottom edge facing OpenLLC's top (1097 nets), MemMisc
    left of it (710) and OpenNCB_1 left of MemMisc (714). Until then the row was
    MemMisc, OpenNCB_1, OpenNCB from the left, over MemBlock and L2Top, where OpenNCB
    faced neither OpenLLC nor MemMisc and its nets ran ~2 mm (#120o's gaps).
    """
    C = CHANNEL
    pos = {}
    bx, by = snap(MARGIN + S["Frontend"] + C), snap(MARGIN)
    pos["Backend"] = (bx, by)
    pos["MemBlock"] = (bx, snap(by + S["Backend"] + C))
    usable = S["Frontend"] - C - 2 * CORNER
    pos["Frontend"] = (snap(MARGIN), snap(by + S["Backend"] - usable * 2081 / (2081 + 1201) - CORNER))
    my = pos["MemBlock"][1]
    pos["L2Top"] = (snap(bx + S["MemBlock"] + C), snap(my + (S["MemBlock"] - S["L2Top"]) / 2))
    pos["OpenLLC"] = (snap(pos["L2Top"][0] + S["L2Top"] + 200), snap(MARGIN))
    gy = snap(max(my + S["MemBlock"], pos["L2Top"][1] + S["L2Top"],
                  pos["OpenLLC"][1] + S["OpenLLC"]) + C)
    pos["OpenNCB"] = (pos["OpenLLC"][0], gy)
    pos["MemMisc"] = (snap(pos["OpenNCB"][0] - C - S["MemMisc"]), gy)
    pos["OpenNCB_1"] = (snap(pos["MemMisc"][0] - C - S["OpenNCB_1"]), gy)
    W = snap(pos["OpenLLC"][0] + S["OpenLLC"] + MARGIN)
    H = snap(max(max(pos[b][1] + S[b] for b in pos), pos["OpenLLC"][1] + S["OpenLLC"]) + MARGIN)
    return pos, (W, H)

def facing(a, b, pos, S):
    """(edge of a, edge of b, axis, lo, hi) in top coordinates."""
    ax, ay = pos[a]; bx, by = pos[b]
    aX, aY, bX, bY = ax + S[a], ay + S[a], bx + S[b], by + S[b]
    xo = (max(ax, bx) + CORNER, min(aX, bX) - CORNER)
    yo = (max(ay, by) + CORNER, min(aY, bY) - CORNER)
    if xo[1] - xo[0] > 50:
        return ("T", "B", "x", *xo) if aY <= by else ("B", "T", "x", *xo)
    if yo[1] - yo[0] > 50:
        return ("R", "L", "y", *yo) if aX <= bx else ("L", "R", "y", *yo)
    raise SystemExit(f"{a} and {b} share nets but no edge faces the other")

def slots(lo, hi, layer):
    off, pitch = TRACK[layer]
    v = off + (int((lo - off) / pitch) + 1) * pitch
    out = []
    while v <= hi:
        out.append(round(v, 4)); v += pitch * SLOT_TRACKS
    return out

def spread(avail, n):
    if n > len(avail):
        raise SystemExit(f"need {n} pin slots, have {len(avail)}")
    return [avail[int((i + 0.5) * len(avail) / n)] for i in range(n)]

def read_conn(path):
    """block -> [(pin, net, partners)] for every hardened block."""
    rows = collections.defaultdict(list)
    for line in open(path):
        f = line.rstrip("\n").split("\t")
        if f[0] in CORE + GLUE:
            rows[f[0]].append((f[1], f[2], f[3].split()))
    return rows

def assign(rows, pos, S):
    pins = {b: {} for b in CORE + GLUE}   # pin -> (edge, layer, top x, top y)
    report = []

    def put(b, pin, edge, v):
        x0, y0 = pos[b]; s = S[b]
        if edge in "TB":
            pins[b][pin] = (edge, "M5", v, y0 + s if edge == "T" else y0)
        else:
            pins[b][pin] = (edge, "M4", x0 + s if edge == "R" else x0, v)

    # Pairs within the core, then within the glue; never core with glue. The few nets
    # between the two groups stay "other" pins on both sides, so the core blocks'
    # pins are what they were when the core was re-hardened (`facing`).
    pairs = [(A, B) for g in (CORE, GLUE) for i, A in enumerate(g) for B in g[i + 1:]]
    for A, B in pairs:
        if True:
            by_net = collections.defaultdict(dict)
            for blk, other in ((A, B), (B, A)):
                for pin, net, partners in rows[blk]:
                    # a net that also taps the top's glue ("cell") still runs block to block
                    if [q for q in partners if q != "cell"] == [other]:
                        by_net[net][blk] = pin
            nets = sorted((d[A], d[B]) for d in by_net.values() if A in d and B in d)
            nets.sort(key=lambda t: natkey(t[0]))
            if not nets:
                continue
            ea, eb, axis, lo, hi = facing(A, B, pos, S)
            layer = "M5" if axis == "x" else "M4"
            for (pa, pb), v in zip(nets, spread(slots(lo, hi, layer), len(nets))):
                put(A, pa, ea, v); put(B, pb, eb, v)
            report.append(f"{A}.{ea} - {B}.{eb}: {len(nets)} nets in {hi - lo:.0f} um on {layer}"
                          f" ({len(nets) / (hi - lo):.1f}/um)")
    for b in CORE + GLUE:
        rest = sorted({p for p, _, _ in rows[b]} - set(pins[b]) - {"VDD", "VSS"}, key=natkey)
        e = GLUE_EDGE[b]; layer = "M5" if e in "TB" else "M4"
        x0, y0 = pos[b]; a0 = x0 if e in "TB" else y0
        taken = {(v[2] if e in "TB" else v[3]) for v in pins[b].values() if v[0] == e}
        lo, hi = GLUE_SPAN.get(b, (None, None))
        lo = a0 + (CORNER if lo is None else lo)
        hi = a0 + S[b] - CORNER if hi is None else a0 + hi
        free = [v for v in slots(lo, hi, layer) if v not in taken]
        for p, v in zip(rest, spread(free, len(rest))):
            put(b, p, e, v)
        report.append(f"{b}: {len(rest)} other pins on its {e} edge")
    return pins, report

def local(b, pos, p):
    e, layer, x, y = p
    return e, layer, round(x - pos[b][0], 4), round(y - pos[b][1], 4)

def write_pins_tcl(path, b, pins, pos):
    with open(path, "w") as f:
        f.write(f"# {b}'s pins, assigned top-down from XSTop's floorplan: GENERATED by\n"
                f"# designs/xiangshan/hw/pnr/assign-pins.py (TODO #120o). Read by ORFS as IO_CONSTRAINTS.\n")
        for pin in sorted(pins, key=natkey):
            e, layer, x, y = local(b, pos, pins[pin])
            size = "0.024 0.084" if e in "TB" else "0.084 0.024"
            f.write(f"place_pin -pin_name {{{pin}}} -layer {layer} -location {{{fmt(x)} {fmt(y)}}}"
                    f" -pin_size {{{size}}}\n")

def rewrite_lef(src, dst, b, pins, pos, s):
    new = {p: local(b, pos, v) for p, v in pins.items()}
    lines = open(src).read().split("\n")
    out, pin, moved, i = [], None, 0, 0
    while i < len(lines):
        st = lines[i].split()
        if st[:1] == ["PIN"]:
            pin = st[1]
        if pin in new and st[:1] == ["PORT"]:
            e, layer, x, y = new[pin]
            # centred on the edge, as place_pin puts a 0.024 x 0.084 pin (a hardened
            # block's LEF has them at -0.042..0.042); until 2026-12-14 these were drawn
            # from the edge inward, inside the block's obstruction, where the top's pin
            # access found no access point for some of them (DRT-0073)
            if e in "TB":
                r = (x - 0.012, y - 0.042, x + 0.012, y + 0.042)
            else:
                r = (x - 0.042, y - 0.012, x + 0.042, y + 0.012)
            out += [lines[i], f"      LAYER {layer} ;", "        RECT  " + " ".join(fmt(c) for c in r) + " ;"]
            while lines[i].split()[:1] != ["END"]:
                i += 1
            out.append(lines[i]); moved += 1; i += 1
            continue
        out.append(lines[i]); i += 1
    if moved != len(new):
        raise SystemExit(f"{dst}: moved {moved} of {len(new)} pins")
    open(dst, "w").write("\n".join(out))

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    design = os.path.normpath(os.path.join(here, "..", ".."))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--conn", default=f"{design}/build/pnr/pins/conn.tsv")
    ap.add_argument("--results", default=f"{design}/build/pnr/results/asap7",
                    help="holds xiangshan_<Block>/base/<Block>.lef (the block sizes)")
    ap.add_argument("--pnr", default=f"{design}/pnr", help="where io-pins.tcl and XSTop's files go")
    ap.add_argument("--probe-lefs", help="also write the base abstracts with their pins moved here")
    a = ap.parse_args()
    lef = {b: f"{a.results}/xiangshan_{b}/base/{b}.lef" for b in CORE + GLUE}
    S = {b: lef_size(p) for b, p in lef.items()}
    pos, (W, H) = floorplan(S)
    pins, report = assign(read_conn(a.conn), pos, S)

    for b in CORE + GLUE:
        write_pins_tcl(f"{a.pnr}/{b}/io-pins.tcl", b, pins[b], pos)
        if a.probe_lefs:
            os.makedirs(a.probe_lefs, exist_ok=True)
            rewrite_lef(lef[b], f"{a.probe_lefs}/{b}.lef", b, pins[b], pos, S[b])
    with open(f"{a.pnr}/XSTop/block-positions.tcl", "w") as f:
        f.write("# XSTop's block origins (lower left, R0, um): GENERATED by\n"
                "# designs/xiangshan/hw/pnr/assign-pins.py (TODO #120o). The core blocks' io-pins.tcl\n"
                "# are placed for exactly these origins: change one only through that script.\n"
                "set positions {\n" + "".join(f"  {b:<9} {{{fmt(x)} {fmt(y)}}}\n" for b, (x, y) in pos.items())
                + "}\n")
    with open(f"{a.pnr}/XSTop/die.mk", "w") as f:
        f.write("# GENERATED by designs/xiangshan/hw/pnr/assign-pins.py (TODO #120o).\n"
                f"export DIE_AREA  = 0 0 {fmt(W)} {fmt(H)}\n"
                f"export CORE_AREA = 4 4 {fmt(W - 4)} {fmt(H - 4)}\n")
    print(f"die {fmt(W)} x {fmt(H)} um")
    for b, (x, y) in pos.items():
        print(f"  {b:<9} at ({fmt(x)}, {fmt(y)})  {S[b]:.0f} um square")
    print("\n".join(report))

if __name__ == "__main__":
    main()
