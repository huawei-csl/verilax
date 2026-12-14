---
name: flow
description: Run the NDF-to-GDS flow for one design, and change what the flow IS. Use when running or debugging `scripts/flow.sh`, reading a run's report, adding or changing a stage, declaring an artifact a stage writes, answering for a stage in a design's `flow:` table, or explaining why a stage is `n/a`, `unserved`, MISSING or PARTIAL. Adding a stage means editing `harness.yaml` and every `design.yaml` — never `flow.sh` alone.
---

# The flow, and the manifest that shapes it

`scripts/flow.sh --design <name>` takes one design from its NDF specification to
GDS. It is a **driver**, not an implementation: the stage list, each stage's
command, its fail policy and every file it writes come from
[`harness.yaml`](../../../harness.yaml), and which of those stages a given design
runs comes from that design's own `design.yaml`. Four stages keep a bash body in
`flow.sh` because their logic is not a command; everything else about the flow is
data (TODO #91, #92).

**The rule that follows from that:** a request to add, remove or change a stage is
a change to `harness.yaml` and to every `designs/*/design.yaml`. Editing
`flow.sh` is the exception, not the starting point — and `scripts/design.py check`
will refuse the tree until every design has answered for the new stage. Every
chunk of `harness.yaml` is also a clause of `docs/ndf-harness/`, so after any
edit to it run `scripts/ndf2manifest.py --absorb` and commit the catalogue it
rewrites; `test_ndf2manifest.py` fails until you do.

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
scripts/flow.sh --design fir --cores 8      # cap OpenROAD/yosys threads (memory; see below)
```

**A run reads a frozen copy of the tree, not the checkout** (TODO #156). Before
stage 1, `flow.sh` copies every file `git add -A` sees into
`.flow-src/<commit12>-<tree12>/` (`scripts/src_copy.sh`), a small git repository
of its own at the run's commit, and runs every stage there with `REPO_DIR` set
to it. Every ignored path and submodule is a link back into the checkout, and
so are the run's build root, its board and the top-level `build/`, so output
lands where it always did and `${REPO_DIR}/${DESIGN_BUILD}` still names the
real build root. Consequences worth knowing when you change a stage:

- **Main moves under a live run, freely.** No land waits; no run is renamed
  `_moved_`. `meta.tsv` records `repo` (the checkout) and `src` (the copy).
- **A stage must write only under its build root.** A write into a source path
  lands in the copy, is lost with it, and is reported as `src_written`.
- **Do not `Path.resolve()` a build path and then take it `relative_to` the
  repository root**: the build root is a link, and resolving it leaves the copy.
- **Submodules, `.venv` and the nested design clone are read live**, as before;
  the copy freezes only what the run's provenance names.
- Copies are kept 30 days (an artifact may name a source by absolute path) and
  pruned at the start of every run; one a live run reads is never pruned.

`--exclude` subtracts from whatever else was selected — the whole flow, a
`--from`/`--to` window or a named list — and it repeats and takes a
comma-separated list. It is an invocation's own claim and nothing more: an
excluded stage is simply not in the run, the way the stages after `--to` are
not, and it never becomes an `n/a` in a report.

Also `-k/--keep-going` (do not stop at the first failure), `--allow-missing`
(exit 0 despite unimplemented or `unserved` stages), `--no-report`, and the two clock flags —
`--clock-ns <ns>` measures an exploration beside the target, `--relax-clock`
searches for a period the design closes at. The two are mutually exclusive. A
relaxed winner is PARTIAL, so `conform-pnr` measures it and `signoff`/`power`
are `not-run`: only a layout that closes at the target is signed off (D-0022).

**One design per run, one build root per design.** Everything a run generates
lands in `designs/<name>/build/`, and its record and the design's one status
board in `designs/<name>/reports/status/` (see "The status file" below); both are gitignored, because a run's record is
an artifact of the tree and not a change to it. A pid lock at
`designs/<name>/build/.flow.pid` refuses a second concurrent run of the same
design — two runs share every artifact path under that root and would garble each
other's evidence. **Never kill a lock holder without asking**; check it is really
stale with `ps -p <pid>` first.

**A comma-separated `--design` is N runs, not one run over N designs.**
`--design cva6-ara,fir` (the flag repeats, and takes a list, the way `--exclude`
does) invokes `flow.sh` once per design, in the order given, waits for each, and
exits with the worst code any of them returned — the run's own ranking, `1` FAIL
over `2` MISSING over `3` PARTIAL over `0`. Every run in it is a run in the full
sense above: its own lock, its own build root, its own record, its own report.
A failing design does **not** stop the sequence — designs are unordered where
the stages inside a run are not — and a signalled one does, with the designs
after it reported as `not-run` rather than as anything about themselves.

**Memory: lower `--cores` first.** The host has 91 GiB and 32 cores, and
several agents' runs share it. By default every OpenROAD and ORFS-yosys
process takes all 32 threads. `--cores <n>` caps them through ORFS's
`NUM_CORES` (`openroad -threads <n>`) in `synth`, `pnr` and `signoff`.
`flow.sh` exports it as `PNR_CORES`, so `hdl/scripts/pnr.sh` and
`signoff.sh` run by hand honour that variable too. The value is recorded as
`cores` in `meta.tsv`. Use `--cores 8` (or lower) when:

- a previous run died from OOM. That includes a `mem-floor` stop, and a stage
  that just vanished: `systemd-oomd` kills on pressure and leaves nothing in
  `journalctl -k`;
- another heavy run is already live on the host (`ps`, `free -g`);
- you are starting a run next to a peer's.

Fewer threads lower the peak of the thread-parallel phases (route workers,
repair, abc) and make the run slower. They do not lower the serial phases: the
large design's detailed-route ramp was measured thread-insensitive (see the
comment in `designs/cva6-ara/pnr/config.mk`). If it still runs out at a low
`--cores`, threads are not the cause. Say so, and do not keep lowering them.
`--mem-floor` (on by default, 4 GiB) is the safety net that stops a run cleanly.
`--cores` is how you avoid needing it. On the cluster, `scripts/slurm/batch.sh`
sets `PNR_CORES` to the job's `-c`.

**A long OpenROAD step can be paused, checkpointed, stopped and resumed** (TODO #157).
ORFS resumes only between stages, and one stage is one OpenROAD process, so a
multi-day `5_1_grt` had no way to stop without losing everything (#155). With
`LONGRUN_DMTCP` set to a DMTCP install prefix, `pnr.sh` runs every OpenROAD step
under DMTCP through `hdl/scripts/longrun.sh` (it is off when the variable is unset).
`longrun.sh ls <WORK>/longrun` lists the steps. `checkpoint <entry>` writes an
image and keeps running. `stop <entry>` writes one and ends the process, which
frees its memory, and the stage exits 75. Re-running the same command resumes from
the image. `freeze`/`thaw <scope>` pause the CPU only and need no DMTCP. An image
is about the process's RSS, and it restores only on the same host with the same
paths. A grt checkpointed mid-iteration and restored in a new chroot namespace
gave an md5-identical `5_1_grt.odb`. The script's header has the knobs
(`LONGRUN_INTERVAL` for periodic images, `LONGRUN_LDPATH`). On the cluster: `submit.sh --chroot --longrun`, and resume with
`--nodelist` set to the node it stopped on (the cluster skill, #157e).

**KLayout is capped by itself, and the floor cannot see swap.** Every KLayout
launch (`signoff`'s DRC, `pnr`'s GDS merge) goes through
`hdl/scripts/klayout-capped.sh`: a systemd scope of its own, `KLAYOUT_MEM_MAX`
(default 80G) of RAM and no swap, the cap read back from inside the scope
before KLayout starts, and the scope's peak written to the stage log and to
`signoff.txt` (`drc_mem_cap`, `drc_mem_peak`). A run that outgrows it is
`KILLED at the 80G cap` in the log and an `error` row that says so. That means
the deck does not fit, and the levers are the deck's, not a bigger cap.
A design whose GDS the full deck cannot finish declares a split in its own
`design.yaml`. cva6-ara's is `signoff-drc: metal/tiled near/tiled far/deep lup/deep`
(`near` + `far` is `front`, its two 1 mm rules apart so the rest can tile: D-0013).
Each deck runs as `signoff.sh --only drc --drc-deck <d> --drc-engine <e>` with its
own `signoff-<deck>[-tiled].txt`, and the drc row of `signoff.txt` is their
roll-up (#122). `design.py check` refuses a split that is not the whole deck.
`lup` is the latch-up rule alone, its 30 um sizing grown stepwise
(`drc_subset.py --grow-stepwise`). That is the same union as the deck's rule,
and the deck's own expression never finished. `SIGNOFF_DRC_REUSE=1` keeps a
deck's record when the generated deck is byte-identical and the report is newer
than the GDS. The cap itself exists for the reason the floor is
not enough: this host's user slice is capped at 80 GiB of RAM with unlimited
swap, so a process that outgrows the slice is paged rather than killed and
`MemAvailable` never falls below the floor — a full-deck DRC reached 260 GB that
way over 24 h on 2026-10-13 (#123). OpenROAD has no such cap yet; `--cores` and
the floor are still all it has.

**A run executes a copy of `flow.sh`, not the file in the tree** (TODO #101), so
editing the script while a run is in progress no longer splices new bytes into
its interpreter's old offset — the copy is kept in the run's record as
`<build>/flow-logs/<run>/flow.sh` and collected beside its report. Installing a
change to `flow.sh` while a run is live is still a `mv` over the path and never a
write in place: a rename leaves the running interpreter reading the old inode,
where a truncating write is the very thing the copy protects the *next* run from.

## Continuing a run — `--freshness` and `--reuse`

`--from pnr` has always let a run start from a netlist that is already there.
What it could not say is whether that netlist is any good. `--freshness` is that
question, asked without running anything, and `--reuse` is the flow acting on the
answer.

```sh
scripts/flow.sh --design fir --freshness              # a row per stage
scripts/flow.sh --design fir --freshness --artifacts  # a row per file, with its own date
scripts/harness.py freshness fir                      # the same table, from the reader that owns it
```

| Verdict | What it claims |
| --- | --- |
| `current` | every output is present and none of them is older than anything it was made from. The only verdict `--reuse` skips |
| `stale` | an input changed, or a stage above it will rewrite one. The row names the file and both dates |
| `absent` | an output the manifest declares was never written |
| `unknown` | the manifest names nothing on disk that could answer, so the stage runs. Every verification stage whose tally has no `from:` reports this |
| `always` | `reuse: never` in the manifest — the stage writes nothing of its own. `impl` only |
| `n/a` / `MISSING` | the flow's own two words, unchanged |

**Nothing is declared for this.** `artifacts:` already says which file each stage
writes (`by:`) and which files it was made from (`from:`), and freshness is that
graph walked with the clock. The consequence for anyone adding a stage: **a row
with no `from:` is a stage the check cannot answer for.** It reports `unknown`
and runs, forever. Declaring the edge is cheaper than explaining the hole.

**`--reuse` records `reused`, which is a fourth claim and not a quieter `ok`.**
The row carries the date the artifact was written and which test vouched for it;
the report leads with the count and renders the stage `♻ reused`; `MANIFEST.tsv`
marks those files `kept=reused`. A board of fifteen green stages six of which
this run did not measure has to say so on its face.

**Two tests, and the second is why this is not `make`.** The mtime decides
first. When an input merely *looks* newer, its content is compared against the
fingerprint the stage left in `<build>/.flow-stamps/<stage>.tsv` when it last
returned `ok` — identical bytes leave the stage `current` and the row says that
is what happened. A `git checkout`, a `git stash` and `scripts/slurm/pull.sh` all
move mtimes over unchanged bytes, and a relaxation attempt is three quarters of
an hour. The stamp is also the record that the last run was `ok`: `flow.sh`
removes it before the stage runs, and a stage with no stamp is `stale`, never
`current` — so a FAIL that left its files on disk is not reused (D-0021).

Directories over 64 MiB are not fingerprinted — `<build>/sim` is 974 MB and
`<build>/pnr` is 22 GB — so they are mtime-only and the row says which test
answered.

**What it refuses.** `--reuse` does not combine with `--relax-clock`, which
rewrites the pnr variant underneath the snapshot. It never overrides the
`needs-stage:` gate: a `signoff` whose `pnr` FAILED *in this run* is `not-run`,
not reused, because the snapshot predates the failure. And `stale` **propagates**
— `synth` is not current merely because its netlist is newer than the `<top>.v`
that `rtl` is about to rewrite.

**Why it is this careful.** On 2026-09-01 ORFS's own `make` found the routed
artifacts up to date over a netlist with 142 ports against the RTL's 96, and the
`pnr.txt` written three minutes before the RTL changed said so. Every number in
that report described a design that had stopped existing and nothing in it said
so. Hence: opt-in, propagating, and every `current` row carrying the two dates
and the file that holds the newer one, so a reader can disagree with it.

`--from` and `--exclude` are unchanged and still the invocation's own claim to
make — but a run that skips a stage whose artifacts are **not** current now says
so, by name, before it starts. It warns; it never refuses.

## Every number is traceable and reproducible

**Every number that ends up in a report must be traceable and reproducible.** This
covers the README, a design's README, a status report or deck, a review, a paper, an
ITERATIONS log, a TODO close and a commit message. A number is publishable only when a
reader can go from it to:

1. **the commit it was measured at.** That commit holds everything the run read: the
   source, the NDF tree, `design.yaml`, `pnr/config.mk`, the SDC, the scripts and the
   toolchain pins. A dirty run is no exception: its patch is kept
   (`logs/patches/<id>.patch`), and the commit plus the patch is the source.
2. **the exact command and configuration that produced it.** That means the
   `flow.sh` line with every option that changed the result (`--clock-ns`,
   `--relax-clock`, a variant, `--hdl`, a seed, a corner), and any environment
   variable it read.
3. **the record that holds it.** That is the run id and the file and line the
   figure was read from (`logs/runs/<run>/`, `pnr.txt`, a log).

**Reproducible** means that checking out that commit and running that command gives
the same number, or one within the design's measured noise floor (#170). Where no
floor is measured yet, say that the number is a single run.

In practice:

- **Quote a number with its provenance**, not from memory or from another document.
  Name the commit and the run beside it (`113 ps, +1 ps WNS — 55be0aca,
  status_fir10ghz_55be0aca`), or link the record. A number copied from a deck or a
  report inherits nothing; re-read it from the record.
- **Measure at a commit, then quote it.** A figure measured in a worktree whose
  changes never landed, or on a tree that has since moved, names the commit it
  really ran on. Cite only a commit `main` has: a branch commit that `land`
  rebases away leaves the number untraceable.
- **Experiments and sweeps keep their configuration beside their results**, in
  the same commit: the script, its parameters and seeds, the table it wrote.
  Scratch-only results are not reportable until that is true.
- **A number nobody can reproduce gets withdrawn**, not footnoted. Missing
  provenance is a gap, and a gap is reported, not hidden (the rule of the next
  section, applied to reports).

## The status file

A design has **one** status board, not one report per run. A report carries
only what is true of its design; what every report shares (what each verdict,
column and figure box means) is [`docs/reading-status-reports.md`](../../../docs/reading-status-reports.md),
linked once from the top of each. A generic explanation belongs there, not in
`flow_report.py`'s prose.


| Path under `designs/<name>/reports/status/` | What it is |
| --- | --- |
| `status.md`, `status.html` | the board: every stage's latest verdict, whichever run produced it |
| `logs/stages.tsv` | the state the board is drawn from — verdict, when it ran, run id, commit, patch, host, CPU seconds, peak RSS |
| `logs/<stage>.log` | that stage's latest log |
| `logs/runs/<run>/` | each run's `meta.tsv`, `run.tsv` (`stage verdict wall_s why cpu_s peak_rss_kib`; the last two on every stage that ran, from getrusage — CPU of the whole tree, RSS of its largest process), `MANIFEST.tsv`, the `flow.sh` it executed |
| `logs/patches/<id>.patch` | the diff a dirty run measured |
| `archive/` | per-run reports from before this layout, kept read-only for now |

Tool output and intermediates stay under the build root;
`<build>/flow-logs/<run>/` is the run's working directory. An exploratory clock
(`--clock-ns`, `--relax-clock`) writes `status-<variant>.*` over
`stages-<variant>.tsv`, laid over the base board, so the target run's `pnr` row
is never replaced by an experiment.

**Rewritten before and after every stage**, through a temporary file and a
rename. After stage 1 finishes the board already shows its verdict.

**A row changes only when its stage ran.** `ok`, `FAIL`, `PARTIAL`, `MISSING`,
`KILLED` and `n/a` replace it. `reused` and `not-run` do not, because the files
on disk are still the ones the earlier run wrote. So a `--from pnr` run keeps
`synth`'s row from the run that synthesised, with that run's date and a link to
its record. Each row shows **Last ran** (when the stage finished, which run) and
**Output written** (the oldest declared output on disk).

**Out of sync.** A stage is out of sync when a file it reads changed after its
own oldest output was written, unless the stamp shows the bytes are the same.
Example: stage1 → stage2 → stage3, with stage2 re-run and stage3 not yet. The
row says which file moved and when. The figure draws that arrow **dashed red**,
and the bottom line names the stage. This is asked directly of each stage's own
inputs. `--freshness`'s propagated `stale` ("after rtl, which will rewrite …")
is not counted, because that stage agrees with the files it read.

A design's first board is seeded from its old per-run records (`<name>/run.tsv`,
`archive/*/run.tsv`), replayed oldest first. It does not start one stage long.

**Verdicts, and the distinctions the flow never collapses:**

| Verdict | What it claims |
| --- | --- |
| `ok` | the stage ran and stood behind its result |
| `FAIL` | it ran and refused this tree. Stops the run unless the stage is `on-fail: soft` |
| `PARTIAL` | exit 2 from a stage whose manifest says `on-exit-2: partial` — it answered part of its question and said which part. Never stops the run |
| `MISSING` | the repository owes this design the stage and has not written it. Exit 42 — from the flow itself, or from a command whose stage declares `on-exit-42: missing`; any other stage's 42 is a FAIL |
| `n/a` | this design has no need of what the stage does, with its own manifest's reason |
| `unserved` | it IS owed what the stage does and this repository cannot provide it. Skipped like `n/a`, but recorded as `unserved` in `run.tsv` and on the board, where the bottom line names it as a gap; it never excuses a harness role. A board row an older flow wrote as `n/a` with the manifest's `unserved` reason is relabelled when the board renders |
| `KILLED` | the run was signalled |
| `pending` / `running` | only in an intermediate report: selected and not reached yet, and the stage being run as that report was written. Neither is in `run.tsv` |
| `reused` | `--reuse` did NOT run it: what it writes was already on disk and current against everything the manifest says it was made from, and the row carries the dates that rests on. The report quotes those artifacts; nothing in this run re-measured them |
| `not-run` | it was selected and never ran — either the run was stopped before it, or the stage its `needs-stage:` names did not return `ok`. The row says which. It is not a gap and not an `n/a`: the report claims nothing about it either way |

Run exit: `1` any FAIL, `2` any MISSING or `unserved` (unless `--allow-missing`;
`n/a` never counts), `3` any PARTIAL, `0` otherwise — and a stopped run exits on its signal (`130`/`129`/`143`)
ahead of all of them. `not-run` never contributes: what caused it already has.

**A stopped run still writes its report**, and the report leads with the stop,
names the stage it died in and carries a `not-run` row per stage it never
reached. What a run measured before it was stopped is not withdrawn by the stop.

**The report is rewritten before every stage**, so a run can be read while it
runs — a two-hour `pnr` is two hours in which everything before it has already
answered. An intermediate report leads with `NOT FINAL`, names the stage running
now, and renders every stage it has not reached as `pending` (derived from
`stages_selected`, never written into `run.tsv`). `meta.tsv`'s `running` is what
carries that; `flow.sh` clears it after the loop, which is what makes the last of
those renders the final report. `--no-report` suppresses these too, and a render
that fails never fails the run.

**A stage can decline to run on a predecessor that did not stand behind itself.**
`needs-stage: <stage>` in `harness.yaml` skips it as `not-run` when that stage
ran in this run and returned anything but `ok`. `signoff` declares `needs-stage:
pnr`: a `pnr` that ROUTED and did not CLOSE still writes a GDS, and hours of DRC
on a layout whose timing nothing vouches for answers a question nobody can act
on. A predecessor that is `n/a`, or simply not in this run — `--from signoff`, or
a named-stage invocation — does not gate: there is no verdict to read, and naming
the stage is the invocation's own claim to make.

**Host prerequisites**, none of them in the repository: `hdl/scripts/local.env`
(sourced first if present; real environment variables win) sets `PYTHON` — an
interpreter with `click`, `pyyaml` and `pytest` — plus `PYCIRCUIT_ROOT`,
`MLIR_PREFIX` and the OpenROAD/yosys/verilator binaries. Without it the `deps`
stage says which one is missing. See [`toolchains/README.md`](../../../toolchains/README.md)
for building pyCircuit. If a stage dies for a missing module, a missing tool or a
`pycc` that will not start, check `local.env` exists before debugging the stage.

## Three manifests, and what each one owns

| File | Question it answers | Read it with |
| --- | --- | --- |
| `designs/<name>/ndf/ndf.yaml` | what the design **is** — normatively | `scripts/ndf.py` |
| `designs/<name>/design.yaml` | where its things **live**, and which stages it **runs** | `scripts/design.py` |
| `harness.yaml` | what a design of each class is **owed**, and what the flow **does** | `scripts/harness.py` |

Never parse any of them a second time — each has one reader, and the readers are
stdlib-only so the shell stages can call them before anything is installed.

```sh
scripts/harness.py stages          # the stage map: order, what each stage is, who owns it
scripts/harness.py roles           # every role a design is owed, its binding, its generator
scripts/harness.py report          # the gap list, every design × every role
scripts/harness.py show fir        # one design, every role resolved to a path
scripts/harness.py check           # exit non-zero if the manifest lies
scripts/design.py stages fir       # one design's answer for all 36 stages
scripts/design.py env fir          # the shell assignments flow.sh evals
```

## Adding or changing a stage

In this order. Steps 1–4 are always required; step 5 almost never is.

**1. `harness.yaml`, `stages:` — put the entry where it belongs in the order.**
The block's key order *is* the run order; there is no separate `order:` field to
disagree with it. A stage that checks the one above it carries
`tier: verification` and is indented in the map.

```yaml
  <name>:
    title: what it does — the middle column of the stage map
    map: hdl/scripts/<owner>.sh          # the right-hand column; not always a command
    tier: verification                   # only when it CHECKS the stage above it
    run: bash                            # bash | python | direct
    owner: hdl/scripts/<owner>.sh --design <name>
    needs-impl: required                 # it cannot act on a design with no pyCircuit source
    needs:
      <tool>: why this stage needs it    # a missing tool is a FAIL, never a skip
    requires: <repo>/<some-path>         # must exist, or the stage reports `missing:`
    gap: hdl/scripts/<owner>.sh --design <name>   # what to CALL it when it reports a gap
    on-fail: soft                        # a FAIL here does not stop the run
    on-exit-2: partial                   # exit 2 means "answered part of its question"
    on-exit-42: missing                  # the command exits 42 for MISSING; elsewhere 42 is FAIL
    reuse: never                         # it writes nothing of its own; --reuse never skips it
    reuse-why: |                         # required with `reuse:` — --freshness prints it
      why there is nothing here to reuse
    why: |
      Why it is where it is, and why its policy is what it is.
```

A stage **this repository does not implement** has no `owner:`. It carries
`missing:` — a headline then one reason per line — and `owed:`, the harness roles
it would consume, which `check` verifies are real roles:

```yaml
  <name>:
    title: ...
    map: no <thing> here
    owed: [program-runner]
    missing: |
      <the headline, which is what a reader should go and write>
      <why it does not exist here>
      <what it would take>
```

Template keys, substituted into commands at run time: `<name>` (the design),
`<ndf> <src> <top> <build> <tests> <surface> <surface-test> <variant> <gen>
<repo> <python>`. They stay unexpanded until `flow.sh` uses them, because
`<variant>` is rewritten mid-run by the relax-clock search.

**2. `harness.yaml`, `artifacts:` — a row per file the stage writes.** `from` and
`by` are the report figure's edges, so declaring them is what puts the stage in
the picture. A stage's outputs are derived from `by:`; never list them on the
stage as well.

```yaml
  <key>:
    title: <top>.thing            # the box's first line — only when `kind` is set
    path: <build>/<top>.thing     # required
    kind: file                    # clauses|pyloc|file|report|measured — set means DRAWN
    note: a second line           # unless the run measures something better to say
    from: <the artifact it was made from>    # or [a, b] for a stage that reads two
    by: <the stage that writes it>
    collect: keep                 # keep | stamp — into the run's own record
    records: stimulus             # this file is a tally the summary totals
    presence: optional            # written only under a flag; its absence says nothing
```

Leave `at:` off. Placement is derived — column by depth in the `from` graph, row
by order within it. Fifteen artifacts predate the derivation and carry the
coordinates the figure was hand-tuned to, only so it did not move.

**One case needs a stated `at:` anyway, and it is not a matter of taste: a stage
whose input sits on the row-0 spine.** Depth is computed from the `from` graph
and never reads an `at:`, so a box descending from `gds`, `finalv` or `signoff`
— whose columns are stated, and further right than their depth — is derived to a
column the spine has already run past, and its arrow is drawn BACKWARDS into it.
`power` arrived that way and ran 186 px through the `gds` box before TODO #103
gave it `at: 7 1`. `scripts/tests/test_pnr_gate.py`'s
`test_a_box_is_never_drawn_behind_the_box_it_reads` fails the run when it happens
again and names the box to place, so this is a gate rather than a thing to
remember.

**3. Every `designs/*/design.yaml`, `flow:` — a row for the new stage.** The
table answers for *every* stage, in the flow's order, and `design.py check`
refuses a manifest with a row missing. That is deliberate: a new stage is a
question each design has to answer, and an inclusion list would let silence
answer it by skipping.

```yaml
flow:
  ...
  <name>:        run
  <name>:        n/a       <why this design has no need of what the stage does>
  <name>:        unserved  <why the repository cannot serve it, though it is owed>
```

Pick the verdict honestly. `n/a` and `unserved` are different claims and
`harness.py` reads them apart — an `unserved` stage never lets a harness role
report `n/a`. A skip with no reason fails `check`.

**4. `README.md` — the stage table and the counts.** The root README's stage
table is the flow's shape restated for a reader who has not opened
`harness.yaml`, so it is part of the same edit: a row for the stage, in the
manifest's order, in column 1 if it carries the design forward and in column 3
of its parent's row if it is `tier: verification`. The prose counts beside it
(the stage total, the 10 + 17 split, the number with a body in `flow.sh`) and
the per-design `run / applicable` figures in **both** `README.md` and
`designs/README.md` move with it (applicable = run + `unserved`; a design's
`n/a` stages are not counted).

`scripts/tests/test_readme_flow.py` checks every one of those against the
manifest, so this step is a gate and not a courtesy — the numbers sat at *23
stages* through five additions before it existed, and no reader could tell. The
HTML comments around the two tables are what it reads; do not remove them to
silence a failure.

**5. Only if the stage's logic is not a command**, add `stage_<name>()` to
`flow.sh` and `body: shell` to its manifest entry, with `why:` saying what makes
it more than a command. Four stages qualify today: `deps` (four probes, four
different messages), `impl` (counts source, runs no tool), `pnr` (the relax-clock
search), `signoff` (its predicate is an artifact). `flow.sh` refuses to start if a
`body: shell` stage has no function.

### A stage's script: no evidence is never a pass

The release review (2026-12-01) found five scripts that turned a hole into a
green verdict. Each is fixed; the pattern is what to keep out of new code:

- **A report that is not there is a gap, not a zero.** `pnr.sh` wrote
  `drc_violations 0` when `5_route_drc.rpt` was missing, and counted hold,
  slew, fanout and cap as met when their line was absent. Parse for the line;
  no line means MISSING (exit 42 under `on-exit-42: missing`) or FAIL.
- **A check that did not reach its subject has not passed.** `lec.sh` printed
  "top not checked" / "NOT proven transitively" and exited 0. Exit 2 (PARTIAL)
  or 1, never 0 with a warning.
- **A child's exit code is read, every time.** `signoff.sh` dropped a dead DRC
  child's status and counted the previous run's record as "reused". Clear or
  date-check a record before the child that writes it starts.
- **All-skipped is not passed.** A test suite whose every test skipped for a
  missing tool reported `ok`; `scripts/pytest_or_gap.py` makes it PARTIAL. A
  stage that needs a tool declares it under `needs:`.
- **An exit code means what the stage says it means.** 42 is MISSING only from
  a stage that declares `on-exit-42: missing`; `unserved` costs the run its
  exit 0, as MISSING does.

Code that runs on another person's machine also holds to the review's
security findings (Appendix A): no `eval` of a design's data (`ndf_surface.py`
evaluates through an AST whitelist), capture only stdout of anything you then
`eval`, refuse absolute and `..` paths before `rm -rf`, and pin every download
by SHA-256 with `curl --proto =https --max-time`.

## Adding a design

`scripts/design-consistency.py scaffold <name>` prints the whole file set in
checkable order; [`designs/README.md`](../../../designs/README.md) has the
`design.yaml` shape. The design declares its paths and its `flow:` table; it
declares nothing about what a stage *is*. A design that needs a stage nobody has
written yet is the one case that also adds to `harness.yaml`.

## The manifest's YAML subset — three traps

`harness.py:read_yaml` is a reader for this file's shape, not a YAML
implementation, and `scripts/tests/test_harness_manifest.py` asserts it agrees
with a real parser over the whole file. So, in `harness.yaml`:

- **No `yes`/`no`/`true`/`false`.** PyYAML coerces them to booleans and this
  reader keeps strings. Use a value that says something: `tier: verification`,
  `needs-impl: required`, `on-exit-2: partial`.
- **No bare integers in lists.** `at: 5 0`, not `at: [5, 0]`.
- **No `: ` or ` #` inside a plain scalar**, and no quoting to escape it — the
  quotes survive this reader and not the other. Prose goes in a `|` block, which
  is what `why:`, `note:` and `missing:` are for.
- No sequences of maps (`- key: v`); both blocks are maps keyed by name.

## Before calling it done

```sh
scripts/harness.py check                     # the manifest against the flow it drives
scripts/harness.py freshness fir             # the new stage answers for its own artifacts
scripts/design.py check                      # every design's manifest against the tree
scripts/design-consistency.py check          # the designs against each other
python -m pytest scripts/tests               # the manifests, their readers, and the READMEs
scripts/flow.sh --design fir --dry-run       # every stage's actual command
```

`--dry-run` prints the command each stage would run, for every design, without
running any of it. It is the cheapest complete check that a manifest change did
what you meant: capture it for all three designs before the change and diff it
after. Anything that differs and should not have is the finding.

Then run the thing for real — `scripts/flow.sh --design fir --to <your stage>` —
because the dry run proves the commands and not the plumbing around them.
