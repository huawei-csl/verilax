# fir10ghz — the iteration log

> **The port rule changed on 2026-10-21, and the target follows: 181.8 ps → 166.7 ps
> (6 GHz, TODO #133), closed at I8 ([D-0025](ndf/decisions/D-0025.md)).** From **I4a** on, CON-TIME-001's 20 % I/O delays are measured
> against a virtual clock whose source latency (50–77 ps) models the block's own
> clock-tree insertion ([D-0020](ndf/decisions/D-0020.md), Q-012's option 2); rows
> before it measured the ports from the ideal edge. Each routed row from I4a on
> states its measured insertion range in the *record* column.
>
> **The target changed on 2026-10-20: 100 ps → 181.8 ps (5.5 GHz).** The user
> answered [Q-012](ndf/open/Q-012.md) with *"okay, let's change to a target
> frequency of 5.5 GHz"* ([D-0018](ndf/decisions/D-0018.md)): the latency
> ceiling stays at 25, CON-TIME-001's 20 % I/O rule is kept, and the name
> `fir10ghz` is historical. Rows **F1–I2** were measured against the 100 ps goal
> and read as written; rows from **I3** (#130d2) on are measured against
> 181.8 ps. The paragraph below states the original goal.

The record every architectural step on this design is written into, as the work
goes (TODO #130). The goal is a **100 ps** period at ASAP7, SLVT, TT setup with
hold at FF, with output latency **up to 25 cycles** — a ceiling, not a target
([D-0016](ndf/decisions/D-0016.md)). One row per iteration in the table, one
section per iteration below it. A step that did not help stays here as
`reverted`, with its numbers.

The report over this log, [`report/REPORT.md`](report/REPORT.md) (TODO #130g), is
generated from the table below by `report/build.py`; rebuild it after editing a row.

**Read a step's gain against the noise floor** (from 2026-12-09). The same RTL
with only its internal names permuted routes to a different slack and area, and
[`noise.yaml`](noise.yaml) records how far, at `synth` and `pnr`
(`scripts/noise.py`; the harness tree's HAR-NOISE-*). A change between two rows no
larger than that floor is *within noise*, and the report's table of plotted values
marks each step's change against the one before it so. Before a step goes to a
full run, `scripts/noise.py ab --design fir10ghz --a <main's build> --b <the
worktree's build>` compares the two netlists over several permutations each in
minutes.

**The first floor puts the 113 ps closure inside the noise.** Measured on
2026-12-09 at `967c1aa6`: the routed setup slack moves by 5 ps and the area by
4 µm² over four permutations, synthesis area by 0.07 µm². I15's +0.86 ps at 113 ps
is a fifth of that floor, and none of the four permutations closed: they missed
by 0 to 5 ps, with 1 to 33 failing endpoints. 113 ps is where this RTL sits, not a
margin it holds.

**Write the guess down before the run** (from 2026-12-10). A step's section may open
with what its author expects the routed layout to show, dated and written before the
flow runs; after the run, `scripts/predictions.py score --file designs/fir10ghz/ITERATIONS.md
--section <id> --build designs/fir10ghz/build --record <run id>` writes the error
under it (the harness tree's HAR-DRIFT-005). A prediction is not edited after its run:
a wrong one is the measurement.

```text
predicted (2026-12-10): area_um2 870, fmax_mhz 8900, power_mw 34
scored (status_fir10ghz_1a2b3c4d): area_um2 870 vs 861 (+1.0 %), fmax_mhz 8900 vs 8917.12 (-0.2 %), power_mw 34 vs 34.4 (-1.2 %)
```

`F1`…`Fn` are `fir`'s own history before the fork, oldest first; `I0` is the
fork reproducing `fir`'s result; `I1`… are this design's steps.

`F1`…`F14` were back-filled on 2026-10-20 from `fir`'s records at `605c58a`
(TODO #130b). Every figure in them is quoted from the record named beside it.
A cell reading *unmeasured* means no record measured it; *not recorded* means a
run existed but no record states the figure. Nothing is estimated. Where a row
names two commits, the first is the one that landed the change and the second
(*measured at*) the tree the figures were taken from. Commits are cited by their hash on `main`;
a run id such as `status_fir10ghz_a1b88f3` keeps the hash of the worktree commit it ran
at before that commit was rebased onto `main` (here `040e4a9`), so the two can differ.
*Measured on its branch* means the run was at that worktree commit, and the hash
cited is the commit its change landed as on `main`: the design's own files the same,
the flow's scripts beneath them not byte for byte (`main` moved while the branch was
open). Where a run on `main` reproduced or reused the layout, the row names it.

**Read F1–F6 with one caveat.** [D-0012](ndf/decisions/D-0012.md) found that
every place-and-route figure before 2026-09-23 was taken at ASAP7's **FF**
liberty (the platform's `CORNER ?= BC`), whatever the record calls it,
including Q-005's "TT/RVT" label. Synthesis and power figures were TT
throughout. Hold at that time was read at the same FF run.

In the F-rows, *achieved ps (WNS)* is `target − setup slack`, the clock sweep's
convention; energy is pJ per cycle = per sample (one sample per cycle,
CON-RATE-001). *route DRC* is the router's count over the abstract LEF; the
independent KLayout signoff count is given in the section where a record
states it.

**The cost columns** (from 2026-12-09) say what an iteration cost, because a result
without its cost cannot be compared. *core-h* is the CPU core-hours of the flow runs the row
measured, and *peak GiB* the largest peak resident memory among them: the report's bottom
line gives both for a run (`run.tsv`'s `cpu_s` and `peak_rss_kib` columns; sum the core-h
over the runs a row names). *tokens* is the model tokens (input + output) spent working the
iteration, *money USD* what those tokens and any paid compute cost at list price, and *human
turns* how many times a person had to step in: an answer, a correction, a go-ahead. A cell
reads `—` when no record states the figure, which is every row before these columns existed
— never `0`, and never an estimate. A cost is a number and the record it came from, never a
session or agent id.

| id | date | commit | change | target ps | achieved ps (WNS) | area µm² | flops | L | power mW / pJ per sample | route DRC | hold | verdict | record | core-h | peak GiB | tokens | money USD | human turns |
| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | --- | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| F1 | 2026-08-28 | before this repo's import; first here in `33bd277` (Q-005), SDC in `7677c81` | first implementation through ASAP7 synth + P&R at the 2.0 ns *synthesis probe*: uniform 32-bit accumulators, RVT, multiplier-then-adder cell | 2000 (probe; no clause) | WNS +774 ps; Fmax 815 MHz | 477 @ 43 % | 241 (synthesis) | 1 (asserted by VER-STREAM-001; not yet reported as a number) | unmeasured (no `power` stage yet) | 0 | not recorded | probe-only | Q-005 § Evidence, 2026-08-28 | — | — | — | — | — |
| F2 | 2026-09-18 | `c1aa0ca` | 500 ps asked of F1's structure (uniform, RVT), and the two levers compared pre-layout | 500 | 739 ps (WNS −239 ps), TNS −15.8 ns, 111 violations | not recorded post-route; 449.9 synthesis | 241 | 1 | unmeasured | 0 | not recorded | probe-only | D-0009 *Context*; Q-005 § Closed | — | — | — | — | — |
| F3 | 2026-09-18 | `c1aa0ca` | D-0009: target 500 ps; SLVT; tapered accumulators (18,18,18,17,17,16) | 500 | 485 ps (WNS +15 ps), TNS 0; Fmax 2063.25 MHz — **at FF**, see F7 | 348 @ 50 % (FF) | 153 | 1 (measured on rtl, synth, pnr) | 3.81 mW (12 % of pins seeded, D-0010) → restated 2.42 mW = 1.21 pJ (100 %, D-0011) | 0 | met — single FF run | kept (evidence corrected by F7) | D-0009; CON-TIME-001; NDF_changes 2026-09-18 | — | — | — | — | — |
| F4 | 2026-09-18 | `c1aa0ca` | D-0010: a `power` stage annotated from the oracle's own trace (instrument; no design change) | 500 | — | — | — | — | 3.81 mW annotated vs 5.29 mW from the default toggle rate | — | — | kept (instrument) | D-0010; CON-PWR-001 | — | — | — | — | — |
| F5 | 2026-09-21 | `4c4e818` | D-0011: `--trace-underscore`, the trace seeds 100 % of pins (instrument; no design change) | 500 | — | — | — | — | 3.81 → **2.42 mW** = 1.21 pJ; 1 162 → 9 556 of 9 556 pins | — | — | kept (instrument) | D-0011; CON-PWR-001 | — | — | — | — | — |
| F6 | 2026-09-21 | `4c4e818` (geometry measured at `9e66fdb-dirty`, power at `25787a2-dirty`) | #107: nine-point clock sweep of F3's netlist, 1000 → 300 ps — **at FF** | 1000…300 | wall 436 ps (350 → 436, 300 → 437); 500 → 485 (+15) | 326 … 394 | 2741 synth cells at every target | 1 | min 1.14 pJ at the 600 ps target (544 ps); 1.21 pJ at 485 ps | 0 at all nine | not recorded | probe-only (superseded by F8) | clock-sweep README at `4c4e818`; TODO #107 | — | — | — | — | — |
| F7 | 2026-09-23 (reproduced 2026-09-28 from `f21a93b`) | `45d7403`; `1a6664c` | D-0012: P&R moves to TT (`CORNER = TC`), FF declared beside it for hold (`CORNERS = tc bc`); no design change | 500 | 563 ps (WNS −63 ps), TNS −1203 ps, 33 endpoints; Fmax 1775.89 MHz | 379 @ 55 % | 153 | 1 | not run on the base layout (pnr PARTIAL, #115); sweep's 500 ps row 2.29 mW / 1.29 pJ at 563 ps | 0 | 0 violations at FF, worst +33.44 ps | kept (instrument; build now non-conforming) | D-0012; TODO #115; NDF_changes 2026-09-23, 2026-09-28 | — | — | — | — | — |
| F8 | 2026-09-28 | `b7d7fcc` (measured at `f21a93b-dirty`) | #114: the nine-point clock sweep re-run at TT, hold at FF | 1000…300 | wall ~551 ps; nothing below the 600 ps target closes | 328 … 396 | 2741 synth cells at every target | 1 | min 1.179 pJ at the 850 ps target (776 ps); 1.28 pJ at 585 ps | 0 at all nine | not recorded per point | probe-only | clock-sweep README § RESULT 2026-09-28; TODO #114 | — | — | — | — | — |
| F9 | 2026-09-28 | `b7d7fcc` | D-0013: target 500 → **600 ps** (I/O 120 ps); no design change | 600 | 585 ps (WNS +15 ps), TNS 0; Fmax 1710.53 MHz | 358 @ 52 % | 153 | 1 | 2.12 mW = 1.27 pJ (100 % of pins) | 0 | 0 violations at FF | kept | D-0013; CON-TIME-001 | — | — | — | — | — |
| F10 | 2026-09-28 | `9604aed` (measured on its branch, whose design tree is `29464ab`'s) | #117 arith-routes: three synthesis options and two RTL restructurings (fused MAC, carry-save), 12 layouts | 600, 450, 400, 350, 320 | base@450 562 (−112); best option `noadd@450` 513 (−63); `fused@600` 544 (+56), wall 473; **`cs@400` 382 (+18)**, wall ~351–357 | base@450 388; noadd 617; fused@600 296; cs@400 323 | not recorded (cs: 216 accumulator bits vs 104) | 1 | unmeasured (no power in the experiment) | 0 at all twelve | no violation at any | probe-only | arith-routes README; TODO #117, #119 | — | — | — | — | — |
| F11 | 2026-10-05 | `2b5ff53`, `d518a89`, `fd51c3b` (the flow at a commit no history keeps); sweep `7dca840` (measured at `fd51c3b`) | D-0014: carry-save accumulator pairs, one output adder, uniform W = 18; target **400 ps** (I/O 80 ps) | 400 | 384 ps (WNS +16 ps), TNS 0; Fmax 2603.53 MHz | 327 @ 47 % | 265 (synthesis, CON-RES-001); 248 routed (pipeline-routes) | 1 | 2.94 mW = 1.18 pJ (100 % of pins) | 0 | 0 violations at FF | kept | D-0014; CON-TIME-001; clock-sweep § RESULT 2026-10-05 (wall ~350 ps) | — | — | — | — | — |
| F12 | 2026-10-13 | `64a2362` (measured at `e5ac37e`) | #124a pipeline-routes: 12 latency-releasing routes × 5 targets, 60 layouts | 300, 275, 250, 225, 200 | `cs@250` 333 (−83); `s2@250` 321 (−71); **`s2o@250` 223 (+27)**, wall ~204; `d@250` 229 (+21); `s3io` the only one closing 200 (+7), wall <193 | s2o 430; d 408; s3io 498 | s2o 508; d 579; s3io 695 | 1…6 (s2o 3) | unmeasured (no power in the experiment) | 0 at all sixty | met at all sixty | probe-only | pipeline-routes README; TODO #124a | — | — | — | — | — |
| F13 | 2026-10-14 | `1d7e6da` (clauses + RTL), `c97df7d` (SDC 250 ps; the flow run), `9faf54d` (measured); sweep `91c7d82` | D-0015 `s2o`: one register cut in every cell's tree + output register, **L = 3**; target **250 ps** (I/O 50 ps) | 250 | 240 ps (WNS +10 ps), TNS 0; Fmax 4160.69 MHz | 454 @ 48 % | 510 routed (717 synthesis) | 3 (measured on emitted, mapped, routed) | 7.03 mW = **1.76 pJ** (100 % of 11 309 pins) | 0 | 0 violations at FF | kept | D-0015; CON-TIME-001/-RES-001/-PWR-001; clock-sweep § RESULT 2026-10-14 (wall ~208 ps) | — | — | — | — | — |
| F14 | 2026-10-19 | `c7719da` (#126b); re-run at `8b5f607` (#126c) | #126b: F13 reproduced by `flow.sh --design fir` from main; no change | 250 | +10 ps; Fmax 4160.69 MHz | 454 | not stated | 3 | 7.03 mW | 0 router; signoff 27 (13 design, 14 vendored) | not stated | probe-only (reproduction) | TODO #126b, #126c | — | — | — | — | — |
| I0 | 2026-10-20 | `1b4b560` | the fork: `designs/fir/` at `605c58a`, unchanged — `s2o`, one cut in every cell's tree + output register | 250 | 240.34 (+9.66 ps; Fmax 4160.69 MHz) | 454 | 510 | 3 | 7.03 / 1.76 | 0 (signoff 27: 13 in `fir6_top`, 14 in cells) | met at FF, +7.31 ps | kept | [D-0016](ndf/decisions/D-0016.md), run `status_fir10ghz_dea19bd` | — | — | — | — | — |
| I1 | 2026-10-20 | `31905e9` | none — I0's structure asked for 100 ps (`--clock-ns 0.1`; synth still maps at 250 ps) | 100 | 204.70 (−104.70 ps; Fmax 4885.19 MHz; TNS −28.40 ns, 493 of 543 endpoints) | 534 | 510 | 3 | not run | 0 | met at FF (0 violations) | probe-only | [Q-012](ndf/open/Q-012.md), run `status_fir10ghz_clk100ps_ea276b3` | — | — | — | — | — |
| I2a | 2026-10-20 | `677e427` | probe `s2o`: I0's structure through the deep-routes generator, the 100 ps baseline | 100 | 209 (−108.6 ps) | 537 | 509 | 3 | not run | 0 | met at FF | probe-only | [`experiments/deep-routes`](experiments/deep-routes/README.md) | — | — | — | — | — |
| I2b | 2026-10-20 | `677e427` | probe `s2o_a3`: the output adder alone in three stages | 100 | 207 (−107.0 ps) | 543 | 567 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2c | 2026-10-20 | `677e427` | probe `s3o_a2`: a second tree cut (two layers per stage) + the adder in two stages | 100 | 175 (−74.7 ps) | 610 | 708 | 5 | not run | 0 | met at FF | probe-only (taken as I2) | deep-routes | — | — | — | — | — |
| I2d | 2026-10-20 | `677e427` | probe `s3o_a3`: the same cut, the adder in three stages | 100 | 173 (−72.5 ps) | 620 | 737 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2e | 2026-10-20 | `677e427` | probe `s3o_a3` asked for 175 ps | 175 | 191 (−15.5 ps) | 554 | 737 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2f | 2026-10-20 | `677e427` | probe `s3o_a4`: the same cut, the adder in four stages | 100 | 172 (−72.0 ps) | 633 | 764 | 7 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2g | 2026-10-20 | `677e427` | probe `l4_a3`: one 3:2 layer per product stage (four cuts), adder in three | 100 | 168 (−67.9 ps) | 852 | 1257 | 8 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2h | 2026-10-20 | `677e427` | probe `l4_a6`: one layer per product stage, adder in six | 100 | 167 (−67.4 ps) | 879 | 1344 | 11 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2i | 2026-10-20 | `677e427` | probe `l4c2_a3`: one layer per stage, the product resolved to one row, a one-layer loop | 100 | 191 (−90.7 ps) | 986 | 1512 | 10 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2j | 2026-10-20 | `677e427` | probe `l4c2_a3n`: `l4c2_a3` with no reset on the data registers (not expressible in pyCircuit) | 100 | 178 (−78.4 ps) | 899 | 1507 | 10 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I2 | 2026-10-20 | this row's commit (measured at `98298e3`) | D-0017 (`s3o_a2`): a second cut in every cell's tree, the output adder in two stages; reg → reg wall ~175 ps | 250 (SDC); explored 100, 150, 175, 190 | 250: 211 (+39.0 ps; Fmax 4730.35 MHz). 190: 181.54 (+8.46, closes). 100: 174.67 (−74.67) | 529 (604 at 100 ps) | 708 routed (963 synthesis) | 5 (measured on emitted, mapped, routed) | 8.84 / 2.21 | 0 (signoff 37: 25 in `fir6_top`, 12 in cells) | met at FF, +8.61 ps | kept | [D-0017](ndf/decisions/D-0017.md), runs `status_fir10ghz_d030f42`, `…_clk100ps_d030f42`, `…_clk190ps_d030f42` | — | — | — | — | — |
| I3a | 2026-10-20 | `c85e1bd` | probe `s3o_a2` (I2's structure) at the new target | 181 | 182 (−0.9 ps; the pair, from `v2`) | 544 | 708 | 5 | not run | 0 | met at FF, +11.2 | probe-only | [`experiments/deep-routes`](experiments/deep-routes/README.md) | — | — | — | — | — |
| I3b | 2026-10-20 | `c85e1bd` | probe `s3o_a2` | 180 | 182 (−1.8; first product stage) | 546 | 708 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3c | 2026-10-20 | `9365cac` | probe `s3o_a2` | 182 | 177 (+5.2) | 545 | 708 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3d | 2026-10-20 | `9365cac` | probe `s3o_a2` | 185 | 178 (+7.1) | 539 | 708 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3e | 2026-10-20 | `c85e1bd` | probe `s3o_a2e6`: one enable copy per cell, `(* keep *)` | 181 | 177 (+4.5) | 545 | 713 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3f | 2026-10-20 | `9365cac` | probe `s3o_a2e6` | 180 | 190 (−10.2; the `rst` port; reg → reg −0.4) | 550 | 713 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3g | 2026-10-20 | `9365cac` | probe `s3o_a2e6` | 175 | 176 (−1.1) | 555 | 713 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3h | 2026-10-20 | `9365cac` | probe `s3o_a2e6` | 182 | 175 (+6.9) | 544 | 713 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3i | 2026-10-20 | `9365cac` | probe `s3o_a2e6` | 185 | 178 (+6.5) | 539 | 713 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3j | 2026-10-20 | `c85e1bd` | probe `s3o_a2e12`: one copy per cell and pair half | 181 | 177 (+3.6) | 550 | 719 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3k | 2026-10-20 | `9365cac` | probe `s3o_a2e12` | 180 | 179 (+0.7) | 548 | 719 | 5 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3l | 2026-10-20 | `9365cac` | probe `s3o_a3e6`: copies + the output adder in three stages | 181 | 176 (+5.3) | 557 | 742 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3m | 2026-10-20 | `9365cac` | probe `s3o_a3e6` | 175 | 173 (+1.5) | 558 | 742 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3n | 2026-10-20 | `c85e1bd` | probe `s4o_a2e12`: copies + the first product stage at one layer (`sched 1,1,2`) | 181 | 188 (−6.6; the output adder) | 665 | 1033 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3o | 2026-10-20 | `c85e1bd` | probe `s4o_a2`: `sched 1,1,2` alone | 181 | 188 (−6.7) | 659 | 1022 | 6 | not run | 0 | met at FF | probe-only | deep-routes | — | — | — | — | — |
| I3p | 2026-10-20 | `99abef0` | implementation: each cell's own enable register (`acc_en_reg`, hierarchy kept), I2's adder | 181 | 190.21 (−9.21; adder stage 2) | 549 | 714 | 5 | not run | 0 | met at FF | probe-only (superseded by I3) | `flow.sh --clock-ns 0.1818` | — | — | — | — | — |
| I3q | 2026-10-20 | `f694e24` | + the adder's carry as carry-in | 181 / 180 / 182 / 185 / 175 | +1.85 / −2.50 / −0.97 / +1.24 / −6.41 (adder stage 2) | 544 | 714 | 5 | not run | 0 | met at FF | probe-only (superseded by I3) | `flow.sh --clock-ns` | — | — | — | — | — |
| I3r | 2026-10-20 | `067c51b` | + the adder's high half carry-selected across the cut | 181 / 180 / 182 / 185 / 175 / 170 | +0.56 / −1.04 / −0.93 / +3.93 / −7.28 / −10.25 (adder stage 1, 9-bit adds) | 548 | 719 | 5 | not run | 0 | met at FF | probe-only (superseded by I3) | `flow.sh --clock-ns` | — | — | — | — | — |
| I3 | 2026-10-20 | this row's commit (measured at `040e4a9`) | D-0019: each cell's own enable register + a conditional-sum output adder in three chunks; **target 181.8 ps** (D-0018) | 181.8 (SDC) | **178.12 (+3.68 ps; Fmax 5614.29 MHz), closes** | 551 | 719 routed (974 synthesis) | 5 | 12.6 / 2.29 | 0 (signoff 30: 19 in `fir6_top`, 11 in cells) | met at FF, +7.12 ps | kept | [D-0019](ndf/decisions/D-0019.md), run `status_fir10ghz_a1b88f3`; clock sweep 220 → 150 ps (wall ~175 ps) | — | — | — | — | — |
| I4a | 2026-10-21 | `842ade6` (measured at `b831f49`; the two earlier routes at `001a6b6`, `10822fc`) | none in the RTL — I3 re-routed under D-0020's port rule: the 20 % I/O delays against a virtual clock with source latency 50–77 ps | 181.8 (SDC) | 197.19 (−15.39 ps on `x_data` → first stage register; reg → reg +5.28, Fmax 5665.05 MHz) | 563 | 719 routed (974 synthesis) | 5 | not run (pnr PARTIAL) | 0 | met at FF, +20.30 ps | probe-only | [D-0020](ndf/decisions/D-0020.md), run `status_fir10ghz_49a1fab`; insertion TT 68.43–74.49, FF 52.07–57.15 ps | — | — | — | — | — |
| I4b | 2026-10-21 | `9c7fbd4` | implementation: `x_data`/`x_valid` registered once, in the top level; L 5 → 6 | 167 | 194.34 (−27.34; the first product stage, from the one sample register through the broadcast) | 570 | 728 | 6 | not run | 0 | met at FF | probe-only (superseded by I4) | `flow.sh --clock-ns 0.167`, run `status_fir10ghz_clk167ps_122c890` | — | — | — | — | — |
| I4 | 2026-10-21 | `a7d61bf` (measured at `064553f`) | D-0021: every cell registers the sample (`sample_reg`, hierarchy kept), `x_valid` registered as `v0`; **L 5 → 6** | 181.8 (SDC); explored 167, 166 | 181.8: 185.81 (−4.01 on `rst`; reg → reg +5.18, Fmax 5661.88 MHz). 167: 176.23 (−9.23). 166: 179.06 (−13.06; adder mid chunk) | 569 (595 at 167) | 768 routed (1023 synthesis) | 6 (measured on emitted, mapped, routed) | not run (pnr PARTIAL) | 0 | met at FF, +20.87 ps | kept | [D-0021](ndf/decisions/D-0021.md), runs `status_fir10ghz_91112d2`, `…_clk167ps_91112d2`, `…_clk166ps_91112d2`; insertion TT 67.88–72.42, FF 51.83–55.59 ps | — | — | — | — | — |
| I5 | 2026-10-21 | `380da37` (measured at `0d45418`) | D-0022: the output adder in four chunks (5/4/4/5), one more 2:1 mux level behind the cut; L = 6 | 166.7 (explored 167, 166; SDC 181.8) | 167: 183.31 (−16.31 on `rst`; reg → reg −10.54). 166: 173.97 (−7.97; first product stage) | 595 (591 at 166) | 771 routed (1026 synthesis) | 6 | not run (pnr PARTIAL) | 0 | met at FF, +18.44 ps | kept | [D-0022](ndf/decisions/D-0022.md), runs `status_fir10ghz_clk167ps_4d1423d`, `…_clk166ps_4d1423d`; insertion TT 67.52–76.10, FF 50.95–58.26 ps | — | — | — | — | — |
| I6 | 2026-10-21 | `cef58fc` (measured at `eb79fd2`) | D-0023: radix-4 Booth rows over a coefficient held encoded (12 bits a cell), five rows and one 3:2 layer in the first stage; L = 6 | 166.7 (explored 167, 166; SDC 181.8) | 167: 183.27 (−16.27 on `rst`; reg → reg +2.92). 166: 190.27 (−24.27 on `rst`; **reg → reg +0.72**) | 548 (547 at 166) | 759 routed (1050 synthesis) | 6 | not run (pnr PARTIAL) | 0 | met at FF, +18.04 ps | kept | [D-0023](ndf/decisions/D-0023.md), runs `status_fir10ghz_clk167ps_cfe82e9`, `…_clk166ps_cfe82e9`; insertion TT 68.79–75.18, FF 52.46–57.33 ps | — | — | — | — | — |
| I7a | 2026-10-21 | `79a1521` | probe: `set_max_fanout 10` in the SDC | 166 / 167 | 166: 167.35 (−1.35, `rst`; pair −0.19). 167: 170.58 (−3.58, `rst`) | 557 / 558 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns … --from pnr` | — | — | — | — | — |
| I7b | 2026-10-21 | `e4061ce` | probe: `set_max_fanout 16` + `set_max_transition 40` | 166 / 167 | 166: 167.30 (−1.30, the pair; `rst` +0.35). 167: 175.11 (−8.11, the pair; `rst` +1.10) | 593 / 591 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns … --from pnr` | — | — | — | — | — |
| I7 | 2026-10-21 | `0799a16` (measured at `6a83522`) | D-0024: `set_max_fanout 16` design-wide, so `repair_design` builds the reset tree | 166.7 (explored 166, 167) | 166: 168.74 (−2.74 on `rst`; pair +0.43). 167: **165.19 (+1.81), closes** | 550 | 759 routed (1050 synthesis) | 6 | not run (pnr PARTIAL at 166) | 0 | met at FF, +19.56 ps | kept | [D-0024](ndf/decisions/D-0024.md), runs `status_fir10ghz_clk166ps_18d35f8`, `…_clk167ps_18d35f8`; insertion TT 66.96–73.19, FF 51.35–56.06 ps | — | — | — | — | — |
| I8a | 2026-10-21 | `d24f00a` | probe: I7 with 166.7 ps stated in the clause, the SDC and `clock-ns` | 166.7 (SDC) | 170.80 (−4.10 on `rst`; reg → reg +2.99, Fmax 6108.32 MHz) | 551 | 759 | 6 | not run | 0 | met at FF | probe-only | run `status_fir10ghz_ae05a87` (full flow; `pnr` PARTIAL) | — | — | — | — | — |
| I8b | 2026-10-21 | `7f57793` | probe: `set_max_fanout 12` | 166.7 (SDC) | 168.09 (−1.39, `rst`; `c_shift` −0.80; pair +5.59) | 553 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 | — | — | — | — | — |
| I8c | 2026-10-21 | `b50142f` | probe: `set_max_fanout 20` | 166.7 (SDC) | 169.59 (−2.89, `rst`; pair +5.51) | 549 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 | — | — | — | — | — |
| I8d | 2026-10-21 | `275cf8b` | probe: fan-out 16 + `SETUP_SLACK_MARGIN 10` | 166.7 (SDC) | 162.67 (+4.03; `rst` +5.87) — but 35 fan-out violations, every one a clock-tree leaf, so `pnr` PARTIAL | 556 | 759 | 6 | not run | 0 | met at FF | probe-only | also as a full flow at `41dd74c` | — | — | — | — | — |
| I8e | 2026-10-21 | `772d4fd` | probe: margin 10, no fan-out limit | 166.7 (SDC) | 168.51 (−1.81, the pair; `rst` +4.90) | 555 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 | — | — | — | — | — |
| I8f | 2026-10-21 | `9fd527c` | probe: margin 10, `set_max_fanout 32` | 166.7 (SDC) | 167.72 (−1.02, the pair; `rst` +5.51) | 559 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 | — | — | — | — | — |
| I8g | 2026-10-21 | `44354f0` | probe: margin 10, no fan-out limit, `ADDER_MAP_FILE` empty (no `FAx1`) | 166.7 (SDC) | 169.39 (−2.69, `rst`; **the pair +16.52**) | 608 | 759 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7; second PDK: [`experiments/second-pdk`](experiments/second-pdk/README.md), 2026-12-11 — on today's RTL ASAP7 −11.7 ps (9 %), nangate45 −54.5 ps (17 %), sign held, within that platform's floor; 2026-12-14, Firn (ASAP7's twin) reg → reg −3.8 ps (3 %), within its 22.5 ps floor, area −3.4 % | — | — | — | — | — |
| I8 | 2026-10-21 | `6a30642` (measured at `2969453`; power at `1db5061`) | D-0025: `SETUP_SLACK_MARGIN 10`, `set_max_fanout 32`, no full-adder cells; **target 166.7 ps** (clause, SDC, `clock-ns`) | 166.7 (SDC) | **164.12 (+2.58 ps on `rst`), closes**; reg → reg +10.66, Fmax 6408.42 MHz | 597 | 759 routed (1050 synthesis) | 6 | 15.3 / 2.55 | 0 (signoff 85: 71 in `fir6_top`, 14 in cells) | met at FF, +20.23 ps | kept | [D-0025](ndf/decisions/D-0025.md), runs `status_fir10ghz_a864385`, `…_6c1b4ff` (power); insertion TT 68.55–74.12, FF 52.23–56.82 ps; clock sweep 190 → 145 ps at `6a30642` (wall ~157–159 ps); the no-full-adder part re-run on two more PDKs (nangate45, Firn): [`experiments/second-pdk`](experiments/second-pdk/README.md) | — | — | — | — | — |
| I9a | 2026-10-23 | `b3a6738` (measured at `d8bac46`) | probe: I8 with the `rst` port a two-cycle path (D-0026, IO-RST-001: `set_multicycle_path -setup 2` / `-hold 1` from `rst`) | 166.7 (SDC); explored 153, 154 | 166.7: 155.79 (+10.91, the first product stage; `rst` +89.50). 153: 156.33 (−3.33). 154: 155.73 (−1.73) | 591 (608 / 609 at 153 / 154) | 759 routed (1050 synthesis) | 6 | not run | 0 | met at FF, +19.69 ps | probe-only | [D-0026](ndf/decisions/D-0026.md), runs `status_fir10ghz_e15c17c`, `…_clk153ps_e15c17c`, `…_clk154ps_e15c17c`; insertion TT 63.40–73.60, FF 51.59–60.39 ps | — | — | — | — | — |
| I10a | 2026-10-23 | `d57ee14` (measured on its branch) | probe: the first product stage's 3:2 sum takes the rows' signs as one parity held with the coefficient (15 bits a cell) | 153 | 146.84 (+6.16, the `c_shift` port; reg → reg +8.34, the output adder stage 1; first product stage +9.58) | 613 | 777 routed (1068 synthesis) | 6 | not run | 0 | met at FF, +19.01 ps | probe-only (taken as I10) | `flow.sh --clock-ns 0.153 --from pnr --to pnr`, run `status_fir10ghz_clk153ps_6ec49f1`; insertion TT 64.35–74.15, FF 52.24–60.60 ps | — | — | — | — | — |
| I10b | 2026-10-23 | `d57ee14` (measured on its branch) | probe: the same | 154 | 146.75 (+7.25, the second stage; first product stage +8.72) | 612 | 777 routed (1068 synthesis) | 6 | not run | 0 | met at FF, +18.01 ps | probe-only (taken as I10) | `flow.sh --clock-ns 0.154 --from pnr --to pnr`, run `status_fir10ghz_clk154ps_6ec49f1`; insertion TT 63.80–75.72, FF 52.04–61.98 ps | — | — | — | — | — |
| I10 | 2026-10-23 | `fc103b9` (measured on its branch as `03f37f9`; `--reuse` at `d295db2c` found that layout current) | D-0027: the first product stage's signs as one held parity; **target 153.8 ps** (clause, SDC, `clock-ns`), the `rst` port a two-cycle path (D-0026) | 153.8 (SDC) | **144.28 (+9.52 ps, the first product stage), closes**; Fmax 6931.11 MHz | 612 | 777 routed (1068 synthesis) | 6 | 16.7 / 2.57 | 0 (signoff 91: 78 in `fir6_top`, 13 in cells) | met at FF, +17.64 ps | kept | [D-0027](ndf/decisions/D-0027.md), run `status_fir10ghz_5660b45`; insertion TT 62.99–73.82, FF 51.38–60.67 ps; clock sweep 175 → 138 ps at `b1c6e7b` (measured on its branch; wall ~145–147 ps) | — | — | — | — | — |
| I11a | 2026-10-26 | `92b056e`-dirty (this item's RTL; pyCircuit `1afc298a`) | probe: D-0028 — the accumulator pairs, each cell's sample and stage registers, the output adder's and the output register without reset (pyCircuit `no_reset`); coefficients and the valid pipeline keep theirs | 153.8 (SDC) | 142.59 (+11.21, the `c_shift` port → a coefficient register; reg → reg Fmax 7067.98 MHz) | 553 | 777 routed (1068 synthesis) | 6 | not run | 0 | met at FF | probe-only (taken as I11) | run `status_fir10ghz_63e87cd_dirty5637a8cf1781` (`--to pnr`) | — | — | — | — | — |
| I11b | 2026-10-26 | the same | probe: the same | 145 | 137.84 (+7.16, `c_shift` → a coefficient register; reg → reg Fmax 7347.96 MHz) | 561 | 777 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.145 --from pnr --to pnr` | — | — | — | — | — |
| I11c | 2026-10-26 | the same | probe: the same | 140 | 136.71 (+3.29, cell 0's pair → the output adder's first stage; Fmax 7314.95 MHz) | 569 | 777 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.140 --from pnr --to pnr` | — | — | — | — | — |
| I11d | 2026-10-26 | the same | probe: the same | 135 | 135.49 (−0.49, one endpoint: cell 0's pair → the output adder's first stage; Fmax 7380.79 MHz) | 582 | 777 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.135 --from pnr --to pnr` | — | — | — | — | — |
| I11e | 2026-10-26 | the same | probe: the same | 130 | 133.75 (−3.75, 28 endpoints: a coefficient register → the first product stage; Fmax 7476.56 MHz) | 587 | 777 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.130 --from pnr --to pnr` | — | — | — | — | — |
| I11 | 2026-10-26 | `1492d380` (measured on its branch; `--reuse` at `1492d380` found that layout current) | D-0028: the accumulator pairs, each cell's sample and stage registers, the output adder's and the output register without reset (pyCircuit `1afc298a`, `no_reset`); the first `TAPS - 1` results after a reset undefined, a drain for a zero-padded start; target unchanged | 153.8 (SDC) | **142.59 (+11.21 ps, the `c_shift` port), closes**; reg → reg Fmax 7067.98 MHz | 553 | 773 routed (1068 synthesis) | 6 | 14.6 / 2.25 | 0 (signoff 55: 42 in `fir6_top`, 13 in cells) | met at FF (0 violations) | kept | [D-0028](ndf/decisions/D-0028.md), runs `status_fir10ghz_de960d4_moved_clean_3e9378df1417` (renamed: the surface map moved under it, the RTL did not) and `status_fir10ghz_4a2cb9f` (`--reuse`, `params`/`unit`/`impl-gate` green); sweep I11b–I11e: closes 145 / 140, wall ~134–136 ps | — | — | — | — | — |
| I12 | 2026-10-26 | `e2ee59a7` (measured at `04b9ba0` with the uncommitted edits this commit carries; pyCircuit `1afc298a`) | D-0029: the coefficient registers without reset too, every stimulus loads a set (zeros for the zero filter) after a reset; **target 140 ps** (clause, SDC, `clock-ns`), the user's | 140 (SDC) | **134.16 (+5.84 ps, cell 1's second stage → its sum register), closes**; reg → reg Fmax 7453.79 MHz | 564 | 773 routed (1068 synthesis) | 6 | 16.7 / 2.34 | 0 (signoff 68: 53 in `fir6_top`, 15 in cells) | met at FF (0 violations) | kept | [D-0029](ndf/decisions/D-0029.md), run `status_fir10ghz_7ba89ed_moved_313b4a0d0a68_756c74611879` (renamed: the clauses moved under it, the RTL did not) and its `--reuse` at the commit; insertion TT 64.66–73.99 ps | — | — | — | — | — |
| I13a | 2026-10-27 | `a70fb93` (I12's RTL; pyCircuit `1afc298a`) | probe: none — I12's netlist re-routed asked for less | 138 | +0.005 ns in `pnr.txt` (reg → reg Fmax 7516.67 MHz) | 568 | 773 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.138 --from pnr --to pnr` | — | — | — | — | — |
| I13b | 2026-10-27 | the same | probe: the same | 136 | −0.000 ns in `pnr.txt` (under 0.5 ps), one endpoint; Fmax 7333.15 MHz | 571 | 773 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.136 --from pnr --to pnr` | — | — | — | — | — |
| I13c | 2026-10-27 | the same | probe: the same | 134, 132, 130 | −0.001, −0.002, −0.003 ns (1, 5, 18 endpoints) | 577, 581, 586 | 773 | 6 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.134 / 0.132 / 0.130 --from pnr --to pnr` | — | — | — | — | — |
| I13 | 2026-10-27 | `824375c` (measured at `a70fb93` with the uncommitted edits this commit carries; the run at `824375c` routed the identical layout) | D-0030: no RTL change; **target 140 → 137 ps** (clause, SDC, `clock-ns`), the fastest that closes, the user's ask | 137 (SDC) | **135.07 (+1.93 ps, cell 4's first product stage), closes**; reg → reg Fmax 7403.54 MHz | 569 | 773 routed (1068 synthesis) | 6 | 16.8 / 2.30 | 0 (signoff 51: 36 in `fir6_top`, 15 in cells) | met at FF (0 violations) | kept | [D-0030](ndf/decisions/D-0030.md), run `status_fir10ghz_b0301f1_dirty1242bc6454bb` in worktree `todo-145`, then the whole flow on main | — | — | — | — | — |
| I14a | 2026-10-28 | `f46ff8ed` (measured on its branch; pyCircuit `1afc298a`) | probe: the chain retimed one cycle a cell, the sample and the enable travelling down it, the accumulate 4:2 cut over two stages; L 6 → 12 | 125 | 131.6 (−7 ps; Fmax 7599.58 MHz); binds the first product stage −6.59, the pair's enable net −4.48, the output adder −4.18 | 681 | not recorded | 12 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.125 --from synth --to pnr` | — | — | — | — | — |
| I14b | 2026-10-28 | `52766c4d` (measured on its branch) | probe: and one 3:2 layer a stage (Booth rows, then 5 → 4 → 3 → 2), two pair enables a cell, the adder in six chunks over three stages; L = 15 | 115 | 127.75 (−12.75 ps, the adder's first select stage); Fmax 7827.73 MHz | 818 | not recorded | 15 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.115 --from synth --to pnr` | — | — | — | — | — |
| I14c | 2026-10-28 | `52766c4d` (measured on its branch, with uncommitted edits) | probe: and the adder over four stages; L = 16 | 115 | 116.97 (−3 ps; the `y_data` port −2.51, the pair −1.97); Fmax 8549.39 MHz | 826 | not recorded | 16 | not run | 0 | met at FF | probe-only | the same | — | — | — | — | — |
| I14d | 2026-10-28 | `a383bb47` (measured on its branch) | probe: and four pair enables a cell, the output's sign in three kept copies | 115 | 116.08 (−1.08 ps, one endpoint, a Booth row); Fmax 8614.57 MHz | 824 | not recorded | 16 | not run | 0 | met at FF | probe-only | the same | — | — | — | — | — |
| I14e | 2026-10-28 | `a383bb47` (measured on its branch) | probe: the same, swept | 118, 116, 113, 112, 111, 110 | +0.002, +0.002, +0.001, −0.002, −0.004, −0.001 ns (0, 0, 0, 7, 5, 5 endpoints) | 813, 819, 833, 834, 832, 840 | not recorded | 16 | not run | 0 | met at FF | probe-only | `flow.sh --clock-ns 0.<p> --from synth --to pnr` | — | — | — | — | — |
| I14 | 2026-10-28 | `bc0b691e` (measured on its branch; `--reuse` at `87e6ebf8` routed the identical layout) | D-0031: **the chain retimed one cycle a cell** (no broadcast; the sample and the enable travel down it; the accumulate 4:2 cut over two stages), **one 3:2 layer a stage**, four pair enables a cell, the output's sign in three kept copies, the output adder in six chunks over four stages; **L 6 → 16**; a coefficient load waits five cycles after the last sample (IO-COEF-003); **target 137 → 113 ps** | 113 (SDC) | **112.34 (+0.66 ps, a Booth row register), closes**; reg → reg Fmax 8901.54 MHz | 833 | 1528 routed (2341 synthesis) | 16 | 35.1 / 3.97 | 0 (signoff 38: 25 in `fir6_top`, 13 in cells) | met at FF (0 violations) | kept | [D-0031](ndf/decisions/D-0031.md), the whole flow at 113 ps in worktree `todo-146` | — | — | — | — | — |
| I15 | 2026-11-13 | `0c8a99ac` (measured on its branch; pyCircuit 6 `f0f1bec5`; the run at `1b8ad364` reproduces it, [RESULTS.tsv](RESULTS.tsv)) | D-0032: I14's design in pyCircuit 6 (#159b; −2.72 ps on `c_shift` → coefficient enable, 25 settings at margin 10 failing), with `c_in` and `c_shift` registered at the boundary, `c_shift` once a cell (+14 flip-flops); placement density 0.60 → 0.85 (probes 0.60–0.80 at −0.8 to −4.5 ps) | 113 (SDC) | **112.14 (+0.86 ps, a Booth row register), closes**; reg → reg Fmax 8917.12 MHz | 861 | 1542 routed (2355 synthesis) | 16 | 34.4 / 3.89 | 0 (signoff 71: 48 in `fir6_top`, 23 in cells) | met at FF, +13.09 ps | kept | [D-0032](ndf/decisions/D-0032.md), run `status_fir10ghz_506a3ef`; lec 16/16, conformance 19 497 077 compared, 100 % | — | — | — | — | — |
| I15r | 2026-12-15 | `c7749ba3` (main; I15's RTL, no design change) | re-judged, not re-designed: a closure must clear the measured noise floor at TT, the corner that decides ([HAR-NOISE-006](../../docs/ndf-harness/20-behavior/noise.md), [D-0050](../../docs/ndf-harness/decisions/D-0050.md)), with the slow corner (SS) reported beside it | 113, 117, 119 | +0.001, +0.003 ns: **inside the ±0.005 ns floor, not closures**; **+0.007 ns at 119 ps (8.40 GHz), closes outside it** (Fmax 8920.37 MHz); SS, reported: −0.047, −0.043, −0.043 ns | 861, 846, 837 | not recorded | 16 | not run | 0, 0, 0 | met at FF, +13, +14, +12 ps | 113 ps inside noise; closes outside it at 119 ps; static IR drop VDD 5.11, 4.78, 5.40 % against CON-IR-001's 5 % (problem P-0023) | `scripts/flow.sh --design fir10ghz --from pnr --relax-clock` on main at `c7749ba3`; floor ±0.005 ns over 4 permutations at `408c495f` ([noise.yaml](noise.yaml)) | — | — | — | — | — |
| I15g | 2026-12-15 | `d591eaef` (main) | [D-0035](ndf/decisions/D-0035.md): the power grid's M5/M6 straps at a 3.6 µm pitch instead of the platform's 5.4 µm, for CON-IR-001's 5 % static IR drop (problem P-0023); swept in [`experiments/pdn-straps`](experiments/pdn-straps/README.md) | 113, 118 | +0.000 ns: **inside the ±0.005 ns floor**; **+0.007 ns at 118 ps (8.47 GHz), closes outside it** (Fmax 8991.71 MHz); SS, reported: −0.047, −0.043 ns | 861, 836 | not recorded | 16 | not run | 0, 0 | met at FF, +13, +10 ps | kept; 113 ps inside noise, closes outside it at 118 ps; static IR drop VDD 2.93, 3.00 % (5.11 % at 113 ps on the platform's grid) | `scripts/flow.sh --design fir10ghz --from pnr --relax-clock` on main at `d591eaef` | — | — | — | — | — |

## F1 — the 2.0 ns synthesis probe (2026-08-28)

**Hypothesis.** None about a bound. The tree stated no period: CON-TIME-001 carried
⟨TBD⟩ because no technology was named (Q-005). Q-005 asked for "one synthesis point — any
technology — with both options built, reporting area and the achieved period. The ratio is
what matters." 2.0 ns was a probe in `design.yaml`; the SDC's own header said "This period
has no NDF clause behind it" (`designs/fir/pnr/constraint.sdc` at `7677c81`).

**What changed.** `designs/fir/hw/` implemented and taken through `scripts/flow.sh --design
fir`: uniform 32-bit accumulators, ASAP7 RVT, each cell an 8×8 multiplier then a
carry-propagate adder. No clause moved.

**Measurement** (Q-005, *Evidence: half the point exists, 2026-08-28*): 4877 cells, 449.94 µm²
synthesis; 241 flip-flops, exactly CON-RES-001's prediction for the uniform option;
post-route 477 µm² at 43 %, setup +0.774 ns at 2.0 ns, Fmax 815 MHz, 0 DRC. Q-005's closure
later records a second uniform/RVT/2 ns post-route point, **386 µm² at 47 %, setup
+0.672 ns, 0 DRC**, with no date. Q-005 labels both "TT"; per D-0012 they are FF. The
signoff deck's count for this era is 51 (40 design-side), from NDF_changes 2026-09-18
("29 violations against 51 before this change"). Power and hold: unmeasured.
**Critical path after:** "accumulator-to-accumulator inside one cell, which is the
partial-sum path CON-TIME-001 names … the broadcast net … does not bind at N = 6" (Q-005).

**What it led to.** Half of Q-005 (uniform only). The tapered column was one flag away and
unbuilt. Then a 500 ps target was asked for (F2).

## F2 — 500 ps asked of the uniform structure (2026-09-18, probe-only)

**Hypothesis.** A 500 ps target was asked for. D-0009: "Measured at the time of asking, the
block as this tree specified it … closed at 739 ps post-route … So the period was a real
1.48x away and not a matter of tuning a floorplan." Two levers were candidates: threshold
flavour and tapered accumulator widths (a shorter carry chain in cell 0, 32 → 18 bits).

**What changed.** Nothing landed. A post-route run at 500 ps of the uniform/RVT structure,
and a pre-layout 2×2 of the levers.

**Measurement** (D-0009 *Context* and *What the two levers are worth*; Q-005 § Closed;
both written at `c1aa0ca`, over its parent's tree with the SDC at 500 ps).
Post-route, uniform/RVT at 500 ps: setup −239 ps, TNS −15.8 ns, 111 violations, 0 DRC.
Area: not recorded. Corner: FF, per D-0012. Pre-layout arrival on the mapped netlist:

```text
  accumulators   VT     cells   flip-flops   area µm²   arrival ns
  uniform        RVT     4877       241        449.9      1.285
  uniform        SLVT    4877       241        449.9      0.834
  tapered        RVT     3843       153        355.6      0.838
  tapered        SLVT    3843       153        355.6      0.573
```

LVT: 0.984 ns uniform, 0.663 ns tapered (CON-TECH-001; D-0009 (b)). Neither lever alone
reaches the period ("1.53x and 1.54x against the 1.48x needed at the pre-layout ratio, which
post-layout optimisation does not repeat"). No post-route run of uniform at SLVT was made
(D-0009, Q-005: "(not built)"). Critical path after: not recorded.

**What it led to.** D-0009 took the two levers as a pair (F3). Pipelining the multiplier
was rejected (alternative (a)) because it would cost FIR-LAT-001's one-cycle latency.

## F3 — D-0009: 500 ps, SLVT, tapered accumulators (2026-09-18, kept)

**Hypothesis.** Together, SLVT (1.54x) and tapering (1.53x) clear the 1.48x the period
needs, with no behaviour change.

**What changed** (`c1aa0ca`). `designs/fir/pnr/constraint.sdc` 2.0 ns → 500 ps;
`design.yaml` `clock-ns: 0.5`, `vt: SLVT`; `hw/fir_params.py`, `hw/fir6_top.py` (tapered
default). Clauses: CON-TECH-001 and DEF-VT-001 added; Q-010 opened; CON-TIME-001 ⟨TBD⟩ →
500 ps MUST; CON-RES-001 area ⟨TBD⟩ → 348 µm², flip-flops 153; PRM-ACCW-001 `level=tbd` →
`should`, `default=tapered`; ARCH-BLOCK-001 and MAC-CELL-001 narrowed from *identical in
structure* to *identical in composition* (five width shapes); Q-005 closed. Four tests in
`designs/fir/tests/test_params.py` were rewritten. `hdl/scripts/conform.sh` derives SLVT
models from RVT by renaming.

**Measurement** (D-0009; CON-TIME-001; NDF_changes 2026-09-18; D-0012). Setup +15 ps,
TNS 0, "no violation on any of the six axes"; 348 µm² at 50 %; Fmax 2063.25 MHz (D-0012).
**Every one of these is an FF figure** (D-0012). Synthesis (TT): 3843 cells, 355.6 µm²,
arrival 0.573 ns. Conformance: 6 499 015 of 6 499 015 results matched. Latency measured as 1
on the emitted, mapped and routed netlists (NDF_changes 2026-09-18, *latency, measured
rather than predicted*). Signoff deck: 29 violations, 20 design-side (51 / 40 before).
`lec` went from ok to PARTIAL: three of five narrower `mac_cell` proofs do not converge.
Power: 3.81 mW on 2026-09-18 (F4), restated 2.42 mW = 1.21 pJ on 2026-09-21 (F5,
CON-PWR-001). Critical path after: not recorded.

**What it led to.** Q-010 (a 3 % margin, no derate, one corner), the `power` stage (F4),
the clock sweep (F6) and, through it, D-0012 (F7), which showed the +15 ps was never TT.

## F4 — D-0010: power is annotated from the oracle's trace (2026-09-18, instrument)

**Hypothesis.** OpenROAD's `6_finish.rpt` power rests on a flat default toggle rate, "an
assumption about this design that nobody made and nobody checked."

**What changed.** `hdl/scripts/power.sh` drives the routed netlist with VER-STIM-001's
vocabulary, records a VCD, and annotates it (`read_vcd`) before `report_power`. It reads
the period from the SDC and fails on a VCD/SDC period mismatch. CON-PWR-001 and Q-011
added; CON-TECH-001 and Q-010 edited.

**Measurement** (D-0010, at `c1aa0ca`, on F3's layout). 5.29 mW default against 3.81 mW
annotated, 39 % high. The
silent trap: with a mismatched VCD period, OpenSTA reported 60.6 mW, sixteen times the
right answer, as a warning only.

**What it led to.** The energy axis of the clock sweep (F6), which exposed F5.

## F5 — D-0011: the trace reached 12 % of the netlist (2026-09-21, instrument)

**Hypothesis.** Found by #107. Annotation coverage moved with the layout (7.8 / 12.2 /
19.5 % at 724 / 485 / 437 ps), and the unannotated count was 8 394 at all three: the
2 484 yosys-named `_1234_` cells were absent from the trace.

**What changed.** `power.sh` passes `--trace-underscore`, and it records
`activity_coverage_pct` with a warning below 95 %. CON-PWR-001 restated with a new SHOULD
(state the seeded fraction).

**Measurement** (D-0011; NDF_changes 2026-09-21; both at `4c4e818`). Trace variables 1 477 → 19 857; pins
seeded 1 162 → 9 556 of 9 556; power 3.81 → **2.42 mW** (combinational 2.79 → 1.40 mW);
1.64 mW internal, 751 µW switching, 28.3 µW leakage. Against the new figure the default is
119 % high, not 39 %. The trace grew from 515 KB to 5.1 MB.

**What it led to.** Every later power figure is 100 % seeded. The FF sweep's energy curve
was re-measured the same day (F6).

## F6 — #107: the FF-era clock sweep (2026-09-21, probe-only)

**Hypothesis.** One post-route point said nothing about where area starts to pay for
frequency, where energy per sample is cheapest, or whether 500 ps sits near the AT/EDP
minimum (#107).

**What changed.** `designs/fir/experiments/clock-sweep/` (#105, #106): nine targets over
one netlist, power at the *achieved* period (`power.sh --period-ps`).

**Measurement** (clock-sweep README at `4c4e818`; TODO #107). All at FF, unlabelled
(D-0012):

```text
target    1000  850  700  600  500  450  400  350  300  ps
achieved   724  669  612  544  485  454  451  436  437  ps
area       326  326  328  329  348  367  379  392  394  um^2
energy    1.15 1.16 1.15 1.14 1.21 1.27 1.31 1.33 1.33  pJ
```

Wall 436 ps. 500 ps was "1.3 % off the AT-product minimum (168.8 against 166.6 µm²·ns at
the 450 ps target)". "Q-010's 10 % margin costs 5.5 % area" (348 → 367 µm²). ORFS synthesis
does not respond to the clock: 2741 cells / 313.966 µm² at every target.

**What it led to.** #108/D-0011 (F5). After D-0012, all of it was withdrawn as FF claims
and re-run at TT (F8). Its shapes survived that re-run; none of its numbers did.

## F7 — D-0012: every P&R number was taken at the fast corner (2026-09-23, instrument)

**Hypothesis.** CON-TECH-001 names TT as a MUST, but the vendored ASAP7 platform defaults to
`CORNER ?= BC` (the FF liberty), and neither `pnr/config.mk` nor `pnr.sh` overrode it.
The 2026-09-18 run read 950 `_FF_` liberty files and no `_TT_` ones, and its IR report shows
"Supply voltage 7.70e-01 V" against TT's 0.70 V.

**What changed** (`45d7403`). `designs/fir/pnr/config.mk`: `CORNER = TC`,
`CORNERS = tc bc` (setup read at TT, hold at FF). `hdl/scripts/pnr.sh` records `corner` and
`hold_corner` in `pnr.txt`. CON-TIME-001 restated as FAIL at 500 ps; CON-RES-001 348 →
379 µm²; Q-010 rewritten; D-0009 gained a correction note. The design did not change.

**Measurement** (D-0012; reproduced by #115 from committed `f21a93b`, report
`status_fir_45812fb`, `1a6664c`). Setup −63 ps, TNS −1203 ps, 33 violating endpoints;
Fmax 1775.89 MHz; 379 µm² at 55 %; 0 DRC; hold 0 violations at FF, worst +33.44 ps. TC alone
had given −56 ps and 30 endpoints, so declaring both corners cost 7 ps. Power was not run
(pnr PARTIAL). `lec` PARTIAL (`mac_cell_w16_16`, `mac_cell_w17_16` time out at ~165 s, #115).
Critical path after: not recorded.

**What it led to.** The base run (#115) and the sweep (#114, F8) re-measured at TT, then the
target decision (F9).

## F8 — #114: the clock sweep at TT (2026-09-28, probe-only)

**Hypothesis.** D-0012: the FF sweep "wants re-running rather than discarding". Whether its
shape carries to TT was untested.

**What changed.** Nothing in the design. Nine targets at `tc bc`.

**Measurement** (clock-sweep README § RESULT 2026-09-28, at `f21a93b` with the
experiment's own runner uncommitted; TODO #114):

```text
target   1000  850  700  600  500  450  400  350  300   ps
achieved  806  776  664  585  563  562  551  552  556   ps
area      328  328  333  358  379  388  396  394  393   um^2
energy   1.21 1.18 1.18 1.28 1.29 1.36 1.39 1.37 1.33   pJ
```

Wall ~551 ps: "a 150 ps range of requests producing an 11 ps range of results". AT
minimum at the 600 ps target (209.4 µm²·ns), EDP minimum at the 500 ps one (0.726 pJ·ns).
Synthesis: 2741 cells at every target. Every point 0 DRC, 100 % seeded.

**What it led to.** D-0013 (F9): no constraint reaches past the structure.

## F9 — D-0013: the target moves to 600 ps (2026-09-28, kept)

**Hypothesis.** The structure, not the constraint, bounds the block: the fan-out-6
broadcast and the multiplier-plus-adder chain (D-0013). The user: *"let's first set it to
600ps. later, we might want to apply architectural changes to reach higher frequency."*

**What changed** (`b7d7fcc`). `designs/fir/pnr/constraint.sdc`, `designs/fir/design.yaml`;
CON-TIME-001 (500 → 600 ps, I/O 100 → 120 ps); CON-RES-001 (379 → 358 µm², 55 → 52 %);
Q-010 (reading 2 taken; still open). The design did not change.

**Measurement** (D-0013; CON-TIME-001). Setup +15 ps at TT, TNS 0, 0 endpoints; hold 0
at FF; Fmax 1710.53 MHz = 585 ps; 358 µm² at 52 %; 2.12 mW = 1.27 pJ, 100 % of pins; 0 DRC.
Signoff deck: 51 at 600 ps (#126b's note). **Critical path after** (arith-routes §1, the
600 ps base layout, `x_data[2]` → cell 1's accumulator bit 16): 120 ps input delay, 33 ps
input buffer + broadcast, 17 ps partial-product AND, 215 ps multiplier FA array, **113 ps**
multiplier's final ripple adder, **138 ps** accumulate ripple adder. The coefficient path
had +35 ps against the input path's +15 ps.

**What it led to.** #117 (F10). 700 ps was not taken (+36 ps at 664 ps, 333 µm²).

## F10 — #117: arith-routes (2026-09-28, probe-only)

**Hypothesis.** The wall is "two carry-propagate adders in series, together 251 ps — 40 %
of the period" (arith-routes §1). Synthesis options cost nothing to adopt and are measured
first. RTL routes must keep FIR-LAT-001's one cycle.

**What changed.** Nothing in the design. `experiments/arith-routes/gen.py` probes, each
simulated against the emitted RTL (37 318 results, 0 mismatches), 12 layouts.

**Measurement** (arith-routes README, on #117's branch; its design tree is `29464ab`'s):

```text
point        achieved  slack    area   instances
base@450     562 ps   -112 ps   388     3570
wrap@450     561      -111      445     4349    Booth $macc + Han-Carlson $alu
swap@450     568      -118      501     4861    operator swapping in repair
noadd@450    513       -63      617     5607    no extract_fa adder map
fused@600    544       +56      296     2767    one tree + one adder per cell
fused@450    473       -23      336     3140
cs@600       442      +158      319     2905
cs@450       405       +45      320     2916
cs@400       382       +18      323     2943    carry-save, one adder in the block
cs@350       357        -7      336     3082
cs@320       351       -31      348     3168
```

`base@450` reproduces the sweep's 562 ps "to the picosecond and the µm²". Retiming was not
run: it cannot help a port-to-first-register path. The emitted 16×16 multiply of
sign-extended operands synthesises to the netlist of a true 8×8 signed multiply. **Critical
path after** (`cs@400`): `k0[3]` → the output adder → the `y_data[25]` port. Flip-flops
per point: not recorded, but carry-save costs 112 more (216 accumulator bits against 104).
Power and energy: unmeasured.

**What it led to.** #118 (carry-save) and #119 (fused: wall 473 ps, +56 ps at 600 ps, the
margin Q-010 asked for at 17 % less area). The user took #118 at 400 ps. #119 was *not
taken* (2026-10-05), so it has no row of its own.

## F11 — D-0014: carry-save accumulators, 400 ps (2026-10-05, kept)

**Hypothesis.** Removing both ripple adders from every cell moves the wall from ~551 to
~351–357 ps (`cs@350`/`cs@320`). `cs@400` predicts +18 ps at 323 µm².

**What changed** (`2b5ff53` clauses, `d518a89` RTL, `fd51c3b` numbers). `hw/mac_cell.py`
spells the Baugh-Wooley partial products and 3:2 compressors bit by bit (`pyc.mul` cannot
express a shared tree), and each cell registers a (sum, carry) pair. `hw/fir6_top.py` adds
one 18-bit `pyc.add`, then sign-extends to 32. Clauses: MAC-CELL-001, ARCH-BLOCK-001 (a fourth
thing: the output adder; cells identical in structure again), ARCH-CHAIN-001,
ARCH-RESET-001, MAC-REC-001, DEF-CELL-001, FIR-EXACT-001 (exactness of values, modulo 2^W
admitted), PRM-ACCW-001 (`default=18`, tapering removed), CON-TIME-001 (600 → 400 ps, I/O
80 ps, path list rewritten; the dominant path starts at the `x_data` port), CON-RES-001,
CON-PWR-001, Q-010.

**Measurement** (D-0014; CON-TIME-001; TODO #118e; at `fd51c3b`). Setup +16 ps at TT,
TNS 0; hold 0 at FF; Fmax 2603.53 MHz = 384 ps; 327 µm² at 47 %; 0 DRC; 2.94 mW = 1.18 pJ per
cycle; `lec` PROVEN for the first time (4 s and 1 s); conform 6 499 015 matched at each of
rtl, synth and pnr. Synthesis 4589 cells, 419 µm², 265 flip-flops (CON-RES-001); 248 routed
(pipeline-routes; D-0015). Signoff deck: CON-TIME-001 gives "29 on the previous structure —
20 in this design's routing and 9 inside vendored ASAP7 cells". *Note: the same
digits as F3's count; the record does not date it.* **Critical path after:** from cell 0's
carry register bit 6, through the output adder, to `y_data[28]`, arriving at 304 ps against
the 320 ps the 80 ps output delay leaves. Clock sweep re-run (clock-sweep § RESULT
2026-10-05): every target 1000–400 ps closes; 350 → 367 ps, 300 → 350 ps; wall ~350 ps;
area 321–327 µm² from 1000 to 400 ps; energy 1.18–1.24 pJ over the same range.

**What it led to.** The user's 4 GHz goal (#124). At 250 ps the output path to the port
binds and no adder fixes it (F12).

## F12 — #124a: pipeline-routes (2026-10-13, probe-only)

**Hypothesis.** With FIR-LAT-001 released up to 20 cycles, two terms must move: the output
path ("75 ps of clock insertion + 50 ps output delay leave ~125 ps", against a measured
320 ps output path) and the uncut tree from a register (322 ps, route `o`). A uniform cut in
every cell does not disturb MAC-REC-001 (D-0009 (a)'s condition).

**What changed.** Nothing in the design. `experiments/pipeline-routes/gen.py`: 12 routes
× 5 targets. Each probe was simulated at its own latency against the emitted RTL (0
mismatches).

**Measurement** (pipeline-routes README, at `e5ac37e`). All 60 layouts: 0 DRC, hold met.
Excerpt at 250 ps (achieved / slack / area / flops / wall):

```text
cs    L1  333  -83  367  248  ~326   binds: cell 0 pair -> adder -> y_data port
o     L2  323  -73  370  267  ~322   binds: c[k] -> AND -> five 3:2 layers -> s[k]
s2    L2  321  -71  429  489  ~311   binds: output adder -> y_data port
s2o   L3  223  +27  430  508  ~204   binds: s[0] -> output adder -> output register
s2io  L4  223  +27  441  526  ~202
s3o   L4  235  +15  489  677  ~213   binds: v2 -> 199 state-register enables
s3io  L5  224  +26  498  695  <193   the only route closing 200 ps (+7)
d     L6  229  +21  408  579  ~200   direct form; differs under a coefficient shift
p/s2p/dp: prefix adder 60–70 ps worse than `+` (extract_fa maps it onto HAxp5)
```

**`s2o` slack by path class at 250 ps:** output adder +27 ps (18 endpoints), recurrence
stage +41 (199), sample stage +61 (240), valid chain +102, coefficient +116. At 200 ps the
recurrence stage is −4 ps, so "the pipeline is balanced". The output adder's 177 ps of logic
includes a 58 ps `HAxp5` at fan-out 6. Power: unmeasured (the harness assumed L = 1).

**What it led to.** The user chose `s2o`, L = 3 (2026-10-14), as F13.

## F13 — D-0015: `s2o`, latency three, 250 ps (2026-10-14, kept)

**Hypothesis.** The output register and one tree cut are each necessary and together
sufficient (pipeline-routes §3). `s2o@250` predicts +27 ps at 430 µm², 508 flops.

**What changed** (`1d7e6da`, then `c97df7d` for SDC + `clock-ns` + CON-TIME-001 target).
`hw/mac_cell.py` cuts the tree after two 3:2 layers into four stage rows. `hw/fir6_top.py`
adds the valid pipeline `v1 → v2 → y_valid` and the 18-bit output register, still one
`mac_cell` ×6 with `+` kept. The reference, drive, bulk engine and tests moved to `LATENCY`
(`fir6_model.py`, `fir6_drive.py`, `tests/sim/fir6_sim.cpp`, `test_stream.py`). Clauses
(D-0015 `affects=`): FIR-LAT-001 (1 → L = 3), IO-RES/SAMP/NOBP/COEF-002/COEF-003, ARCH-BLOCK/
CHAIN/RESET-001, MAC-CELL/REC/EQV-001, FIR-ADV/RESET-001, DEF-*, PRM-TAPS-001, CON-TIME-001
(400 → 250 ps, I/O 50 ps), CON-RES-001, VER-STREAM/BULK/IDLE/REF-001, and head notes on
D-0001 and D-0009.

**Measurement** (CON-TIME-001; CON-RES-001; CON-PWR-001; D-0015; TODO #124d/e; flow at
`c97df7d`). Setup +10 ps at TT, TNS 0; hold 0 at FF; Fmax 4160.69 MHz = 240 ps; 454 µm² at
48 %; 0 router DRC; signoff deck 27 (13 in this routing, 14 in vendored cells). 510 routed
flip-flops (717 in synthesis: 8389 cells, 763 µm²). Latency measured 3 on the emitted, mapped
and routed netlists. Conform 6 499 015 of 6 499 015 at each of rtl, synth and pnr. `lec`
PROVEN 2/2. Power 7.03 mW = **1.76 pJ** per cycle (internal 5.29, switching 1.71, leakage
34.6 µW; sequential 3.22, combinational 1.89, clock 1.92 mW; 11 309 of 11 309 pins).
**Critical path after:** the output adder, from cell 0's sum register bit 13 into the output
register's bit 14, arriving at 307 ps against 316 ps. That is 17 ps below the probe, because
the output register has a synchronous reset (12 ps, an AND2) and the adder's head
half-adder drives fan-out 7 in 70 ps where the probe's drove 6 in 58. Clock sweep
(§ RESULT 2026-10-14): 275 → 260 (+15), 225 → 233 (−8), 200 → 208 (−8); wall ~208 ps;
area 448–456 µm² from 1000 to 225 ps; energy 1.75–1.81 pJ at every target.

**What it led to.** `fir` stands here. #130 forks it as `fir10ghz` at 100 ps.

## F14 — #126b: the 250 ps run reproduced on main (2026-10-19, reproduction)

**Hypothesis.** None about the design. #126 found main's status board still at the
2026-10-05 run, because `wt.sh land` discarded the worktree's results.

**What changed.** Nothing in the design. `flow.sh --design fir` at `c7719da`, folded by
#126a's land. #126c re-ran at `8b5f607` after the fold was made to carry the whole build
root; no figures from that re-run are stated in TODO.md.

**Measurement** (TODO #126b). "Reproduced #124e exactly (+10 ps, 4160.69 MHz, 454 µm², L = 3,
7.03 mW, lec 2/2, 3 × 6 499 015 matched)". Signoff PARTIAL (no LVS deck); DRC 27 (13 in
`fir6_top`, 14 in vendored cells; 51 at 600 ps).

**What it adds.** The F13 figures come from a committed tree on main, plus the one
signoff-deck count no other record gives (51 at 600 ps). This is the baseline #130a's fork
must reproduce (I0).

### Gaps in F1…F14 a reader should know about

- **F1–F6 corner.** FF, by D-0012's finding, whatever their records say.
- **Unmeasured power.** F1, F2, F10 and F12 (the probes) and F7's base layout.
- **No flip-flop count per point** in F10 (arith-routes records instances, not flops).
- **Not recorded.** Hold before F7. Critical paths for F2, F3 and F7. F2's post-route
  area. Per-point hold in the sweeps.
- **Signoff DRC counts.** They are sparse. 51 (40 design-side) before 2026-09-18 and 29
  (20) after, in NDF_changes at `c1aa0ca`. 51 at the 600 ps target and 27 (13 + 14) at
  250 ps, as F14 quotes them beside its run at `c7719da`. CON-TIME-001 once also stated
  "29 … 20 … 9" on the structure before D-0015, with no date and no run; it is not a
  figure this log can trace, and is not used.


## I0 — the fork reproduces `fir`

**Hypothesis.** A copy of `fir`'s sources with only paths and the design name
changed is the same design, so its flow run reproduces `fir`'s #124e / #126b
result: +10 ps at 250 ps, 4160.69 MHz, 454 µm², latency 3, 7.03 mW. Anything
else is a copying mistake to fix before any architectural step, which is why
this step moves nothing ([D-0016](ndf/decisions/D-0016.md)).

**What changed.** `designs/fir10ghz/` created from `designs/fir/` at `605c58a`
(TODO #130a): `design.yaml`, `ndf/` (D-0001…D-0015 and the change log kept, D-0016
added), `hw/`, `pnr/`, `tests/`, the experiment scripts. Module names stay
`fir6_top` / `mac_cell`. No clause moved: `CON-TIME-001` 250 ps,
`FIR-LAT-001` L = 3.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `1b4b560`,
run `status_fir10ghz_dea19bd`, 2026-10-20. Every stage `ok` but `signoff`,
which is PARTIAL as on every ASAP7 run (no LVS deck; KLayout DRC 27). `lec`
proved both modules; `conform-rtl`, `conform-synth` and `conform-pnr` each
compared 6 499 015 results, 100 % matched. `designs/fir10ghz/tests` 258 passed on
that build.

```text
setup (TT)   +9.66 ps at 250 ps     period_min 240.34 ps, Fmax 4160.69 MHz
hold (FF)    +7.31 ps               c_in[0] -> cell5.pyc_reg_11 (a port path)
area         454 um^2, 48 % util    synth: 8389 cells, 717 sequential, 763 um^2 pre-route
flops        510 routed (509 DFFHQNx1, 1 DFFHQNx3)
power        7.03 mW = 5.29 internal + 1.71 switching + 0.035 leakage
             1.76 pJ per cycle (one sample per cycle), 100 % of 11 309 pins seeded
DRC          0 router; signoff 27 (13 in fir6_top, 14 inside ASAP7 cells)
```

`fir`'s figures from #126b are reproduced exactly: +10 ps, 4160.69 MHz, 454 µm²,
7.03 mW, DRC 27 split 13 / 14.

**Critical path at 250 ps (the one I1 starts from).** From `cell0`'s
carry-save sum register into the output register, through the output adder:

```text
clock insertion at launch            74.40 ps  (clk -> BUFx8 -> BUFx8 fo13 -> BUFx16f fo21)
cell0.pyc_reg_12 (s[13]) clk->QN     37.73
INV                                   6.98
HAxp5 (fan-out 7, slew 99 ps)        69.93    one weak half-adder, ~36 % of the logic
OR3 -> OA33 -> OA211                 81.27    the output adder's carry chain
XOR2                                 22.76    the sum bit
AND2                                 12.48    the synchronous reset (pyc_reg's _SDFF_)
arrival at pyc_reg_32.q[14]/D       306.66
required (250 + 68.06 capture insertion + 5.42 CRPR - 7.16 setup)  316.32
```

Of the 250 ps, the flip-flop costs ~45 ps (37.7 clk-to-q + 7.2 setup), the logic
~194 ps, and the clock tree ~1 ps net: launch insertion 74.4 ps against
capture 68.1 ps is 6.3 ps of skew, of which reconvergence pessimism returns 5.4. At 100 ps the flop overhead alone is
nearly half the period, and the output adder's carry chain by itself is ~80 ps.

**Next.** I1 (TODO #130c): the same structure asked for 100 ps, its report read
for clk-to-q, setup, insertion and skew, and the I/O-budget question put to the
user before any port path is touched.

## I1 — the unchanged structure asked for 100 ps

**Hypothesis.** None to test: this is the measurement every later step starts
from (TODO #130c). I0's critical path at 250 ps was ~194 ps of logic, ~45 ps of
flip-flop (37.7 clk-to-q + 7.2 setup) and ~74 ps of clock insertion with ~1 ps
of net skew. At 100 ps the logic alone misses by about 100 ps, and the I/O
delays of `CON-TIME-001` (20 % = 20 ps) leave the port paths no room once the
insertion is counted. This run measures both, per path class, before any RTL
moves.

**What changed.** Nothing in the tree. `scripts/flow.sh --design fir10ghz
--clock-ns 0.1 --cores 8 --to pnr` at `31905e9` (the design as at `1b4b560`),
2026-10-20, run `status_fir10ghz_clk100ps_ea276b3`. `--clock-ns` swaps the
period in a derived SDC for `pnr` only (variant `clk100ps`); the committed SDC,
`CON-TIME-001` and the base board stay at 250 ps, and `synth` still maps against
250 ps (the flag does not move it). Every stage to `pnr` `ok`; `pnr` PARTIAL,
as a non-closing exploration must be. `power` and `signoff` were not run.

**Measurement.** Setup at TT, every endpoint read from the route's
`6_final.odb` (the per-endpoint technique: `make run RUN_SCRIPT=` with the
point's own variables), since `6_finish.rpt` shows one path.

```text
setup (TT)   -104.70 ps at 100 ps   period_min 204.70 ps, Fmax 4885.19 MHz
             TNS -28.40 ns, 493 of 543 endpoints violating
hold (FF)    0 violations           (54 hold buffers; I0 had 12)
area         534 um^2, 56 % util    (I0 454: repair_timing upsizing at 100 ps)
flops        510 (499 x1, 10 x2, 1 x3)
DRC          0 router
clock tree   insertion 53.2-76.4 ps over all sinks; worst setup skew 8.05 ps
```

The worst path in each class, with the clock at each end (launch / capture
insertion, and the net skew once reconvergence pessimism is returned):

| class | worst path | slack ps | clk-to-q | setup | launch / capture ins. | net skew | logic |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: |
| reg → reg, output adder | `cell0` carry `k[7]` → output reg `[16]` | −104.70 | 36.46 | 7.24 | 76.37 / 68.40 | 4.9 | 156.1 |
| reg → reg, accumulate | `cell4` sum `s[12]` → `cell3` sum `s[12]` | −103.07 | 36.36 | 7.12 | 72.33 / 67.50 | 1.6 | 158.0 |
| reg → reg, stage | `cell1` coef `c[3]` → `cell1` stage row | −75.39 | 41.16 | 6.94 | 73.52 / 68.06 | 2.4 | 124.9 |
| reg → reg, enable | `v1` (x3, fan-out 6) → `v2` | −18.68 | 51.29 | 7.11 | 72.82 / 67.60 | 0.1 | 60.2 |
| coefficient shift chain | `cell2` `c[1]` → `cell1` `c[1]` | −12.53 | 40.73 | 2.71 | 73.18 / 68.08 | 2.0 | 67.1 |
| reg → output port | output reg `[17]` → `y_data[25]` | −63.09 | 42.39 | — | 74.93 / — | — | 25.8 |
| reg → output port | `y_valid` reg → `y_valid` | −42.31 | 33.05 | — | 73.20 / — | — | 16.1 |
| input port → reg | `x_data[4]` → `cell4` stage row | −19.91 | — | 6.98 | — / 67.84 | — | 160.8 |
| input port → reg | `c_shift` → `c[5]` enable | +25.08 | — | — | — | — | — |
| input port → reg | `c_in` → `c[5]` | +49.19 | — | — | — | — | — |
| input port → reg | `x_valid` → `v1` | +62.66 | — | — | — | — | — |
| reset | `rst` → `cell5` `c[6]` | −9.58 | — | 1.86 | — / 68.32 | — | 156.0 |

Grouped by endpoint: the output register 15 of 18 violating (worst −104.70),
the sum/carry registers 200 of 200 (−103.07), the stage registers 229 of 241
(−75.39), `y_data` 32 of 32 (−63.09), `y_valid` (−42.31), `v2` (−18.68), the
coefficient registers 15 of 48 (−12.53).

Read against I0: clk-to-q plus setup is ~44 ps, nearly half the period, on
every reg → reg path; the clock nets out to a few picoseconds of skew there, as
it did at 250 ps. The accumulate path (three 3:2 layers and the reset/enable
mux, 158 ps) binds as hard as the output adder (156 ps): cutting only the adder
would move the wall by ~2 ps. The stage path is the coefficient register's
fan-out into the partial products plus two 3:2 layers. The shift chain's 67 ps
is three buffers (36 ps) and the enable/reset mux (31 ps) for what is one wire.

The port paths are where the insertion shows. An output path launches ~74 ps
late and its flop's clk-to-q puts the data at the pin at 106-117 ps, more than
the 80 ps the 20 ps output delay leaves, before the inverter and output buffer
(16-26 ps) a registered output still has. An input is captured ~67 ps late
against a 20 ps input delay, which is setup credit (`x_valid`, `c_in`,
`c_shift` all positive) and hold debt the flow pays with buffers: four of them,
~50 ps, on `rst`, which is why reset misses at setup. `x_data` misses on its own
logic (the broadcast's 52 ps of buffering, a NAND and two 3:2 layers).

**Next.** The port-path question is the user's:
[Q-012](ndf/open/Q-012.md) lays out the readings of `CON-TIME-001`'s I/O delays
(register every port and keep 20 %; a virtual clock carrying the insertion; a
stated insertion budget; another percentage), their latency cost, and
recommends the stated budget with every input registered. Until it is answered,
#130d's steps work on the register-to-register paths, the accumulate and output
adder paths first, since they bind together within 2 ps.

## I2 — a second cut in every cell's tree and the output adder in two stages, L = 5 (2026-10-20, kept)

**Hypothesis.** Quoted from I1's per-class read at 100 ps: *"The accumulate
path (three 3:2 layers and the reset/enable mux, 158 ps) binds as hard as the
output adder (156 ps): cutting only the adder would move the wall by ~2 ps."*
I1's two worst reg → reg paths were `cell4` sum `s[12]` → `cell3` sum `s[12]`
(−103.07 ps) and `cell0` carry `k[7]` → output register `[16]` (−104.70 ps),
with the stage path, `cell1` coefficient `c[3]` → stage row, at −75.39 ps. So a
step has to shorten the accumulate stage and the output adder together: a
second register cut in the tree, which takes the upstream pair's path from
three layers to two, and the adder split over two cycles. The cheapest such
combination was not obvious — finer adders, one layer per stage and a
one-row product were all candidates — so they were probed first.

**Probes** (`experiments/deep-routes`, rows I2a–I2j above, all `probe-only`,
2026-10-20 at `677e427`): ten hand-written `fir6_top`s, each simulated against
the emitted RTL at its own latency and routed at 100 ps, every endpoint
classed by the stage it ends. Every one 0 DRC, hold met.

```text
probe     L   achieved  area     flops  binds (reg -> reg)
s2o       3   209 ps    537 um^2   509  pair -108.6, output register -107.8
s2o_a3    5   207       543        567  pair -107.0   (the adder alone: 2 ps)
s3o_a2    5   175       610        708  product stage 1 -74.7, output reg -73.2, adder 1 -71.6, pair -65.8
s3o_a3    6   173       620        737  product stage 1 -72.5, adder 2 -63.7, pair -62.9
s3o_a4    7   172       633        764  pair -72.0
l4_a3     8   168       852       1257  adder 2 -67.9, pair -62.3 (the enable net)
l4_a6     11  167       879       1344  pair -63.5 (the enable net)
l4c2_a3   10  191       986       1512  the product's own adder -90.7
l4c2_a3n  10  178       899       1507  the same, data registers without reset
```

By #130d's rule — wall moved per cycle and per µm² — `s3o_a2` wins: 34 ps for
two cycles and 73 µm², 17 ps per cycle, against 12, 9, 8 and 5 for the next
four. The finer adders buy 2–3 ps because the adder's halves are within 2 ps
of the product and accumulate stages; one layer per product stage buys 7 ps
for three to six more cycles and lands on the valid bit's fan-out to the 199
pair enables, three buffer levels deep — the wall under every structure here,
at ~163–165 ps; resolving the product to one row is worse (its own adder
binds); and the reset-less twin prices pyCircuit's synchronous reset at
~12 ps on an adder stage.

**What changed.** [D-0017](ndf/decisions/D-0017.md): `hw/mac_cell.py` cuts the
tree a second time — the four registered rows through two more 3:2 layers to
two, registered (`q0`, `q1`), then the two rows and the upstream pair through a
4:2 into the pair; `hw/fir6_top.py` enables the pairs with `v2`, runs the valid
pipeline five deep and splits the output adder at `W/2`: the low halves' sum
and carry and the pair's high halves registered (`oa_*`), the high half added
the cycle after into `y_q`. `LATENCY` 3 → 5 in `fir_params.py`, the model and
the C++ bulk engine. Clauses: `FIR-LAT-001` (L = 5), `FIR-ADV-001`,
`IO-RES-001`, `ARCH-BLOCK-001`, `ARCH-CHAIN-001`, `ARCH-RESET-001`,
`MAC-CELL-001` (six elements), `MAC-REC-001`, `DEF-CELL-001`, `PRM-TAPS-001`,
`CON-TIME-001` (its path list; target stays 250 ps), `CON-RES-001` (963
flip-flops), `VER-BULK-001`. `designs/fir10ghz/tests` 261 passed.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at
`98298e3` (run `status_fir10ghz_d030f42`): every stage `ok` but `signoff` (PARTIAL as always: no LVS deck).
`lec` PROVEN, `conform-rtl`, `conform-synth` and `conform-pnr` matched every result (19 497 077 comparisons over the four oracle stages), latency measured 5 on
the routed netlist. Then `--clock-ns` explorations at `98298e3` to `pnr`:

```text
target  achieved   slack     area      binds
250     211        +39.0     529 um^2  closes; worst x_data[5] -> cell3's first stage (a port path)
190     181.54     +8.46     545 um^2  closes; worst c_in[7] -> c[5] (a port path)
175     212.92     -37.92    556 um^2  v2 -> BUFx24 fan-out 89 -> NAND2 (112 ps) -> cell0's pair:
                                       the enable net, under-repaired at a relaxed target
150     174.88     -24.88    590 um^2  x_data[0] -> cell0's first stage (a port path)
100     174.67     -74.67    604 um^2  cell4 c[3] -> first stage row (reg -> reg)
flops 708 routed at every target; hold met at FF at every target (+6.35 … +9.38 ps); 0 router DRC
```

At 250 ps (the committed SDC): power 8.84 mW = 6.84 internal + 1.96 switching
+ 0.041 leakage, **2.21 pJ per sample**, 100 % of 12 357 pins seeded; hold
+8.61 ps at FF; signoff DRC 37 (25 in `fir6_top`, 12 inside ASAP7 cells,
against I0's 27); synthesis maps 963 sequential cells, CON-RES-001's count.

The implementation lands on its probe: 174.67 ps at 100 ps against `s3o_a2`'s
175, 604 against 610 µm², 708 flip-flops on both. **The structure closes
190 ps, every path included** (the I/O delays at 20 % of 190), and its
register-to-register wall is **~175 ps**, 30 ps below I1's 204.70.

**Critical path after, at 100 ps** (every endpoint of the `clk100ps` layout,
classed): the first product stage binds, with the output adder's second half,
the accumulate stage and its first half within 8 ps of it:

```text
first product stage   241 endpoints  -74.67   cell4 c[3] (DFFHQNx2, fan-out 3) 45.8 clk->q
                                              -> INVx4 fan-out 5 13.7 -> AND2 17.9
                                              -> FAx1 26.1 -> INV 12.8 -> FAx1 36.3
                                              -> NOR2 (the reset) 10.7; launch 72.0 / capture 65.0
output register        18 endpoints  -71.49
pair (accumulate)     199 endpoints  -67.56
output adder stage 1   28 endpoints  -66.62
y_data port            32 endpoints  -58.15   (Q-012)
second product stage  169 endpoints  -49.32
coefficient chain      48 endpoints  -15.23
valid / enable          5 endpoints   +4.87 / +48.47
```

Of the 174.67 ps: 45.8 ps clk-to-q on a ×2 flop with fan-out 3, 7.1 ps setup,
7.0 ps of net skew, and 117 ps of logic for an AND and two `FAx1` layers plus
the reset's `NOR2`. Every stage now holds two 3:2 layers, and two `FAx1`
layers with an inverter between them are ~75 ps: the structure is balanced,
and two layers per stage is its wall.

**Next.** Proposed as #130d2: one 3:2 layer per stage needs the enable net
fixed first, since `l4_a3`/`l4_a6` showed it binding at ~163 ps beneath every
structure: distribute the accumulator enable (a valid copy per cell, if
synthesis can be kept from merging the copies, or a registered enable tree),
then cut the first product stage to one layer (`sched = 1,1,2` keeps the
4:2 accumulate), measured as probes the same way. Dropping the data
registers' synchronous reset (~12 ps a stage, `l4c2_a3n`) needs pyCircuit to
emit a register without one, and is a toolchain question before it is an
architectural one.

## I3 — each cell's own enable register and a conditional-sum output adder: 181.8 ps closes at L = 5 (2026-10-20, kept)

**The target moved first.** The user answered Q-012 with a retarget to 5.5 GHz
= 181.8 ps ([D-0018](ndf/decisions/D-0018.md)); this is the first row measured
against it.

**Hypothesis.** Quoted from I2: asked for 175 ps, `s3o_a2` reached *"212.92
ps: v2 → BUFx24 fan-out 89 → NAND2 (112 ps) → cell0's pair: the enable net,
under-repaired at a relaxed target"*, and asked for 190 ps it closed by
+8.46 ps. So at 181.8 ps the first thing to bind should be the single `v2`
register driving all 199 enable muxes, and distributing it — one valid copy per
cell that synthesis cannot merge — should move it at no latency.

**Probes** (`experiments/deep-routes`, rows I3a–I3o, every one simulated
against the emitted RTL at `L = 5` first, 0 DRC, hold met). I2's structure
itself misses 181 ps by 0.9 ps on the pair and closes 182 by 5.2: the enable
net binds exactly at the target. One `(* keep *)` copy per cell (`s3o_a2e6`)
closes 181 by +4.5 ps; twelve copies are no better; the third adder stage
(`s3o_a3e6`, `L = 6`) adds 1 ps; a one-layer first product stage
(`s4o_a2e12`, `L = 6`) is 7 ps worse, the output adder binding. With the
copies, the output adder, the first product stage and the `y_data` port sat
within 3 ps of each other.

**What changed.** [D-0019](ndf/decisions/D-0019.md). (1) `hw/mac_cell.py`:
each cell takes `v1` (`acc_v`) and registers its own enable in an `acc_en_reg`
instance; `pnr/config.mk` keeps that module's hierarchy (`SYNTH_KEEP_MODULES`),
since six flip-flops with one input are one to yosys (measured: `(* keep *)`
on a register does not stop `opt_merge`; a kept module does). Routed at 181 ps
this missed by 9.21 ps on the output adder's second stage (I3p): the
implementation's `sh + kh + c` had a 3:2 layer in front of its carry chain.
(2) The carry as carry-in (`{a, 1} + {b, 1}`): +1.85 ps at 181, but −0.97 at
182 and −2.50 at 180 (I3q) — the second stage's 9-bit chain was the wall.
(3) That half carry-selected across the cut moved the bind to the first
stage's 9-bit adds, no better (I3r). (4) Kept: a conditional-sum adder in
three 6-bit chunks, cut between its levels — the first stage adds the low chunk
and both carry cases of the mid and high chunks side by side, the second is two
2:1 muxes. Clauses: `CON-TIME-001` (target **181.8 ps**, I/O 36.36 ps, path
list), `CON-RES-001` (974 / 1684 flip-flops: enable and adder rows), `CON-PWR-001`,
`ARCH-BLOCK-001` (the adder), `MAC-CELL-001` (seven elements). The SDC, `clock-ns`,
and `hdl/scripts/power.sh` (100 fs VCD ticks for a period that is not an even
number of picoseconds) moved with them (TODO #130f).

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `040e4a9`
(run `status_fir10ghz_a1b88f3`), the SDC at 181.8 ps: every stage `ok` but
`signoff` (PARTIAL, no LVS deck). **+3.68 ps at TT** (Fmax 5614.29 MHz =
178.12 ps), hold +7.12 ps at FF, 0 router DRC (signoff 30: 19 / 11), 551 µm²,
719 flip-flops routed of 974, latency 5 on every netlist, `lec` 3/3, 6 499 015
results matched at each of rtl, synth and pnr, `designs/fir10ghz/tests` 265
passed. Power **12.6 mW = 2.29 pJ per sample**, 100 % of 12 553 pins seeded.

The clock sweep (`experiments/clock-sweep`, 2026-10-20 at `1a129a4`):

```text
target   220   210   200   190   182   175   170   165   160   150   ps
reached  209   198   193   183   180   176   179   175   174   175   ps
slack    +11   +12   +7    +7    +2    -1    -9    -10   -14   -25   ps
area     532   535   539   545   552   562   566   570   573   583   um^2
energy   2.22  2.24  2.28  2.32  2.34  2.31  2.34  2.33  2.30  2.40  pJ/sample
```

**Critical path after, at 181.8 ps** (every endpoint of the base layout,
classed): the accumulate stage binds, +3.68 ps — a second stage register
(clk-to-q 38.3 ps) through an inverter at fan-out 6, two `FAx1` layers and the
enable/reset `NAND2`/`OA211` into cell 0's pair, 129 ps of logic; then the
first product stage +4.03, the adder's first stage (mid chunk) +4.99, `y_data`
+6.43, the high chunk +7.67. Balanced, every stage two 3:2 layers or a 6-bit
add, and the wall is ~175 ps.

**Next.** #130d is closed: 181.8 ps is met at TT with hold met at FF, 0 DRC,
`L = 5` and every gate green (#130e's closing condition). The margin is a few
picoseconds; a faster target would need every stage cut at once (the first
product stage, the accumulate stage, the adder) and the `y_data` port would
bind next under the 20 % output delay (+6.43 ps here) — and the synchronous
reset pyCircuit puts on every data register costs ~12 ps a stage (I2j). That
is the user's to ask for.

## I4a — I3 under the new port rule (2026-10-21, probe-only)

**Hypothesis.** Quoted from Q-012's option 2, which TODO #133a takes
([D-0020](ndf/decisions/D-0020.md)): with the I/O delays against a clock that
carries the insertion, *"the outputs close with no RTL change. The input credit
disappears … so every input needs a register (+1 cycle)"*. At I3 `y_data` closed
by +6.43 ps, 139 ps after the ideal edge; it should gain the ~70 ps of insertion
less the early end of the stated range.

**What changed.** `pnr/constraint.sdc` only: a virtual clock `core_clock_io` of
the same period with *source* latency 50 ps early / 77 ps late (OpenSTA drops a
propagated clock's network latency from I/O delays, and ORFS propagates every
clock from CTS on), the I/O delays at 20 % against it, and an ideal 70 ps on
`core_clock` until CTS. The range is the span of the trees measured: I3's
(66.79–72.44 ps TT, 50.88–55.37 FF), and this row's first two routes at a late
end of 73 and 75 ps, whose trees reached 74.51 and 76.23 ps — each past the
number then stated, which is why the range is the span and not one tree's.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `b831f49`
(run `status_fir10ghz_49a1fab`), the RTL as I3, the SDC at 181.8 ps: every stage
`ok` to `conform-pnr`, `pnr` PARTIAL (setup missed), so `signoff` and `power`
not run. **−15.39 ps at TT** (TNS −0.30 ns, 50 endpoints), register to register
+5.28 ps (Fmax 5665.05 MHz), hold +20.30 ps at FF (0 violations), 0 router
DRC, 563 µm², 719 flip-flops routed of 974, `lec` 3/3, 6 499 015 matched at
rtl and synth, the routed suite 99 passed. The tree: 68.43–74.49 ps at TT,
52.07–57.15 at FF, inside the stated range.

```text
port       setup     hold      (worst endpoint per port, ps)
x_data     -15.39    +38.55    the broadcast, a NAND2, two FAx1 into a first stage register
rst         +8.63    +52.49    the synchronous reset to all 974 flops; -15.07 / +0.80 on the two earlier routes
c_shift    +32.56    +46.06
c_in       +79.77    +45.57
x_valid    +96.78    +28.73
y_data     +43.43    +47.48    was +6.43 under the ideal edge (I3)
y_valid    +76.83    +47.56
```

**Critical path after.** `x_data[*]` → input buffer → the broadcast buffer
(fan-out 7) → `NAND2` → two `FAx1` → `NOR2` → a cell's first stage register:
77 ps of reference latency, 36.36 ps of input delay and ~139 ps of path against
a capture at ~248 ps. Register to register the classes are I3's, +5.28 ps.

**Next** (TODO #133b1). Register `x_data` and `x_valid` at the boundary — one
cycle, `L` 5 → 6. `c_in` and `c_shift` need no register: they end in a
register or its enable mux and keep 33–80 ps, and since the product reads the
coefficient register combinationally in the cycle after a sample is accepted, a
shift is still never seen by a sample already accepted (IO-COEF-003 forbids the
one cycle in which it could be). `rst` cannot be registered without moving
ARCH-RESET-001 (zero at the same edge as `rst`), so its tree has to be fast
enough on its own; at 166.7 ps its budget shrinks by ~12 ps, and it is the port
path to watch.

## I4 — every cell registers the sample: L = 6 (2026-10-21, kept)

**Hypothesis.** Quoted from I4a: *"`x_data[*]` → input buffer → the broadcast
buffer (fan-out 7) → `NAND2` → two `FAx1` → `NOR2` → a cell's first stage
register: 77 ps of reference latency, 36.36 ps of input delay and ~139 ps of
path"*, −15.39 ps. A register at the boundary leaves the port path only the
input buffer and makes the rest a register-to-register path of the first product
stage's shape, which closed by +5 ps at I3 — one cycle, the cost Q-012 named.

**What changed.** First (I4b) one register in the top level, `x_data_q` with
`x_valid_q`: at 167 ps it bound at **−27.34 ps** on the first product stage
*from* that register — a `DFFHQNx1` driving a `BUFx10` at fan-out 29 and an
`OR2x6` (39 ps) into two `FAx1`, 143 ps of logic; one flip-flop for all 48
partial-product gates per bit is worse than the port's large input buffer. Kept
([D-0021](ndf/decisions/D-0021.md)): every cell registers the sample in its own
`sample_reg` (`hw/mac_cell.py`), a module whose hierarchy `pnr/config.mk` keeps,
as `acc_en_reg`'s; `x_valid_q` stays in the top level as the valid pipeline's
`v0` (`hw/fir6_top.py`); `c_in`, `c_shift` and `rst` stay direct. `LATENCY = 6` in
`hw/fir_params.py`, the cycle model and the bulk simulator; `tests/test_params.py`
counts the new registers. Clauses: FIR-LAT-001, IO-RES-001, IO-COEF-002,
ARCH-BLOCK-001, MAC-CELL-001 (eight elements), PRM-TAPS-001, CON-TIME-001,
CON-RES-001 (1023 flip-flops), VER-BULK-001.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `064553f`
(run `status_fir10ghz_91112d2`), the SDC at 181.8 ps: every stage `ok` to
`conform-pnr`, `pnr` PARTIAL, so no `signoff` or `power`. `lec` 4/4, 6 499 015
results matched at rtl, synth and pnr, latency 6 on every netlist, the design
suite green in `impl-gate`.

```text
                    181.8 ps       167 ps         166 ps
worst setup         -4.01 rst      -9.23          -13.06
reg -> reg          +5.18          -9.23          -13.06
achieved            185.81         176.23         179.06
area um^2           569            595            594
hold at FF          +20.87         +20.81         +18.79
ports (setup)       x_data +81.44  x_data +69.78  x_data +69.91
                    rst -4.01      rst -0.17      rst -9.27
                    y_data +43.65  y_data +31.04  y_data +29.49
insertion TT        67.88-72.42    69.40-74.70    70.46-75.40
```

**Critical path after.** At 181.8 ps the `rst` port: 77 + 36.36 ps of reference
and input delay, then `BUFx10` (fan-out 19), `INVx13` (fan-out 10, 37 ps), two
buffers to fan-out 38 and an `OA211x2` of 46 ps (its input slewed by the
fan-out-38 net) into a pair register's D: 134 ps from the port, against a capture
at 246.7 ps. It measured −15.07, +0.80, +8.63 and −4.01 ps on the four routes at
181.8: the reset tree is rebuilt on each, and it is close to the wall in all of
them. At 166 ps, register to register: the output adder's mid chunk (`oa_m1`,
the 7-bit `+1` add) −13.06, the first product stage −9.87, the third product
row −9.91, the pair −6.11, `rst` −9.27 — every class within 7 ps, the wall
of I3 (~176 ps) unchanged by this step, as it should be.

**Next.** The step is kept: it removed the binding port path it was aimed at,
for its cycle. What binds now is (1) `rst`, a port path that cannot take a
register under ARCH-RESET-001 — its tree is a physical question; and (2) the
same register-to-register wall as I3, every stage at two 3:2 layers or a 6-bit
add. The cheapest move on (2) without a cycle is the output adder in more,
narrower chunks.

## I5 — the output adder in four chunks (2026-10-21, kept)

**Hypothesis.** Quoted from I4: at 166 ps *"the output adder's mid chunk
(`oa_m1`, the 7-bit `+1` add) −13.06, the first product stage −9.87 … the pair
−6.11, `rst` −9.27"*, and the adder's second stage had +23 ps. Narrower chunks
shorten the binding add by one or two bits for a mux level the second stage can
pay for, at no cycle.

**What changed.** [D-0022](ndf/decisions/D-0022.md): `hw/fir6_top.py` builds
the conditional-sum adder over `adder_chunks(W)` (`hw/fir_params.py`): 5/4/4/5 at
`W = 18`, the odd bits at the ends, so the middle chunks — added with a carry
out, in both carry cases — are the narrow ones. Clauses ARCH-BLOCK-001,
CON-TIME-001 (the adder path; and the control path's `v0`, missed in I4),
CON-RES-001 (36 adder flip-flops, 1026 in all).

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8 --clock-ns 0.167`
at `0d45418` (run `status_fir10ghz_clk167ps_4d1423d`), then `--clock-ns 0.166
--from pnr --to pnr`. Every stage `ok` to `conform-pnr` (`pnr` PARTIAL), `lec`
4/4, conformance matched at rtl, synth and pnr.

```text
                    167 ps         166 ps
worst setup         -16.31 rst     -7.97
reg -> reg          -10.54         -7.97
product stage 1     -10.54         -7.97      (p0; the third row p2 -7.68 / -7.38)
the pair            -3.02          -4.15
adder stage 1       +9.61          +10.07     (was -9.23 / -13.06)
adder stage 2       +20.40         +17.51
rst port            -16.31         -0.99
hold at FF          +20.13         +18.44
area um^2           595            591
```

**Critical path after.** The first product stage, in every cell: the cell's
sample register (`QN`) through the partial-product gate and two `FAx1` layers
into the first stage register, 8–11 ps short at 166–167 ps; the third product
row the same within 0.3 ps; the pair 4–7 ps behind; the `rst` port anywhere from
−16 to −1 ps, route to route.

**Next.** Register to register the wall moved +5.09 ps at 166 and −1.31 at
167 — under 5 ps, the first such step for #133b's stop rule. The first product
stage is next: two 3:2 layers behind a partial-product gate. Without a cycle the
gate can become a radix-4 Booth select over a coefficient held encoded (five
rows where there are nine, one 3:2 layer to four); with one, a third cut
(`sched 1,1,2`, ~+650 flip-flops).

## I6 — radix-4 Booth over a coefficient held encoded (2026-10-21, kept)

**Hypothesis.** Quoted from I5: *"The first product stage, in every cell: the
cell's sample register (`QN`) through the partial-product gate and two `FAx1`
layers into the first stage register, 8–11 ps short at 166–167 ps."* Five Booth
rows need one 3:2 layer to reach four where nine Baugh-Wooley rows need two, and
a digit's select (an `AO22` and an `XOR`) is about one gate longer than the
partial-product gate: net, one `FAx1` (~40 ps) for ~15 ps, at no cycle — if the
encoder is kept off the stage, which holding the coefficient encoded does.

**What changed.** [D-0023](ndf/decisions/D-0023.md): `hw/mac_cell.py`'s
`booth_encode` and `booth_rows` (the arithmetic checked against `c * x` for all
65 536 int8 pairs first); the coefficient register 12 bits; one layer in the
first stage; `hw/fir6_top.py` encodes `c_in` ahead of cell 5. Clauses
MAC-CELL-001, IO-COEF-001, ARCH-RESET-001 (six valid bits, missed in I4),
CON-TIME-001 (the product path), CON-RES-001 (72 coefficient bits, 1050 in all).

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8 --clock-ns 0.167`
at `eb79fd2`, then `--clock-ns 0.166 --from pnr --to pnr`. Every stage `ok` to
`conform-pnr` (`pnr` PARTIAL), `lec` 4/4, conformance matched at rtl, synth and
pnr, the design suite green.

```text
                    167 ps         166 ps
worst setup         -16.27 rst     -24.27 rst
reg -> reg          +2.92          +0.72      (the pair)
product stage 1     +5.17          +3.36      (was -10.54 / -7.97)
second stage        +10.27         +8.02
output adder        +10.10         +10.96
ports               c_in +35.97, c_shift +15.66, x_data +71.76, y_data +31.83 (167)
hold at FF          +18.04         +20.51
area um^2           548            547        (595 / 591 in I5)
```

**Critical path after.** Register to register, the pair (+0.72 ps at 166): the
second stage register through two `FAx1` and the enable/reset gate into a sum
register. Every class is now inside 166 ps. The block's worst path is the `rst`
port: 77 ps of reference latency and 33.4 ps of input delay, then its buffer
tree to 1050 synchronous-reset gates, −16.27 ps at 167 and −24.27 ps at 166.

**Next.** The register-to-register wall moved +13.46 / +8.69 ps; 166.7 ps now
fails only on `rst`. That port cannot take a register under ARCH-RESET-001
(the reset takes effect at the edge of the cycle it is high in), and the data
registers that ARCH-RESET-001 allows to go without a reset cannot be written
without one in pyCircuit — both are the user's to change. What is left inside
this task is the physical tree: the router builds it differently on every run
(I4a–I6: −24 … +9 ps), and its last gate is slowed by a fan-out-38 net.

## I7 — a fan-out limit builds the reset tree (2026-10-21, kept)

**Hypothesis.** Quoted from I6: *"its last gate is slowed by a fan-out-38 net"*
— at 166 ps in I6 it was `BUFx24` at fan-out 66 into a `NOR2x1` of 93.58 ps,
−24.27 ps. The reset fans out to ~1050 gates and ORFS's `repair_design` only
buffers against the library's limits; a design-wide fan-out limit should make it
build a tree whose last net is small enough that the last gate is fast.

**What changed.** [D-0024](ndf/decisions/D-0024.md): `pnr/constraint.sdc` gains
`set_max_fanout 16 [current_design]`, a design rule and no timing number. Probes:
a limit of 10 (I7a) and 16 with `set_max_transition 40` (I7b).

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8 --clock-ns 0.166
--from pnr --to pnr` and the same at 0.167, at `6a83522` (runs
`status_fir10ghz_clk166ps_18d35f8`, `…_clk167ps_18d35f8`); the RTL is I6's,
whose `lec` and conformance stand.

```text
                    166 ps         167 ps
worst setup         -2.74 rst      +1.81 (the pair)
rst port            -2.74          +3.27      (I6: -24.27 / -16.27)
the pair            +0.43          +1.81
product stage 1     +5.18          +5.81
hold at FF          +21.53         +19.56
area um^2           550            550
```

I7a (fan-out 10): −1.35 / −3.58 ps on `rst`, 557–558 µm². I7b (+ transition
40 ps): `rst` +0.35 / +1.10, but the pair −1.30 / −8.11 and 591–593 µm².

**Critical path after.** At 166 ps the `rst` port: 77 + 33.2 ps of reference and
input delay, an input buffer and five buffer levels at fan-out 4–9, an `OA211x2`
of 26 ps into a pair register (120 ps from the port). Then the pair, +0.43: the
second stage register through two `FAx1` and the enable/reset gate. **167 ps
closes on every path**; 166.7 ps lies between −2.74 and +1.81.

**Next.** Measure 166.7 ps itself — the flow takes whole picoseconds through
`--clock-ns`, so only the SDC can state it — and if it closes with hold met, 0
DRC and every gate green, that is #133c. Its margin would be a few picoseconds
on two paths that each move 3–5 ps from route to route.

## I8 — 166.7 ps closes: the repair aimed past zero, a fan-out limit above the clock's leaves, no full-adder cells (2026-10-21, kept)

**Hypothesis.** Quoted from I7: *"Measure 166.7 ps itself … Its margin would be a
few picoseconds on two paths that each move 3–5 ps from route to route."* With
the structure fixed — the remaining structural answers to `rst` are the user's
— the implementation's knobs come next ([D-0016](ndf/decisions/D-0016.md)'s
order): the repair's target, the reset tree's fan-out, and the cells the 3:2
layers are mapped onto.

**What changed.** First 166.7 ps itself, in the clause, the SDC
(`set clk_period 166.7`) and `clock-ns: 0.1667` (I8a: −4.10 ps on `rst`). Then
probes I8b–I8g, each `flow.sh --from pnr --to pnr` at that SDC (table in
[D-0025](ndf/decisions/D-0025.md)): the fan-out limit at 12 and 20 is noise;
`SETUP_SLACK_MARGIN = 10` closes `rst` (+5–6 ps) and leaves the pair within
±2 ps of zero; a design-wide limit of 16 flags 35 clock-tree leaves, which CTS
builds at 18–26 sinks; without `FAx1` (`ADDER_MAP_FILE` empty) the pair gains
~18 ps. Kept, `pnr/config.mk` and `pnr/constraint.sdc`: the margin, the limit at
32, no full-adder cells. `hdl/scripts/power.sh` writes 10 fs VCD ticks for 166.7 ps
(16670), which is not an even number of 100 fs.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at `2969453`
(run `status_fir10ghz_a864385`): every stage `ok` but `signoff` (PARTIAL, no LVS
deck) and `power`, which refused the period and was re-run at `1db5061` with the
10 fs tick. **+2.58 ps at TT** (the `rst` port), register to register +10.66
(Fmax 6408.42 MHz = 156.05 ps), hold +20.23 ps at FF, 0 router DRC (signoff 85:
71 / 14, the same rule families as I3's, `M1.S.6` 1 → 24), 597 µm² at 49 %, 759
flip-flops routed of 1050, latency 6 on every netlist, `lec` 4/4, 6 499 015
results matched at rtl, synth and pnr, the design suite green. Power **15.3 mW =
2.55 pJ per sample**, 100 % of 12 366 pins seeded.

```text
class / port          slack at 166.7 ps
rst port              +2.58     the reset tree; the worst path
first product stage   +10.66
output register       +15.82
second stage          +17.16
output adder stage 1  +17.41
the pair              +18.21    (+3.33 at I8a with FAx1)
c_shift / y_data      +22.35 / +33.67
```

**Critical path after.** The `rst` port: 77 ps of reference latency and
33.34 ps of input delay, then the reset tree to a pair register's reset gate,
+2.58 ps. Register to register, the first product stage: a sample register
through a Booth select and one 3:2 layer, +10.66 — the wall there is ~156 ps.

The clock sweep (`experiments/clock-sweep`, 2026-10-21 at `6a30642`, TODO #133c):

```text
target   190   180   175   170   167   165   160   155   150   145   ps
reached  182   174   170   165   165   166   159   157   159   158   ps
slack    +8    +6    +5    +5    +2    -1    +1    -2    -9    -13   ps
area     584   586   588   593   595   602   610   613   631   631   um^2
energy   2.57  2.54  2.55  2.56  2.51  2.62  2.66  2.62  2.64  2.64  pJ/sample
```

Closes 190…167 and 160, misses 165 and 155 by 1–2 ps, reaches 157–159 below:
**the wall is ~157–159 ps**, ~8 ps inside the target.

**Next.** #133b is closed by #130e's condition: 166.7 ps met at TT with hold met
at FF, 0 route DRC, `L = 6` and every gate green. Below 166.7 the `rst` port binds first: it has only the
period's 80 % less 77 ps of reference to reach ~1050 reset gates, and no
register may cut it under ARCH-RESET-001.

## I9a — the `rst` port as a two-cycle path (2026-10-23, probe-only)

**Hypothesis.** Quoted from I8: *"Below 166.7 the `rst` port binds first: it has
only the period's 80 % less 77 ps of reference to reach ~1050 reset gates, and no
register may cut it under ARCH-RESET-001."* Asked which structural answer to take
before 6.5 GHz (TODO #134), the user answered on 2026-10-23: *"wait, the rst should
not be used for timing optimization? rst times can be longer."* So the port is
timed as an N-cycle path under a protocol the environment keeps, and nothing in
the block changes.

**What changed.** [D-0026](ndf/decisions/D-0026.md), [IO-RST-001](ndf/30-interfaces/streaming.md):
`rst` held at least N = 2 cycles, `x_valid` and `c_shift` low for 2 cycles after
it, `y_valid`/`y_data` undefined in the cycle after a reset's first;
`pnr/constraint.sdc` gains `set_multicycle_path -setup 2 -from [get_ports rst]`
and `-hold 1`. N from I8's tree: port to reset gate 62.22–116.90 ps at TT
(41.44–82.95 at FF) over all 759 endpoints, against ~100 ps one edge leaves at
153.8 ps and ~255 ps two leave. The tests release reset under the protocol
(`fir6_model.reset_cycles`, the bulk engine's `2N + 6 + L + len` trace), and
`tests/sim/rst-skew/pyc_reg.v` gives every register bit its own rise and fall
delay of 0–1 cycles: 24 such layouts of the tree match the reference outside the
undefined cycle (4 610 cycles, 141 resets), and a stream presented without the
quiet window disagrees on 17 of them. The RTL is I8's.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8 --from pnr --to
pnr` at `d8bac46`, and with `--clock-ns 0.153` / `0.154`:

```text
class / port          166.7 ps   153 ps    154 ps    (I8 at 166.7)
first product stage   +10.91     -3.33     -1.73     +10.66
second stage          +23.68     +3.21     +6.33     +17.16
the pair              +16.96     +6.65     +8.71     +18.21
output register       +18.06     +7.41     +8.89     +15.82
output adder stage 1  +19.07     +8.07     +8.77     +17.41
rst port              +89.50     +85.97    +86.13    +2.58
c_shift / y_data      +17.93 / +31.71   +12.43 / +33.04   +8.49 / +31.89
hold at FF            +19.69     +19.60    +19.16    +20.23
area um^2             591        608       609       597
```

**Critical path after.** Register to register, the first product stage: a
coefficient register's Booth digit (clock-to-q 42 ps, a buffer) through the
digit's select (`AO21`, 13 ps), the inversion by the digit's sign (`XNOR2`, 25),
the 3:2 layer's sum as two more `XOR2`/`XNOR2` (23 + 22) and pyCircuit's reset
`AND2` (13) into a first stage register: 151 ps of path at 153 ps. The wall
there is ~155.7 ps; 153.8 ps misses by about 2 ps, with the second stage, the
pair and the output register 3–9 ps behind.

**Next.** The first product stage: three XOR levels follow the select, and one
of them is the inversion by a sign that is static while samples stream. The
sum of a 3:2 over three rows `sel_j ^ neg_j` is `sel_0 ^ sel_1 ^ sel_2` with the
XOR of the three signs folded in once, so holding that XOR with the coefficient
(computed once where it is encoded, like D-0023's digits) takes one XOR level
off the sum path (#134b).

## I10 — 153.8 ps closes: the first product stage takes its rows' signs as one held parity (2026-10-23, kept)

**Hypothesis.** Quoted from I9a: *"three XOR levels follow the select, and one of
them is the inversion by a sign that is static while samples stream … holding
that XOR with the coefficient … takes one XOR level off the sum path."* At a bit
position the 3:2 layer sums rows `j ∈ J ⊆ {0, 1, 2}`, each bit `sel_j ^ neg_j`,
so the sum is `XOR_J sel_j ^ XOR_J neg_j`, and the second term is the
coefficient's.

**What changed.** [D-0027](ndf/decisions/D-0027.md): `booth_encode` appends the
parities of the sets `{0,1}`, `{0,1,2}`, `{1,2}` to the four digits, so the
coefficient register is 15 bits a cell (1068 flip-flops in synthesis, 1050
before); `mac_cell.booth_first_layer` writes the layer as `(sel_0 ^ sel_1) ^
(sel_2 ^ parity)` with the carry the majority of the rows as before. The four
rows registered are `compress`'s, bit for bit. Proven before routing at
`d57ee14`: `impl-gate` ok, the design suite green (291), `lec` 4/4 proven,
6 499 015 results matched at rtl and synth. Then the target: [CON-TIME-001](ndf/40-constraints/constraints.md),
`pnr/constraint.sdc` (`set clk_period 153.8`) and `clock-ns: 0.1538` at
`03f37f93`.

**Measurement.** First the bracket (I10a/I10b, `--clock-ns 0.153` / `0.154
--from pnr --to pnr`): **both close**, +6.16 ps (the `c_shift` port) and +7.25
(the second stage); the first product stage −3.33 → +9.58 ps at 153 and −1.73 →
+8.72 at 154. Then `scripts/flow.sh --design fir10ghz --cores 8` at `03f37f93`
(run `status_fir10ghz_5660b45`): every stage `ok` but `signoff` (PARTIAL, no LVS
deck, as at I8). **+9.52 ps at TT** (the first product stage), Fmax 6931.11 MHz
= 144.28 ps register to register, hold +17.64 ps at FF, 0 router DRC (signoff
91: 78 in `fir6_top`, 13 in cells), 612 µm² at 49 %, 777 flip-flops routed of
1068, latency 6 on the rtl, synth and pnr netlists, `lec` 4/4, 6 499 015
results matched at each of rtl, synth and pnr. Power **16.7 mW = 2.57 pJ per
sample**, 100 % of 12 712 pins seeded.

```text
class / port          slack at 153.8 ps      (I9a at 153)
first product stage   +9.52                  -3.33
the pair              +10.18                 +6.65
output adder stage 1  +11.09                 +8.07
output register       +11.33                 +7.41
second stage          +14.06                 +3.21
c_shift / c_in        +10.08 / +22.92        +12.43 / +29.45
y_data / x_data       +33.43 / +63.59        +33.04 / +61.16
rst port              +97.79 (hold +38.49)   +85.97
```

**Critical path after.** Five classes within 2 ps of each other: the first
product stage (+9.52), the `c_shift` port (+10.08: 77 ps of reference latency,
30.76 of input delay, then every cell's coefficient enable), the pair (+10.18),
the output adder's first stage (+11.09) and the output register (+11.33). Every
register-to-register path ends in pyCircuit's synchronous reset `AND2`
(12–15 ps a stage).

The clock sweep (`experiments/clock-sweep`, 2026-10-23 at `b1c6e7b0`, TODO #134c):

```text
target   175    165    160    157    154    150    147    145    142    138    ps
reached  157    152    149    146    147    148    147    145    145    146    ps
slack    +17.9  +13.1  +10.7  +10.6  +7.3   +1.8   -0.2   -0.5   -3.1   -7.6   ps
area     601    605    607    609    612    620    623    630    636    643    um^2
energy   2.48   2.51   2.50   2.54   2.51   2.58   2.59   2.58   2.62   2.61   pJ/sample
```

Closes 175…150, misses 147 and 145 by under 0.5 ps, reaches 145–147 below:
**the wall is ~145–147 ps**, ~7–9 ps inside the target (I8's was ~157–159).

**Next.** #134 is closed by #133b's condition: 153.8 ps met at TT with hold met
at FF, 0 route DRC, `L = 6` and every gate green. Below it the first product
stage, `c_shift`, the pair, the output adder's first stage and the output
register sit within 2 ps of one another, and every register-to-register path
ends in pyCircuit's synchronous reset gate (12–15 ps a stage); the reset-less
data registers ARCH-RESET-001 allows are what a further step would buy back.

## I11 — the data registers and the accumulators without reset (2026-10-26, kept)

**Hypothesis.** Quoted from I10: *"every register-to-register path ends in
pyCircuit's synchronous reset gate (12–15 ps a stage); the reset-less data
registers ARCH-RESET-001 allows are what a further step would buy back."* The
accumulator pairs are on both ends of the accumulate path, so their gate is
worth as much as the stage registers', and it is the one ARCH-RESET-001 did
not allow — the user released it on 2026-10-26: *"the first outputs can be
neglected, e.g., after 6 cycles they have to be correct"* ([D-0028](ndf/decisions/D-0028.md)).

**What changed.** pyCircuit gained an opt-in register without reset
(`domain.signal(..., no_reset=True)`, pyCircuit `1afc298a`): the emitters tie the
instance's reset off and synthesis drops the gate. The six accumulator pairs,
each cell's sample register and two stage registers, the output adder's stage
registers and the output register take it; the coefficients and the valid
pipeline keep their reset. No structural change, `L = 6`. The clauses moved
with D-0028: the first `TAPS - 1` results after a reset are undefined, every
later one exact, and a drain gives the zero-padded start. The harness powers
the RTL up at random, and every compared stream drains after its load.

**Measurement.** Probe first (I11a, the same RTL at the SDC's 153.8 ps,
`--to pnr`): +11.21 ps, then the bracket below it (I11b–I11e,
`--clock-ns … --from pnr --to pnr`). Then `scripts/flow.sh --design fir10ghz
--cores 8` at `1492d380` (run `status_fir10ghz_de960d4_moved_clean_3e9378df1417`): **+11.21 ps at TT**
(the `c_shift` port; reg → reg Fmax 7067.98 MHz = 141.48 ps), 0 hold
violations at FF, 0 router DRC (signoff 55: 42 in `fir6_top`, 13 in cells; LVS
PARTIAL as ever, gate-level simulation passes), **553 µm²** at 48 %, 773
flip-flops routed of 1068, latency 6, `lec` 4/4, 6 499 015 results matched at
each of rtl, synth and pnr. Power **14.6 mW = 2.25 pJ per sample** (sequential
7.67, combinational 2.64, clock 4.32 mW), 100 % of 10 799 pins seeded.
(`params`, `unit` and `impl-gate` failed in that run on the surface map's
missing triage line for D-0028; re-run green with `--reuse` at `1492d38`, run `status_fir10ghz_4a2cb9f`.)

```text
target ps   worst setup         binds                          reg->reg Fmax  area um^2
153.8       +11.21              c_shift -> a coefficient reg   7067.98 MHz    553
145         +7.16               c_shift -> a coefficient reg   7347.96 MHz    561
140         +3.29               cell 0's pair -> adder st. 1   7314.95 MHz    569
135         -0.49 (1 endpoint)  cell 0's pair -> adder st. 1   7380.79 MHz    582
130         -3.75 (28)          a coefficient -> product st. 1 7476.56 MHz    587
I10 153.8   +9.52               first product stage            6931.11 MHz    612
```

**The wall is ~134–136 ps**, from ~145–147 ps: 140 ps (7.14 GHz) closes on
every path. At the target the step is worth 1.7 ps of slack, 59 µm² (10 %) and
13 % of the energy per sample.

**Next.** The target is the user's to move (D-0028). What binds at 153.8 and
145 ps is the `c_shift` port through the coefficient registers' enable and the
reset gate D-0028 left on them; below 140 ps, cell 0's pair into the output
adder's first stage and the coefficient into the first product stage.
Clearing the coefficients by another means than a reset gate (a load of zeros
under the reset protocol, say) is the coefficient half of this step, and a
question for the user, since D-0005's defined zeros before a load rest on it.

## I12 — 140 ps, and the coefficient registers without reset (2026-10-26, kept)

**Hypothesis.** Quoted from I11: *"What binds at 153.8 and 145 ps is the
`c_shift` port through the coefficient registers' enable and the reset gate
D-0028 left on them … Clearing the coefficients by another means than a reset
gate (a load of zeros under the reset protocol, say) is the coefficient half of
this step."* The user took both on 2026-10-26: *"2 let's set the target to
140ps. for 3. let's assume, that we load 0s in the beginning in the
stimuli/expected responses creation"* ([D-0029](ndf/decisions/D-0029.md)).

**What changed.** The six coefficient registers take pyCircuit's `no_reset`;
only the valid pipeline and the cells' enable copies keep a reset. The target
moves to 140 ps in CON-TIME-001, the SDC and `clock-ns` (I/O delays 28 ps). No
structural change, `L = 6`. The reference makes the coefficients undefined at
the start and at every reset, so every result before a whole load is undefined;
`fresh_cycles` loads zeros when a test names no set. The skew test's "hurried"
trace now sends samples straight after `rst` falls, since a load after the
reset is itself a quiet window and the coefficients no longer see the skew.

**Measurement.** `scripts/flow.sh --design fir10ghz --cores 8` at
`04b9ba0`-dirty (run `status_fir10ghz_7ba89ed_moved_313b4a0d0a68_756c74611879`):
**+5.84 ps at TT** (register to register, the accumulate path; Fmax 7453.79 MHz
= 134.16 ps), 0 hold violations at FF, 0 router DRC (signoff 68: 53 in
`fir6_top`, 15 in cells; LVS PARTIAL as ever, gate-level simulation passes),
**564 µm²** at 49 %, 773 flip-flops routed of 1068, latency 6, `lec` 4/4,
6 499 015 results matched at synth and pnr. Power **16.7 mW = 2.34 pJ per
sample** (sequential 8.53, combinational 3.25, clock 4.97 mW), 100 % of 10 911
pins seeded. (`impl-gate`/`conform-rtl` failed in that run on the old skew
test, fixed before the commit, and `check-pycc` on the worktree's unbuilt
`pycc`; both green in the `--reuse` run at the commit.)

```text
                     I11 at 153.8   I11c (asked 140)   I12 at 140
worst setup          +11.21         +3.29              +5.84
binds                c_shift port   cell 0's pair      cell 1's 2nd stage -> sum
reg->reg Fmax        7067.98 MHz    7314.95 MHz        7453.79 MHz
area um^2            553            569                564
energy per sample    2.25 pJ        -                  2.34 pJ
```

**The coefficient reset was worth 2.55 ps and 5 µm² at 140 ps**, and the
`c_shift` port no longer binds. 7.14 GHz costs 4 % more energy per sample than
6.5 GHz.

**Next.** The worst path is the accumulate path, register to register, 134 ps
minimum. No sweep below 140 ps was run on this RTL; I11d/I11e put the wall at
~134–136 ps with the coefficient gate in place.

## I13 — 137 ps (7.30 GHz), the fastest the current RTL closes at (2026-10-27, kept)

**Hypothesis.** From I12: *"No sweep below 140 ps was run on this RTL; I11d/I11e
put the wall at ~134–136 ps with the coefficient gate in place."* The user asked
on 2026-10-27 for a complete flow by the next day *"with the fastest clock
frequency supported now"* (TODO #145). Without the coefficient gate the wall
should sit at the low end of that range.

**What changed.** Nothing in the RTL. The target moves to 137 ps in
CON-TIME-001, the SDC and `clock-ns` ([D-0030](ndf/decisions/D-0030.md)); the
I/O delays follow at 20 % (27.4 ps).

**Measurement.** Six probes over I12's netlist (`--clock-ns … --from pnr --to
pnr`, I13a–c): 138 and 137 ps close (+5, +2 ps), 136 ps misses on one endpoint
by under half a picosecond, 134/132/130 ps miss on 1/5/18 endpoints. Then the
whole flow at 137 ps, synthesis included (run
`status_fir10ghz_b0301f1_dirty1242bc6454bb` in the worktree; the same `flow.sh` on main
at `824375c`, run `status_fir10ghz_c9440b8`, routed the identical layout: the same
synthesised netlist and the same routed and filled databases, byte for byte):
**+1.93 ps at TT** at `824375c` (register to register, cell 4's first product stage: an enabled register, an inverter, the
digit select `AO22` and two XOR levels; Fmax 7403.54 MHz = 135.07 ps), 0 hold
violations at FF, 0 router DRC (signoff 51: 36 in `fir6_top`, 15 in cells; the
families `gcd` shares plus M4.S.3/M4.S.4, as #142 explained for rv32i; LVS
unsupported on asap7), gate-level simulation passes, **569 µm²** at 50 %, 773
flip-flops routed of 1068, latency 6, `lec` 4/4, 6 499 015 results matched at
RTL, synth and pnr. Power **16.8 mW = 2.30 pJ per sample** (sequential 8.72,
combinational 3.41, clock 4.70 mW), 100 % of 11 027 pins seeded. The
undefined results before the first coefficient load are don't-cares in every
comparison (VER-REF-001, since D-0029), and none failed.

```text
                     I12 at 140     I13 at 137
worst setup          +5.84          +1.93
binds                cell 1's 2nd   cell 4's 1st product stage
reg->reg Fmax        7453.79 MHz    7403.54 MHz
area um^2            564            569
energy per sample    2.34 pJ        2.30 pJ
```

**137 ps is 2 % faster than 140 ps, for 5 µm² and 3.9 ps of margin.** The
energy per sample fell slightly: the same work in a shorter cycle, at about the
same power.

**Next.** The wall is ~136 ps on this RTL. Below it, the first product stage
binds (as at I11e), and only a structural step moves it. The 1.93 ps margin is
inside run-to-run noise and smaller than Q-010's missing derate.


### I13, register to register (2026-10-28, TODO #146a; analysis, no new run)

**What was measured.** Every endpoint's setup slack on I13's own layout
(`build/pnr/results/asap7/fir6_top/base/6_final.odb`, the 137 ps run on main at
`824375c`), read with OpenSTA over its SPEF at TT with propagated clocks
(`report_checks -format end` over every register-to-register endpoint, then
`-from [all_inputs]` and `-to [all_outputs]`), and the endpoints grouped by the
register they end at. Each of the six cells holds the same stages, so a cell
stage's slack is the worst over all six.

```text
stage (endpoint register)                          endpoints   worst slack ps
cell, first product stage  p0 (pyc_reg_235)            78         +1.93
cell, accumulate pair      s  (pyc_reg_10)            105         +1.95
cell, accumulate pair      k  (pyc_reg_11)             92         +6.78
cell, first product stage  p1 (pyc_reg_236)            54         +7.43
output adder, stage 1      oa_h1 (pyc_reg_134)          5         +8.24
cell, second product stage q0 (pyc_reg_259)            90         +8.89
output register            y_q (pyc_reg_154)           18        +10.98
cell, first product stage  p2 (pyc_reg_237)            54        +13.51
cell, second product stage q1 (pyc_reg_260)            72        +17.17
cell, coefficient          c  (pyc_reg_9)              90        +26.18
port c_shift -> c (pyc_reg_9)                          90         +5.49
port -> y_data                                         32        +19.50
```

**The two worst paths, term by term** (ps; the terms sum to the period):

```text
                      first product stage   accumulate pair s
                      cell4 c[5] -> p0[8]   cell2 q0[11] -> s[11]
clock-to-Q (DFFHQNx1)        39.06                41.28
logic                        84.36                85.41
                      INV 13.28, AO22 22.15, 3 x XNOR2 ~22-24,
                      XOR2 22.76, XNOR2 23.62  OA21 (enable mux) 15.28
setup                         2.61                 2.20
clock skew against it         9.03                 6.15
slack                         1.93                 1.95
period                      137.00               137.00
```

**What it says.** The stages are balanced: the six in-cell stages and the
output adder all bind within 9 ps of each other, so no single stage is the wall
and moving one buys at most that. About 50 ps of every 137 ps cycle is
clock-to-Q, setup and skew; the rest is four gates of logic at 22-24 ps each.
The clock tree's insertion is 65-75 ps (setup skew on the worst path 9.69 ps,
`report_clock_skew`). Three things on the worst paths are not arithmetic: the
inverter behind the coefficient register (ASAP7's `DFFHQN` has only an inverted
output, 13.28 ps at fanout 8), the accumulate pair's enable mux (`OA21`,
15.28 ps), and the skew (6-9 ps). The ports come next: `c_shift` has +5.49 ps,
`y_data` +19.50 ps.

**Next (TODO #146b, #146c).** Take the three non-arithmetic terms out first
(no latency); then cut each stage to one 3:2 layer, which roughly halves the
logic term and leaves the ~50 ps overhead — the latency ceiling of 25 has room.


## I14 — the chain retimed one cycle a cell, one level of arithmetic a stage: 113 ps (8.85 GHz) at L = 16 (2026-10-28, kept)

**Hypothesis.** From *I13, register to register*: every stage binds within 9 ps
of the others and about 50 ps of each 137 ps cycle is clock-to-Q, setup and skew,
so the next step is one level of arithmetic a stage. The stage that cannot be
cut in the transposed chain is the accumulate stage: the upstream pair crosses a
4:2 and the enable mux in the cycle it is read. Retiming the chain one cycle a
cell lets that hop take two registers. The user, 2026-10-28: *"let's try the
various options"*, and *"okay, let's do it"* to the change of architecture
(TODO #146); for the coefficient load the five-cycle gap over hardware.

**What changed** ([D-0031](ndf/decisions/D-0031.md)). In steps, each probed
(I14a–e): the sample and the enable enter cell 5 and travel down the chain
through the cells' own registers, and the 4:2 is cut — stage A, `q` rows and
`s[k+1]` through one 3:2 layer, registered beside `k[k+1]`; stage B, one layer
into the pair (I14a, L = 12, 125 ps reached 131.6). Then the product one 3:2
layer a stage (the five Booth rows registered, then 5 → 4 → 3 → 2), two pair
enables a cell and the adder in six chunks over three stages (I14b, L = 15,
127.75 at 115, bound by the adder's first select stage, −12.75); the adder over
four stages (I14c, L = 16, 116.97, bound by the `y_data` port −2.51 and the
pair's enable buffer tree −1.97); four enables a cell and the output's sign in
three kept copies, one driving at most five extension ports (I14d, 116.08, one
endpoint −1.08). The sweep (I14e): 118, 116 and 113 ps close; 112, 111 and
110 ps miss by one to four picoseconds.

**Measurement.** The whole flow (`flow.sh --design fir10ghz -k --cores 8`, run
`status_fir10ghz_26772ab` in the worktree; `--reuse` on main at `87e6ebf8`, run
`status_fir10ghz_8064007`, re-ran synth and pnr to the identical layout: every ORFS
database from synthesis's netlist to the filled route, byte for byte):
**+0.66 ps at TT** at `87e6ebf8` and 113 ps (register to register, into a Booth row register: a coefficient register, a buffer, the
digit select `AO21` and the sign's `XNOR2`; Fmax 8901.54 MHz = 112.34 ps), hold
met at FF, 0 router DRC (signoff 38: 25 in `fir6_top`, 13 in cells; LVS
unsupported on asap7), gate-level simulation passes, **833 µm²** at 50 %, 1528
flip-flops routed of 2341, latency 16 measured, `lec` 4/4, 6 499 015 results
matched at RTL, synth and pnr. Power **35.1 mW = 3.97 pJ per sample**
(sequential 19.7, combinational 3.13, clock 12.2 mW), 100 % of 14 261 pins
seeded. The design suite: 307 passed.

```text
                     I13 at 137     I14 at 113
worst setup          +1.93          +0.66
binds                cell 4's 1st   a Booth row register
                     product stage
reg->reg Fmax        7403.54 MHz    8901.54 MHz
latency              6              16
area um^2            569            833
flip-flops routed    773            1528
energy per sample    2.30 pJ        3.97 pJ
throughput           7.30 GS/s      8.85 GS/s
GS/s per 1000 um^2   12.83          10.62
```

**113 ps is 21 % faster than 137 ps, for 46 % more area, 73 % more energy per
sample and ten cycles of latency.** The wall moved from ~136 to ~112–113 ps.
The retiming is what made the gain possible: without it, one layer a stage
stalled at ~163–167 ps on the pair (`experiments/deep-routes`, `l4_a3`,
`l4_a6`, measured on 2026-10-20's structure, before the enable copies and the
Booth rows).

**Next.** The next limits stand within 4 ps of each other: the Booth rows
(+0.66), the pair's high half (+1.88) and the `c_shift` port into the
coefficient registers (+3.74). About 50 ps of the cycle is still clock-to-Q,
setup (7.2 ps into the row registers) and skew, so a further cut buys little:
the select-and-sign stage is two gates. Registering `c_shift` costs a cycle of
the load protocol. Below ~110 ps the remaining terms are the flip-flop and the
clock tree, not the arithmetic.
