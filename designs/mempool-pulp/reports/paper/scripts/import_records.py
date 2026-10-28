#!/usr/bin/env python3
"""Snapshot the mempool variant's measurement records into this paper's data/.

TODO #R9, variant `mempool-pulp`. This tree has no RTL of its own yet (it
forks from designs/mempool/'s when #141c and #141d have built what it changes,
ndf/README.md), so every measured number in this paper is a measurement of the
mempool variant's RTL that this variant's deltas leave unchanged. Which ones
those are is decided by scripts/isa_delta.py and by make_figures.py's
TRANSFER table, not here: this script only copies the records, so that the
paper builds from a fixed snapshot and says which one.

It refuses a record taken on RTL, software or tests that have changed since:
the snapshot would then describe another design.

    python3 designs/mempool-pulp/reports/paper/scripts/import_records.py
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
REPO = PAPER.parents[3]
SRC = REPO / "designs" / "mempool" / "reports" / "paper" / "data"     # read only
INPUTS = ("designs/mempool/hw", "designs/mempool/sw", "designs/mempool/tests")


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=REPO, text=True, capture_output=True, check=True).stdout.strip()


def main() -> int:
    runs = json.loads((SRC / "runs.json").read_text())
    tile = json.loads((SRC / "tile.json").read_text())
    if runs.get("rtl_sw_dirty"):
        raise SystemExit("import_records: the mempool record was taken on uncommitted RTL or software")
    moved = git("diff", "--name-only", runs["commit"], "HEAD", "--", *INPUTS)
    if moved:
        raise SystemExit(f"import_records: {len(moved.splitlines())} RTL/software/test files changed since "
                         f"the record's commit {runs['commit']}; re-measure the mempool variant first")
    prov = {"imported_by": "designs/mempool-pulp/reports/paper/scripts/import_records.py",
            "imported_on": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "imported_at_commit": git("rev-parse", "--short", "HEAD"),
            "inputs_unchanged_since_record": list(INPUTS)}
    for name, rec, src in (("mempool_runs.json", runs, "runs.json"), ("mempool_tile.json", tile, "tile.json")):
        rec = {"import": {**prov, "source": f"designs/mempool/reports/paper/data/{src}",
                          "source_last_commit": git("log", "-1", "--format=%h", "--", str(SRC / src))},
               **rec}
        (PAPER / "data" / name).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"wrote data/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
