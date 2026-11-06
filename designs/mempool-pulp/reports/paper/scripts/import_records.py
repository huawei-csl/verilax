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
since 1aa214f they changed only which programs the gate-netlist legs run. A
change in SIM_INVISIBLE is left out too, as the exact blobs before and after, so
that any later change to the same files still refuses.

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
# Changes under INPUTS read and found not to reach an RTL simulation, as (path,
# blob before, blob after); a record's commit need not be an ancestor of HEAD,
# so these are net file changes, not commits. Both are 245ddd4's: mp_sram's g_roc
# branch is under !Behav and every RTL model is built with -DMP_BEHAV_SRAM
# (tests/mempool_sim.py); hw/syn is synthesis's alone.
SIM_INVISIBLE: set[tuple[str, str, str]] = {
    ("designs/mempool/hw/rtl/mp_bank.sv", "6b264753b91c86f015b09ca84dba8ae73405f2ac", "fdeee66bc9c460d487b392fd9534b606e52ef03f"),
    ("designs/mempool/hw/syn/fakeram_bb.sv", "9cbe296cc65684401e9e9e0a4154a6fbeb5fe29e", "108d31aca8e2e31eb21269a0272914a61251dcc4"),
}
# the last commit whose mempool runs256.json predates #141s's class counters
PRE_COUNTER = "0851106"
# The commits a study record (Fig. 10's dma.json, §V-E's axi.json) may sit behind,
# each read for what it does to those studies: the network study's Topology, at
# its default, and its generators under a define (2b2fbc3); the studies' own
# parameters, at defaults for the other study (202c45e, 79c9820); #141s's counters, which no
# study program reads and which change no timing (3e8f5e6, 3b2e907; checked for
# the applications below); and synthesis's RO-cache macro, under !Behav (245ddd4).
STUDY_PASSES = {"2b2fbc3", "202c45e", "79c9820", "3e8f5e6", "3b2e907", "245ddd4"}


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=REPO, text=True, capture_output=True, check=True).stdout.strip()


def moved_since(commit: str) -> list[str]:
    """The files under INPUTS that differ from `commit` in a way that could change a run."""
    moved = []
    for line in git("diff", "--raw", "--abbrev=40", commit, "HEAD", "--", *INPUTS).splitlines():
        _, _, old, new, _, path = line.split(maxsplit=5)
        if (path, old, new) not in SIM_INVISIBLE:
            moved.append(path)
    return moved


def study_moved_since(commit: str) -> list[str]:
    """The commits since `commit` touching INPUTS that STUDY_PASSES does not name."""
    log = git("log", "--format=%h", f"{commit}..HEAD", "--", *INPUTS).split()
    return [c for c in log if not any(c.startswith(p) or p.startswith(c) for p in STUDY_PASSES)]


def main() -> int:
    runs = json.loads((SRC / "runs.json").read_text())
    tile = json.loads((SRC / "tile.json").read_text())
    net = json.loads((SRC / "net.json").read_text())
    if runs.get("rtl_sw_dirty"):
        raise SystemExit("import_records: the mempool record was taken on uncommitted RTL or software")
    moved = moved_since(runs["commit"])
    if moved:
        raise SystemExit(f"import_records: {moved} changed since "
                         f"the record's commit {runs['commit']}; re-measure the mempool variant first")
    prov = {"imported_by": "designs/mempool-pulp/reports/paper/scripts/import_records.py",
            "imported_on": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "imported_at_commit": git("rev-parse", "--short", "HEAD")}
    todo = [("mempool_runs.json", runs, "runs.json"), ("mempool_tile.json", tile, "tile.json"),
            ("mempool_net.json", net, "net.json")]
    # the 256-core runs (the mempool tree's #141p), set beside ours (#148f) under the same check
    full = SRC / "runs256.json"
    if full.exists():
        runs256 = json.loads(full.read_text())
        if runs256.get("rtl_sw_dirty"):
            raise SystemExit("import_records: the mempool runs256 record was taken on uncommitted RTL or software")
        moved = moved_since(runs256["commit"])
        if moved:
            raise SystemExit(f"import_records: {moved} changed since "
                             f"runs256.json's commit {runs256['commit']}; re-run its measure256 first")
        todo.append(("mempool_runs256.json", runs256, "runs256.json"))
    # The same 256-core runs before #141s's class counters, the like-for-like baseline:
    # this tree's instrumentation reads instret and cycles only, as that record's did,
    # while #141s's moves mempool's own kernels by up to 2.8 % through code placement
    # alone. Its RTL differs from today's by the counters, which do not change timing:
    # the applications, which that instrumentation does not touch, take the same cycles
    # in both records (checked here), so the input check above does not apply to it.
    pre = json.loads(git("show", f"{PRE_COUNTER}:{full.relative_to(REPO)}"))
    for a in ("raytrace", "bfs", "histeq"):
        x, y = [next(r for r in rec["runs"] if r["program"] == a) for rec in (pre, runs256)]
        if (x["parallel"], x["serial"]) != (y["parallel"], y["serial"]):
            raise SystemExit(f"import_records: {a} differs between the mempool 256-core records; "
                             "the class counters changed timing, so the older is no baseline")
    todo.append(("mempool_runs256_precounter.json", pre, "runs256.json"))
    # Fig. 10 and §V-E on the mempool tree (#141n, #141m), beside ours (#148f)
    for src in ("dma.json", "axi.json"):
        rec = json.loads((SRC / src).read_text())
        if rec.get("rtl_sw_dirty"):
            raise SystemExit(f"import_records: the mempool {src} was taken on uncommitted RTL or software")
        moved = study_moved_since(rec["commit"])
        if moved:
            raise SystemExit(f"import_records: {moved} touched the mempool RTL since {src}'s commit "
                             f"{rec['commit']}; read them, then pass them or re-run the study")
        todo.append((f"mempool_{src}", rec, src))
    for name, rec, src in todo:
        last = PRE_COUNTER if name == "mempool_runs256_precounter.json" else git("log", "-1", "--format=%h", "--", str(SRC / src))
        checked = {"inputs_unchanged_since_record": list(INPUTS)} if last != PRE_COUNTER else \
            {"applications_same_cycles_as_current_record": ["raytrace", "bfs", "histeq"]}
        if src in ("dma.json", "axi.json"):
            checked = {"inputs_changed_only_by": sorted(STUDY_PASSES)}
        rec = {"import": {**prov, **checked, "source": f"designs/mempool/reports/paper/data/{src}",
                          "source_last_commit": last},
               **rec}
        (PAPER / "data" / name).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"wrote data/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
