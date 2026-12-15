---
name: flow
description: Run the NDF-to-GDS flow for one design and read what it says. Use when running or debugging `scripts/flow.sh`, continuing a run with `--freshness`/`--reuse`, reading a design's status board, explaining why a stage is `n/a`, `unserved`, MISSING, PARTIAL or `reused`, or quoting a number from a run. To add or change a stage, a manifest or a design, the `flow-stage` skill; for DRC/KLayout/signoff, the `signoff` skill.
---

# Running the flow, and reading what it says

`scripts/flow.sh --design <name>` takes one design from its NDF specification to
GDS. It is a driver: the stages, their commands and what they write are data in
[`harness.yaml`](../../../harness.yaml), and which stages a design runs is its own
`design.yaml`. **Changing any of that is the `flow-stage` skill** — never `flow.sh`
alone. Signoff, DRC and KLayout are the `signoff` skill.

## Running it

```sh
scripts/flow.sh --design fir                # every stage in order, gaps reported
scripts/flow.sh --designs                   # what --design accepts, and what each can run
scripts/flow.sh --list                      # the stage map (= scripts/harness.py stages)
scripts/flow.sh --design fir --to rtl       # stop after a stage
scripts/flow.sh --design fir --from synth   # resume from one
scripts/flow.sh --design fir rtl backends   # only these, in the manifest's order
scripts/flow.sh --design fir --exclude pnr  # everything but these
scripts/flow.sh --design fir --dry-run      # print each stage's command, run nothing
scripts/flow.sh --design fir,rv32i          # each design in turn, one whole run each
scripts/flow.sh --design fir --freshness    # what each stage last wrote, and whether it still holds
scripts/flow.sh --design fir --reuse        # run only what is not already current
scripts/flow.sh --design fir --cores 8      # cap OpenROAD/yosys threads (memory)
```

Also `-k/--keep-going`, `--allow-missing` (exit 0 despite MISSING/`unserved`),
`--no-report`, and two mutually exclusive clock flags: `--clock-ns <ns>` measures
an exploration beside the target, `--relax-clock` searches for a period the design
closes at (a relaxed winner is PARTIAL and is not signed off, D-0022). `--exclude`
is the invocation's own claim: an excluded stage is simply not in the run, never an
`n/a`.

