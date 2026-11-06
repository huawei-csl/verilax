#!/usr/bin/env python3
"""VER-AXI-001 (TODO #148f; the mempool tree's #141m): the AXI tree's radix and the RO cache's line, timed.

The paper (tc23 §V-E) times the matmul kernel with a cold cache on several AXI
trees and RO-cache line widths against a non-hierarchical, cacheless one:
radix 8 (three RO caches per group) is 1.59x faster, radix 16 (one) 1.54x, the
cache works best with a line at least the tile cache's (256 bit), and the
DMA's performance does not depend on the radix. Each point here is one
Verilator model of the 256-core cluster, built with mp_group's parameters of
mempool:D-0034 (AxiRadix, RocEnable, RocLineBits); the cacheless baseline is the
radix-16 tree with no cache, the same four 512-bit group ports.

Every run starts from reset, so every cache is cold. Two times are recorded
for matmul: the kernel's own timed region (sw/kernels/matmul.c, unchanged),
and the whole program from reset to its end (`EOC ... after N cycles`). A
third program, matmul_x2, is a copy of matmul.c under build/ whose timed
region runs twice, the same code at the same addresses: the first pass cold,
the second warm, so their difference is what a cold cache costs at all, the
part the AXI tree and its caches can act on. The DMA's time is
tests/sw/axi_dma.c's, per size and direction.

Models build one at a time, and wait while another session builds a model of
the same configuration (a 256-core build takes ~15 min and several GB); the
runs then go in parallel. The record is data/axi.json, which make_figures.py
draws.

    python3 designs/mempool-pulp/reports/paper/scripts/axi_study.py [--cfg g4t16c4] [--jobs 8]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
DESIGN = PAPER.parents[1]
REPO = DESIGN.parents[1]
sys.path.insert(0, str(DESIGN / "tests"))
import mempool_sim as ms  # noqa: E402

# (name, radix, RO caches on, line bits): the design point is r16
VARIANTS = (
    ("flat", 16, False, 512),
    ("r16", 16, True, 512),
    ("r8", 8, True, 512),
    ("r4", 4, True, 512),
    ("r16-l128", 16, True, 128),
    ("r16-l256", 16, True, 256),
    ("r16-l1024", 16, True, 1024),
    ("r8-l128", 8, True, 128),
    ("r8-l256", 8, True, 256),
)
PROGRAMS = ("matmul", "matmul_x2", "axi_dma")

# matmul_x2: the timed region in a loop of two the compiler may not unroll, so
# both passes run one copy of the code; an exact substitution that must match once
X2_OLD = """  region_begin(id);
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    mm_tile(A + i * N, B + j, C + i * N + j);
  }
  region_end(id);
"""
X2_NEW = r"""  static volatile uint32_t passes = 2;
#pragma clang loop unroll(disable)
  for (uint32_t pass = 0; pass < passes; pass++) {
  region_begin(id);
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    mm_tile(A + i * N, B + j, C + i * N + j);
  }
  region_end(id);
  if (id == 0) { puts_("x2 pass "); putu(pass); puts_(" cycles "); putu(kernel_t1 - kernel_t0); puts_("\n"); }
  }
