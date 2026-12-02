#!/usr/bin/env python3
r"""Write the reproduction report (TODO #141h) from its ledger and the paper's records.

The ledger (ledger.yaml) has one row per number or claim of the paper, grouped by
figure and table: the paper's value, the tolerance kind of VER-TOL-001, the
D-*s the number rests on and the TODO item that owes the measurement. A row
either names where ours comes from in the records -- `measure:`, a metric of
../paper/data/derived.json (the 16-core reduced clusters) and derived256.json
(the 256-core cluster, TODO #141p) -- or states ours and its verdict itself.

A measured row's verdict is computed here, by VER-TOL-001 (D-0021): at 256
cores inside the tolerance is `reproduced`, outside it `deviates`; with only
the reduced clusters it is `not run`, followed by what they indicate. A
criterion's verdict is its worst row's. `deviates` must name its cause; until a
row's `cause:` does, the report says the cause is still owed.

The records keep the commit id each run was taken at; the report cites it as
today's id through commit-ids.tsv, since the history was rewritten.

    python3 designs/mempool/reports/reproduction/make_report.py           # writes README.md
    python3 designs/mempool/reports/reproduction/make_report.py --check   # ledger lint only
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parents[1]
LEDGER = HERE / "ledger.yaml"
REPORT = HERE / "README.md"
COMMIT_IDS = HERE / "commit-ids.tsv"     # a record's commit id -> today's (the history was rewritten)
DATA = DESIGN / "reports" / "paper" / "data"
ACCEPTANCE = DESIGN / "ndf" / "50-verification" / "acceptance.md"
DECISIONS = DESIGN / "ndf" / "decisions"

CONFIGS = ("g4t2c2", "g1t4c4", "g2t2c4")
FULL_CORES = 256
# the reproduction clauses of acceptance.md, one criterion each (TODO #141g)
CRITERIA = ("VER-LAT-001", "VER-NET-001", "VER-HYB-001", "VER-IC-001", "VER-AXI-001", "VER-DMA-001",
            "VER-KERN-001", "VER-SCALE-001", "VER-BRK-001", "VER-DBUF-001", "VER-APP-001",
            "VER-EPI-001", "VER-AREA-001", "VER-POW-001", "VER-TIME-001")
VERDICTS = ("reproduced", "deviates", "not reproduced", "not run")
# VER-TOL-001's kinds: (how it is normalised, passes(ours, paper))
KINDS = {
    "exact": ("exact by construction", lambda o, p: o == p),
    "text": ("cycle-derived, ±5 % of the paper's", lambda o, p: abs(o - p) <= 0.05 * abs(p)),
    "plot": ("plot read-off, ±5 % of the full axis", lambda o, p: abs(o - p) <= 5),
    "cycles-share": ("share of cycles, ±5 points", lambda o, p: abs(o - p) <= 5),
    "share": ("share of area or power, ±10 points", lambda o, p: abs(o - p) <= 10),
    "tech-abs": ("technology-normalised (D-0020), ±25 %", lambda o, p: abs(o - p) <= 0.25 * abs(p)),
    "tech-ratio": ("technology-normalised ratio (D-0020), ±15 %", lambda o, p: abs(o - p) <= 0.15 * abs(p)),
    "claim": ("the same direction or order", None),
}


def load_records() -> tuple[dict, dict | None]:
    red = json.loads((DATA / "derived.json").read_text())
    p256 = DATA / "derived256.json"
    full = json.loads(p256.read_text()) if p256.exists() else None
    gaps = DATA / "gaps256.json"             # the rows no other record makes (measure_gaps.py)
    if full is not None and gaps.exists():
        g = json.loads(gaps.read_text())
        full["gaps"] = {"date": g["date"], "commit": g["commit"], "latency_all": g["latency_all"]}
        full["losses"] = {f"{a}/{k}": {"share": v} for a, s in g["losses"].items() for k, v in s.items()
                          if not k.startswith("instructions_")}
    return red, full


def commit_ids() -> dict[str, str | None]:
    """commit-ids.tsv: a record's commit id -> today's (None: in no rewrite map, no successor named)."""
    ids = {}
    for n, line in enumerate(COMMIT_IDS.read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split()
        if len(f) != 2 or not all(re.fullmatch(r"[0-9a-f]{7,40}|-", x) for x in f) or f[0] == "-":
            raise ValueError(f"{COMMIT_IDS.name}:{n}: not 'record-id<TAB>today-id' or '-': {line!r}")
        ids[f[0]] = None if f[1] == "-" else f[1]
    return ids


def cite(commit: str) -> str:
    """A record's commit id as the report cites it: today's id where the history was rewritten."""
    ids = commit_ids()
    if commit not in ids:
        return f"`{commit}`"
    if ids[commit] is None:
        return f"`{commit}` (the run's own commit, not in this history)"
    return f"`{ids[commit]}`"


def value(entry: dict, m: dict) -> float | None:
    """One configuration's value of a measured row, in the row's units (None: not recorded)."""
    if not isinstance(entry, dict) or m["metric"] not in entry:
        return None
    v = entry[m["metric"]]
    if m.get("per_core"):
        v /= entry["cores"]
    return v * 100 if m.get("percent") else v


def paper_value(row: dict) -> float:
    p = row["paper"]
    m = row["measure"]
    if m.get("per_core"):
        p /= FULL_CORES
        if m.get("percent"):
            p *= 100
    return p


def fmt(v: float, row: dict) -> str:
    d = row["measure"].get("digits", 2)
    s = f"{v:.{d}f}"
    return s + (" %" if row["measure"].get("percent") else "")


def measured(row: dict, red: dict, full: dict | None) -> tuple[str, str, str | None]:
    """(ours, verdict text, verdict) of a measured row."""
    m, kind = row["measure"], KINDS[row["kind"]][1]
    p = paper_value(row)
    key = m.get("item", row.get("item"))
    if full is not None and isinstance(full.get(m["table"]), dict):
        v = value(full[m["table"]].get(key), m)
        if v is not None:
            if kind(v, p):
                return f"**{fmt(v, row)}** (256c)", "`reproduced`", "reproduced"
            cause = row.get("cause") or "cause still owed"
            outside = row.get("outside", "deviates")     # `not reproduced`: the claimed loss is absent
            return f"**{fmt(v, row)}** (256c)", f"`{outside}` ({cause})", outside
    vals = {c: value(red.get(m["table"], {}).get(f"{c}/{key}"), m) for c in CONFIGS}
    vals = {c: v for c, v in vals.items() if v is not None}
    if not vals:
        return "not yet", "`not run`", "not run"
    lo, hi = min(vals.values()), max(vals.values())
    unit = " %" if m.get("percent") else ""
    a, b = fmt(lo, row).removesuffix(unit), fmt(hi, row).removesuffix(unit)
    ours = f"**{a}{unit}**" if a == b else f"**{a}–{b}{unit}**"
    inside = [c for c, v in vals.items() if kind(v, p)]
    if len(inside) == len(vals):
        ind = "`reproduced`"
    elif not inside:
        ind = "`deviates`" + (" (higher)" if lo > p else " (lower)" if hi < p else "")
    else:
        ind = f"`reproduced` on {', '.join(f'`{c}`' for c in inside)} only"
    return f"{ours} (16c)", f"`not run` → indicates {ind}", "not run"


def stated(row: dict) -> tuple[str, str, str]:
    v = row["verdict"]
    text = f"`{v}`"
    if row.get("indicates"):
        text += f" → indicates `{row['indicates']}`"
    if v in ("deviates", "not reproduced") and row.get("cause"):
        text += f" ({row['cause']})"
    return row.get("ours", "not yet"), text, v


def worst(verdicts: list[str]) -> str:
    for v in ("not run", "not reproduced", "deviates"):
        if v in verdicts:
            return v
    return "reproduced"


def check(ledger: dict) -> list[str]:
    """The ledger's own rules; each finding is one line."""
    errs = []
    clauses = set(re.findall(r"\{#(VER-[A-Z]+-\d{3})\}", ACCEPTANCE.read_text()))
    decisions = {p.stem for p in DECISIONS.glob("D-*.md")}
    seen = set()
    for sec in ledger["sections"]:
        for c in sec.get("clauses", []):
            if c not in clauses:
                errs.append(f"{sec['title']}: {c} is not a clause of acceptance.md")
            seen.add(c)
        for row in sec["rows"]:
            where = f"{sec['title']} / {row.get('item', '')} {row['quantity']}".strip()
            if row.get("kind") not in KINDS:
                errs.append(f"{where}: kind {row.get('kind')!r} is not one of VER-TOL-001's")
            for d in row.get("rests_on", []):
                if d not in decisions:
                    errs.append(f"{where}: {d} has no decision record")
            if "measure" in row:
                if row["kind"] == "claim":
                    errs.append(f"{where}: a text claim cannot be measured")
                if "verdict" in row:
                    errs.append(f"{where}: a measured row's verdict is computed, not stated")
                if not row.get("owner"):
                    errs.append(f"{where}: names no TODO item to owe its 256-core run")
                continue
            v = row.get("verdict")
            if v not in VERDICTS:
                errs.append(f"{where}: verdict {v!r} is not one of VER-TOL-001's four")
            if v == "deviates" and not row.get("cause"):
                errs.append(f"{where}: `deviates` must name its cause")
            if v == "not run" and not row.get("owner"):
                errs.append(f"{where}: `not run` must name what owes it")
            if row.get("indicates") and row["indicates"] not in VERDICTS[:3]:
                errs.append(f"{where}: indicates {row['indicates']!r}")
    for c in CRITERIA:
        if c not in seen:
            errs.append(f"{c}: no section of the ledger judges it")
    return errs