**Run it in the main checkout** whenever stages are missing or stale there: a run
reads a **frozen copy** of the tree (`.flow-src/<commit12>-<tree12>/`, TODO #156)
with its build root, board and ignored paths linked back, so `main` moves freely
under it and output lands where it always did. Copies are kept 30 days. A run also
executes a copy of `flow.sh`, kept in its record.

**One design per run, one build root per design.** Everything a run generates is in
`designs/<name>/build/`, its record and the design's one board in
`designs/<name>/reports/status/` (both gitignored). A pid lock at
`designs/<name>/build/.flow.pid` refuses a second concurrent run of the same design.
**Never kill a lock holder without asking**; check it is stale with `ps -p <pid>`.
A comma-separated `--design` is N runs in order, each with its own lock and report;
a failing design does not stop the sequence, a signalled one does, and the exit is
the worst code.

**Memory: lower `--cores` first.** By default every OpenROAD and ORFS-yosys process
takes all 32 threads. `--cores <n>` caps them through `NUM_CORES` in `synth`, `pnr`
and `signoff` (exported as `PNR_CORES`, honoured by `pnr.sh`/`signoff.sh` run by
hand; recorded in `meta.tsv`; on the cluster `batch.sh` sets it from `-c`). Use
`--cores 8` or lower after an OOM — including a `mem-floor` stop or a stage that
just vanished (systemd-oomd leaves nothing in `journalctl -k`) — or next to another
heavy run. Threads lower the parallel phases' peak, not the serial ones (the large
design's detailed-route ramp is thread-insensitive): if it still runs out at low
`--cores`, threads are not the cause — say so. `--mem-floor` (4 GiB, on) stops a run
cleanly, but cannot see swap. Before a heavy stage, `how-to-work-here`'s
heavy-jobs.md decides where it runs.

**A long OpenROAD step can be checkpointed** (TODO #157): with `LONGRUN_DMTCP` set to
a DMTCP prefix, `pnr.sh` runs each step under `hdl/scripts/longrun.sh` (`ls`,
`checkpoint <entry>`, `stop <entry>` → the stage exits 75; re-running resumes;
`freeze`/`thaw` need no DMTCP). Images restore only on the same host and paths. On
the cluster: `submit.sh --chroot --longrun`, resume with `--nodelist` (the cluster
skill).

**What is running anywhere** — flow runs here and in worktrees, cluster jobs,
big-memory-host tmux sessions, meridian's agents — is `scripts/harness.py inflight`:
each with its item and goal, how long it has run and its latest result (the running
stage, the verdicts so far, this run's candidate ledger figures). Launch a run with
`FLOW_ITEM=#<id>` so it names its item (recorded in `meta.tsv`).

**A wrapped background run reports the wrapper's exit**, and `--reuse` exits 0 over
stages it never ran: read the board, not the exit code.

**Host prerequisites**, none in the repository: `hdl/scripts/local.env` (sourced
first; real environment variables win) sets `PYTHON` (the gitignored `.venv` at
the repository root, with `click`, `pyyaml`, `pytest`, and `matplotlib` for
experiments' `plot.py`), `PYCIRCUIT_ROOT`, `MLIR_PREFIX` and the tool binaries. Without it `deps`
says what is missing. A stage dying for a missing module, tool or a `pycc` that will
not start: check `local.env` before debugging the stage.

## Continuing a run — `--freshness` and `--reuse`

`--freshness` asks, without running anything, whether each stage's outputs still
hold; `--reuse` runs only what does not.

```sh
scripts/flow.sh --design fir --freshness              # a row per stage
scripts/flow.sh --design fir --freshness --artifacts  # a row per file, with its own date
scripts/harness.py freshness fir                      # the same table, from its reader
```

| Verdict | What it claims |
| --- | --- |
| `current` | every output is present and none is older than anything it was made from. The only verdict `--reuse` skips |
| `stale` | an input changed, or a stage above it will rewrite one. The row names the file and both dates |
| `absent` | an output the manifest declares was never written |
| `unknown` | the manifest names nothing on disk that could answer (no `from:`), so the stage runs |
| `always` | `reuse: never` — the stage writes nothing of its own. `impl` only |
| `n/a` / `MISSING` | the flow's own two words, unchanged |

It is the manifest's `artifacts:` graph (`by:`, `from:`) walked with the clock.
**Two tests:** the mtime first; when an input merely *looks* newer, its content is
compared with the fingerprint the stage left in `<build>/.flow-stamps/<stage>.tsv`
on its last `ok` (a checkout, a stash or `slurm/pull.sh` move mtimes over unchanged
bytes). No stamp means `stale`, so a FAIL that left files is never reused (D-0021).
Directories over 64 MiB are mtime-only. `stale` **propagates**. `--reuse` refuses
`--relax-clock` and never overrides `needs-stage:`. It records `reused` — a claim of
its own, rendered `♻ reused`, never a quieter `ok`. Why so careful: on 2026-09-01
ORFS's `make` found routed artifacts up to date over a netlist with 142 ports
against the RTL's 96, and the report described a design that no longer existed.

A run that skips (by `--from`/`--exclude`) a stage whose artifacts are not current
says so by name before it starts; it warns, never refuses.

## Every number is traceable and reproducible

**Every number that ends up in a report must be traceable and reproducible** — the
README, a design's README, a status report or deck, a review, a paper, an
ITERATIONS log, a TODO close, a commit message. A reader must be able to go from it
to:

1. **the commit it was measured at** — which holds everything the run read: source,
   NDF tree, `design.yaml`, `pnr/config.mk`, SDC, scripts, toolchain pins. A dirty
   run's patch is kept (`logs/patches/<id>.patch`); commit plus patch is the source.
2. **the exact command and configuration** — the `flow.sh` line with every option
   that changed the result (`--clock-ns`, `--relax-clock`, a variant, `--hdl`, a
   seed, a corner) and every environment variable it read.
3. **the record that holds it** — the run id and the file and line it was read from
   (`logs/runs/<run>/`, `pnr.txt`, a log).

**Reproducible** means that commit and command give the same number, or one within
the design's measured noise floor (#170); where none is measured, say it is a single
run. So: quote a number with its provenance (`113 ps, +1 ps WNS — 55be0aca,
status_fir10ghz_55be0aca`), re-read it from the record rather than another document;
cite only a commit `main` has; keep an experiment's script, parameters, seeds and
table beside its results in the same commit; and withdraw a number nobody can
reproduce rather than footnote it.

**The ledger.** A design's headline figures — period, setup slack and TNS per corner,
hold, area, power, DRC (router, own cells, library), LVS, gate-level sim, the signoff
verdict — live in the tracked `designs/<d>/RESULTS.tsv`, one row each with its
commit, command, run, record and date. Every run writes a candidate beside the board
(`reports/status/RESULTS.tsv`, ignored). To publish it: in a worktree,
`scripts/results_ledger.py record --design <d>` (reads the main checkout's board),
then `scripts/results_ledger.py tables`, commit both, land. A run at a branch commit
that `land` rebased is cited as the landed commit only when the design's inputs are
byte-identical between the two; otherwise, or for a run with uncommitted edits to
them, the row is `untraceable` or `dirty` and the README tables print it *withheld*
— so measure in the main checkout. Quote a figure from the ledger, not the board;
`wt.sh verify` fails a README, `hw/README.md`, experiments README or ITERATIONS line
that adds a measured figure with no commit id, no `RESULTS.tsv` link and no
`<!-- target -->` mark. `results_ledger.py audit` lists every figure a report states
and whether it is cited.

## The status file

A design has **one** status board, not one report per run. What every report shares
(what each verdict, column and figure box means) is
[`docs/reading-status-reports.md`](../../../docs/reading-status-reports.md).

| Path under `designs/<name>/reports/status/` | What it is |
| --- | --- |
| `status.md`, `status.html` | the board: every stage's latest verdict, whichever run produced it |
| `logs/stages.tsv` | the board's state — verdict, when, run id, commit, patch, host, CPU seconds, peak RSS |
| `logs/<stage>.log` | that stage's latest log |
| `logs/runs/<run>/` | each run's `meta.tsv`, `run.tsv` (`stage verdict wall_s why cpu_s peak_rss_kib`), `MANIFEST.tsv`, the `flow.sh` it executed |
| `logs/patches/<id>.patch` | the diff a dirty run measured |
| `archive/` | per-run reports from before this layout, read-only |

Tool output stays under the build root; `<build>/flow-logs/<run>/` is the run's
working directory. An exploratory clock writes `status-<variant>.*` over
`stages-<variant>.tsv`, so the target's `pnr` row is never replaced by an experiment.

The board is **rewritten before and after every stage** (temp file and rename): an
intermediate one leads with `NOT FINAL` and shows unreached stages as `pending`. **A
row changes only when its stage ran** — `reused` and `not-run` leave it, so a
`--from pnr` run keeps `synth`'s row from the run that synthesised. Rows show **Last
ran** and **Output written**. A stage is **out of sync** when a file it reads changed
after its own oldest output (unless the stamp shows the same bytes): the figure draws
that arrow dashed red and the bottom line names the stage. A stopped run still writes
its report, leading with the stop.

**Verdicts, and the distinctions the flow never collapses:**

| Verdict | What it claims |
| --- | --- |
| `ok` | the stage ran and stood behind its result |
| `FAIL` | it ran and refused this tree. Stops the run unless `on-fail: soft` |
| `PARTIAL` | exit 2 from a stage with `on-exit-2: partial` — it answered part of its question and said which. Never stops the run |
| `MISSING` | the repository owes this design the stage and has not written it. Exit 42 — from the flow, or a command whose stage declares `on-exit-42: missing`; elsewhere 42 is a FAIL |
| `n/a` | this design has no need of what the stage does, with its manifest's reason |
| `unserved` | it IS owed what the stage does and this repository cannot provide it. Skipped like `n/a`, recorded as `unserved`, named as a gap on the bottom line; never excuses a harness role |
| `KILLED` | the run was signalled |
| `pending` / `running` | intermediate reports only; never in `run.tsv` |
| `reused` | `--reuse` did NOT run it: its outputs were current, and the row carries the dates that rests on |
| `not-run` | selected and never ran — the run stopped before it, or its `needs-stage:` predecessor ran in this run and was not `ok`. Claims nothing either way |

Run exit: `1` any FAIL, `2` any MISSING or `unserved` (unless `--allow-missing`;
`n/a` never counts), `3` any PARTIAL, `0` otherwise; a stopped run exits on its
signal (`130`/`129`/`143`) ahead of all of them. `not-run` never contributes.
