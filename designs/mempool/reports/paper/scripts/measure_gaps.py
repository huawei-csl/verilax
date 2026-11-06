#!/usr/bin/env python3
"""The 256-core rows no other record makes (TODO #141h), into data/gaps256.json:

  latency_all  tests/sw/latency_all.c: VER-LAT-001 as written, every core to every
               tile with one request in the system, every core to every bank
  losses       the applications built with -DOMP_STATS (D-0037): where the parallel
               region's core-cycles go, for VER-APP-001's split. Ray tracing runs
               without its serial reference, about 7 h at this model's speed;
               derived256.json has its cycles. BFS's reference runs here, since
               the split needs its instructions too.
               A run without a reference still prints the few cycles between its
               stamps, so which runs have one is stated here, not read off them.

    python designs/mempool/reports/paper/scripts/measure_gaps.py [--cfg g4t16c4]

--cfg with a reduced cluster is the quick check tests/test_rtl_sim.py uses the
parsing of; only the design point's record is written to data/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
DESIGN = HERE.parents[2]
REPO = DESIGN.parents[1]
sys.path.insert(0, str(DESIGN / "tests"))
import mempool_sim as ms  # noqa: E402

CLASSES = ("local", "group", "remote-group")


def parse_latency(out: str) -> dict:
    """The sweep's lines; raises if a line is missing, so a truncated run cannot pass."""
    rec = {c: dict(zip(("loads", "min", "max"), map(int, re.search(
        rf"all-pairs {c} (\d+) loads min (\d+) max (\d+)", out).groups()))) for c in CLASSES}
    rec["wrong_data_cores"] = int(re.search(r"wrong-data cores (\d+)", out).group(1))
    rec["slot_used"], rec["slot"] = map(int, re.search(r"slot used (\d+) of (\d+)", out).groups())
    rec["reach"] = dict(zip(("cores", "banks", "wrong"), map(int, re.search(
        r"reach (\d+) cores x (\d+) banks, wrong (\d+)", out).groups())))
    return rec


def parse_stats(out: str) -> dict:
    m = re.search(r"omp-stats (.*)", out).group(1).split()
    rec = {k: int(v) for k, v in zip(m[::2], m[1::2])}
    m = re.search(r"\w+ par (\d+) par_ins0 (\d+) ser (\d+) ser_ins (\d+) of (\d+)", out)
    rec.update(zip(("par", "par_ins0", "ser", "ser_ins", "cores"), map(int, m.groups())))
    return rec


def split(s: dict, serial: int | None = None) -> dict:
    """D-0037: the parallel run's N x T core-cycles, as shares that sum to 1. `serial`
    overrides the run's own reference, for a run made without one."""
    n, t = s["cores"], s["par"]
    total = n * t
    t_ser = serial if serial is not None else s["ser"]
    outside = t - s["region0"]                   # core 0 alone, before and after the fork
    work = s["region"] - s["barrier"] - s["sched"] + outside
    r = {"of_ideal": t_ser / total,
         "imbalance": s["barrier"] / total,
         "scheduling": (s["sched"] + s["wake"]) / total,
         "alone": (total - s["region"] - s["wake"] - outside) / total,
         "work_excess": (work - t_ser) / total}
    if serial is None:
        i_par = s["ins_region"] - s["ins_runtime"] + s["par_ins0"] - s["ins_region0"]
        r["instructions_par"], r["instructions_ser"] = i_par, s["ser_ins"]
        r["extra_instructions"] = (i_par - s["ser_ins"]) * (t_ser / s["ser_ins"]) / total
        r["slower_instructions"] = r["work_excess"] - r["extra_instructions"]
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cfg", default="g4t16c4")
    ap.add_argument("--max-cycles", type=int, default=20_000_000)
    ap.add_argument("--timeout", type=int, default=6 * 3600)
    a = ap.parse_args(argv)
    cfg = ms.Config.parse(a.cfg)
    full = cfg.num_cores == 256
    exe = ms.build_sim(cfg)
    ms.BUILD = DESIGN / "build" / "gaps"
    clean = json.loads((DATA / "derived256.json").read_text())["apps"] if full else None
    par_only = {"raytrace"} if full else set()
    jobs = {
        "latency_all": ms.build_program("latency_all", cfg),
        "raytrace": ms.build_program("raytrace", cfg, app=True,
                                     extra_defines={"OMP_STATS": 1, **({"APP_PAR_ONLY": 1} if "raytrace" in par_only else {})}),
        "bfs": ms.build_program("bfs", cfg, app=True, extra_defines={"OMP_STATS": 1}),
    }

    def one(name):
        rc, out = ms.run(exe, jobs[name], max_cycles=a.max_cycles, timeout=a.timeout)
        print(f"  {cfg.name} {name} exit {rc}\n{out}", flush=True)
        return name, rc, out

    with ThreadPoolExecutor(3) as pool:
        done = {n: (rc, out) for n, rc, out in pool.map(one, jobs)}
    bad = [n for n, (rc, out) in done.items() if rc or "EOC 0" not in out]
    if bad:
        print(f"measure_gaps.py: not ok: {bad}")
        return 1

    apps = {n: parse_stats(done[n][1]) for n in ("raytrace", "bfs")}
    shares = {n: split(s, clean[n]["serial"] if n in par_only else None) for n, s in apps.items()}
    if full:
        for n in shares:       # what the counting cost, against the run without it
            shares[n]["counted_over_clean"] = apps[n]["par"] / clean[n]["parallel"]
        shares["bfs"]["serial_over_clean"] = apps["bfs"]["ser"] / clean["bfs"]["serial"]
    rec = {"written_by": "designs/mempool/reports/paper/scripts/measure_gaps.py",
           "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True,
                                    capture_output=True).stdout.strip(),
           "rtl_sw_dirty": bool(subprocess.run(
               ["git", "status", "--porcelain", "--", "designs/mempool/hw", "designs/mempool/sw",
                "designs/mempool/tests"], cwd=REPO, text=True, capture_output=True).stdout.strip()),
           "config": cfg.name, "latency_all": parse_latency(done["latency_all"][1]),
           "app_counts": apps, "losses": shares}
    print(json.dumps(rec["losses"], indent=1))
    if full:
        (DATA / "gaps256.json").write_text(json.dumps(rec, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
