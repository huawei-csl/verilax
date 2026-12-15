# Reading a design's status report

Every design has one status board, `designs/<name>/reports/status/status.{md,html}`,
rendered by [`scripts/flow_report.py`](../scripts/flow_report.py) from the runs of
[`scripts/flow.sh`](../scripts/flow.sh). Each report links here once, near its
top. A report carries only what is true of its own design; this page is what
every report has in common: what its words claim, what its columns and its
figure mean, and what a green row does and does not establish.

The verdicts themselves, and the rules for when a row changes, are defined in the
`flow` skill (`.agents/skills/flow/SKILL.md`, "The status file"). What each stage
runs is `scripts/flow.sh --list`; what a design of each class is owed is
[`harness.yaml`](../harness.yaml).

## The board

Every row is that stage's **latest** result, from whichever run produced it. A
`--from pnr` run leaves `synth`'s row as the run that synthesised wrote it, with
that run's date and a link to its record. So the rows of one report can come from
different runs, commits and days, and each says which.

## The bottom line

The box at the top is a short list of facts about this design. What they mean:

- **Stages: N ok of M applicable.** Applicable is every stage except the `n/a`
  ones. An `unserved` stage stays in the denominator: the design is owed it.
- **`n/a` is not a gap.** The design has no need of what the stage does, and its
  `design.yaml` gives the reason. These stages are listed in one line under the
  stage table, with their reasons in a fold, and are absent from the figure rather
  than drawn as holes.
- **`unserved` is a gap.** The design *is* owed what the stage does and this
  repository has no stage that can do it for it. The flow skips it as it skips an
  `n/a`, but counts it apart, keeps its row and its stage detail, and never lets it
  excuse a harness role.
- **`MISSING` / unimplemented** means the repository owes the stage and has not
  written it. If one of them stands between the design and a GDS, the bottom line
  says that no GDS was produced; if a GDS exists, it says nothing signed it off.
- **PARTIAL is not FAIL, and not ok.** The stage delivered part of its answer
  and said which part. A run that records it neither halts nor goes green: it
  exits 3. It does not mean the same thing on every stage: a `lec` PARTIAL is a
  proof that did not converge in its budget (nothing disproven); a `pnr` PARTIAL
  is a design that routed and did not close, which is a finding about the design
  on a stage that still delivered a GDS; a `signoff` PARTIAL names the leg that
  was not made or did not pass.
- **Reused, not re-measured.** `scripts/flow.sh --reuse` found each such stage's
  outputs already on disk and current against every file `harness.yaml` says they
  were made from, so the run skipped it and read what was there. Its row carries
  the date the artifact was written and which test vouched for it; everything
  quoted from it is as old as that date. `scripts/flow.sh --design <name>
  --freshness` asks the same question without running anything.
- **Out of sync.** Something the stage was made from changed after it last ran,
  so its row describes inputs that no longer exist. The row names the file that
  moved and when; the figure draws the arrow from it dashed red. Re-running the
  stage (or `--reuse` over the flow) brings it back in line. This is asked of each
  stage's own inputs; a stage that is only stale by propagation ("after `rtl`,
  which will rewrite `<top>.v`") agrees with the files it read and is not counted.
- **Not run.** A stage that was selected and never ran: either the run was
  stopped before it, or the stage its `needs-stage:` names did not stand behind
  its result. It is not a gap and not an `n/a`; the report claims nothing about it
  either way.
- **STOPPED / KILLED.** A run that was signalled, or stopped by its own
  `--mem-floor`, still writes its report and leads with the stop. Everything
  measured before the stop stands; a `KILLED` stage was cut off mid-measurement
  and has no verdict, and its stage detail is the log as far as it got.
- **NOT FINAL.** The report is rewritten before and after every stage, so a run
  can be read while it runs. Until the last stage finishes, the report says which
  stage is running, every count is a count of what has happened so far, and the
  stages not reached yet are rows marked `pending`. Re-reading gives the run's
  latest answer; the last one is the final one.
- **EXPLORATORY clock.** A `--clock-ns` or `--relax-clock` run measured `pnr` and
  `signoff` at a clock that is not the design's target, in their own variant.
  Whatever the `pnr` table says about closure is about that clock only; the
  design's SDC and the clause behind it are unchanged, and `synth` is still
  measured against the SDC.
