# Noise — how far a figure moves when nothing changed

[[CHR-GOAL-002]] applied to a difference between two figures. On logic that is
provably identical, with only its internal names permuted, a mapper's area and
delay move, and a placer and router move further. A step that gains less than
that has measured the tool, not the change, and an agent iterating on a design
keeps such a step as readily as a real one. Nothing in the flow said how large
that motion is, so every delta read as exact ([[D-0036]]).

The floor is a property of the design, not of the flow: a regular datapath maps
nearly the same in any order, a netlist full of control does not. It is
therefore measured per design and recorded with it.

## Each design's noise floor is measured and recorded with it {#HAR-NOISE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 -->

A design's noise floor MUST be measured by running a stage N times on the same
logic with a different permutation of its names each time ([[HAR-NOISE-002]]),
at `synth` and at `pnr`, and MUST be recorded in `designs/<name>/noise.yaml`.
For each stage the record MUST state the seeds, the commit the samples were
measured at, the date, the tool's version where its record prints one, and for
each metric its samples, their median and its floor:

```text ndf:normative
synth   area_um2 (lower is better)   arrival_ns (lower)   cells (lower)
pnr     design_area_um2 (lower)      setup_slack_ns (higher)   fmax_mhz (higher)
```

A metric's floor MUST be the spread of its samples (largest minus smallest), and
MUST be at least one unit of the last digit its record prints, since a printed
figure cannot show a smaller move. A metric whose samples did not move at that
resolution MUST say so beside its floor. A floor MUST NOT be recorded from fewer
than two samples, nor from a sample older than the RTL it was meant to measure.
A `pnr` sample that routes and writes its record but does not meet timing MUST
be kept: its slack is the measurement, and a floor that left out the seeds that
miss would be too small.
A metric whose record prints too few digits to show the motion MUST NOT be used
for a floor: `synth`'s slack is printed to 10 ps and its delay is read from the
critical path's arrival, printed to 0.1 ps.

The spread of N samples is a lower bound on the noise, not its range: a delta
above the floor is not by that alone a gain ([[HAR-NOISE-004]]).

## A sample differs from the design's own run in its names only {#HAR-NOISE-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-NOISE-001 -->

A noise sample MUST give every wire and cell that is not a port a seeded random
name and MUST then re-order the design by the new names; renaming alone keeps
every object where it was, and the tools walk the design in that order. No
cell, connection, port, constraint or configuration value MAY differ from the
design's own run. In `synth` this happens after the first `check` and before any
optimisation; in `pnr`, on the design's emitted RTL elaborated through `proc`,
written back as Verilog and handed to ORFS as its source. A permutation before
`proc` MUST NOT stand for a sample: it was measured to reach nothing. A design
with no single emitted netlist to permute, whose sources ORFS reads itself
through slang, MUST be permuted inside that read instead, after `proc`, and
MUST keep public the names that were public ([[D-0055]]); its `synth` sample is
ORFS's own synthesis, and its record MUST say which files its figures were read
from. Any other design without an emitted netlist MUST be refused a sample
rather than sampled some other way.

A sample MUST be written beside the design's own run and never over it: `synth`
under `<build>/noise/synth/s<seed>/`, `pnr` as the ORFS variant
`noise-s<seed>` with its record in `<build>/pnr/pnr-noise-s<seed>.txt`. A sample
MUST say in its own record that it is one.

## The status board shows the floor beside the figures {#HAR-NOISE-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=HAR-NOISE-001,CLI-REP-001 -->

Each time the status board renders ([[CLI-REP-001]]), the `synth` and `pnr`
tables MUST carry a *Noise floor* row: each metric's floor with its percentage
of the median, the number of permutations, the commit and the date — or
`unmeasured` and the command that measures it. An unmeasured floor MUST NOT
read as a floor of zero. A `noise.yaml` that cannot be read MUST be reported
and MUST NOT stop the board from rendering.

## A delta within the floor is reported as noise {#HAR-NOISE-004}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-NOISE-001 -->

Wherever the flow's tools compare a figure of two runs of one design, a delta
whose size is at most that metric's floor MUST be reported as *within noise*,
and MUST NOT be reported as a gain or a loss. A delta above the floor MUST be
reported with its size as a multiple of the floor. Where the design has no
floor for the metric, the comparison MUST say so and claim neither noise nor a
gain.

Two sets of samples, one per side, are compared the same way: the sides are
*within noise* when their ranges overlap or their medians differ by at most the
larger floor of the two, and B is better or worse only when neither holds.

An iteration log whose steps are compared by a generated report MUST mark each
step's change against the one before it as within noise or not, against the
floor of the design it records.

## A long run is preceded by a module-level A/B {#HAR-NOISE-005}
<!-- ndf: kind=req level=should layer=L2 status=draft since=0.1 refines=HAR-NOISE-004 -->

Before a change is taken to a run expected to last hours, the module it changes
SHOULD be synthesised N times on each side — the build before the change and
the build after it, each with its own emitted RTL — and compared by
[[HAR-NOISE-004]]'s rule for two sets of samples. A change whose A/B is within
noise on every metric SHOULD NOT be taken to the long run as a gain. A module's
slack measured alone budgets its boundary at zero and is compared against the
same module only.

## A routed run closes only outside the floor, at the corner that decides it {#HAR-NOISE-006}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-NOISE-004
     depends-on=HAR-VRD-004 derived-from=scripts/noise.py -->

A routed run's setup slack is the worst over the corners its configuration
optimises against (`CORNERS`), and the corner it belongs to is the *deciding
corner*: the typical one. A design's configuration MUST NOT optimise against the
library's slow corner, and MUST list it as a *reported* corner
(`REPORT_CORNERS`), unless the design reads a hard macro with no timing view at
that corner. A reported corner's setup and hold MUST be read on the finished
layout and written beside the deciding corner's, and MUST NOT decide closure
([[D-0050]], superseding point 1 of [[D-0049]]).

A routed run whose deciding slack is not negative MUST be judged against the
design's `pnr` floor of `setup_slack_ns` measured at that same corner:

```text ndf:normative
slack < 0                   violated          not closed
0 <= slack <= floor         inside-noise      not closed: the margin has measured the tool
slack > floor               closes
no floor at that corner     floor-unmeasured  closes, and says the floor is unmeasured
```

A floor records the corner its samples' slack was read at; a floor recorded
before it did is the typical corner's. A reported corner's slack has its own
floor (`setup_slack_ns_ss`), printed beside that slack and judging nothing. A floor of another corner MUST NOT be
used: the verdict is then `floor-unmeasured`, naming the corner the floor was
measured at. The verdict, the floor and the sentence that states them MUST be
written into the run's own record (`closure`, `slack_floor_ns`,
`slack_floor_from`, `closure_said`), so the stage, the board and the ledger
read one judgement. A noise sample MUST NOT be judged against the floor it is
measuring.

