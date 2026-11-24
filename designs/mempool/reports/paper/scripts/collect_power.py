#!/usr/bin/env python3
"""data/power_tile.json from the five kernels' power.sh runs (TODO #141q, D-0041, D-0043).

    collect_power.py --run matmul=<power.sh out dir> ... --out data/power_tile.json

Reads each run's power.txt. Refuses a set whose runs read different macro
liberties, layouts or corners: one record, one energy model.
"""
import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

ORDER = ["matmul", "conv2d", "dct", "axpy", "dotp"]


def read_txt(path):
    rows, multi = {}, {}
    for line in Path(path).read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        k, _, v = line.partition("\t")
        if k in rows:
            multi.setdefault(k, [rows[k]]).append(v)
        rows[k] = v
    for k, vs in multi.items():
        rows[k] = vs
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", action="append", required=True, help="<workload>=<dir>")
    ap.add_argument("--layout", default="mp_tile 6_final, cluster job 5961325 at 348b13c")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    runs, common = [], None
    for spec in a.run:
        w, d = spec.split("=", 1)
        r = read_txt(Path(d) / "power.txt")
        if r.get("activity_workload") != w:
            sys.exit(f"collect_power: {d} is workload {r.get('activity_workload')}, not {w}")
        libs = r.get("macro_liberty", [])
        libs = [libs] if isinstance(libs, str) else libs
        key = (r["corner"], r["vt"], r["clock_period_ps"], r["parasitics"], tuple(sorted(libs)))
        if common is None:
            common = key
        elif key != common:
            sys.exit(f"collect_power: {w}'s run differs from the first in corner, clock, "
                     f"parasitics or macro liberty: {key} vs {common}")
        groups = {}
        for g in ("sequential", "combinational", "clock", "macro"):
            i, s, l, t = (float(x) for x in r[f"group_{g}"].split("\t"))
            groups[g] = {"internal": i, "switching": s, "leakage": l, "total": t}
        lo, hi = (int(x) for x in r["activity_window"].split(".."))
        runs.append({"workload": w, "cycles": int(r["activity_cycles"]),
                     "window": r["activity_window"],
                     "coverage_pct": float(r["activity_coverage_pct"]),
                     "total_w": float(r["total_w"]), "internal_w": float(r["internal_w"]),
                     "switching_w": float(r["switching_w"]), "leakage_w": float(r["leakage_w"]),
                     "groups_w": groups})
        assert hi - lo == runs[-1]["cycles"], w
    runs.sort(key=lambda r: ORDER.index(r["workload"]) if r["workload"] in ORDER else 99)
    corner, vt, period, spef, libs = common
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "?"
    power_only = all("/pnr/lib-power/" in l for l in libs)
    rec = {
        "written_by": "reports/paper/scripts/collect_power.py from hdl/scripts/power.sh "
                      "--design mempool --workload <k> (TODO #141q, D-0041, D-0043)",
        "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "commit": commit,
        "layout": a.layout,
        "method": "global tile 1 of the 256-core RTL cluster is the routed netlist; trace over "
                  "kernel_t0..kernel_t1, that tile only",
        "corner": corner, "vt": vt, "clock_period_ps": int(period),
        "parasitics": Path(spef).name,
        "macro_liberty": list(libs),
        "sram_model": ("CACTI 7 per-access energy at 22 nm, scaled to 7 nm / 0.7 V, "
                       "conditional on ce_in / we_in (D-0043; pnr/sram-energy.json)") if power_only
                      else "FakeRAM2.0's flat per-edge energy (D-0041)",
        "runs": runs,
    }
    a.out.write_text(json.dumps(rec, indent=1) + "\n")
    for r in runs:
        print(f"{r['workload']:8s} {1e3 * r['total_w']:6.2f} mW  macro "
              f"{1e3 * r['groups_w']['macro']['total']:5.2f} mW")


if __name__ == "__main__":
    main()