- **Compared.** How much was put through the design, next to whether it passed
  (see *What it was driven with* below).
- **Tree.** The commit the latest run measured. A *dirty* tree means the run
  measured a working tree, not a commit; the exact diff is under `logs/patches/`
  and each row's run names its own commit and patch. If the tree **changed while
  the run was measuring it**, no number that run produced can be attributed to a
  single tree state: the bottom line names the paths that moved, the provenance
  table lists them all, and the numbers should be re-measured on a tree that
  holds still before anyone cites them.

## The stage table

- **Status** is the verdict, and links to the stage's latest log
  (`logs/<stage>.log` beside the report).
- **Last ran (UTC)** is when the stage last finished and which run that was:
  *this run* for the latest run (its date is in the bottom line; the stage detail
  heading has the minute), otherwise the date and a link to that run's record
  under `logs/runs/`.
- **Output written (UTC)** is the oldest of the files the stage declares, as they
  stand on disk now: usually just before *last ran*. Much earlier means that run
  found its outputs up to date and rewrote nothing.
- **Time, CPU and Peak RSS** are what the run that wrote the row cost:
  wall-clock seconds, the CPU seconds (user + system) of every process the
  stage ran and waited for, and the peak resident memory of the stage's
  *largest single process*. That is not the sum of processes running side by
  side: eight 4 GiB jobs in parallel read 4 GiB. CPU ÷ Time is how many cores
  the stage kept busy on average. `—` means unknown, never zero: the row
  predates these columns, or the stage was stopped before it finished. The
  bottom line totals the latest run in core-hours and names its largest stage.
  `run.tsv` holds the raw figures in its fifth and sixth columns (`cpu_s`,
  `peak_rss_kib`).
- **What it established** is the stage's headline: the number or verdict its own
  output file states. An out-of-sync row leads with which input moved.

## What it was driven with

**Compared** counts comparisons against an *independent* oracle (the golden
model for the `conform-*` legs, the Python reference model for `check-pycc`), not
assertions, cycles or tests. The last column is what was driven; it is larger
than the comparison count because not every cycle produces a result to compare.
The percentage is recomputed from the totals rather than averaged across stages,
and it is never rounded up to 100 % from below: one mismatch in six million is
the finding these stages exist to catch.

**Compared against** decides what a number is worth, and the totals are kept
apart on it:

- *An independently written model*: a disagreement is a finding about the design
  (the design's golden model, and `check-pycc`'s Python reference).
- *The other backend from the same MLIR*: two lowerings of one source checked
  against each other. Worth running, but unable in principle to disagree with the
  source they were both generated from, so a million of those cycles is not a
  million checks of the design (`sim/verif/README.md` makes the same point about
  what a `PASS` there means).
- *An ESL model, held to a per-trace band* (`perf`): each drained trace's cycle
  count over the RTL's must lie in [0.25, 4]; *matched* is the traces inside it.
  A board from before that band (D-0041 of the harness tree) shows *an ESL model,
  with no agreed band*: there nothing matched or failed and it is in no total.
- *The routed figures, a limit on synthesis's error* (`drift`): one comparison per
  figure synthesis states, area and fmax, held to the routed record's as a ratio
  with a limit (`HAR-DRIFT-002`, `-003`); *matched* is the figures within it.
  Both are estimates held to a measurement, not equalities, so each is subtotalled
  on its own, and a miss is PARTIAL, never FAIL.

**Subject**: `conform-*` compares the design; `check-pycc` compares the *code
generator*, a fixed pyCircuit regression that is the same sixteen cycles for
every design, so only the first is about the design.

A stage absent from this table recorded no tally. That is not the same as driving
nothing: `unit` runs the suite with every artifact-driving test deselected, so
it has nothing to record. An unrecorded stage is left out rather than shown as
zero.

## Physical bounds

Every figure the board quotes is checked against what it cannot be, whatever
the stage measured: area at least its sequential part and its hard macros
(LEF footprint × instances in the routed netlist), total power at least its
leakage and equal to its parts, `1/fmax` no shorter than the stage's own
critical path with its wires taken out, every share within 0–100 %, every
match of something compared, a speedup at most its core count. The bounds are
the harness tree's `HAR-BND-*` clauses (`docs/ndf-harness/20-behavior/bounds.md`),
checked by `scripts/bounds.py` at every render.

