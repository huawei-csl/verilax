#!/usr/bin/env python3
"""Fig. 10 (VER-DMA-001, TODO #148f; the mempool tree's #141n): utilization of the group AXI ports by the DMA,
per backend count and transfer size; records data/dma.json for make_figures.py.

For each backend count per group (1, 2, 4, 8, 16; mempool:D-0025's design point is 4), a
256-core model (g4t16c4) is built with `NumDmaBackends` set, one build at a time.
On each, tests/sw/dma.c checks the data the DMA moves, and tests/sw/dma_sweep.c
times one transfer at a time, 8 to 512 KiB, L2 -> SPM ("in") and SPM -> L2
("out"). The bench reports each transfer's START and DONE cycles at the frontend
and the beats every group port carried meanwhile (tests/tb/mempool_tb.sv).

    utilization = bytes / (64 B x groups x (DONE - START))

the share of the four 512-bit ports' capacity over the transfer's window
(mempool:D-0033). The beat counts include core 0's polling of DONE, one R beat each.

    python3 designs/mempool-pulp/reports/paper/scripts/measure_dma.py [--backends 1,2,4,8,16]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
DESIGN = PAPER.parents[1]
REPO = DESIGN.parents[1]
sys.path.insert(0, str(DESIGN / "tests"))
import mempool_sim as ms  # noqa: E402

CFG = "g4t16c4"
BACKENDS = (1, 2, 4, 8, 16)
PORT_BYTES = 64                     # one 512-bit beat per port per cycle (PRM-AXIW-001)

DMA_RE = re.compile(r"\[tb\] dma (\d+) start (\d+) done (\d+) r (\d+) w (\d+)")
XFER_RE = re.compile(r"^xfer (\d+) (in|out) (\d+)$")


def parse(out: str, groups: int) -> list[dict]:
    timed = {int(m[1]): tuple(int(x) for x in m.groups()[1:]) for m in DMA_RE.finditer(out)}
    rows = []
    for line in out.splitlines():
        m = XFER_RE.match(line.strip())
        if not m:
            continue
        i, d, n = int(m[1]), m[2], int(m[3])
        start, done, r, w = timed[i]
        cyc = done - start
        rows.append({"dir": d, "bytes": n, "start": start, "done": done, "cycles": cyc,
                     "r_beats": r, "w_beats": w,
                     "util": n / (PORT_BYTES * groups * cyc)})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backends", default=",".join(map(str, BACKENDS)))
    ap.add_argument("--jobs", type=int, default=8, help="Verilator build jobs")
    ap.add_argument("--out", type=Path, default=PAPER / "data" / "dma.json")
    a = ap.parse_args(argv)
    cfg = ms.Config.parse(CFG)
    points = []
    for nbe in (int(x) for x in a.backends.split(",")):
        exe = ms.build_sim(cfg, jobs=a.jobs, tag=f"be{nbe}", params=(f"NumDmaBackends={nbe}",))
        rc, out = ms.run(exe, ms.build_program("dma", cfg), timeout=3600)
        check = next((l for l in out.splitlines() if l.startswith("dma in")), "")
        ok = rc == 0 and "EOC 0" in out
        print(f"  {nbe:2d} backends: dma.c exit {rc} {check}", flush=True)
        rc2, out2 = ms.run(exe, ms.build_program("dma_sweep", cfg), timeout=3600)
        rows = parse(out2, cfg.groups)
        for r in rows:
            print(f"  {nbe:2d} backends {r['dir']:3s} {r['bytes'] // 1024:4d} KiB "
                  f"{r['cycles']:6d} cycles  {100 * r['util']:5.1f} %", flush=True)
        points.append({"backends": nbe, "tiles_per_backend": cfg.tiles // nbe,
                       "check_ok": ok, "check": check, "exit": rc2,
                       "ok": ok and rc2 == 0 and "EOC 0" in out2 and len(rows) == 14,
                       "transfers": rows})

    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO,
                          text=True, capture_output=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "designs/mempool-pulp/hw",
                            "designs/mempool-pulp/tests"], cwd=REPO,
                           text=True, capture_output=True).stdout.strip()
    rec = {"written_by": "designs/mempool-pulp/reports/paper/scripts/measure_dma.py",
           "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "commit": head, "rtl_sw_dirty": bool(dirty),
           "simulator": subprocess.run(["verilator", "--version"], text=True,
                                       capture_output=True).stdout.strip(),
           "config": CFG, "groups": cfg.groups, "port_bytes": PORT_BYTES,
           "points": points}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=1) + "\n")
    bad = [p["backends"] for p in points if not p["ok"]]
    print(f"wrote {a.out}: {len(points)} backend counts, not ok {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
