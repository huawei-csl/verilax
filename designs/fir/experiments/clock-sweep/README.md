# Clock-period sweep — what frequency costs this block

**The question.** `fir6_top` closes at 500 ps with 15 ps of setup slack, and
that single point is everything this repository knows about its speed. Three
things nobody could answer from it:

1. **What does a faster clock cost in area?** The A–T curve — and whether the
   design is anywhere near the knee where area starts running away.
2. **Where is energy per sample cheapest?** A 6-tap MAC array retires one
   `int8` sample per cycle, so energy per sample is the figure of merit, and it
   is not minimised at the same period as area or as delay.
3. **Is 500 ps a good place to stand?** [`Q-010`](../../ndf/open/Q-010.md) asks
   what the 3 % margin does not cover and observes that "a stated margin
   requirement — a period the design closes at with, say, 10 % to spare" would
   settle it. The cost of that margin is a number this sweep produces.

It is an experiment and not a stage: nothing here re-targets the design.
[`CON-TIME-001`](../../ndf/40-constraints/constraints.md) owns 500 ps,
[`D-0009`](../../ndf/decisions/D-0009.md) owns SLVT, and every layout below is
written to a variant directory that leaves the design's own alone.

## Method

Nine target periods from 1000 ps down to 300 ps, all against **the behavioural
Verilog that was already in the build root** (`build/fir6_top.v`, emitted by the
`rtl` stage). One netlist measured at nine periods is a sweep of the clock; nine
netlists measured once each is a sweep of whatever else moved.

Per point:

| Step | What runs | Where it lands |
| --- | --- | --- |
| P&R | `hdl/scripts/pnr.sh --clock-ns <T>` — ORFS, synthesis through `6_final.gds` | `build/pnr/…/clk<T>ps/`, `pnr-clk<T>ps.txt` |
| the achieved period | `T − setup_slack`, rounded to whole ps | the TSV |
| power | `hdl/scripts/power.sh --variant clk<T>ps --period-ps <achieved>` | `build/power/clk<T>ps/` |

**Everything is plotted against the period the layout ACHIEVED, not the one it
was asked for.** A layout that closed at 500 ps with 15 ps to spare is a 485 ps
design; one that missed by 40 ps is a 540 ps design. Same arithmetic either way,
which is why a point that did not close is still on the curve — at the period it
can actually be clocked, marked as having missed. Energy follows from the pair:
one sample per clock, so `E = P × T_achieved`, and 1 W × 1 ps is exactly 1 pJ.