- **BROKEN** fails the stage that wrote the figure, on the board and in its
  state file; the stage's reason names the clause and ends with the verdict
  `flow.sh` gave, which comes back by itself once the figure is within bound.
- **unchecked** means the figure is there and the evidence the bound needs is
  not (no routed netlist to count macros in, no timing report). It is not a
  pass, and it does not fail the stage.
- **n/a** means no stage of this design writes the figure — today, a speedup.

A comparison allows only for the rounding of the printed figures it reads: a
synthesis `fmax` is derived from a WNS printed to 0.01 ns, so it may sit up to
5 ps inside its floor and hold.

## The noise floor

The `synth` and `pnr` tables end with a *Noise floor* row: how far each figure
moved over N runs of the same logic with only its internal names permuted
(`scripts/noise.py`, the harness tree's `HAR-NOISE-*`), with the commit and date
it was measured at. A difference between two runs no larger than the floor is
**within noise** — the tool's, not the design's — and is not a gain. The floor
is the spread of N samples, a lower bound on the noise, so a difference just
above it is not proof either; `scripts/noise.py ab` compares two sets of
samples instead of one figure.

`unmeasured` means the design has no `noise.yaml` yet, and the row names the
command that measures it. It does not mean the figure is exact.

## The figure: what each stage reads and writes

Boxes are files as they stand on disk after the run, under the design's build
root; a **dashed box** is a file that does not exist, which is a file the design
is owed. The stage named above a box is the one that **wrote** it, and the arrows
into it are what that stage read; a stage that writes three files is named above
all three, and arrows carry no names of their own. **Arrow colour** is how that
stage went. Everything leaving one box shares a line until it turns toward its
own target, so a trunk that branches is one file read several times, not several
claims. A **red box** is a file its producing stage refused to stand behind: it
exists, but the stage that wrote it refused this tree. An **amber box** is one the
stage stood behind only in part, and the box's note says which part. A **dashed
red arrow** is an input that changed after the stage reading it ran (out of sync).
Stages that are `n/a` are absent rather than dashed; so are `unserved` ones, for
the opposite reason: the design is owed what they do and nothing here writes it.

**What an fmax is.** No stage here searches for a maximum frequency. `synth`
computes 1/(period − WNS) on the one clock its timing run creates, `clk`; `pnr`
reads ORFS's `report_clock_min_period`, the same arithmetic per clock, and takes
the clock with the longest minimum period — the one that limits the design —
naming it in `pnr.txt` (`fmax_clock`, every clock's figure in `fmax_clocks`).
So every fmax on a board is the target minus the slack, inverted, at the corner
the row names, and moves with the target: a design that meets a slack target is
not made faster by a tighter one unless it closes there. The board says so beside
each figure. A `pnr.txt` written before the clock was named is checked against
its own period and slack, and flagged when the two disagree.

**Which corner decides, and what "closed" needs.** Setup slack, TNS and fmax
are read at TT, the corner the layout was optimised against, and TT decides
closure. A design that reports the slow corner (`REPORT_CORNERS = wc`) also has
the finished layout timed at SS. The `pnr` table's *Per corner* row gives each
corner's own setup and hold, marks TT as deciding, and marks SS as reported,
deciding nothing, with SS's own noise floor where one is measured. A negative
SS slack under a TT closure is still a closure. A record
without that row says what its figures are the worst over. A slack that meets
the clock is a closure only when it clears the design's measured noise floor at
the deciding corner. Inside the floor the row reads **ROUTED, INSIDE NOISE** and
the stage is PARTIAL. With no floor at that corner the run closes, and the row
says the floor is unmeasured.

**Never ran** is a stage the design's manifest says applies and no run has
recorded — typically one added to the flow after the design's last run. It is
counted among the applicable stages, so the bottom line's "of N applicable"
is the count `scripts/design.py stages <name>` and the README state, and it
claims nothing about the stage either way.

What particular boxes carry:

- **The IR box** (`<top>.ir`, the MLIR or linked design): everything the
  equivalence checks compare descends from it and can only ever agree with it. A
  `--hdl spire` run puts no IR on disk, and its figure draws the source straight
  to `<top>.v`.
- **The gate-netlist box**, on a design whose RTL this repository emits, carries
  what synthesis *measured* (fmax, worst slack and area) rather than its size.
  The slack is pre-layout and therefore optimistic (see the `synth` stage
  detail). *fanout, not depth* means one hop of the critical path carries most of
  it, on a net nothing has buffered yet: the number describes a broadcast, not the
  logic, and P&R's fmax is the one to read.
- **The gate-netlist box**, on a design whose `synth` is ORFS's own front end
  (`pnr.sh --to synth`), carries what yosys counted (cells and chip area) and
  deliberately no fmax: nothing measured that netlist's speed before placement.
  `pnr`'s box is where speed is answered.
- **The GDS box** (`6_final.gds`). Which of two opposite claims holds depends on
  the design's synthesis path, so the report's caption states the one that is
  true for it. On a design whose RTL this repository emits, `synth` and ORFS each
  run their own yosys over the same `<top>.v`: the GDS does not descend from the
  measured netlist, which is why the two report different areas and why neither
  stage waits on the other. On a design whose `synth` is ORFS's own front end,
  the GDS *does* descend from the netlist beside it: one yosys run, one area.
- **The `lec` box** is the one stage that reads *two* files and compares them, so
  it has two arrows: the gold side is the emitted `<top>.v`, the gate side is the
  mapped netlist, and the box's note says which way the verdict went. Each module
  is proven with its children taken from the RTL, so the table is a conjunction,
  not a score.
- **The `signoff` box** reads two files for the same reason and is the last one on
  the top row: DRC over the drawn shapes in `6_final.gds`, and a gate-level
  simulation of the routed `6_final.v`. That box, not the GDS beside it, is where
  *would this survive a mask shop* is answered, and it is answered only when all
  three legs (DRC, LVS, simulation) were made and passed, so its note names the
  leg that was not.
- **The `power` box** carries the only numbers in the figure that are neither a
  size nor a verdict, with the two things that decide what they are worth: the
  corner and period they were measured at, and the fraction of the netlist's pins
  the recorded trace seeded. That fraction is not a footnote. OpenSTA propagates
  activity to every pin the trace did not reach, so a partly seeded figure is part
  measurement and part the tool's model of the design; and a figure taken from
  the tool's default toggle rate instead of a trace prints in the same units and
  is not a bound on it, which is why that case leads the note.
- **The bottom row** is one suite pointed at three artifacts: the `conform-*`
  stages run the design's own acceptance oracle against the emitted `<top>.v`,
  the mapped netlist and the routed `6_final.v`, so each box is the same question
  asked of a different description of the same design. The two gate legs are the
  only checks that compare the design after mapping and after placement to
  something other than a description of itself.

## What a green row does and does not establish

- A green `check-backends` or `sweep` establishes that the **C++ and Verilog
  lowerings of one MLIR file agree**: a check of the emitter, not of the design
  against the ISA or the NDF. `check-pycc` has an independent oracle, and it
  covers a reproducer rather than the design's top module.
- `coverage`'s headline (*UNION toggling: n of m outputs*) counts interface
  ports; ports that never move contribute nothing.
- `sweep` is bounded at a cycle cap per trace (the provenance table's *sweep cycle
  cap*); `CAPPED` rows in the sweep summary did not drain.
- `lec` compares the mapped netlist against the RTL one module at a time, each
  module's children taken from the RTL rather than re-derived. The claim for the
  top module is the conjunction over its subtree, and the `lec` table states which
  rows it rests on. A TIMEOUT there is an unanswered question, not a finding.
- An unimplemented stage means no statement in the report covers what that stage
  would have established (synthesis, equivalence to a gate netlist, layout, ISA
  conformance).

## Recent runs

The table lists the design's recent runs, newest first, numbered, with each run's
date, invocation, tree and host, and a link to its record. The grid under it has
one row per stage and one column per run, numbered as in the table, with one
verdict glyph per cell (the same glyphs as the stage table: ✅ ok, ❌ FAIL,
◐ PARTIAL, ⚠️ MISSING, ♻ reused, ⛔ KILLED, · not-run, ⊘ unserved, — n/a). A
blank cell is a stage that run did not select. A stage that was `n/a` or
`unserved` in every listed run has no row. Rows of a renamed stage are counted
under its current name.

## Reproducing the latest run

The last section gives the commit (and patch, for a dirty tree) and the
invocation. Each stage's latest log is `logs/<stage>.log` beside the report; the
latest run's working directory, with every intermediate it kept, is named there.
