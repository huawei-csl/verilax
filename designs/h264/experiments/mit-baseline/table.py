#!/usr/bin/env python3
"""The table run.sh writes, read off ORFS's and power.sh's own records.

    table.py <pnr-work> <power-root> <nickname> <points> <rev> <out>   > points.tsv

Read from jpegdec's core-jpeg experiment's table.py, for mkH264Mit's points
`mit@<ps>` (variant mit_clk<ps>ps). Per point: setup and hold worst slack at the end of the flow
(6_report.json), the achieved period (target - setup slack), instance area and
count, sequential cells, the detailed router's DRC count, the annotated power
and the period it was measured at, the cycles the traced run took (power.txt's
activity_cycles: the power workload, qcif-11x9 within the subset, four
pictures — mit_driver.POWER_STREAM), and the energy per frame: power x period x
cycles / 4; 1 W x 1 ps = 1 pJ; and the gate-level gate, from <out>/gate-<variant>.log
(mit_driver.py): `pass` with the streams it held equal, `FAIL`, or blank when it did
not run. A point with no 6_report.json is a row of blanks, not a missing row.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FRAMES_TRACED = 4       # mit_driver.POWER_STREAM: qcif-11x9 within the subset, an IDR and three P


def worst_path(rpt: Path) -> tuple[str, str]:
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


def power(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return dict(l.split("\t", 1) for l in path.read_text().splitlines()
                if "\t" in l and not l.startswith("#"))


def glsim(log: Path) -> str:
    if not log.exists():
        return ""
    text = log.read_text().splitlines()
    n = sum(1 for l in text if l.startswith(("matrix ", "subset ")) and " equal " in l)
    return f"pass {n}" if "mit_driver: gate passed" in text else "FAIL"


def main() -> None:
    work, proot, top = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    points, rev = [p for p in sys.argv[4].split(",") if p], sys.argv[5]
    out = Path(sys.argv[6]) if len(sys.argv) > 6 else None
    print(f"# MIT's decoder as mkH264Mit (line buffers on FakeRAM macros), h264's config.mk "
          f"settings and SDC, by designs/h264/experiments/mit-baseline/run.sh at {rev}")
    print("# achieved_ps = target_ps - setup_ws; area = ORFS instance area; power = power.sh, "
          "VCD-annotated, TT/RVT, at power_ps; energy_pj_frame = power x power_ps x cycles / "
          f"{FRAMES_TRACED} frames")
    print("point\trtl\ttarget_ps\tsetup_ws_ps\tachieved_ps\tclosed\tarea_um2\tinstances\tflops\t"
          "hold_ws_ps\tdrc\tglsim\tpower_ps\tpower_mw\tcycles\tenergy_pj_frame\tcoverage_pct\tstart\tend")
    for pt in points:
        rtl, ps = pt.split("@")
        v = f"{rtl}_clk{ps}ps"
        f = work / "logs" / "asap7" / top / v / "6_report.json"
        if not f.exists():
            print(f"{pt}\t{rtl}\t{ps}" + "\t" * 16)
            continue
        r = json.loads(f.read_text())

        def g(k: str):
            return next((r[x] for x in r if x.endswith(k)), float("nan"))

        ws = g("timing__setup__ws")
        ach = int(ps) - ws
        route = work / "logs" / "asap7" / top / v / "5_2_route.json"
        drc = json.loads(route.read_text()).get("detailedroute__route__drc_errors", float("nan")) \
            if route.exists() else float("nan")
        kv = power(proot / v / "power.txt")
        pw = float(kv.get("total_w", "nan"))
        pps = float(kv.get("clock_period_ps", "nan"))
        cyc = float(kv.get("activity_cycles", "nan"))
        gl = glsim(out / f"gate-{v}.log") if out else ""
        start, end = worst_path(work / "reports" / "asap7" / top / v / "6_finish.rpt")
        print(f"{pt}\t{rtl}\t{ps}\t{ws:.1f}\t{ach:.0f}\t{'yes' if ws >= 0 else 'no'}\t"
              f"{g('design__instance__area'):.1f}\t{g('design__instance__count'):.0f}\t"
              f"{g('count__class:sequential_cell'):.0f}\t{g('timing__hold__ws'):.1f}\t{drc:.0f}\t{gl}\t"
              f"{pps:.0f}\t{pw * 1e3:.2f}\t{cyc:.0f}\t{pw * pps * cyc / FRAMES_TRACED:.2f}\t"
              f"{kv.get('activity_coverage_pct', '')}\t{start}\t{end}")


if __name__ == "__main__":
    main()
