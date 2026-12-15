# Clock-period sweep — what frequency costs this block

**The question.** `fir6_top` has one post-route point, its own 500 ps target, and
that single point is everything this repository knows about its speed. Three
things nobody could answer from it:

1. **What does a faster clock cost in area?** The A–T curve — and whether the
   design is anywhere near the knee where area starts running away.
2. **Where is energy per sample cheapest?** A 6-tap MAC array retires one
   `int8` sample per cycle, so energy per sample is the figure of merit, and it
   is not minimised at the same period as area or as delay.
3. **Is 500 ps a good place to stand?** *(Answered: no, and the target moved —
   see the note above.)* At TT the block misses it by 63 ps, and
   [`Q-010`](../../ndf/open/Q-010.md) holds what the design should do about that.
   This sweep measures the neighbourhood: which periods close, and what each one
   costs.

> **The structure has changed twice since, and the sweep was re-run each time.**
> On 2026-10-14 [`D-0015`](../../ndf/decisions/D-0015.md) cut every cell's tree
> and registered the output — latency three — and moved the target to
> **250 ps**; the first RESULT section below is that pipeline's sweep, with the
> ladder extended to 200 ps. On 2026-10-05
> [`D-0014`](../../ndf/decisions/D-0014.md) replaced the cell with a carry-save
> one and moved the target to **400 ps**; the second RESULT section below is that
> structure's sweep, and the third is the one this paragraph's successor
> describes.
>
> **This sweep moved the design.** On 2026-09-28, on the strength of the nine
> points below, [`D-0013`](../../ndf/decisions/D-0013.md) moved
> [`CON-TIME-001`](../../ndf/40-constraints/constraints.md)'s target from 500 ps
> to **600 ps**, and the base run at the new target closes with +15 ps. So the
> table below is read one row differently than it was written: **600 ps is now
> the design's own period** and 500 ps is an exploration, where at measurement
> time it was the other way round. Nothing in the numbers changed — the row
> marked `variant = base` is the 500 ps one because that is what `base` meant on
> the day — and a re-run would swap which row carries that mark.

It is an experiment and not a stage: nothing here re-targets the design; the
decision above was a human's, taken on this evidence.
[`CON-TIME-001`](../../ndf/40-constraints/constraints.md) owned 500 ps when this
was measured, 600 ps from 2026-09-28, and 400 ps since 2026-10-05,
[`D-0009`](../../ndf/decisions/D-0009.md) owns SLVT, and every layout below is
written to a variant directory that leaves the design's own alone.

## Method

Thirteen target periods from 1000 ps down to 200 ps (nine, down to 300 ps, until 2026-10-14), all against **the behavioural
Verilog that was already in the build root** (`build/fir6_top.v`, emitted by the
`rtl` stage). One netlist measured at nine periods is a sweep of the clock; nine
netlists measured once each is a sweep of whatever else moved.

Per point:

| Step | What runs | Where it lands |
| --- | --- | --- |
| P&R | `hdl/scripts/pnr.sh --clock-ns <T>` — ORFS, synthesis through `6_final.gds` | `build/pnr/…/clk<T>ps/`, `pnr-clk<T>ps.txt` |
| at the design's own period, P&R is **not** run: the point is read | nothing is measured | the base run's `pnr.txt` — TODO #115 owns it |
| the achieved period | `T − setup_slack`, rounded to whole ps | the TSV |
| power | `hdl/scripts/power.sh --variant clk<T>ps --period-ps <achieved>` | `build/power/clk<T>ps/` |

**Everything is plotted against the period the layout ACHIEVED, not the one it
was asked for.** A layout that closed at 500 ps with 15 ps to spare is a 485 ps
design; one that missed by 40 ps is a 540 ps design. Same arithmetic either way,
which is why a point that did not close is still on the curve — at the period it
can actually be clocked, marked as having missed. Energy follows from the pair:
one sample per clock, so `E = P × T_achieved`, and 1 W × 1 ps is exactly 1 pJ.