"""


def x2_kernels() -> Path:
    """sw/kernels/ copied under build/, with matmul_x2.c beside matmul.c."""
    dst = ms.BUILD / "kernels-axi"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(ms.KERNELS_DIR, dst)
    text = (dst / "matmul.c").read_text()
    if text.count(X2_OLD) != 1:
        raise SystemExit("axi_study.py: matmul.c's timed region changed; X2_OLD no longer matches")
    (dst / "matmul_x2.c").write_text(text.replace(X2_OLD, X2_NEW))
    return dst


def params(radix: int, roc: bool, line: int) -> tuple[str, ...]:
    return (f"AxiRadix={radix}", f"RocEnable={int(roc)}", f"RocLineBits={line}")


def others_building(cfg: str) -> list[str]:
    """Verilator builds of this configuration by anyone else (the mempool tree's rule:
    big model builds one at a time)."""
    p = subprocess.run(["pgrep", "-af", "verilator"], text=True, capture_output=True)
    return [l for l in p.stdout.splitlines()
            if f"/sim/{cfg}" in l and "axi-" not in l and "pgrep" not in l]


def build(cfg: ms.Config, name: str, radix: int, roc: bool, line: int, jobs: int) -> Path:
    while (busy := others_building(cfg.name)):
        print(f"[axi] {name}: waiting for another {cfg.name} build ({len(busy)} processes)", flush=True)
        time.sleep(120)
    t = time.time()
    exe = ms.build_sim(cfg, jobs=jobs, tag=f"axi-{name}", params=params(radix, roc, line))
    print(f"[axi] {name}: model ready ({time.time() - t:.0f} s)", flush=True)
    return exe


def parse(prog: str, rc: int, out: str) -> dict:
    r: dict = {"rc": rc}
    m = re.search(r"EOC (\d+) after (\d+) cycles", out)
    r["total_cycles"] = int(m.group(2)) if m else None
    eoc = int(m.group(1)) if m else None
    if prog == "matmul_x2":
        p = {int(a): int(b) for a, b in re.findall(r"x2 pass (\d+) cycles (\d+)", out)}
        r["cold_cycles"], r["warm_cycles"] = p.get(0), p.get(1)
        m = re.search(r"matmul cycles (\d+) ops (\d+) .* (ok|FAIL) (\d+)", out)
        r["ok"] = bool(m) and m.group(3) == "ok" and rc == 0 and eoc == 0 and len(p) == 2
    elif prog == "matmul":
        m = re.search(r"matmul cycles (\d+) ops (\d+) .* (ok|FAIL) (\d+)", out)
        r["region_cycles"] = int(m.group(1)) if m else None
        r["ops"] = int(m.group(2)) if m else None
        r["ok"] = bool(m) and m.group(3) == "ok" and rc == 0 and eoc == 0
    else:
        r["dma"] = {int(k): {"in": int(i), "out": int(o)}
                    for k, i, o in re.findall(r"axi_dma (\d+) in (\d+) out (\d+)", out)}
        r["ok"] = "axi_dma ok 0" in out and rc == 0 and eoc == 0 and bool(r["dma"])
    if not r["ok"]:
        r["log_tail"] = out[-2000:]
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cfg", default="g4t16c4")
    ap.add_argument("--jobs", type=int, default=8, help="parallel runs, and the model build's -j")
    ap.add_argument("--only", help="comma-separated variant names")
    ap.add_argument("--out", type=Path, default=PAPER / "data" / "axi.json")
    a = ap.parse_args(argv)
    cfg = ms.Config.parse(a.cfg)
    variants = [v for v in VARIANTS if not a.only or v[0] in a.only.split(",")]
    hexes = {"matmul": ms.build_program("matmul", cfg, kernel=True),
             "axi_dma": ms.build_program("axi_dma", cfg)}
    ms.KERNELS_DIR = x2_kernels()
    hexes["matmul_x2"] = ms.build_program("matmul_x2", cfg, kernel=True)
    exes = {v[0]: build(cfg, *v, jobs=a.jobs) for v in variants}

    def one(job):
        (name, radix, roc, line), prog = job
        t = time.time()
        rc, out = ms.run(exes[name], hexes[prog], max_cycles=50_000_000, timeout=6 * 3600)
        r = {"variant": name, "radix": radix, "roc": roc, "line_bits": line, "program": prog,
             **parse(prog, rc, out), "wall_s": round(time.time() - t)}
        print(f"[axi] {name} {prog}: ok={r['ok']} total={r['total_cycles']} "
              f"region={r.get('region_cycles')} dma={r.get('dma')}", flush=True)
        return r

    with ThreadPoolExecutor(a.jobs) as ex:
        runs = list(ex.map(one, [(v, p) for v in variants for p in PROGRAMS]))

    git = lambda *c: subprocess.run(["git", *c], cwd=REPO, text=True, capture_output=True).stdout.strip()
    rec = {
        "written_by": "designs/mempool-pulp/reports/paper/scripts/axi_study.py",
        "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "rtl_sw_dirty": bool(git("status", "--porcelain", "--", "designs/mempool-pulp/hw",
                                 "designs/mempool-pulp/sw", "designs/mempool-pulp/tests")),
        "simulator": subprocess.run(["verilator", "--version"], text=True, capture_output=True).stdout.strip(),
        "config": cfg.name,
        "baseline": "flat",
        "runs": runs,
    }
    if a.out.exists() and a.only:            # a partial re-run replaces only its own variants
        old = json.loads(a.out.read_text())
        if old.get("config") == cfg.name:
            keep = [r for r in old["runs"] if r["variant"] not in {v[0] for v in variants}]
            rec["runs"] = keep + runs
    a.out.write_text(json.dumps(rec, indent=1) + "\n")
    bad = [f"{r['variant']}/{r['program']}" for r in runs if not r["ok"]]
    print(f"[axi] wrote {a.out}; {len(runs) - len(bad)} of {len(runs)} runs ok" + (f"; failed: {bad}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
