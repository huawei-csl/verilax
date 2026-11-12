#!/usr/bin/env python3
"""The tables run.sh writes, read off ORFS's and power.sh's own records.

    table.py <out> <pnr-work> <power-root> <top> <points> <rev>   > points.tsv
    table.py --sloc <file>...                                       # generator size

Per point `<rtl>@<ps>`: setup and hold worst slack, the achieved period
(target - setup slack), instance area and count, sequential cells, the
detailed router's DRC count, the annotated power at the achieved period and
energy per sample (one sample per cycle, so E = P x T; 1 W x 1 ps = 1 pJ), and
the worst setup path's two ends from 6_finish.rpt. A point with no
6_report.json is a row of blanks, not a missing row.

`--sloc` counts a Python generator's source lines without blanks, comments or
docstrings — both front ends' sources carry long clause-quoting docstrings, and
a line count that included them would measure the prose.
"""
from __future__ import annotations

import ast
import io
import json
import sys
import tokenize
from pathlib import Path


def sloc(path: Path) -> int:
    src = path.read_text()
    doc_lines: set[int] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                doc_lines.update(range(body[0].lineno, body[0].end_lineno + 1))
    code: set[int] = set()
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                        tokenize.DEDENT, tokenize.ENDMARKER):
            continue
        for ln in range(tok.start[0], tok.end[0] + 1):
            if ln not in doc_lines:
                code.add(ln)
    return len(code)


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


def power(path: Path) -> tuple[float, str]:
    if not path.exists():
        return float("nan"), ""
    kv = dict(l.split("\t", 1) for l in path.read_text().splitlines() if "\t" in l and not l.startswith("#"))
    return float(kv.get("total_w", "nan")), kv.get("activity_coverage_pct", "")


def main() -> None:
    if sys.argv[1] == "--sloc":
        for f in sys.argv[2:]:
            print(f"{sloc(Path(f))}\t{f}")
        return
    out, work, proot, top, points, rev = (Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]),
                                          sys.argv[4], [p for p in sys.argv[5].split(",") if p], sys.argv[6])
    print(f"# fir6_top, pyCircuit (ref) against Spire, by designs/fir/experiments/spire/run.sh at {rev}")
    print("# achieved_ps = target_ps - setup_ws; setup at TT, hold at FF; SLVT; area = ORFS instance area;")
    print("# power = power.sh, VCD-annotated, at the achieved period; energy = power x achieved period")
    print("point\trtl\ttarget_ps\tsetup_ws_ps\tachieved_ps\tclosed\tarea_um2\tinstances\tflops\t"
          "hold_ws_ps\tdrc\tpower_mw\tenergy_pj\tcoverage_pct\tstart\tend")
    for pt in points:
        rtl, ps = pt.split("@")
        v = f"spire_{rtl}_clk{ps}ps"
        f = work / "logs" / "asap7" / top / v / "6_report.json"
        if not f.exists():
            print(f"{pt}\t{rtl}\t{ps}" + "\t" * 13)
            continue
        r = json.loads(f.read_text())

        def g(k: str):
            return next((r[x] for x in r if x.endswith(k)), float("nan"))

        ws = g("timing__setup__ws")
        ach = int(ps) - ws
        nff = g("count__class:sequential_cell")
        route = work / "logs" / "asap7" / top / v / "5_2_route.json"
        drc = json.loads(route.read_text()).get("detailedroute__route__drc_errors", float("nan")) \
            if route.exists() else float("nan")
        pw, cov = power(proot / v / "power.txt")
        start, end = worst_path(work / "reports" / "asap7" / top / v / "6_finish.rpt")
        print(f"{pt}\t{rtl}\t{ps}\t{ws:.1f}\t{ach:.0f}\t{'yes' if ws >= 0 else 'no'}\t"
              f"{g('design__instance__area'):.1f}\t{g('design__instance__count'):.0f}\t{nff:.0f}\t"
              f"{g('timing__hold__ws'):.1f}\t{drc:.0f}\t{pw * 1e3:.2f}\t{pw * ach:.2f}\t{cov}\t{start}\t{end}")


if __name__ == "__main__":
    main()
