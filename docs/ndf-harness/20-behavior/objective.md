# Objective — one score per run, on the rates the tree states

[[CHR-GOAL-002]] applied to a trade. A design's caps bound one figure each, and
a step that gives up area for energy, or energy for period, was judged by
whoever made it, against a preference stated nowhere. Since [[FMT-OBJ-001]] a
tree may state that preference as exchange rates, and the flow's tools read it
from the tree, so an optimiser reads the trade-off from the specification and
not from its prompt ([[D-0042]]).

## The report scores each run on its tree's objective {#HAR-OBJ-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002
     depends-on=FMT-OBJ-001 -->

Where a design's tree states a `kind=objective` clause, the status report
MUST print one score for the run, in the table that quotes its area, timing
and power: the score in percent of area against the clause's reference, and
each figure's term. The figures are read from the run's records:

```text ndf:normative
area     pnr.txt design_area_um2
period   10^6 / pnr.txt fmax_mhz
energy   power.txt total_w x power.txt clock_period_ps, only where
         power.txt says activity simulated
```

A run whose records lack a rated figure, or whose figure comes from the tool's
default activity, MUST be reported as *not scored*, naming the figure and why.
A run outside a cap its records state (negative setup slack) MUST be reported
as *not scored* and as outside the caps. The objective is read through
`scripts/ndf.py`, from the tree the run read; a malformed clause is reported,
never scored around. A design whose tree states no objective gets no row.

## An A/B is judged on the score {#HAR-OBJ-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-NOISE-004
     depends-on=HAR-OBJ-001 -->

Where a design's tree states an objective, `scripts/noise.py` MUST judge an
A/B on its score, by [[HAR-NOISE-004]]'s rule:

- `ab` MUST add a row scoring every seed of each side on the rated figures
  synthesis measures (area from `area_um2`, period from `arrival_ns`), scored
  against A's medians, and compare the two sets of scores. A rated figure
  synthesis has no measure of MUST be named, and the verdict marked partial.
- `objective` MUST score two finished builds from their `pnr.txt` and
  `power.txt`, and judge the difference against a floor that is each rated
  figure's own floor in percent (pnr's), times its rate, summed. Where a rated
  figure has no floor, it MUST say so and claim neither noise nor a gain; where
  a build lacks a figure or is outside the caps, it MUST NOT score either side.
