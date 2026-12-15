#!/usr/bin/env python3
"""VER-OUT-001's campaign on the RTL, in parallel: one harness process per run.

    python3 designs/ringnoc/experiments/ver-out-001/campaign.py --out <dir> [--jobs 8]
        [--cycles 10000000] [--seeds 8] [--quick]

The runs: `--seeds` seeds at `Kout = 5` with `Tdrain = 0` and with `Tdrain = 16`,
each `--cycles` cycles of closed-loop traffic then drained to an empty
scoreboard; and the control, the same number of seeds at 12 outstanding and
`Tdrain = 0`, which SHOULD stall. A run stalls when an accepted flit is older
than 50 000 cycles (the model's unproven-stall bound). Writes `runs.tsv` (one row
per run) and `summary.tsv` (one row per group) into `--out`.

Drives the Verilator model `designs/ringnoc/tests/ringnoc_sim.py` builds from
`designs/ringnoc/build/ringnoc_top.v` — the RTL leg; build it first with
`hdl/scripts/gen-rtl.sh --design ringnoc`.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parents[2] / "tests"
sys.path.insert(0, str(TESTS))
import ringnoc_sim  # noqa: E402

STALL = 50_000


def one(exe: Path, group: str, seed: int, cycles: int, kout: int, tdrain: int) -> dict:
    t0 = time.time()
    p = subprocess.run([str(exe)], input=f"C {seed} {cycles} {kout} {tdrain} {STALL}\n",
                       text=True, capture_output=True, check=True)
    f = p.stdout.split()
    keys = ("seed", "cycles_run", "accepted", "delivered", "in_flight", "stall", "max_latency",
            "errors")
    row = dict(zip(keys, map(int, f[1:9])))
    row.update(group=group, kout=kout, tdrain=tdrain, cycles=cycles,
               wall_s=round(time.time() - t0, 1))
    print(group, row, flush=True)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--cycles", type=int, default=10_000_000)
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--quick", action="store_true", help="cycles / 100")
    a = ap.parse_args()
    cycles = a.cycles // 100 if a.quick else a.cycles
    exe = ringnoc_sim.build_harness()
    plan = []
    for s in range(1, a.seeds + 1):
        plan.append(("kout5-tdrain0", s, cycles, 5, 0))
        plan.append(("kout5-tdrain16", s, cycles, 5, 16))
        plan.append(("control-kout12-tdrain0", s, cycles, 12, 0))
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(lambda p: one(exe, *p), plan))
    a.out.mkdir(parents=True, exist_ok=True)
    cols = ("group", "seed", "kout", "tdrain", "cycles", "cycles_run", "accepted", "delivered",
            "in_flight", "stall", "max_latency", "errors", "wall_s")
    with open(a.out / "runs.tsv", "w") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r[c]) for c in cols) + "\n")
    with open(a.out / "summary.tsv", "w") as f:
        f.write("group\truns\tstalled\tscoreboard_errors\tdelivered\tmax_latency\t"
                "stall_cycles_min_med_max\n")
        for g in dict.fromkeys(r["group"] for r in rows):
            rs = [r for r in rows if r["group"] == g]
            st = sorted(r["stall"] for r in rs if r["stall"] >= 0)
            med = st[len(st) // 2] if st else "-"
            f.write(f"{g}\t{len(rs)}\t{len(st)}\t{sum(r['errors'] for r in rs)}\t"
                    f"{sum(r['delivered'] for r in rs)}\t{max(r['max_latency'] for r in rs)}\t"
                    f"{(st[0], med, st[-1]) if st else '-'}\n")
    print((a.out / "summary.tsv").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