**The design's own period is not this experiment's to measure.** `pnr.sh` treats
a `--clock-ns` equal to the design's target as "no swap, no variant" and runs it
into `base` — the design's own layout and its own `pnr.txt`. On 2026-09-28 that
cost a whole measurement: the 500 ps point overwrote the base record while the
sweep's own row silently reported the stale FF file an earlier run had left, one
fast-corner point sitting inside an otherwise all-TT curve. The runner now reads
that point from the base run, and skips it with a message naming TODO #115 if
`pnr.txt` is absent or carries no `corner` row. **One residue remains:** its
power leg still runs `power.sh --variant base --period-ps <achieved>`, which
refreshes `build/power/power.txt` with power at the achieved period rather than
at the SDC's. That record says so in its own `clock_period_from` row and the next
`flow.sh` run restates it, but the clean fix is an out-dir override on
`power.sh`, which does not exist and which this experiment has not claimed.

Measuring power at the achieved period is what
[`power.sh --period-ps`](../../../../hdl/scripts/power.sh) was added for
(TODO #106): before it, a variant's power was annotated with a trace and an SDC
that both stated the design's own 500 ps regardless of what the layout was built
for, and it overwrote the target run's `power.txt` while doing so.

```sh
scripts/experiment.py run fir10ghz/clock-sweep                          # all thirteen, ~50 min
scripts/experiment.py run fir10ghz/clock-sweep -- --periods 500,450     # a couple
scripts/experiment.py run fir10ghz/clock-sweep -- --skip-power          # geometry only, ~15 min
scripts/experiment.py run fir10ghz/clock-sweep -- --reuse               # keep finished layouts
designs/fir10ghz/experiments/clock-sweep/plot.py \
    --tsv designs/fir10ghz/build/experiments/clock-sweep/sweep.tsv \
    --out designs/fir10ghz/build/experiments/clock-sweep/figures        # redraw without re-measuring
```

## RESULT — fir10ghz at 153.8 ps, latency six, 2026-10-23

**Measured 2026-10-23** at `b1c6e7b0` (on its branch, before it landed; TODO #134c), ASAP7 TT with hold at FF, on
[D-0027](../../ndf/decisions/D-0027.md)'s build — D-0025's, with the `rst` port
a two-cycle path under [D-0026](../../ndf/decisions/D-0026.md)'s reset protocol
and the first product stage's signs as one parity held with the coefficient —
whose target is 153.8 ps, the I/O delays against D-0020's reference. The default
ladder is now 175 → 138 ps (154 standing for the target). Every point routed
with 0 DRC; power at the achieved period, 100 % of the pins seeded at every
point. Slack is the finished layout's worst (`6_finish.rpt`).

| Target | Achieved | Slack | Area | Power | Energy/sample |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 175 ps | 157 ps | +17.90 ps | 601 µm² | 15.8 mW | 2.48 pJ |
| 165 ps | 152 ps | +13.13 ps | 605 µm² | 16.5 mW | 2.51 pJ |
| 160 ps | 149 ps | +10.67 ps | 607 µm² | 16.8 mW | 2.50 pJ |
| 157 ps | 146 ps | +10.60 ps | 609 µm² | 17.4 mW | 2.54 pJ |
| 154 ps | 147 ps | +7.25 ps | 612 µm² | 17.1 mW | 2.51 pJ |
| 150 ps | 148 ps | +1.78 ps | 620 µm² | 17.4 mW | 2.58 pJ |
| 147 ps | 147 ps | −0.18 ps ✗ | 623 µm² | 17.6 mW | 2.59 pJ |
| 145 ps | 145 ps | −0.47 ps ✗ | 630 µm² | 17.8 mW | 2.58 pJ |
| 142 ps | 145 ps | −3.09 ps ✗ | 636 µm² | 18.1 mW | 2.62 pJ |
| 138 ps | 146 ps | −7.59 ps ✗ | 643 µm² | 17.9 mW | 2.61 pJ |

**The wall is about 145–147 ps**: every target from 175 to 150 ps closes; 147
and 145 ps miss by under half a picosecond, and asked for 147 ps or less the
layouts reach 145–147 ps. The closure at 153.8 ps (+9.52 ps on the design's own
run, `status_fir10ghz_5660b45`) sits ~7–9 ps above it — the 6 GHz build's wall
was ~157–159 ps, so D-0026 and D-0027 moved it ~12 ps. The 154 ps point
reproduces I10b to the hundredth (+7.25 ps): ORFS is deterministic over one
netlist and one SDC. Energy per sample stays flat, 2.48–2.62 pJ, and area grows
7 % from 175 ps to the wall. The sweep does not class each point's binding path;
at 153.8 ps five classes lie within 2 ps (the first product stage +9.52, then
`c_shift`, the pair, the output adder's first stage, the output register).

## RESULT — fir10ghz at 166.7 ps, latency six, 2026-10-21

**Measured 2026-10-21** at `6a30642` (TODO #133c), ASAP7 TT with hold at FF, on
[D-0025](../../ndf/decisions/D-0025.md)'s build — the sample registered in every
cell (`L = 6`), a four-chunk output adder, radix-4 Booth rows, and the repair
margin, fan-out limit and ABC-mapped 3:2 layers of D-0025 — whose target is
166.7 ps, with the I/O delays against [D-0020](../../ndf/decisions/D-0020.md)'s
reference. The default ladder is now 190 → 145 ps (167 standing for the
target). Every point routed with 0 DRC; power at the achieved period, 100 % of
the pins seeded at every point.

| Target | Achieved | Slack | Area | Power | Energy/sample |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 190 ps | 182 ps | +8 ps | 584 µm² | 14.1 mW | 2.57 pJ |
| 180 ps | 174 ps | +6 ps | 586 µm² | 14.6 mW | 2.54 pJ |
| 175 ps | 170 ps | +5 ps | 588 µm² | 15.0 mW | 2.55 pJ |
| 170 ps | 165 ps | +5 ps | 593 µm² | 15.5 mW | 2.56 pJ |
| 167 ps | 165 ps | +2 ps | 595 µm² | 15.2 mW | 2.51 pJ |
| 165 ps | 166 ps | −1 ps ✗ | 602 µm² | 15.8 mW | 2.62 pJ |
| 160 ps | 159 ps | +1 ps | 610 µm² | 16.7 mW | 2.66 pJ |
| 155 ps | 157 ps | −2 ps ✗ | 613 µm² | 16.7 mW | 2.62 pJ |
| 150 ps | 159 ps | −9 ps ✗ | 631 µm² | 16.6 mW | 2.64 pJ |
| 145 ps | 158 ps | −13 ps ✗ | 631 µm² | 16.7 mW | 2.64 pJ |

**The wall is about 157–159 ps**: every target from 190 to 167 ps closes, and
160 ps; 165 ps misses by 1 ps and 155 by 2, and asked for 155 ps or less the
layouts reach 157–159 ps. So the closure at 166.7 ps (+2.58 ps on the design's
own run, `status_fir10ghz_a864385`) sits ~8 ps above the wall, and 165 ps
missing between two closing points is the route-to-route spread of the `rst`
tree and the pair D-0025 describes, not a wall. Energy per sample is nearly flat
again — 2.51–2.66 pJ — and area grows 8 % from 190 ps to the wall. The sweep
does not class each point's binding path; at 166.7 ps it is the `rst` port
(+2.58), the first product stage +10.66 behind it.

## RESULT — fir10ghz at 181.8 ps, latency five, 2026-10-20

**Measured 2026-10-20** at `1a129a4` (TODO #130f), ASAP7 TT with hold at FF,
on [D-0019](../../ndf/decisions/D-0019.md)'s structure — each cell's own enable
register and a conditional-sum output adder, `L = 5` — whose target is 181.8 ps
([D-0018](../../ndf/decisions/D-0018.md)). The default ladder is now 220 → 150 ps
around that target (182 standing for it, the ladder being whole picoseconds).
Every point routed with 0 DRC; power at the achieved period, 100 % of the pins
seeded at every point.

| Target | Achieved | Slack | Area | Power | Energy/sample |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 220 ps | 209 ps | +11 ps | 532 µm² | 10.6 mW | 2.22 pJ |
| 210 ps | 198 ps | +12 ps | 535 µm² | 11.3 mW | 2.24 pJ |
| 200 ps | 193 ps | +7 ps | 539 µm² | 11.8 mW | 2.28 pJ |
| 190 ps | 183 ps | +7 ps | 545 µm² | 12.7 mW | 2.32 pJ |
| 182 ps | 180 ps | +2 ps | 552 µm² | 13.0 mW | 2.34 pJ |
| 175 ps | 176 ps | −1 ps ✗ | 562 µm² | 13.1 mW | 2.31 pJ |
| 170 ps | 179 ps | −9 ps ✗ | 566 µm² | 13.1 mW | 2.34 pJ |
| 165 ps | 175 ps | −10 ps ✗ | 570 µm² | 13.3 mW | 2.33 pJ |
| 160 ps | 174 ps | −14 ps ✗ | 573 µm² | 13.2 mW | 2.30 pJ |
| 150 ps | 175 ps | −25 ps ✗ | 583 µm² | 13.7 mW | 2.40 pJ |

**The wall is about 175 ps**: every target from 220 to 182 ps closes, none
below does, and asked for 175 ps or less the layouts reach 174–179 ps. The
committed 181.8 ps target closes by +3.68 ps on the design's own run
(`status_fir10ghz_a1b88f3`). Energy per sample is nearly flat — 2.22 pJ at
209 ps, 2.30–2.40 pJ at the wall — so the power rises with the frequency and
the energy hardly moves; area grows 10 % from the relaxed end to the wall as
the repair works harder.

## RESULT — the pipeline, latency three, 2026-10-14

**Measured 2026-10-14** at `91c7d82` (TODO #124e), ASAP7 TT with hold at FF,
thirteen targets — the nine of the earlier sweeps and 275, 250, 225, 200 ps —
over the `build/fir6_top.v` the `rtl` stage emitted from the pipeline of
[`D-0015`](../../ndf/decisions/D-0015.md). Every point routed with **0 DRC
violations**; 100 % of pins seeded at every point. The 250 ps row is the
design's own base layout — 250 ps is its period since D-0015 — read and not
re-run.

| Target | Achieved | Slack | Area | Power | Energy/sample |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 ps | 446 ps | +554 ps | 449 µm² | 4.05 mW | 1.81 pJ |
| 850 ps | 333 ps | +517 ps | 448 µm² | 5.34 mW | 1.78 pJ |
| 700 ps | 366 ps | +334 ps | 448 µm² | 4.82 mW | 1.76 pJ |
| 600 ps | 334 ps | +266 ps | 449 µm² | 5.34 mW | 1.78 pJ |
| 500 ps | 279 ps | +221 ps | 450 µm² | 6.43 mW | 1.79 pJ |
| 450 ps | 323 ps | +127 ps | 449 µm² | 5.43 mW | 1.75 pJ |
| 400 ps | 278 ps | +122 ps | 449 µm² | 6.35 mW | 1.77 pJ |
| 350 ps | 272 ps | +78 ps | 451 µm² | 6.49 mW | 1.77 pJ |
| 300 ps | 282 ps | +18 ps | 451 µm² | 6.22 mW | 1.75 pJ |
| 275 ps | 260 ps | +15 ps | 453 µm² | 6.75 mW | 1.75 pJ |
| **250 ps** | **240 ps** | **+10 ps** | **454 µm²** | 7.33 mW | **1.76 pJ** |
| 225 ps | 233 ps | −8 ps ✗ | 456 µm² | 7.49 mW | 1.75 pJ |
| 200 ps | 208 ps | −8 ps ✗ | 473 µm² | 8.60 mW | 1.79 pJ |

Power is at the achieved period, so the 250 ps row's 7.33 mW is at 240 ps; the
`power` stage's 7.03 mW is the same layout at the 250 ps it is constrained to.

**250 ps is the fastest target that closes.** Everything from 1000 ps to 250 ps
closes; 225 and 200 ps both miss by 8 ps and run at 233 and 208 ps. The wall is
about **208 ps** — the probe `s2o` put it at ~204 ps (TODO #124a), so the
implementation's wall is within a layout's noise of the probe's even where its
margin at 250 ps is not (+10 against +27 ps, CON-TIME-001 says why).

**Area and energy do not move with the clock.** Area is 448–456 µm² from
1000 ps to 225 ps and rises only at 200 ps (473 µm²); energy per sample is
1.75–1.81 pJ at every point. So the pipeline's cost against the one-cycle
block below — 39 % more area, half again the energy — is the structure's, paid
at any period, and the period is free up to the wall. Slow targets are not
cheaper here: 1000 ps runs at 446 ps for 1.81 pJ.

**The achieved period is noisy above 300 ps** (446, 333, 366, 334, 279, 323,
278 ps for targets 1000 down to 400): with slack to spare, repair has nothing to
push against and the reported period is whatever placement left. Only the
targets near the wall say anything about the structure.

Figures in `designs/fir10ghz/build/experiments/clock-sweep/figures/`.

## RESULT — carry-save accumulators, 2026-10-05

**Measured 2026-10-05** at `fd51c3b` (TODO #118e), ASAP7 TT with hold at FF,
the same nine targets over the `build/fir6_top.v` the `rtl` stage emitted from
the carry-save cell of [`D-0014`](../../ndf/decisions/D-0014.md). Every point
routed with **0 DRC violations**; 100 % of pins seeded at every point. The
400 ps row is the design's own base layout — 400 ps is its period since D-0014
— read and not re-run.

| Target | Achieved | Slack | Area | Power | Energy/sample | AT µm²·ns | EDP pJ·ns |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 ps | 525 ps | +475 ps | 321 µm² | 2.27 mW | 1.19 pJ | 168.5 | 0.626 |
| 850 ps | 494 ps | +356 ps | 322 µm² | 2.44 mW | 1.21 pJ | 159.1 | 0.595 |
| 700 ps | 464 ps | +236 ps | 322 µm² | 2.67 mW | 1.24 pJ | 149.4 | 0.575 |
| 600 ps | 445 ps | +155 ps | 323 µm² | 2.74 mW | 1.22 pJ | 143.7 | 0.543 |
| 500 ps | 424 ps | +76 ps | 323 µm² | 2.81 mW | 1.19 pJ | 137.0 | 0.505 |
| 450 ps | 412 ps | +38 ps | 324 µm² | 2.89 mW | 1.19 pJ | 133.5 | 0.491 |
| **400 ps** | **384 ps** | **+16 ps** | **327 µm²** | 3.07 mW | **1.18 pJ** | 125.6 | 0.453 |
| 350 ps | 367 ps | −17 ps ✗ | 338 µm² | 3.33 mW | 1.22 pJ | 124.0 | 0.449 |
| 300 ps | 350 ps | −50 ps ✗ | 360 µm² | 3.62 mW | 1.27 pJ | 126.0 | 0.443 |

Power is at the achieved period, so the 400 ps row's 3.07 mW is at 384 ps; the
`power` stage's 2.94 mW is the same layout at the 400 ps it is constrained to.

**What moved.** Every target from 1000 ps to 400 ps closes, and the slowest of
them now runs at 525 ps — faster than anything the previous structure reached
at any target (551 ps). The wall is at about **350 ps**: asking for 350 ps gets
367 ps and asking for 300 ps gets 350 ps, for 3 % and 10 % more area. That is
the probe's `cs@350`/`cs@320` (357 and 351 ps) to within a layout's noise.

**400 ps is the fastest target that closes, and nearly the cheapest.** Area is
flat from 1000 ps to 400 ps (321 → 327 µm²) and the energy per sample is
lowest at 400 ps (1.18 pJ). The area×time minimum is at the 350 ps target
(124.0 against 125.6), and EDP keeps falling into the two points that miss —
both by about 1 %, and both by layouts that do not meet the period they were
asked for. So the user's 400 ps is the knee of this curve: the fastest
conforming point, at no area premium.

**The cost of the target is margin, not area.** +16 ps is 4 %; 450 ps would give
+38 ps (8 %) for 3 µm² less, 500 ps +76 ps (15 %). Q-010 owns that trade.

Figures in `designs/fir10ghz/build/experiments/clock-sweep/figures/`.

## RESULT — the multiplier-then-adder structure, 2026-09-28

Everything from here to "What the numbers are worth" is about the structure
D-0014 replaced, and stays true of it.

**Measured 2026-09-28** at `f21a93b-dirty` (the dirt is this experiment's own runner), ASAP7 **TT with hold at FF** (`CORNER = TC`,
`CORNERS = tc bc`), nine targets from 1000 ps to 300 ps over `build/fir6_top.v`
of 2026-09-18. Every point routed with **0 DRC violations** and every record
carries a `corner` row reading TT. 100 % of pins seeded from the trace at every
point.

This supersedes the 2026-09-21/22 measurement entirely. That one was taken at the
FF corner the ASAP7 platform defaults to — [`D-0012`](../../ndf/decisions/D-0012.md)
is the record — and its numbers are not comparable with these. Where a finding
changed, §6 says so rather than quietly replacing it.

| Target | Achieved | Slack | Area | Cells | Power | Energy/sample | Default-activity | Seeded |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1000 ps | 806 ps | +194 ps | 328 µm² | 2741 | 1.50 mW | 1.21 pJ | 3.04 mW | 100 % |
| 850 ps | 776 ps | +74 ps | 328 µm² | 2741 | 1.52 mW | 1.18 pJ | 3.12 mW | 100 % |
| 700 ps | 664 ps | +36 ps | 333 µm² | 2741 | 1.78 mW | 1.18 pJ | 3.71 mW | 100 % |
| 600 ps | 585 ps | +15 ps | 358 µm² | 2741 | 2.18 mW | 1.28 pJ | 4.74 mW | 100 % |
| 500 ps | 563 ps | -63 ps ✗ | 379 µm² | 2741 | 2.29 mW | 1.29 pJ | 5.12 mW | 100 % |
| 450 ps | 562 ps | -112 ps ✗ | 388 µm² | 2741 | 2.42 mW | 1.36 pJ | 5.31 mW | 100 % |
| 400 ps | 551 ps | -151 ps ✗ | 396 µm² | 2741 | 2.52 mW | 1.39 pJ | 5.50 mW | 100 % |
| 350 ps | 552 ps | -202 ps ✗ | 394 µm² | 2741 | 2.48 mW | 1.37 pJ | 5.39 mW | 100 % |
| 300 ps | 556 ps | -256 ps ✗ | 393 µm² | 2741 | 2.40 mW | 1.33 pJ | 5.26 mW | 100 % |

The **500 ps row is the base run of the day, read and not re-measured**
(`variant = base` — 500 ps was the design's own period when this was measured,
and 600 ps is now). A sweep target equal to the design's period is not an
exploration: `pnr.sh` runs it into `base`, which is the design's own layout and
its own `pnr.txt`, and this experiment does not write there. Those figures come
from TODO #115's run in a detached worktree and were reproduced independently
here — 563 ps, −63 ps, 379 µm², 33 violating endpoints, from two sessions and
two invocation paths.

Figures in `designs/fir10ghz/build/experiments/clock-sweep/figures/`.

### 1. At TT there is no fast half: below the 600 ps target the clock buys nothing

| Target | 1000 | 850 | 700 | 600 | 500 | 450 | 400 | 350 | 300 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| achieved | 806 | 776 | 664 | 585 | 563 | 562 | 551 | 552 | 556 |
| area µm² | 328 | 328 | 333 | 358 | 379 | 388 | 396 | 394 | 393 |

**The wall is ~551 ps and it is nearly vertical.** Every target from 450 ps down
lands between 551 and 562 ps — a 150 ps range of *requests* producing an 11 ps
range of *results* — while area climbs 388 → 396 µm². Asking for 300 ps gets a
556 ps design that is 20 % larger than the 806 ps one and no faster than the
450 ps attempt. **Nothing below the 600 ps target is worth asking for.**

### 2. The AT minimum is the 600 ps target; the EDP minimum is the 500 ps one

| Target | 1000 | 850 | 700 | **600** | **500** | 450 | 400 | 350 | 300 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AT µm²·ns | 264.4 | 254.5 | 221.1 | **209.4** | 213.4 | 218.1 | 218.2 | 217.5 | 218.5 |
| EDP pJ·ns | 0.974 | 0.915 | 0.785 | 0.746 | **0.726** | 0.764 | 0.765 | 0.756 | 0.742 |

The two products no longer minimise at the same point, and the gap between them
is one target wide: geometry prefers 600 ps (209.4, against 213.4 at 500 ps),
energy-delay prefers 500 ps (0.726, against 0.746). Both curves are flat — 2 %
separates the two candidates on either measure — so **the honest reading is that
the design's own 500 ps target and the 600 ps one beside it are the same design
by either product**, and everything faster is strictly worse on both.

### 3. Energy per sample is cheapest slow, and the target costs 9 % of it

Minimum **1.179 pJ at the 850 ps target**; the design's own point is
**1.289 pJ, 9.3 % above it**; the worst is 1.389 pJ at 400 ps. The curve rises
monotonically from 776 ps inward, which is the buffering that the tighter
constraint inserts and that then switches every cycle — the same mechanism §1
charges for in area.

### 4. Synthesis still does not respond to the clock

2741 cells / 313.966 µm² at every one of the nine targets, unchanged from the FF
sweep. The corner moved every post-route number and moved none of ORFS's
synthesis, which is consistent: `CORNER` reaches yosys through `LIB_FILES`, but
this netlist's mapping is not close enough to any timing boundary for the
library swap to change it.

### 5. What the corner cost, finding by finding

| FF, 2026-09-21 | TT, 2026-09-28 |
| --- | --- |
| wall at 436 ps | wall at ~551 ps, **26 % slower** |
| 500 ps closes, +15 ps | 500 ps **misses by 63 ps** |
| AT minimum at the 450 ps target | AT minimum at the **600 ps** target |
| EDP minimum at the 450 ps target | EDP minimum at the **500 ps** target |
| cheapest sample 1.142 pJ at 544 ps | cheapest **1.179 pJ at 776 ps** |
| "500 ps is 1.3 % off the AT minimum" | 500 ps is **1.9 % off**, and on the wrong side |
| "Q-010's 10 % margin costs 5.5 % area" | **withdrawn** — see below |

**The margin figure is withdrawn and not restated.** At FF it read "build at the
450 ps target and you get 9.2 % slack at 500 ps for 5.5 % more area". At TT there
is no target that closes at 500 ps at all, so the question Q-010 asked — what a
10 % margin costs — has no answer at this period. The answer it does have is
harder: *the design does not meet its stated period, and the nearest period it
does meet is around 585 ps.* That is a design decision, and
[`Q-010`](../../ndf/open/Q-010.md) is where it belongs, not here.

### 6. What survived the corner change, and what that is worth

Three shape claims survived and one did not. **Survived:** the period stops
buying speed at some point and only buys area after it; energy per sample rises
into the wall for the same reason; synthesis does not respond. Each was called a
hypothesis in the superseded version of this file, and each re-measured true at a
corner 26 % slower. **Did not survive:** every absolute number, and the claim
that the AT and EDP minima coincide — at FF both sat at 450 ps, at TT they are a
target apart.

Which is the sweep's own methodological result: **the shapes were portable across
the corner and not one of the numbers was.** A reader tempted to quote a single
figure from a sweep should take that as the warning it is.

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
OpenSTA propagates activity to the rest; the `Seeded` column and
`figures/annotation-coverage.png` measure how much of each point that reached,
and TODO #108 is the flag that took it to all of it.
Every point is still measured twice — the annotated figure (the one the `power`
stage reports) and the `--default-activity` one (a worse estimate everywhere,
but uniformly worse, so its shape is not contaminated by what matched) — and
the coverage is still recorded per point, in the TSV and in
`figures/annotation-coverage.png`. **Where the two curves agree in shape, the
shape is the design's**; here they now do, which is why the energy section
states a direction where an earlier version of this file declined to.

**What 100 % coverage does not buy.** The trace is zero-delay, so it carries
the transitions the logic requires and not the glitches a real layout adds; a
gate-level run with SDF back-annotation would seed the same pins with more
transitions on some of them. The figure is still of one stimulus, one corner,
and no IR drop.
