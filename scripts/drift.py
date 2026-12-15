#!/usr/bin/env python3
"""Drift: each early estimate held to the figure that later replaced it.

    scripts/drift.py --build designs/fir/build [--variant base] [--top fir6_top]
    scripts/drift.py --build <build> --print        # check, write nothing

Synthesis states an area and an fmax before anything is placed, and the routed
layout measures both again. The ratio of the two is the estimate's error, and
the harness's own tree states a limit on each ratio
(`docs/ndf-harness/20-behavior/drift.md`, HAR-DRIFT-*). `LIMITS` below names the
clause each band comes from and `scripts/tests/test_drift.py` holds the two to
each other both ways. `hdl/scripts/perf_compare.py` reads its per-trace band
from here too, so every drift limit has one home.

A pair outside its limit is OUTSIDE and makes the stage PARTIAL (exit 2), not
FAIL: the limits are report-only until a decision promotes them (D-0041). A
pair whose early end exists and whose late end does not is `unchecked`, never
`within`; one neither end of which this design writes is `n/a`, with the
reason. Power is `n/a` on every design today: no stage before `pnr` writes one.

Writes `<build>/drift/drift.txt` (one row per pair) and
`<build>/drift/stimulus.tsv` (the tally: `compared` pairs, `matched` within).
Exit 0 when every checked pair is within, 2 when one is OUTSIDE or unchecked,
42 (MISSING) when there is no routed record to compare against, 1 when a
record is unreadable.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # scripts/verdict.py
import verdict as V  # noqa: E402

WITHIN, OUTSIDE, UNCHECKED, NA = "within", "OUTSIDE", "unchecked", "n/a"
MISSING = V.MISSING

# clause -> (low, high, what the ratio is). Both ends included (HAR-DRIFT-001).
LIMITS: dict[str, tuple[float, float, str]] = {
    "HAR-DRIFT-002": (0.5, 1.5, "routed design area / synthesised cell area"),
    "HAR-DRIFT-003": (0.5, 10.0, "routed fmax / synthesised fmax"),
    "HAR-DRIFT-004": (0.25, 4.0, "esl cycles / RTL last-retire cycle, per drained trace"),
}

CHIP_AREA = re.compile(r"Chip area for (?:top )?module\s+'?\\?([^':]+)'?:\s*([0-9.eE+-]+)")


@dataclass
class Pair:
    clause: str      # the HAR-DRIFT-* clause, or "" for a pair no clause limits yet
    figure: str      # area_um2 | fmax_mhz | power_mw
    early: str       # the early figure as printed, or ""
    late: str        # the routed figure as printed, or ""
    ratio: float | None
    verdict: str
    said: str        # the numbers, or why there are none


def judge(clause: str, ratio: float) -> str:
    """WITHIN or OUTSIDE for one ratio against its clause's band."""
    lo, hi, _ = LIMITS[clause]
    return WITHIN if lo <= ratio <= hi else OUTSIDE


def band(clause: str) -> str:
    lo, hi, _ = LIMITS[clause]
    return f"[{lo:g}, {hi:g}]"


def facts_of(path: Path) -> dict[str, str]:
    """A stage record's `key<TAB>value` lines (area.txt, pnr.txt)."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("#") or "\t" not in line:
            continue
        k, _, rest = line.partition("\t")
        out.setdefault(k.strip(), rest.split("\t")[0].strip())
    return out


def chip_area(path: Path, top: str | None) -> str:
    """yosys `stat`'s chip area for the top module, as printed, or ""."""
    if not path.is_file():
        return ""
    hits = CHIP_AREA.findall(path.read_text(errors="replace"))
    for mod, area in reversed(hits):
        if top is None or mod.strip() == top:
            return area
    return ""


def num(text: str) -> float | None:
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    return v if v == v else None   # NaN is not a figure


def pnr_record(build: Path, variant: str) -> Path:
    return build / "pnr" / ("pnr.txt" if variant == "base" else f"pnr-{variant}.txt")


def synth_stat(build: Path, top: str | None, variant: str) -> Path | None:
    """ORFS's own synthesis report for this variant, when `synth` is ORFS's front end."""
    root = build / "pnr" / "reports" / "asap7"
    if top:
        p = root / top / variant / "synth_stat.txt"
        return p if p.is_file() else None
    found = sorted(root.glob(f"*/{variant}/synth_stat.txt"))
    return found[0] if len(found) == 1 else None


def _pair(clause: str, figure: str, early: str, late: str, early_from: str, late_from: str) -> Pair:
    e, l = num(early), num(late)
    if e is None and l is None:
        return Pair(clause, figure, early, late, None, NA,
                    f"neither {early_from} nor {late_from} states it")
    if e is None:
        return Pair(clause, figure, early, late, None, UNCHECKED,
                    f"{late_from} says {late}; {early_from} states no {figure}")
    if l is None:
        return Pair(clause, figure, early, late, None, UNCHECKED,
                    f"{early_from} says {early}; {late_from} states no {figure}")
    if e <= 0:
        return Pair(clause, figure, early, late, None, UNCHECKED,
                    f"{early_from}'s {figure} is {early}, not a figure a ratio can be taken over")
    r = l / e
    return Pair(clause, figure, early, late, r, judge(clause, r),
                f"{late} / {early} = {r:.3f}, limit {band(clause)}")