Measuring power at the achieved period is what
[`power.sh --period-ps`](../../../../hdl/scripts/power.sh) was added for
(TODO #106): before it, a variant's power was annotated with a trace and an SDC
that both stated the design's own 500 ps regardless of what the layout was built
for, and it overwrote the target run's `power.txt` while doing so.

```sh
scripts/experiment.py run fir/clock-sweep                          # all nine, ~30 min
scripts/experiment.py run fir/clock-sweep -- --periods 500,450     # a couple
scripts/experiment.py run fir/clock-sweep -- --skip-power          # geometry only, ~15 min
scripts/experiment.py run fir/clock-sweep -- --reuse               # keep finished layouts
designs/fir/experiments/clock-sweep/plot.py \
    --tsv designs/fir/build/experiments/clock-sweep/sweep.tsv \
    --out designs/fir/build/experiments/clock-sweep/figures        # redraw without re-measuring
```

## RESULT

**Geometry measured 2026-09-21** at `3df658b-dirty`; **power re-measured the
same day** at `f10f64a-dirty` after TODO #108 fixed the annotation — the nine
layouts are the same nine, reused, and only the trace changed. ASAP7 TT/SLVT,
nine targets from 1000 ps to 300 ps over `build/fir6_top.v` of 2026-09-18.
Every point routed with **0 DRC violations**; the four fastest targets routed
without closing, and are on the curves at the period they achieved.

| Target | Achieved | Slack | Area | Cells | Power | Energy/sample | Default-activity | Seeded |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 ps | 724 ps | +276 ps | 326 µm² | 2741 | 1.59 mW | 1.15 pJ | 3.32 mW | 100 % |
| 850 ps | 669 ps | +181 ps | 326 µm² | 2741 | 1.73 mW | 1.16 pJ | 3.59 mW | 100 % |
| 700 ps | 612 ps | +88 ps | 328 µm² | 2741 | 1.88 mW | 1.15 pJ | 3.93 mW | 100 % |
| 600 ps | 544 ps | +56 ps | 329 µm² | 2741 | 2.10 mW | **1.14 pJ** | 4.43 mW | 100 % |
| 500 ps | 485 ps | +15 ps | 348 µm² | 2741 | 2.49 mW | 1.21 pJ | 5.45 mW | 100 % |
| 450 ps | 454 ps | -4 ps ✗ | 367 µm² | 2741 | 2.80 mW | 1.27 pJ | 6.21 mW | 100 % |
| 400 ps | 451 ps | -51 ps ✗ | 379 µm² | 2741 | 2.90 mW | 1.31 pJ | 6.46 mW | 100 % |
| 350 ps | 436 ps | -86 ps ✗ | 392 µm² | 2741 | 3.06 mW | 1.33 pJ | 6.77 mW | 100 % |
| 300 ps | 437 ps | -137 ps ✗ | 394 µm² | 2741 | 3.04 mW | 1.33 pJ | 6.70 mW | 100 % |

**`Seeded` is the fraction of the netlist's pins `read_vcd` annotated from the
trace**, straight out of `report_activity_annotation`. When this sweep was
first run it read **7.8 % at the slowest layout and 19.5 % at the fastest**,
and that *variation* is the defect the first run found and TODO #108 fixed
(§6). It is in the table because a power column without it is a number of
unstated provenance, not because 100 % nine times is interesting to read.

Figures in `designs/fir/build/experiments/clock-sweep/figures/` —
`summary.png` is the four-panel sheet; `area-vs-delay`, `at-product`,
`energy-vs-delay`, `energy-delay-product`, `energy-delay-pareto`,
`power-vs-frequency`, `closure`, `cells-vs-delay` and `annotation-coverage`
stand alone, each as `.png` and `.pdf`.

### 1. The design stops getting faster at ~436 ps, and only gets bigger

Asking for 450, 400, 350 and 300 ps gets 454, 451, 436 and 437 ps. **The wall is
436 ps** — 10 % below the 485 ps the design's own 500 ps target achieves — and
it costs **+12.6 % area** (348 → 392 µm²) to stand there. Past the 350 ps target
even that stops: 300 ps buys 1 ps *worse* and 2 µm² more. On the slow side the
trade is the opposite shape: 1000 ps down to 600 ps is 724 → 544 ps, a 25 %
shorter period for 1 % more area, because the layout was never the constraint
there.

### 2. 500 ps sits within 1.3 % of the AT-product minimum

| Target | 1000 | 850 | 700 | 600 | **500** | 450 | 400 | 350 | 300 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| area × delay (µm²·ns) | 236.0 | 218.1 | 200.7 | 179.0 | **168.8** | 166.6 | 170.9 | 170.9 | 172.2 |

The minimum is the 450 ps target at 166.6 µm²·ns and the design's own target is
168.8 — **1.3 % off it**, with the curve flat either side. Whatever else is true
of 500 ps, it is not a badly chosen point on the geometry trade, and the sweep
did not have to be run to defend it so much as to find out.

### 3. What [`Q-010`](../../ndf/open/Q-010.md)'s margin would cost: 5.5 % area

Q-010 asks what would settle the 3 % margin and names one answer: "a period the
design closes at with, say, 10 % to spare". This sweep prices it. The layout
built at the **450 ps** target achieves 454 ps; clocked at the design's own
500 ps it has **46 ps of slack — 9.2 %** — against the 15 ps (3.0 %) the
shipping layout has. It costs **+5.5 % die area** (348 → 367 µm²) and nothing
else: same RTL, same clock, same 0 DRC. That is a number the question did not
have, and it is the sweep's most directly useful output.

### 4. Synthesis does not respond to the clock at all; P&R does all of it

`synth_stat.txt` reports **2741 cells / 313.966 µm² at every one of the nine
targets**, identical to the digit — ORFS's yosys maps the same netlist whether
it is asked for 1000 ps or 300 ps. Everything the period moves happens after it:
the routed instance count goes **2734 → 2962 → 3355** from the 1000 ps target to
500 ps to 350 ps, which is buffering, sizing and clock tree. P&R runtime tracks
it, 62 s to 126 s.

Worth knowing before optimising this design: at these periods there is no point
looking for a synthesis knob.

The netlist in question is **ORFS's own**, not the one
[`hdl/scripts/synth.sh`](../../../../hdl/scripts/synth.sh) writes — `pnr.sh`'s
header is explicit that the two are separate paths from the same emitted RTL,
the first the implementation and the second the measurement (3843 cells /
355.6 µm² there, against ORFS's 2741 / 314.0, a standing difference between the
two setups and not a finding of this sweep). Nothing here touched
`build/synth/`, so `lec` and `conform-synth` are exactly as they were.

### 5. Energy per sample is cheapest at 544 ps, and 500 ps costs 5.8 % of it

| | 724 ps | 612 ps | **544 ps** | 485 ps | 436 ps |
| --- | ---: | ---: | ---: | ---: | ---: |
| annotated | 1.151 pJ | 1.151 pJ | **1.142 pJ** | 1.208 pJ | 1.334 pJ |
| default activity (uniform) | 2.404 pJ | 2.405 pJ | 2.410 pJ | 2.643 pJ | 2.952 pJ |
| default ÷ annotated | 2.09 | 2.09 | 2.11 | 2.19 | 2.21 |

**The curve is flat and then it turns.** From 724 ps to 544 ps energy per sample
does not move — 1.151, 1.157, 1.151, 1.142 pJ, a 1.3 % spread across a 25 %
range of periods — because the layout is not the constraint there and the
netlist barely changes (2734 → 2770 routed instances). Below 544 ps it rises
monotonically to **1.334 pJ at 436 ps, +17 %**, which is the buffering the
faster clock needs being paid for in switching every cycle.

**The design's own 485 ps point costs 1.208 pJ — 5.8 % above the minimum.**
That is the answer to the second of this experiment's three questions, and it
is a small number: the target is on the cheap side of the turn, not past it.
On the EDP curve 485 ps is 0.586 pJ·ns against the 0.577 minimum at 454 ps,
**1.6 % off**, with the curve flat from 485 ps down — the same verdict the AT
product gives about area.

**The two models now agree in sign**, which is why the shape is worth trusting.
The uniform model rises +23 % over the same span where the annotated one rises
+17 %, and the ratio between them is 2.08–2.23 at every point: the default is
uniformly about 2.1x the measured figure, which is what "a worse estimate that
is uniformly worse" is supposed to look like.

**This is the second reading of these nine layouts, and the first one was
wrong.** As first run, the annotated curve *fell* 31 % across the sweep while
the uniform one rose 23 % — a disagreement in sign, and the reason this section
used to conclude that the experiment had measured area and timing and not
energy. The cause was the instrument: `read_vcd` was seeding a *different
fraction of each layout* (§6 below), and the fraction grew with the clock, so
the annotated curve was tracking the coverage rather than the design. The
layouts were never re-routed — only the trace changed.

### 6. What the annotation was reaching, and why it moved with the clock

This is the finding the sweep produced about the *flow* rather than about the
design, and it is [TODO #108](../../../../TODO.md). `read_vcd` seeds a pin
activity by matching a VCD variable's scoped name against a pin in the routed
database; OpenSTA then propagates activity forward from the seeds, so a figure
comes out whatever the seeding was. Re-measured on three of these nine layouts
with the trace as it was, using `report_activity_annotation`:

| layout | seeded | of pins | coverage | **unannotated** |
| ---: | ---: | ---: | ---: | ---: |
| 724 ps | 706 | 9100 | 7.8 % | **8394** |
| 485 ps | 1162 | 9556 | 12.2 % | **8394** |
| 437 ps | 2038 | 10432 | 19.5 % | **8394** |

**The unannotated count is identical to the pin at all three**, and that is the
whole diagnosis. Verilator does not trace a scope whose name begins with an
underscore unless told to, and yosys names every cell it creates `_1234_`; so
the hole was exactly the 2484 yosys-named cells — and §4 already established
that ORFS's synthesis emits the same 2484 at every target. Everything that grew
was place-and-route's own insertions (`place*`, `clkbuf_*`, `input*`,
`output*`), which it names itself and which the trace could therefore see: 250
of them at the 1000 ps target and 916 at 300 ps. The coverage tracked the
x-axis because P&R's buffer count does.

`--trace-underscore` on `power.sh`'s verilator line closes it: 1477 trace
variables become 19857, and every point in the table above now seeds 100 % of
its pins. The old caveat — "comparing two annotated numbers across the sweep
compares the mixtures as well as the designs" — is retired, and
`figures/annotation-coverage.png` is now the flat line that says so.

## What the numbers are worth

Every point inherits the caveats of the two stages it is made of.
`pnr.txt`: ORFS's own numbers, unchecked — no LVS, no independent DRC, no
gate-level simulation of the routed netlist. `power.txt`: one corner (TT/SLVT),
no IR drop, no electromigration, and the activity of
[`VER-STIM-001`](../../ndf/50-verification/acceptance.md)'s stimulus rather than
of a workload anybody promised.

**The caveat that used to belong to the sweep itself is now discharged, and
the machinery that discharged it stays.** `read_vcd` seeds only the pins whose
scoped names match between the Verilator trace and the routed database, and
OpenSTA propagates activity to the rest; §6 is the measurement of how much of
each point that reached, and TODO #108 is the flag that took it to all of it.
Every point is still measured twice — the annotated figure (the one the `power`
stage reports) and the `--default-activity` one (a worse estimate everywhere,
but uniformly worse, so its shape is not contaminated by what matched) — and
the coverage is still recorded per point, in the TSV and in
`figures/annotation-coverage.png`. **Where the two curves agree in shape, the
shape is the design's**; here they now do, which is the reason §5 states a
direction where it used to decline to.

**What 100 % coverage does not buy.** The trace is zero-delay, so it carries
the transitions the logic requires and not the glitches a real layout adds; a
gate-level run with SDF back-annotation would seed the same pins with more
transitions on some of them. The figure is still of one stimulus, one corner,
and no IR drop.
