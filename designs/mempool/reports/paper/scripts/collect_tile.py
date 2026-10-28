#!/usr/bin/env python3
"""Snapshot the one routed tile's records, and ASAP7's gate delay, into data/tile.json.

The tile (mp_tile, D-0006) was routed on 2026-10-24 and is stale since TODO
#141c moved SeqBits, BootAddr and the L0 (#141f re-hardens it). Its build root
is gitignored and lives in the main checkout, so this script copies the
numbers the paper uses out of ORFS's own report (6_report.json) into a
committed record, with where they came from and when.

The gate delay is D-0020 item 4's: the FO4 delay of INVx1_ASAP7_75t_R at TT,
four copies of its own input pin as load, its input slew equal to its own
output slew, read from the NLDM library -- never transcribed.

    python3 designs/mempool/reports/paper/scripts/collect_tile.py
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
REPO = PAPER.parents[3]
NAND2X1_UM2 = 0.08748          # DEF-GE-001, as D-0006 uses it


def main_checkout() -> Path:
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            cwd=REPO, text=True, capture_output=True, check=True).stdout.strip()
    return Path(common).parent


def table(block: str, name: str):
    m = re.search(name + r"\s*\(\w+\)\s*\{\s*index_1\s*\(\"([^\"]+)\"\);\s*index_2\s*\(\"([^\"]+)\"\);"
                  r"\s*values\s*\(([^;]+)\);", block)
    i1 = [float(x) for x in m.group(1).split(",")]
    i2 = [float(x) for x in m.group(2).split(",")]
    rows = [[float(x) for x in r.split(",")] for r in re.findall(r"\"([^\"]+)\"", m.group(3))]
    return i1, i2, rows


def interp(tab, x, y):
    i1, i2, v = tab

    def seg(axis, q):
        for k in range(len(axis) - 1):
            if q <= axis[k + 1] or k == len(axis) - 2:
                return k, (q - axis[k]) / (axis[k + 1] - axis[k])
    a, fa = seg(i1, x)
    b, fb = seg(i2, y)
    top = v[a][b] + (v[a][b + 1] - v[a][b]) * fb
    bot = v[a + 1][b] + (v[a + 1][b + 1] - v[a + 1][b]) * fb
    return top + (bot - top) * fa


def fo4(lib: Path) -> dict:
    text = gzip.open(lib, "rt").read()
    start = text.index("cell (INVx1_ASAP7_75t_R)")
    cell = text[start:text.index("\n  cell (", start + 10)]
    cap = float(re.search(r"pin \(A\)\s*\{[^}]*?capacitance\s*:\s*([\d.]+)", cell, re.S).group(1))
    load = 4 * cap
    tabs = {k: table(cell, k) for k in ("cell_rise", "cell_fall", "rise_transition", "fall_transition")}
    slew = 20.0
    for _ in range(100):           # the slew a chain of FO4 inverters settles to
        rt, ft = interp(tabs["rise_transition"], slew, load), interp(tabs["fall_transition"], slew, load)
        new = (rt + ft) / 2
        if abs(new - slew) < 1e-6:
            break
        slew = new
    d = (interp(tabs["cell_rise"], slew, load) + interp(tabs["cell_fall"], slew, load)) / 2
    return {"library": str(lib.relative_to(lib.parents[5])), "cell": "INVx1_ASAP7_75t_R",
            "input_cap_fF": cap, "load_fF": round(load, 4), "slew_ps": round(slew, 3),
            "fo4_ps": round(d, 3)}


def main() -> int:
    main_ = main_checkout()
    base = main_ / "designs/mempool/build/pnr"
    rep = json.loads((base / "logs/asap7/mp_tile/base/6_report.json").read_text())
    std = rep["finish__design__instance__area"] - rep["finish__design__instance__area__class:macro"]
    lib = main_ / "toolchains/openroad/flow/platforms/asap7/lib/NLDM/asap7sc7p5t_INVBUF_RVT_TT_nldm_220122.lib.gz"
    g = fo4(lib)
    period_ps = 3000.0
    out = {
        "written_by": "designs/mempool/reports/paper/scripts/collect_tile.py",
        "source": "designs/mempool/build/pnr/logs/asap7/mp_tile/base/6_report.json (main checkout)",
        "routed": "2026-10-24, commit f85337c (D-0006); stale since #141c, re-hardened by #141f",
        "clock_target_ps": period_ps,
        "fmax_MHz": round(rep["finish__timing__fmax"] / 1e6, 2),
        "area_um2": rep["finish__design__instance__area"],
        "macro_area_um2": rep["finish__design__instance__area__class:macro"],
        "macro_count": rep["finish__design__instance__count__class:macro"],
        "stdcell_area_um2": round(std, 1),
        "stdcell_kGE": round(std / NAND2X1_UM2 / 1000, 1),
        "total_kGE_macros_included": round(rep["finish__design__instance__area"] / NAND2X1_UM2 / 1000, 1),
        "sequential_area_um2": rep["finish__design__instance__area__class:sequential_cell"],
        "combinational_area_um2": rep["finish__design__instance__area__class:multi_input_combinational_cell"],
        "buffer_inverter_area_um2": round(rep["finish__design__instance__area__class:timing_repair_buffer"]
                                          + rep["finish__design__instance__area__class:inverter"]
                                          + rep["finish__design__instance__area__class:clock_buffer"]
                                          + rep["finish__design__instance__area__class:clock_inverter"], 1),
        "die_area_um2": rep["finish__design__die__area"],
        "gate_delay": g,
        "period_in_fo4_at_target": round(period_ps / g["fo4_ps"], 1),
        "period_in_fo4_at_fmax": round(1e6 / (rep["finish__timing__fmax"] / 1e6) / g["fo4_ps"], 1),
    }
    (PAPER / "data" / "tile.json").write_text(json.dumps(out, indent=1) + "\n")
    img = base / "reports/asap7/mp_tile/base/final_routing.webp"
    try:
        from PIL import Image
        im = Image.open(img).convert("RGB")
        im.thumbnail((1000, 1000))
        im.save(PAPER / "figures" / "tile_routing.jpg", quality=80)
    except Exception as e:  # noqa: BLE001  the figure falls back to its placeholder
        print(f"collect_tile: no layout image ({e})", file=sys.stderr)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