def check(build: Path, variant: str = "base", top: str | None = None) -> list[Pair]:
    """Every synth -> pnr pair this design writes, judged. Raises FileNotFoundError
    when the routed record is absent: without it there is nothing to drift to."""
    pnr = pnr_record(build, variant)
    if not pnr.is_file():
        raise FileNotFoundError(pnr)
    late = facts_of(pnr)
    area_txt = build / "synth" / "area.txt"
    stat = synth_stat(build, top, variant)
    pairs: list[Pair] = []
    if area_txt.is_file():
        early = facts_of(area_txt)
        src = "synth/area.txt"
        pairs.append(_pair("HAR-DRIFT-002", "area_um2", early.get("area_um2", ""),
                           late.get("design_area_um2", ""), src, pnr.name))
        pairs.append(_pair("HAR-DRIFT-003", "fmax_mhz", early.get("fmax_mhz", ""),
                           late.get("fmax_mhz", ""), src, pnr.name))
    elif stat is not None:
        src = "synth_stat.txt"
        pairs.append(_pair("HAR-DRIFT-002", "area_um2", chip_area(stat, top),
                           late.get("design_area_um2", ""), src, pnr.name))
        pairs.append(Pair("HAR-DRIFT-003", "fmax_mhz", "", late.get("fmax_mhz", ""), None, NA,
                          "synth is ORFS's own front end here, which writes no pre-layout fmax"))
    else:
        for clause, fig, key in (("HAR-DRIFT-002", "area_um2", "design_area_um2"),
                                 ("HAR-DRIFT-003", "fmax_mhz", "fmax_mhz")):
            pairs.append(Pair(clause, fig, "", late.get(key, ""), None, UNCHECKED,
                              f"{pnr.name} says {late.get(key) or 'nothing'}; no synth record "
                              f"(synth/area.txt or synth_stat.txt) to hold it to"))
    pairs.append(Pair("", "power_mw", "", "", None, NA,
                      "no stage before pnr writes a power figure (HAR-DRIFT-001)"))
    return pairs


def tally(pairs: list[Pair]) -> dict[str, object]:
    checked = [p for p in pairs if p.verdict in (WITHIN, OUTSIDE)]
    return {
        "subject": "synth's area and fmax (the early estimate) against pnr's (the routed result)",
        "oracle": "limits",     # flow_report.ORACLE_KINDS
        "level": "drift",
        "band": "HAR-DRIFT-002 " + band("HAR-DRIFT-002") + ", HAR-DRIFT-003 " + band("HAR-DRIFT-003"),
        "compared": len(checked),
        "matched": sum(p.verdict == WITHIN for p in checked),
        "outside": sum(p.verdict == OUTSIDE for p in pairs),
        "unchecked": sum(p.verdict == UNCHECKED for p in pairs),
        "n/a": sum(p.verdict == NA for p in pairs),
    }


def write(build: Path, pairs: list[Pair]) -> Path:
    out = build / "drift"
    out.mkdir(parents=True, exist_ok=True)
    cols = ("figure", "clause", "early", "late", "ratio", "verdict", "said")
    with (out / "drift.txt").open("w") as fh:
        fh.write("# synth -> pnr drift, one row per figure (docs/ndf-harness HAR-DRIFT-*);\n"
                 "# report-only: OUTSIDE makes the stage PARTIAL, never FAIL (D-0041)\n")
        fh.write("\t".join(cols) + "\n")
        for p in pairs:
            fh.write("\t".join((p.figure, p.clause or "-", p.early or "-", p.late or "-",
                                "-" if p.ratio is None else f"{p.ratio:.3f}",
                                p.verdict, p.said)) + "\n")
    with (out / "stimulus.tsv").open("w") as fh:
        for k, v in tally(pairs).items():
            fh.write(f"{k}\t{v}\n")
    return out / "drift.txt"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--variant", default="base")
    ap.add_argument("--top", default=None,
                    help="the top module, to find ORFS's synth_stat.txt where synth is ORFS's own")
    ap.add_argument("--print", dest="dry", action="store_true", help="check and print; write nothing")
    a = ap.parse_args(argv)
    try:
        pairs = check(a.build, a.variant, a.top)
    except FileNotFoundError as e:
        print(f"[drift] no {e.args[0]} -- run `pnr` first")
        return MISSING
    except (OSError, UnicodeError) as e:
        print(f"[drift] unreadable record: {e}")
        return 1
    for p in pairs:
        print(f"[drift] {p.figure:<9} {p.clause or '-':<14} {p.verdict:<9} {p.said}")
    if not a.dry:
        print(f"[drift] table: {write(a.build, pairs)}")
    bad = [p for p in pairs if p.verdict in (OUTSIDE, UNCHECKED)]
    if bad:
        print(f"[drift] PARTIAL: {len(bad)} pair(s) not within their limit — "
              + "; ".join(f"{p.clause} {p.figure} {p.verdict}" for p in bad)
              + " (report-only, D-0041)")
        return V.PARTIAL
    return 0


if __name__ == "__main__":
    sys.exit(main())
