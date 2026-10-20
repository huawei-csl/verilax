#!/usr/bin/env python3
"""deep-routes: the table run.sh writes: one row per point, read off ORFS's own records.

    table.py <out> <top> <points> <rev>   > routes.tsv

Per point: setup slack and the achieved period (target - slack), area,
instance count and the sequential-cell count from 6_report.json (flip-flops
counted on the routed netlist, 6_final.v, when the metric is absent); hold
slack; the detailed router's DRC count after its last iteration, from
5_2_route.json; the latency gen.py states;
and the worst setup path's two ends read off 6_finish.rpt, which is the path
that binds at that target. A point with no 6_report.json is a row of blanks,
not a missing row, so a failed layout is visible in the table.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen import ROUTES, latency  # noqa: E402


def worst_path(rpt: Path) -> tuple[str, str]:
    """Start and end of the first max-delay path in 6_finish.rpt."""
    if not rpt.exists():
        return "", ""
    start = end = ""
    on = False
    for line in rpt.read_text().splitlines():
        if "report_checks -path_delay max" in line:
            on = True
        elif on and line.startswith("Startpoint:"):
            start = line.split()[1]
        elif on and line.startswith("Endpoint:"):
            end = line.split()[1]
            break
    return start, end


def flops(netlist: Path) -> str:
    if not netlist.exists():
        return ""
    return str(sum(1 for l in netlist.read_text().splitlines() if re.match(r"\s*DFF\w*\s+\S+\s*\(", l)))


def main() -> None:
    out, top, points, rev = Path(sys.argv[1]), sys.argv[2], sys.argv[3].split(","), sys.argv[4]
    print(f"# fir6_top deeper pipelines by designs/fir10ghz/experiments/deep-routes/run.sh at {rev}")
    print("# achieved_ps = target_ps - setup_ws; setup at TT, hold at FF; area is ORFS's instance area;")
    print("# flops = sequential cells; drc = detailed-route violations left; start/end = the worst setup path's ends in 6_finish.rpt")
    print("point\troute\tlatency\ttarget_ps\tsetup_ws_ps\tachieved_ps\tclosed\tarea_um2\tinstances\tflops\thold_ws_ps\tdrc\tstart\tend")
    for pt in points:
        name, ps = pt.split("@")
        lat = latency(ROUTES[name])
        v = f"{name}{ps}"
        work = out / name / "pnr"
        f = work / "logs" / "asap7" / top / v / "6_report.json"
        if not f.exists():
            print(f"{pt}\t{name}\t{lat}\t{ps}" + "\t" * 10)
            continue
        r = json.loads(f.read_text())

        def g(k: str):
            return next((r[x] for x in r if x.endswith(k)), float("nan"))

        ws = g("timing__setup__ws")
        start, end = worst_path(work / "reports" / "asap7" / top / v / "6_finish.rpt")
        nff = str(int(g("count__class:sequential_cell"))) if g("count__class:sequential_cell") == g("count__class:sequential_cell") \
            else flops(work / "results" / "asap7" / top / v / "6_final.v")
        route = work / "logs" / "asap7" / top / v / "5_2_route.json"     # the router's own count, after its last iteration
        drc = json.loads(route.read_text()).get("detailedroute__route__drc_errors", float("nan")) if route.exists() else float("nan")
        print(f"{pt}\t{name}\t{lat}\t{ps}\t{ws:.1f}\t{int(ps) - ws:.0f}\t{'yes' if ws >= 0 else 'no'}\t"
              f"{g('design__instance__area'):.1f}\t{g('design__instance__count'):.0f}\t{nff}\t"
              f"{g('timing__hold__ws'):.1f}\t{drc:.0f}\t{start}\t{end}")


if __name__ == "__main__":
    main()
