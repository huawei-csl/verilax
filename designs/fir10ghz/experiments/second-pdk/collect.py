#!/usr/bin/env python3
"""second-pdk's collector: every routed point into points.tsv, the pair judged into summary.tsv.

    collect.py <out> <top> --asap7-ps 113 --ng45-ps 275 [--firn-ps <ps>] [--commit <sha>] [--firn-commit <sha>]

A point is ORFS variant `<platform>-<arm>-s<seed>` (nangate45's and firn7p5t's
carry `-<ps>ps`; only those at the run's target are read),
under <out>/<platform>/pnr. Per point, from its own 6_report.json and final
netlist: the achieved period (target − worst setup slack, the clock sweep's
arithmetic, so a miss still says where the layout can be clocked), ORFS's
register-to-register fmax as a period, the standard-cell area, and how many
full-/half-adder cells the netlist kept (the arm's mechanism, checked: `fa` has
some and `nofa` none).

Per (platform, metric) the pair is judged against that platform's own floor —
the larger of the two arms' spreads over the seeds (HAR-NOISE's definition, the
spread of N permuted runs, never less than 0.01): a difference of medians no
larger than the floor, or two arms whose ranges overlap, is **within noise**;
otherwise it is a gain or a loss for `nofa`. Lower is better for every metric.
`arms apart` says on its own whether every seed of one arm beat every seed of
the other — reported beside the verdict, never instead of it: a noisy arm can
be wholly separated and still within its own spread.
The ASAP7 row's sign is the claim; another platform **holds** it when its own
verdict has the same sign, **reverses** it on the opposite sign, and is
**within noise** otherwise. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

UNIT_PS = {"asap7": 1.0, "nangate45": 1000.0, "firn7p5t": 1000.0}   # liberty time unit, in ps
ADDERS = {
    "asap7": re.compile(r"^\s*(FAx1|HAxp5)_ASAP7_75t_\w+\s", re.M),
    "nangate45": re.compile(r"^\s*(FA_X1|HA_X1)\s", re.M),
    "firn7p5t": re.compile(r"^\s*(FAx1|HAx1)_firn_\w+\s", re.M),
}
METRICS = [("period_ps", "achieved period, ps"),
           ("fmax_period_ps", "reg→reg period (ORFS fmax), ps"),
           ("area_um2", "standard-cell area, µm²")]
NAME = re.compile(r"^(?P<plat>[a-z0-9]+)-(?P<arm>fa|nofa)-s(?P<seed>\d+)(?:-(?P<ps>\d+)ps)?$")


def route_drc(logdir: Path) -> int | None:
    """The detailed router's own DRC count (5_2_route.json); 6_report.json has none."""
    f = logdir / "5_2_route.json"
    return json.loads(f.read_text()).get("detailedroute__route__drc_errors") if f.is_file() else None


def points(out: Path, top: str, target: dict[str, float]) -> list[dict]:
    rows = []
    for plat, unit in UNIT_PS.items():
        logs = out / plat / "pnr" / "logs" / plat / top
        if not logs.is_dir() or target.get(plat) is None:
            continue
        for d in sorted(logs.iterdir()):
            m = NAME.match(d.name)
            if not m or m["plat"] != plat:
                continue
            if plat != "asap7" and float(m["ps"] or -1) != target[plat]:
                continue                       # another probe's period
            rep = d / "6_report.json"
            if not rep.is_file():
                rows.append({"platform": plat, "arm": m["arm"], "seed": int(m["seed"]),
                             "variant": d.name, "status": "no 6_report.json"})
                continue
            j = json.loads(rep.read_text())
            ws = j["finish__timing__setup__ws"] * unit
            fmax = j.get("finish__timing__fmax__clock:core_clock") or j.get("finish__timing__fmax")
            net = out / plat / "pnr" / "results" / plat / top / d.name / "6_final.v"
            adders = len(ADDERS[plat].findall(net.read_text())) if net.is_file() else None
            rows.append({
                "platform": plat, "arm": m["arm"], "seed": int(m["seed"]), "variant": d.name,
                "status": "routed", "target_ps": target[plat],
                "ws_ps": round(ws, 2),
                "period_ps": round(target[plat] - ws, 2),
                "fmax_period_ps": round(1e12 / fmax, 2) if fmax else None,
                "area_um2": round(j["finish__design__instance__area__stdcell"], 1),
                "adder_cells": adders,
                "hold_ws_ps": round(j["finish__timing__hold__ws"] * unit, 2),
                "drc": route_drc(d),
            })
    return rows


