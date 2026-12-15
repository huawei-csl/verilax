# The power grid's strap pitch: what holds CON-IR-001's 5 %

**The question.** [`CON-IR-001`](../../ndf/40-constraints/constraints.md) caps
static IR drop at 5 % of VDD. fir10ghz's layout reads 5.11 % at its 113 ps
target and 5.40 % at 119 ps, the period it closes at outside its noise floor
(ITERATIONS.md I15r, at `c7749ba3`). The grid is the asap7 platform's own: M5 and
M6 stripes at a 5.4 µm pitch. How much denser must they be to hold 5 %, and what
does that cost in timing and area?

**The answer: a 3.6 µm pitch holds it with two points to spare, and 2.7 µm with
three, at no cost this design can measure.** Every slack below is within the
±0.005 ns floor of the same period on the platform's grid. Area moves by 1 µm² at
most, and the router reports 0 DRC on every point.

```text
M5/M6 pitch   period   setup TT     closure        area µm²   VDD IR   VSS IR
5.4 (now)     113      +0.001 ns    inside-noise     861       5.11 %   4.99 %
5.4 (now)     119      +0.007 ns    closes           837       5.40 %   4.96 %
3.6           113      +0.000 ns    inside-noise     861       2.93 %   2.79 %
3.6           119      +0.007 ns    closes           837       3.07 %   2.53 %
2.7           113      -0.001 ns    violated         860       2.05 %   1.89 %
2.7           119      +0.006 ns    closes           837       2.08 %   1.85 %
```

The 5.4 µm rows are the design's own runs on main at `c7749ba3` (base and the
`--relax-clock` search's `clk119ps`). The others ran on 2026-12-15 on the design
sources of `b5bc9f75`, whose tree differs from `c7749ba3` in nothing under
`hdl/` or the design's `hw/` and `pnr/`. The 113 ps point at 2.7 µm misses by 1 ps, which is inside the
floor of the 5.4 µm grid's +1 ps; neither is a closure.

## Method

- `run.sh` writes the platform's `grid_strategy-M1-M2-M5-M6.tcl` with the M5 and
  M6 stripe pitch changed and nothing else. It passes the result to ORFS as
  `PDN_TCL`, which the platform sets with `?=`, so `pnr/config.mk` is not edited.
- Each point runs `hdl/scripts/pnr.sh --clock-ns` in a detached checkout of HEAD,
  from the design's emitted Verilog, and wipes the point's variant first. A grid
  change is no make prerequisite, so ORFS would otherwise reuse the last layout.
- The IR figures are `6_report.log`'s `Percentage drop` per net, the same numbers
  `hdl/scripts/orfs_checks.py ir-em` holds to CON-IR-001.

```sh
scripts/experiment.py run fir10ghz/pdn-straps                     # 4 points, ~25 min
scripts/experiment.py run fir10ghz/pdn-straps -- --pitches 3.6 --periods 113
```

## What it did not measure

Dynamic IR drop and electromigration (CON-IR-001 states both; ORFS analyses
neither). Signoff DRC on the denser grid: only the router's count is above.
Noise floors at the new pitches: each point is one run, compared against the
floor measured on the platform's grid.
