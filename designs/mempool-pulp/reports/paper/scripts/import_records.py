#!/usr/bin/env python3
"""Snapshot the mempool variant's measurement records into this paper's data/.

TODO #R9, variant `mempool-pulp`. Since edition two (2026-11-03) this
tree's own RTL is measured (scripts/measure.py, data/runs.json); the mempool
variant's records are snapshot for two uses only: its kernel runs, set beside
ours so the paper can say what this variant's deltas change, and its network
study (Figs. 4 and 5, tests/mempool_net.py), which runs traffic generators in
the cores' place on the interconnect this variant inherits. Which use is which
is make_figures.py's TRANSFER table; this script only copies the records, so
that the paper builds from a fixed snapshot and says which one.

It refuses a kernel record taken on RTL, programs or testbench that have
changed since: the snapshot would then describe another design. The runner
(tests/mempool_sim.py) and the gate-netlist tests are left out of that check:
since 1aa214f they changed only which programs the gate-netlist legs run.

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
INPUTS = ("designs/mempool/hw", "designs/mempool/sw", "designs/mempool/tests/sw", "designs/mempool/tests/tb")


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=REPO, text=True, capture_output=True, check=True).stdout.strip()


def main() -> int:
    runs = json.loads((SRC / "runs.json").read_text())
    tile = json.loads((SRC / "tile.json").read_text())
    net = json.loads((SRC / "net.json").read_text())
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
    todo = [("mempool_runs.json", runs, "runs.json"), ("mempool_tile.json", tile, "tile.json"),
            ("mempool_net.json", net, "net.json")]
    # the 256-core runs (the mempool tree's #141p), set beside ours (#148f) under the same check
    full = SRC / "runs256.json"
    if full.exists():
        runs256 = json.loads(full.read_text())
        if runs256.get("rtl_sw_dirty"):
            raise SystemExit("import_records: the mempool runs256 record was taken on uncommitted RTL or software")
        moved = git("diff", "--name-only", runs256["commit"], "HEAD", "--", *INPUTS)
        if moved:
            raise SystemExit(f"import_records: {len(moved.splitlines())} RTL/software/test files changed since "
                             f"runs256.json's commit {runs256['commit']}; re-run its measure256 first")
        todo.append(("mempool_runs256.json", runs256, "runs256.json"))
    for name, rec, src in todo:
        rec = {"import": {**prov, "source": f"designs/mempool/reports/paper/data/{src}",
                          "source_last_commit": git("log", "-1", "--format=%h", "--", str(SRC / src))},
               **rec}
        (PAPER / "data" / name).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"wrote data/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