def judge(rows: list[dict]) -> list[dict]:
    out = []
    for plat in UNIT_PS:
        for key, label in METRICS:
            arm = {a: [r[key] for r in rows if r["platform"] == plat and r["arm"] == a
                       and r.get(key) is not None] for a in ("fa", "nofa")}
            if not arm["fa"] or not arm["nofa"]:
                continue
            med = {a: statistics.median(v) for a, v in arm.items()}
            floor = max(0.01, *(max(v) - min(v) for v in arm.values()))
            delta = med["nofa"] - med["fa"]
            apart = max(arm["nofa"]) < min(arm["fa"]) or min(arm["nofa"]) > max(arm["fa"])
            if abs(delta) <= floor or not apart:
                verdict = "within noise"
            else:
                verdict = "gain" if delta < 0 else "loss"
            out.append({
                "platform": plat, "metric": key, "label": label,
                "n_fa": len(arm["fa"]), "n_nofa": len(arm["nofa"]),
                "fa_median": round(med["fa"], 2), "fa_range": f"{min(arm['fa'])}–{max(arm['fa'])}",
                "nofa_median": round(med["nofa"], 2), "nofa_range": f"{min(arm['nofa'])}–{max(arm['nofa'])}",
                "delta": round(delta, 2), "delta_pct": round(100 * delta / med["fa"], 2),
                "floor": round(floor, 2), "apart": "yes" if apart else "no", "verdict": verdict,
            })
    ref = {s["metric"]: s["verdict"] for s in out if s["platform"] == "asap7"}
    for s in out:
        r = ref.get(s["metric"])
        if s["platform"] == "asap7" or r is None:
            s["vs_asap7"] = "—"
        elif s["verdict"] == "within noise" or r == "within noise":
            s["vs_asap7"] = "within noise" if s["verdict"] == "within noise" else f"{s['verdict']} (asap7 within noise)"
        else:
            s["vs_asap7"] = "holds" if s["verdict"] == r else "reverses"
    return out


def tsv(rows: list[dict], path: Path, head: str) -> None:
    keys: list[str] = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    lines = [head, "\t".join(keys)]
    lines += ["\t".join("" if r.get(k) is None else str(r.get(k)) for k in keys) for r in rows]
    path.write_text("\n".join(lines) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("top")
    ap.add_argument("--asap7-ps", type=float, required=True)
    ap.add_argument("--ng45-ps", type=float, required=True)
    ap.add_argument("--firn-ps", type=float, default=None)
    ap.add_argument("--commit", default="?")
    ap.add_argument("--firn-commit", default=None, help="the host-local Firn clone's commit")
    a = ap.parse_args()
    rows = points(a.out, a.top, {"asap7": a.asap7_ps, "nangate45": a.ng45_ps, "firn7p5t": a.firn_ps})
    if not rows:
        print("collect: no points under", a.out, file=sys.stderr)
        return 1
    head = f"# second-pdk at {a.commit}; asap7 {a.asap7_ps:g} ps, nangate45 {a.ng45_ps:g} ps"
    if a.firn_ps is not None:
        head += f", firn7p5t {a.firn_ps:g} ps (Firn {a.firn_commit or '?'})"
    tsv(rows, a.out / "points.tsv", head)
    summary = judge(rows)
    tsv(summary, a.out / "summary.tsv", head)
    print(head)
    print("| platform | metric | fa median (range) | nofa median (range) | Δ nofa − fa | floor | arms apart | verdict | vs asap7 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for s in summary:
        print(f"| {s['platform']} | {s['label']} | {s['fa_median']} ({s['fa_range']}) | "
              f"{s['nofa_median']} ({s['nofa_range']}) | {s['delta']:+} ({s['delta_pct']:+} %) | "
              f"{s['floor']} | {s['apart']} | {s['verdict']} | {s['vs_asap7']} |")
    missing = [r["variant"] for r in rows if r["status"] != "routed"]
    if missing:
        print("not routed:", ", ".join(missing))
    adders = {(r["platform"], r["arm"]): r["adder_cells"] for r in rows if r["status"] == "routed"}
    print("adder cells kept:", ", ".join(f"{p}/{arm} {n}" for (p, arm), n in sorted(adders.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
