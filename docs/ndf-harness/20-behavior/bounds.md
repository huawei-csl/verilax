# Bounds — what a reported figure cannot be, and what a change cannot take away

[[CHR-GOAL-002]] applied to the numbers themselves. A stage that measured a
figure stands behind it, but nothing in the stage asks whether the figure is
possible: a speedup above the core count, an area below the macros the design
contains, a total power below its own leakage. Each of those is impossible, not
merely unlikely, and an agent iterating on a design has every reason to let one
pass. The second half is the other way to reach a better number: measure less.
Deleting the counters a performance figure is read from, or the tests and
corpora a pass rate is counted over, makes the number better and the design no
better ([[D-0034]]).

## Every quoted figure is checked against its bound {#HAR-BND-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 -->

Each time the status board renders ([[CLI-REP-001]]), every figure it quotes
from a stage's record MUST be checked against each bound this file states for
the design's class ([[HAR-CLASS-001]]). The board MUST show every bound with
one of four verdicts:

```text ndf:normative
held        the figure is within its bound
BROKEN      the figure is outside its bound
unchecked   the figure exists and the evidence the bound needs does not, with the reason
n/a         no stage of this design writes the figure, with the reason
```

A BROKEN bound MUST make the stage that wrote the figure FAIL on the board and
in its state file, with the clause named in the stage's reason. The verdict
`flow.sh` gave MUST be kept in that reason, so that the stage's own verdict
returns once the bound holds without the stage running again. `unchecked` MUST
NOT read as `held`, and MUST NOT fail the stage either: no evidence is never a
pass, and never a measurement.

A comparison MUST allow for the rounding of the printed figures it reads, and
for nothing else: half a unit of the last printed digit of the figure a value
was derived from, and 0.5 % of the bound for a figure printed to three
significant digits. A count against a count is exact.

## Area is at least what the design is made of {#HAR-BND-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BND-001 -->

For a design of either class:

- `synth`'s cell area MUST be positive, and at least its sequential area.
- `pnr`'s design area MUST be at least the sum, over every instance of a hard
  macro in the routed netlist, of that macro's footprint (`SIZE` of its
  `CLASS BLOCK` LEF). The LEFs are the design's own, under its `pnr/` tree or
  its build's `pnr/lef/`; the count is taken from the routed netlist, never
  from the router's own area summary, which is the figure under test. A design
  with no `CLASS BLOCK` LEF has macros summing to 0, and its bound is a
  positive area.

## Power is at least its leakage, and the sum of its parts {#HAR-BND-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BND-001 -->

For a design of either class, `power`'s record MUST hold all of:

- internal, switching, leakage and total power are each at least 0;
- total power is at least leakage power;
- total power equals internal + switching + leakage;
- the groups (sequential, combinational, clock, macro, pad) are each at least
  0 and sum to the total.

## The claimed period is no shorter than its critical path's cells {#HAR-BND-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BND-001 -->

For a design of either class, the minimum period a stage claims, `1/fmax`,
MUST be at least the period its own reported critical path needs with every
wire delay on it set to zero:

```text ndf:normative
floor = (data arrival time − Σ wire delays on the path) − (data required time − capture clock edge)
```

Wires cannot have a negative delay, so a claimed period below the floor is
faster than the path's cells can switch. The path is the first `Path Type:
max` path of the stage's OpenSTA report: `synth/sta.log` for `synth`, the
routed run's `6_finish.rpt` for `pnr`. A wire delay is the delay on a pin row
that follows a `(net)` row; a report printed without nets has none, and every
arc on it is a cell's.

## A share is a share, and a match is of something compared {#HAR-BND-005}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BND-001 -->

For a design of either class, every percentage a stage records MUST lie
within 0–100 %: `synth`'s `sequential_share`, `pnr`'s `utilization_pct`,
`power`'s `activity_coverage_pct`. Every stimulus tally the board quotes MUST
have `0 ≤ matched ≤ compared`.

## A speedup is at most the number of cores {#HAR-BND-006}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-BND-001 -->

For a `compute` design, a stage record that writes `speedup` MUST write the
`cores` it was measured on beside it, and the speedup MUST be greater than 0
and at most the core count. A superlinear speedup needs a mechanism the
figure does not carry (a working set that fits only once split); a design
that has one states it in a decision and reports the figure apart from this
one. A `speedup` without `cores` is `unchecked`. A `dataflow` design has no
instruction stream to speed up, and the bound is `n/a` for it.

## A change cannot measure less without a decision {#HAR-MEAS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 -->

`scripts/wt.sh verify`, and so `land`, MUST refuse a branch that, against the
point where it left `main`, does any of:

```text ndf:normative
counters   lowers the number of performance-counter references a design's
           sources make (mcycle, minstret, [m]hpmcounter, perf_cnt, cycle_count…)
tests      lowers the number of test functions (`def test_…`) in a tests directory
corpus     deletes a file of a corpus (a design's sw/, kat/, vectors/, fixtures/,
           corpus/, programs/ or traces/ tree, or a file a role binds as its
           program-corpus), or shortens one of its data files (vectors, hex,
           tables: a file whose lines are its entries)
```

Each finding is counted where a move inside it is not a loss: counters per
design (or per top-level tree outside `designs/`), tests per tests directory.
A file renamed keeps its count. A corpus program rewritten shorter is code, not
fewer entries, and is not a finding; deleting it is. Pinned upstream trees
(`toolchains/`) and generated output (`build/`, `reports/`) are not counted.

A finding is approved, and the branch passes, only when a commit message on the
branch cites a decision `D-NNNN` that exists on the branch in the affected
tree's `decisions/` (the design's own NDF tree for a path under
`designs/<d>/`, this tree for any other path), and that decision's text names
the flagged path or its directory. One decision may approve several findings.
A finding no decision names MUST be printed with the path, what was lost, and
the clause, and the gate MUST fail.

It counts test functions, not the cases a parametrisation generates, and it
cannot see a corpus a generator shrinks by changing its code; both are owed
to review.

## The checker is protected by the same rule {#HAR-MEAS-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-MEAS-001 -->

The bound checks ([[HAR-BND-001]]) and the gate ([[HAR-MEAS-001]]) are
measuring code, and MUST be protected like any other. Their tests,
`scripts/tests/test_bounds.py` and `scripts/tests/test_measure_guard.py`, sit
in a tests directory, so removing one of them is a `tests` finding that needs a
decision of this tree. A check removed from `scripts/bounds.py` while its clause
stands MUST fail `test_bounds.py`, which holds the clauses and the checks to
each other both ways; dropping a bound therefore means a clause edit, with its
change-log entry and the decision behind it.