def render(ledger: dict, red: dict, full: dict | None) -> str:
    rec = red["macros"]
    out = [ledger["preamble"].rstrip(), "",
           "| Records | Date | Commit |", "| --- | --- | --- |",
           f"| [`paper/data/derived.json`](../paper/data/derived.json): {rec['RunCount']} RTL runs "
           f"on the 16-core reduced clusters | {rec['RunDate']} | {cite(rec['RunCommit'])} |"]
    if full is not None:
        r = full["record"]
        out.append(f"| [`paper/data/derived256.json`](../paper/data/derived256.json): the 256-core "
                   f"cluster | {r['date']} | {cite(r['commit'])} |")
        if "gaps" in full:
            out.append(f"| [`paper/data/gaps256.json`](../paper/data/gaps256.json): the all-pairs sweep and "
                       f"the applications' losses, 256c | {full['gaps']['date']} | {cite(full['gaps']['commit'])} |")
    else:
        out.append("| `paper/data/derived256.json`: the 256-core cluster | not yet (TODO #141p) | |")
    out += ["", ledger["reading"].rstrip(), ""]

    sections, summary = [], {}
    for sec in ledger["sections"]:
        rows, verdicts = [], []
        for row in sec["rows"]:
            ours, vtext, v = measured(row, red, full) if "measure" in row else stated(row)
            verdicts.append(v)
            paper = row.get("paper_text")
            if paper is None:
                paper = ("≈" if row.get("approx") else "") + str(row["paper"])
                if "measure" in row and row["measure"].get("percent") and not row["measure"].get("per_core"):
                    paper += " %"
                if "measure" in row and row["measure"].get("per_core"):
                    paper += f" (= {fmt(paper_value(row), row)} per core)" if not row["measure"].get("percent") \
                        else f" (= {fmt(paper_value(row), row)} of ideal)"
            item = f"{row['item']}: " if row.get("item") else ""
            owner = f" — {row['owner']}" if v == "not run" and row.get("owner") else ""
            rows.append(f"| {item}{row['quantity']} | {paper} | {ours} | {KINDS[row['kind']][0]} | "
                        f"{vtext}{owner} | {', '.join(row.get('rests_on', [])) or '—'} |")
        verdict = worst(verdicts)
        for c in sec.get("clauses", []):
            summary.setdefault(c, []).append((sec, verdict))
        sections += [f"### {sec['title']}", ""]
        if sec.get("note"):
            sections += [sec["note"].rstrip(), ""]
        sections += [("Criterion verdict" if sec.get("clauses") else "Verdict") + f": **`{verdict}`**" + (f" — owed by {sec['owner']}" if verdict == "not run" and sec.get("owner") else ""), "",
                     "| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |",
                     "| --- | --- | --- | --- | --- | --- |", *rows, ""]

    out += ["## Per criterion", "", "| Criterion | Figures and tables | Verdict | Owed by |", "| --- | --- | --- | --- |"]
    for c in CRITERIA:
        secs = summary.get(c, [])
        v = worst([x for _, x in secs]) if secs else "not run"
        owners = sorted({s["owner"] for s, x in secs if x == "not run" and s.get("owner")})
        out.append(f"| {c} | {'; '.join(s['title'] for s, _ in secs)} | `{v}` | {', '.join(owners) or '—'} |")
    out += ["", "## Per figure, table and headline claim", "", *sections]
    if ledger.get("closing"):
        out += [ledger["closing"].rstrip(), ""]
    return "\n".join(out).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="lint the ledger, write nothing")
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    ledger = yaml.safe_load(LEDGER.read_text())
    errs = check(ledger)
    for e in errs:
        print(f"ledger.yaml: {e}", file=sys.stderr)
    if errs or args.check:
        return 1 if errs else 0
    args.out.write_text(render(ledger, *load_records()))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
