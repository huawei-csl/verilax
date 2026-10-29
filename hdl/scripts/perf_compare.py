#!/usr/bin/env python3
"""perf_compare.py — an ESL model's cycle counts against the RTL's, per trace (TODO #131b).

    perf_compare.py --build <build>            the `perf` stage

The `perf` rung of the oracle ladder (README § "Models and oracle levels"). The
`esl` stage replays a design's corpus through its performance model and writes
`<build>/esl/corpus.tsv`, a cycle count per trace; `sweep` replays the same
corpus on the RTL and keeps each trace's retire log beside its
`sweep-summary.tsv`. This joins the two by trace name.

THE RTL'S COUNT IS ITS LAST RETIRE, NOT THE SWEEP'S `cycles` COLUMN. That column
is the budget a trace was run for (records x 25 + 2000, clipped at the cap), so
it is the same number whatever the design did. The cycle the RTL actually
finished on is the last row of `<trace>.v.retire` — the Verilog's log, not the
generated model's, because the subject here is the RTL. Its first column is the
cycle; everything after it is the design's.

A count is compared only when the RTL DRAINED: the run was not capped, and the
log then fell quiet for at least `QUIET` cycles before the budget ran out —
the same window the design's driver uses to call silence with work left a
stall. A capped run's last retire is a lower bound, and one that retired up to
its budget never finished: either would be a smaller number reported as the
answer. Both are listed, with their state, and never counted.

REPORT-ONLY (#131a, decided 2026-10-29). No band is agreed yet, so there is no
pass or fail per trace: the stage records each ratio and a tally whose oracle
is `unbanded`, which the report prints apart from the matched/compared totals.
When a band is chosen it goes here as `BAND`, and `matched` is what lands
inside it.

Writes `<build>/perf/perf.tsv` (one row per trace) and
`<build>/perf/stimulus.tsv`. Exit 0 with any spread, 1 when an input is
unreadable or no trace could be compared, 42 (MISSING) when the design has no
`esl` corpus or no `sweep` summary to join.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

QUIET = 2000          # cycles of silence before the budget that make a run drained
MISSING = 42


def read_tsv(path: Path) -> list[dict[str, str]]:
    """Rows of a header-first TSV, `#` comment lines skipped."""
    lines = [l for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]
    if not lines:
        return []
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:]]


def last_retire(path: Path) -> int | None:
    """The cycle of the last row of a retire log, or None for one with no rows."""
    last = None
    with path.open() as fh:
        for line in fh:
            tok = line.split(None, 1)
            if tok and not tok[0].startswith("#"):
                last = int(tok[0])
    return last


def rtl_state(row: dict[str, str], retire: Path) -> tuple[str, int | None]:
    """(drained|capped|undrained|no-log, last retire cycle) for one sweep row."""
    if not retire.is_file():
        return "no-log", None
    last = last_retire(retire)
    if last is None:
        return "undrained", None
    if row.get("capped") == "yes":
        return "capped", last
    if int(row["cycles"]) - last < QUIET:
        return "undrained", last
    return "drained", last


def compare(build: Path) -> tuple[list[dict], dict]:
    esl = {r["trace"]: r for r in read_tsv(build / "esl" / "corpus.tsv")}
    sys_dir = build / "backends" / "sys"
    rows = []
    for s in read_tsv(sys_dir / "sweep-summary.tsv"):
        t = s["trace"]
        e = esl.get(t)
        state, last = rtl_state(s, sys_dir / f"{t}.v.retire")
        row = {"trace": t, "records": s.get("records", ""),
               "esl_cycles": "", "rtl_cycles": "" if last is None else str(last),
               "rtl_state": state, "ratio": ""}
        if e is None or e.get("status") != "ok":
            row["rtl_state"] = f"{state}; esl {'absent' if e is None else e.get('status')}"
        else:
            row["esl_cycles"] = e["cycles"]
            if state == "drained" and last:
                row["ratio"] = f"{int(e['cycles']) / last:.3f}"
        rows.append(row)
    ratios = [float(r["ratio"]) for r in rows if r["ratio"]]
    tally = {
        "subject": "the ESL model (`esl`) against the RTL's retire log (`sweep`)",
        "oracle": "unbanded",
        "level": "perf",
        "band": "none",
        "traces": len(rows),
        "compared": len(ratios),
        "capped": sum(r["rtl_state"].startswith("capped") for r in rows),
        "undrained": sum(r["rtl_state"].startswith(("undrained", "no-log")) for r in rows),
        "cycles": sum(int(r["rtl_cycles"]) for r in rows if r["ratio"]),
    }
    if ratios:
        tally["ratio_geomean_x1000"] = round(1000 * math.exp(sum(map(math.log, ratios)) / len(ratios)))
        tally["ratio_min_x1000"] = round(1000 * min(ratios))
        tally["ratio_max_x1000"] = round(1000 * max(ratios))
    return rows, tally


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", type=Path, required=True)
    a = ap.parse_args(argv)
    for need, by in ((a.build / "esl" / "corpus.tsv", "esl"),
                     (a.build / "backends" / "sys" / "sweep-summary.tsv", "sweep")):
        if not need.is_file():
            print(f"[perf] no {need} -- run `{by}` first")
            return MISSING
    rows, tally = compare(a.build)
    out = a.build / "perf"
    out.mkdir(parents=True, exist_ok=True)
    cols = ("trace", "records", "esl_cycles", "rtl_cycles", "rtl_state", "ratio")
    with (out / "perf.tsv").open("w") as fh:
        fh.write("# esl cycles / RTL last-retire cycle, per trace; report-only, no band (#131a)\n")
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(r[c] for c in cols) + "\n")
    with (out / "stimulus.tsv").open("w") as fh:
        for k, v in tally.items():
            fh.write(f"{k}\t{v}\n")
    for r in rows:
        print(f"{r['trace']:<60} esl {r['esl_cycles']:>8}  rtl {r['rtl_cycles']:>8}  "
              f"{r['ratio'] or r['rtl_state']:>10}")
    if not tally["compared"]:
        print(f"[perf] no trace compared: {tally['traces']} joined, "
              f"{tally['capped']} capped, {tally['undrained']} undrained")
        return 1
    print(f"[perf] {tally['compared']} of {tally['traces']} traces compared, esl/rtl "
          f"geomean {tally['ratio_geomean_x1000'] / 1000:.3f} "
          f"(min {tally['ratio_min_x1000'] / 1000:.3f}, max {tally['ratio_max_x1000'] / 1000:.3f}); "
          f"{tally['capped']} capped, {tally['undrained']} undrained; no band, report-only")
    print(f"[perf] table: {out / 'perf.tsv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
