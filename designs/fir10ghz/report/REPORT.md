# fir10ghz — from a 2.0 ns probe to 113 ps: the architectural history of a six-tap FIR

> **Generated** from [`ITERATIONS.md`](../ITERATIONS.md) (its rows as of 2026-12-15) by
> `designs/fir10ghz/report/build.py`; the prose is `report.template`. Do not edit the
> generated file: change the log or the prose and rebuild. Every figure is quoted from
> the log or from the record it names; a cell the log leaves blank is blank here. The
> design keeps the name `fir10ghz` as history ([D-0018](../ndf/decisions/D-0018.md)):
> its target is 113 ps, 8.85 GHz, since TODO #146 (137 ps, 7.30 GHz, from TODO #145; <!-- target -->
> 140 ps, 7.14 GHz, from TODO #139; 153.8 ps, 6.5 GHz, from TODO #134; <!-- target -->
> 166.7 ps, 6 GHz, from TODO #133; 181.8 ps, 5.5 GHz, before it). <!-- target -->
> Each figure names the commit of the log's row it is quoted from, and a table row
> its row's; the log says which commit each figure was measured at.

## Executive summary

- **Where it ends.** `fir10ghz` meets its **113 ps (8.85 GHz)** target at ASAP7, <!-- target -->
  SLVT, TT setup with hold at FF, by **+0.66 ps** at `bc0b691e`, inside the noise floor
  measured since and so not a closure (the next point; a Booth row register, register
  to register; Fmax 8901.54 MHz), latency **L = 16**, 833 µm², 1528 routed
  flip-flops, 35.1 mW = 3.97 pJ per sample, 0 router DRC
  ([D-0031](../ndf/decisions/D-0031.md), step I14 at `bc0b691e`): the chain retimed one cycle a
  cell, so the sample and the enable travel down it and a partial sum's hop takes
  two registers, and one 3:2 layer a stage. That is 21 % more samples a second than
  137 ps for 46 % more area and 73 % more energy per sample; 112 to 110 ps miss.
  Before it, the block closed its **137 ps (7.30 GHz)** target by **+1.93 ps** (cell 4's first product stage,
  register to register; Fmax 7403.54 MHz), latency **L = 6**, 569 µm², 773 routed
  flip-flops, 16.8 mW = 2.30 pJ per sample, 0 router DRC
  ([D-0030](../ndf/decisions/D-0030.md), step I13 at `824375c`): the fastest period I12's RTL
  closes at, unchanged — 136 ps misses by under half a picosecond. Before it, the
  block closed its **140 ps (7.14 GHz)** target by **+5.84 ps** (the accumulate path, register to
  register; Fmax 7453.79 MHz), latency **L = 6**, 564 µm², 773 routed flip-flops,
  16.7 mW = 2.34 pJ per sample, 0 router DRC ([D-0029](../ndf/decisions/D-0029.md),
  step I12 at `e2ee59a7`): every register but the valid pipeline and the enable copies without
  reset ([D-0028](../ndf/decisions/D-0028.md), D-0029), so the first five results
  after a reset are undefined and the stimulus loads its coefficients — zeros for
  the zero filter — after every reset. Before it, the block closed its
  **153.8 ps (6.5 GHz)** target at ASAP7,
  SLVT, TT setup with hold at FF, by **+9.52 ps** (the first product stage, register
  to register; Fmax 6931.11 MHz), latency **L = 6**, 612 µm², 777 routed flip-flops,
  16.7 mW = 2.57 pJ per sample, 0 router DRC, hold +17.64 ps
  ([D-0027](../ndf/decisions/D-0027.md), step I10 at `fc103b9`) — with the I/O delays measured
  against a clock that carries the block's own insertion
  ([D-0020](../ndf/decisions/D-0020.md)), and the `rst` port a two-cycle path under a
  reset protocol the environment keeps ([D-0026](../ndf/decisions/D-0026.md)). A
  clock sweep of that build closes every target from 175 to 150 ps, and reaches
  145–147 ps below: **the wall is ~145–147 ps**. The 6 GHz build (I8 at `6a30642`, 166.7 ps by
  +2.58 ps on the `rst` port) had its wall at ~157–159 ps.
- **Judged against its noise floor, 113 ps is not a closure** (I15r at `c7749ba3`).
  Since 2026-12-15 a routed slack closes only when it clears the spread the same
  logic shows when only its names move, at the corner that decides (TT;
  [D-0050](../../../docs/ndf-harness/decisions/D-0050.md)).
  At 113 ps the slack is +0.001 ns against a ±0.005 ns floor (at `c7749ba3`; the floor over 4 permutations at `408c495f`),
  and 117 ps's +0.003 ns is inside it too (at `c7749ba3`).
  On its own power grid since D-0035 (I15g at `d591eaef`), 113 ps reads +0.000 ns, inside the floor,
  and **118 ps (8.47 GHz) is the period that closes outside it**, by +0.007 ns, at 836 µm² (at `d591eaef`).
  The slow corner, reported beside TT and deciding nothing, reads −0.043 ns there (at `d591eaef`).
  The static IR drop is 3.00 % of VDD there and 2.93 % at 113 ps, under CON-IR-001's 5 % (at `d591eaef`);
  the platform's grid gave 5.11 % at 113 ps and 5.40 % at 119 ps, the period that closed on it (at `c7749ba3`).
  The target stays 113 ps; signoff and power wait for a layout that closes it <!-- target -->
  outside the floor.
- **How it got there.** `fir` started as a 2.0 ns synthesis probe (F1 at `33bd277`, Fmax 815 MHz,
  one cycle). Its targets then went 500 ps (F3, SLVT and tapered accumulators,
  [D-0009](../../fir/ndf/decisions/D-0009.md)) → **600 ps** (F9, after
  [D-0012](../../fir/ndf/decisions/D-0012.md) found every earlier layout had been
  read at the fast corner) → **400 ps** (F11, carry-save accumulators) → **250 ps**
  (F13, a register cut in every cell's tree and an output register, L = 3,
  [D-0015](../../fir/ndf/decisions/D-0015.md)). `fir10ghz` forked from there (I0
  reproduced +9.66 ps at 250 ps exactly, `1b4b560`), was asked for 100 ps (10 GHz, I1 at `31905e9`:
  204.70 ps reached, ports failing before any logic), was **retargeted by the user to
  5.5 GHz** (D-0018), and closed it in two kept steps (I2, I3 at `040e4a9`: L = 5, +3.68 ps at
  181.8 ps, wall ~175 ps). The user then set **6 GHz** (TODO #133): the port rule
  moved first (I4a), then five kept steps — the sample registered in every cell
  (I4, L 5 → 6), a four-chunk output adder (I5), radix-4 Booth rows over an encoded
  coefficient (I6), a fan-out limit for the reset tree (I7), and the repair margin,
  a higher fan-out limit and the 3:2 layers mapped by ABC instead of `FAx1` (I8).
  For **6.5 GHz** (TODO #134) the user answered the reset question — *"rst times can be
  longer"* — so the `rst` port became a two-cycle path under a reset protocol (I9a,
  nothing in the block moved), and one kept step closed 153.8 ps: the first product
  stage's 3:2 sum takes the rows' signs as one parity held with the coefficient
  (I10).
- **What 4 GHz → 6 GHz cost.** From I0 to I8 (`1b4b560` → `6a30642`): area 454 → 597 µm², flip-flops
  510 → 759, latency 3 → 6, energy 1.76 → 2.55 pJ per sample, power 7.03 →
  15.3 mW; the 5.5 → 6 GHz part of it (I3 → I8) was 551 → 597 µm², one cycle, and
  2.29 → 2.55 pJ. 6 → 6.5 GHz (I8 → I10 at `fc103b9`) cost 597 → 612 µm², 759 → 777 flip-flops,
  no cycle, and 2.55 → 2.57 pJ — and an assumption on the environment's reset.
  Nineteen of the twenty-five cycles the latency ceiling allows are unspent.
- **What is left.** At 153.8 ps (I10, `fc103b9`) five classes lie within 2 ps of each other — the first
  product stage (+9.52), the `c_shift` port (+10.08), the pair (+10.18), the output
  adder's first stage (+11.09) and the output register (+11.33) — and every
  register-to-register path ends in pyCircuit's synchronous reset gate (12–15 ps a
  stage). The data registers `ARCH-RESET-001` lets go without a reset cannot be
  written without one in pyCircuit; that, and the reset protocol's assumption on the
  environment, are the user's.
- **What did not work** is half the log: synthesis options against a structural wall
  (F10, `9604aed`), finer output adders (2–3 ps, I2b/I2d/I2f at `677e427`), one 3:2 layer per stage (7 ps for
  three to six more cycles, I2g/I2h), twelve enable copies instead of six (I3j), a third
  adder stage (1 ps for a cycle, I3l), a one-layer first product stage (worse,
  I3n/I3o); and toward 6 GHz one sample register for all six cells (−27.34 ps at
  167, I4b), a transition limit on top of the fan-out limit (I7b), and a fan-out
  limit low enough to flag the clock tree's leaves (I8d).

## Every step

The log's own table, every row: `F1`…`F14` are `fir`'s history before the fork,
oldest first, `I0`… this design's steps, and the lettered rows (`I2a`…, `I3a`…) the
probes and explorations of one step. Bold ids are the steps the plots run along.
Each row names the commit its log row cites first; dates, the whole commit cell, route DRC
and hold are in [`ITERATIONS.md`](../ITERATIONS.md) beside it.
**Read F1–F6 at the fast corner**: [D-0012](../../fir/ndf/decisions/D-0012.md) found
that every place-and-route figure before 2026-09-23 was taken at ASAP7's FF liberty,
whatever its record calls it. From F7 on, setup is at TT and hold at FF.

| id | commit | change | target ps | achieved ps (WNS) | area µm² | flops | L | power mW / pJ per sample | verdict | record |
|----|------|---------------------|-----:|-------------|-----:|------:|--:|----------|--------|----------|
| **F1** | `33bd277` | first implementation through ASAP7 synth + P&R at the 2.0 ns *synthesis probe*: uniform 32-bit accumulators, RVT, multiplier-then-adder cell | 2000 (probe; no clause) | WNS +774 ps; Fmax 815 MHz | 477 @ 43 % | 241 (synthesis) | 1 (asserted by VER-STREAM-001; not yet reported as a number) | unmeasured (no `power` stage yet) | probe-only | Q-005 § Evidence, 2026-08-28 |
| **F2** | `c1aa0ca` | 500 ps asked of F1's structure (uniform, RVT), and the two levers compared pre-layout | 500 | 739 ps (WNS −239 ps), TNS −15.8 ns, 111 violations | not recorded post-route; 449.9 synthesis | 241 | 1 | unmeasured | probe-only | D-0009 *Context*; Q-005 § Closed |
| **F3** | `c1aa0ca` | D-0009: target 500 ps; SLVT; tapered accumulators (18,18,18,17,17,16) | 500 | 485 ps (WNS +15 ps), TNS 0; Fmax 2063.25 MHz — **at FF**, see F7 | 348 @ 50 % (FF) | 153 | 1 (measured on rtl, synth, pnr) | 3.81 mW (12 % of pins seeded, D-0010) → restated 2.42 mW = 1.21 pJ (100 %, D-0011) | kept (evidence corrected by F7) | D-0009; CON-TIME-001; NDF_changes 2026-09-18 |
| **F4** | `c1aa0ca` | D-0010: a `power` stage annotated from the oracle's own trace (instrument; no design change) | 500 | — | — | — | — | 3.81 mW annotated vs 5.29 mW from the default toggle rate | kept (instrument) | D-0010; CON-PWR-001 |
| **F5** | `4c4e818` | D-0011: `--trace-underscore`, the trace seeds 100 % of pins (instrument; no design change) | 500 | — | — | — | — | 3.81 → **2.42 mW** = 1.21 pJ; 1 162 → 9 556 of 9 556 pins | kept (instrument) | D-0011; CON-PWR-001 |
| **F6** | `4c4e818` | #107: nine-point clock sweep of F3's netlist, 1000 → 300 ps — **at FF** | 1000…300 | wall 436 ps (350 → 436, 300 → 437); 500 → 485 (+15) | 326 … 394 | 2741 synth cells at every target | 1 | min 1.14 pJ at the 600 ps target (544 ps); 1.21 pJ at 485 ps | probe-only (superseded by F8) | clock-sweep README at `4c4e818`; TODO #107 |
| **F7** | `45d7403` | D-0012: P&R moves to TT (`CORNER = TC`), FF declared beside it for hold (`CORNERS = tc bc`); no design change | 500 | 563 ps (WNS −63 ps), TNS −1203 ps, 33 endpoints; Fmax 1775.89 MHz | 379 @ 55 % | 153 | 1 | not run on the base layout (pnr PARTIAL, #115); sweep's 500 ps row 2.29 mW / 1.29 pJ at 563 ps | kept (instrument; build now non-conforming) | D-0012; TODO #115; NDF_changes 2026-09-23, 2026-09-28 |
| **F8** | `b7d7fcc` | #114: the nine-point clock sweep re-run at TT, hold at FF | 1000…300 | wall ~551 ps; nothing below the 600 ps target closes | 328 … 396 | 2741 synth cells at every target | 1 | min 1.179 pJ at the 850 ps target (776 ps); 1.28 pJ at 585 ps | probe-only | clock-sweep README § RESULT 2026-09-28; TODO #114 |
| **F9** | `b7d7fcc` | D-0013: target 500 → **600 ps** (I/O 120 ps); no design change | 600 | 585 ps (WNS +15 ps), TNS 0; Fmax 1710.53 MHz | 358 @ 52 % | 153 | 1 | 2.12 mW = 1.27 pJ (100 % of pins) | kept | D-0013; CON-TIME-001 |
| **F10** | `9604aed` | #117 arith-routes: three synthesis options and two RTL restructurings (fused MAC, carry-save), 12 layouts | 600, 450, 400, 350, 320 | base@450 562 (−112); best option `noadd@450` 513 (−63); `fused@600` 544 (+56), wall 473; **`cs@400` 382 (+18)**, wall ~351–357 | base@450 388; noadd 617; fused@600 296; cs@400 323 | not recorded (cs: 216 accumulator bits vs 104) | 1 | unmeasured (no power in the experiment) | probe-only | arith-routes README; TODO #117, #119 |
| **F11** | `2b5ff53` | D-0014: carry-save accumulator pairs, one output adder, uniform W = 18; target **400 ps** (I/O 80 ps) | 400 | 384 ps (WNS +16 ps), TNS 0; Fmax 2603.53 MHz | 327 @ 47 % | 265 (synthesis, CON-RES-001); 248 routed (pipeline-routes) | 1 | 2.94 mW = 1.18 pJ (100 % of pins) | kept | D-0014; CON-TIME-001; clock-sweep § RESULT 2026-10-05 (wall ~350 ps) |
| **F12** | `64a2362` | #124a pipeline-routes: 12 latency-releasing routes × 5 targets, 60 layouts | 300, 275, 250, 225, 200 | `cs@250` 333 (−83); `s2@250` 321 (−71); **`s2o@250` 223 (+27)**, wall ~204; `d@250` 229 (+21); `s3io` the only one closing 200 (+7), wall <193 | s2o 430; d 408; s3io 498 | s2o 508; d 579; s3io 695 | 1…6 (s2o 3) | unmeasured (no power in the experiment) | probe-only | pipeline-routes README; TODO #124a |
| **F13** | `1d7e6da` | D-0015 `s2o`: one register cut in every cell's tree + output register, **L = 3**; target **250 ps** (I/O 50 ps) | 250 | 240 ps (WNS +10 ps), TNS 0; Fmax 4160.69 MHz | 454 @ 48 % | 510 routed (717 synthesis) | 3 (measured on emitted, mapped, routed) | 7.03 mW = **1.76 pJ** (100 % of 11 309 pins) | kept | D-0015; CON-TIME-001/-RES-001/-PWR-001; clock-sweep § RESULT 2026-10-14 (wall ~208 ps) |
| **F14** | `c7719da` | #126b: F13 reproduced by `flow.sh --design fir` from main; no change | 250 | +10 ps; Fmax 4160.69 MHz | 454 | not stated | 3 | 7.03 mW | probe-only (reproduction) | TODO #126b, #126c |
| **I0** | `1b4b560` | the fork: `designs/fir/` at `605c58a`, unchanged — `s2o`, one cut in every cell's tree + output register | 250 | 240.34 (+9.66 ps; Fmax 4160.69 MHz) | 454 | 510 | 3 | 7.03 / 1.76 | kept | [D-0016](../ndf/decisions/D-0016.md), run `status_fir10ghz_dea19bd` |
| **I1** | `31905e9` | none — I0's structure asked for 100 ps (`--clock-ns 0.1`; synth still maps at 250 ps) | 100 | 204.70 (−104.70 ps; Fmax 4885.19 MHz; TNS −28.40 ns, 493 of 543 endpoints) | 534 | 510 | 3 | not run | probe-only | [Q-012](../ndf/open/Q-012.md), run `status_fir10ghz_clk100ps_ea276b3` |
| I2a | `677e427` | probe `s2o`: I0's structure through the deep-routes generator, the 100 ps baseline | 100 | 209 (−108.6 ps) | 537 | 509 | 3 | not run | probe-only | [`experiments/deep-routes`](../experiments/deep-routes/README.md) |
| I2b | `677e427` | probe `s2o_a3`: the output adder alone in three stages | 100 | 207 (−107.0 ps) | 543 | 567 | 5 | not run | probe-only | deep-routes |
| I2c | `677e427` | probe `s3o_a2`: a second tree cut (two layers per stage) + the adder in two stages | 100 | 175 (−74.7 ps) | 610 | 708 | 5 | not run | probe-only (taken as I2) | deep-routes |
| I2d | `677e427` | probe `s3o_a3`: the same cut, the adder in three stages | 100 | 173 (−72.5 ps) | 620 | 737 | 6 | not run | probe-only | deep-routes |
| I2e | `677e427` | probe `s3o_a3` asked for 175 ps | 175 | 191 (−15.5 ps) | 554 | 737 | 6 | not run | probe-only | deep-routes |
| I2f | `677e427` | probe `s3o_a4`: the same cut, the adder in four stages | 100 | 172 (−72.0 ps) | 633 | 764 | 7 | not run | probe-only | deep-routes |
| I2g | `677e427` | probe `l4_a3`: one 3:2 layer per product stage (four cuts), adder in three | 100 | 168 (−67.9 ps) | 852 | 1257 | 8 | not run | probe-only | deep-routes |
| I2h | `677e427` | probe `l4_a6`: one layer per product stage, adder in six | 100 | 167 (−67.4 ps) | 879 | 1344 | 11 | not run | probe-only | deep-routes |
| I2i | `677e427` | probe `l4c2_a3`: one layer per stage, the product resolved to one row, a one-layer loop | 100 | 191 (−90.7 ps) | 986 | 1512 | 10 | not run | probe-only | deep-routes |
| I2j | `677e427` | probe `l4c2_a3n`: `l4c2_a3` with no reset on the data registers (not expressible in pyCircuit) | 100 | 178 (−78.4 ps) | 899 | 1507 | 10 | not run | probe-only | deep-routes |
| **I2** | `98298e3` | D-0017 (`s3o_a2`): a second cut in every cell's tree, the output adder in two stages; reg → reg wall ~175 ps | 250 (SDC); explored 100, 150, 175, 190 | 250: 211 (+39.0 ps; Fmax 4730.35 MHz). 190: 181.54 (+8.46, closes). 100: 174.67 (−74.67) | 529 (604 at 100 ps) | 708 routed (963 synthesis) | 5 (measured on emitted, mapped, routed) | 8.84 / 2.21 | kept | [D-0017](../ndf/decisions/D-0017.md), runs `status_fir10ghz_d030f42`, `…_clk100ps_d030f42`, `…_clk190ps_d030f42` |
| I3a | `c85e1bd` | probe `s3o_a2` (I2's structure) at the new target | 181 | 182 (−0.9 ps; the pair, from `v2`) | 544 | 708 | 5 | not run | probe-only | [`experiments/deep-routes`](../experiments/deep-routes/README.md) |
| I3b | `c85e1bd` | probe `s3o_a2` | 180 | 182 (−1.8; first product stage) | 546 | 708 | 5 | not run | probe-only | deep-routes |
| I3c | `9365cac` | probe `s3o_a2` | 182 | 177 (+5.2) | 545 | 708 | 5 | not run | probe-only | deep-routes |
| I3d | `9365cac` | probe `s3o_a2` | 185 | 178 (+7.1) | 539 | 708 | 5 | not run | probe-only | deep-routes |
| I3e | `c85e1bd` | probe `s3o_a2e6`: one enable copy per cell, `(* keep *)` | 181 | 177 (+4.5) | 545 | 713 | 5 | not run | probe-only | deep-routes |
| I3f | `9365cac` | probe `s3o_a2e6` | 180 | 190 (−10.2; the `rst` port; reg → reg −0.4) | 550 | 713 | 5 | not run | probe-only | deep-routes |
| I3g | `9365cac` | probe `s3o_a2e6` | 175 | 176 (−1.1) | 555 | 713 | 5 | not run | probe-only | deep-routes |
| I3h | `9365cac` | probe `s3o_a2e6` | 182 | 175 (+6.9) | 544 | 713 | 5 | not run | probe-only | deep-routes |
| I3i | `9365cac` | probe `s3o_a2e6` | 185 | 178 (+6.5) | 539 | 713 | 5 | not run | probe-only | deep-routes |
| I3j | `c85e1bd` | probe `s3o_a2e12`: one copy per cell and pair half | 181 | 177 (+3.6) | 550 | 719 | 5 | not run | probe-only | deep-routes |
| I3k | `9365cac` | probe `s3o_a2e12` | 180 | 179 (+0.7) | 548 | 719 | 5 | not run | probe-only | deep-routes |
| I3l | `9365cac` | probe `s3o_a3e6`: copies + the output adder in three stages | 181 | 176 (+5.3) | 557 | 742 | 6 | not run | probe-only | deep-routes |
| I3m | `9365cac` | probe `s3o_a3e6` | 175 | 173 (+1.5) | 558 | 742 | 6 | not run | probe-only | deep-routes |
| I3n | `c85e1bd` | probe `s4o_a2e12`: copies + the first product stage at one layer (`sched 1,1,2`) | 181 | 188 (−6.6; the output adder) | 665 | 1033 | 6 | not run | probe-only | deep-routes |
| I3o | `c85e1bd` | probe `s4o_a2`: `sched 1,1,2` alone | 181 | 188 (−6.7) | 659 | 1022 | 6 | not run | probe-only | deep-routes |
| I3p | `99abef0` | implementation: each cell's own enable register (`acc_en_reg`, hierarchy kept), I2's adder | 181 | 190.21 (−9.21; adder stage 2) | 549 | 714 | 5 | not run | probe-only (superseded by I3) | `flow.sh --clock-ns 0.1818` |
| I3q | `f694e24` | + the adder's carry as carry-in | 181 / 180 / 182 / 185 / 175 | +1.85 / −2.50 / −0.97 / +1.24 / −6.41 (adder stage 2) | 544 | 714 | 5 | not run | probe-only (superseded by I3) | `flow.sh --clock-ns` |
| I3r | `067c51b` | + the adder's high half carry-selected across the cut | 181 / 180 / 182 / 185 / 175 / 170 | +0.56 / −1.04 / −0.93 / +3.93 / −7.28 / −10.25 (adder stage 1, 9-bit adds) | 548 | 719 | 5 | not run | probe-only (superseded by I3) | `flow.sh --clock-ns` |
| **I3** | `040e4a9` | D-0019: each cell's own enable register + a conditional-sum output adder in three chunks; **target 181.8 ps** (D-0018) | 181.8 (SDC) | **178.12 (+3.68 ps; Fmax 5614.29 MHz), closes** | 551 | 719 routed (974 synthesis) | 5 | 12.6 / 2.29 | kept | [D-0019](../ndf/decisions/D-0019.md), run `status_fir10ghz_a1b88f3`; clock sweep 220 → 150 ps (wall ~175 ps) |
| I4a | `842ade6` | none in the RTL — I3 re-routed under D-0020's port rule: the 20 % I/O delays against a virtual clock with source latency 50–77 ps | 181.8 (SDC) | 197.19 (−15.39 ps on `x_data` → first stage register; reg → reg +5.28, Fmax 5665.05 MHz) | 563 | 719 routed (974 synthesis) | 5 | not run (pnr PARTIAL) | probe-only | [D-0020](../ndf/decisions/D-0020.md), run `status_fir10ghz_49a1fab`; insertion TT 68.43–74.49, FF 52.07–57.15 ps |
| I4b | `9c7fbd4` | implementation: `x_data`/`x_valid` registered once, in the top level; L 5 → 6 | 167 | 194.34 (−27.34; the first product stage, from the one sample register through the broadcast) | 570 | 728 | 6 | not run | probe-only (superseded by I4) | `flow.sh --clock-ns 0.167`, run `status_fir10ghz_clk167ps_122c890` |
| **I4** | `a7d61bf` | D-0021: every cell registers the sample (`sample_reg`, hierarchy kept), `x_valid` registered as `v0`; **L 5 → 6** | 181.8 (SDC); explored 167, 166 | 181.8: 185.81 (−4.01 on `rst`; reg → reg +5.18, Fmax 5661.88 MHz). 167: 176.23 (−9.23). 166: 179.06 (−13.06; adder mid chunk) | 569 (595 at 167) | 768 routed (1023 synthesis) | 6 (measured on emitted, mapped, routed) | not run (pnr PARTIAL) | kept | [D-0021](../ndf/decisions/D-0021.md), runs `status_fir10ghz_91112d2`, `…_clk167ps_91112d2`, `…_clk166ps_91112d2`; insertion TT 67.88–72.42, FF 51.83–55.59 ps |
| **I5** | `380da37` | D-0022: the output adder in four chunks (5/4/4/5), one more 2:1 mux level behind the cut; L = 6 | 166.7 (explored 167, 166; SDC 181.8) | 167: 183.31 (−16.31 on `rst`; reg → reg −10.54). 166: 173.97 (−7.97; first product stage) | 595 (591 at 166) | 771 routed (1026 synthesis) | 6 | not run (pnr PARTIAL) | kept | [D-0022](../ndf/decisions/D-0022.md), runs `status_fir10ghz_clk167ps_4d1423d`, `…_clk166ps_4d1423d`; insertion TT 67.52–76.10, FF 50.95–58.26 ps |
| **I6** | `cef58fc` | D-0023: radix-4 Booth rows over a coefficient held encoded (12 bits a cell), five rows and one 3:2 layer in the first stage; L = 6 | 166.7 (explored 167, 166; SDC 181.8) | 167: 183.27 (−16.27 on `rst`; reg → reg +2.92). 166: 190.27 (−24.27 on `rst`; **reg → reg +0.72**) | 548 (547 at 166) | 759 routed (1050 synthesis) | 6 | not run (pnr PARTIAL) | kept | [D-0023](../ndf/decisions/D-0023.md), runs `status_fir10ghz_clk167ps_cfe82e9`, `…_clk166ps_cfe82e9`; insertion TT 68.79–75.18, FF 52.46–57.33 ps |
| I7a | `79a1521` | probe: `set_max_fanout 10` in the SDC | 166 / 167 | 166: 167.35 (−1.35, `rst`; pair −0.19). 167: 170.58 (−3.58, `rst`) | 557 / 558 | 759 | 6 | not run | probe-only | `flow.sh --clock-ns … --from pnr` |
| I7b | `e4061ce` | probe: `set_max_fanout 16` + `set_max_transition 40` | 166 / 167 | 166: 167.30 (−1.30, the pair; `rst` +0.35). 167: 175.11 (−8.11, the pair; `rst` +1.10) | 593 / 591 | 759 | 6 | not run | probe-only | `flow.sh --clock-ns … --from pnr` |
| **I7** | `0799a16` | D-0024: `set_max_fanout 16` design-wide, so `repair_design` builds the reset tree | 166.7 (explored 166, 167) | 166: 168.74 (−2.74 on `rst`; pair +0.43). 167: **165.19 (+1.81), closes** | 550 | 759 routed (1050 synthesis) | 6 | not run (pnr PARTIAL at 166) | kept | [D-0024](../ndf/decisions/D-0024.md), runs `status_fir10ghz_clk166ps_18d35f8`, `…_clk167ps_18d35f8`; insertion TT 66.96–73.19, FF 51.35–56.06 ps |
| I8a | `d24f00a` | probe: I7 with 166.7 ps stated in the clause, the SDC and `clock-ns` | 166.7 (SDC) | 170.80 (−4.10 on `rst`; reg → reg +2.99, Fmax 6108.32 MHz) | 551 | 759 | 6 | not run | probe-only | run `status_fir10ghz_ae05a87` (full flow; `pnr` PARTIAL) |
| I8b | `7f57793` | probe: `set_max_fanout 12` | 166.7 (SDC) | 168.09 (−1.39, `rst`; `c_shift` −0.80; pair +5.59) | 553 | 759 | 6 | not run | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 |
| I8c | `b50142f` | probe: `set_max_fanout 20` | 166.7 (SDC) | 169.59 (−2.89, `rst`; pair +5.51) | 549 | 759 | 6 | not run | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 |
| I8d | `275cf8b` | probe: fan-out 16 + `SETUP_SLACK_MARGIN 10` | 166.7 (SDC) | 162.67 (+4.03; `rst` +5.87) — but 35 fan-out violations, every one a clock-tree leaf, so `pnr` PARTIAL | 556 | 759 | 6 | not run | probe-only | also as a full flow at `41dd74c` |
| I8e | `772d4fd` | probe: margin 10, no fan-out limit | 166.7 (SDC) | 168.51 (−1.81, the pair; `rst` +4.90) | 555 | 759 | 6 | not run | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 |
| I8f | `9fd527c` | probe: margin 10, `set_max_fanout 32` | 166.7 (SDC) | 167.72 (−1.02, the pair; `rst` +5.51) | 559 | 759 | 6 | not run | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7 |
| I8g | `44354f0` | probe: margin 10, no fan-out limit, `ADDER_MAP_FILE` empty (no `FAx1`) | 166.7 (SDC) | 169.39 (−2.69, `rst`; **the pair +16.52**) | 608 | 759 | 6 | not run | probe-only | `flow.sh --from pnr --to pnr`, the SDC at 166.7; second PDK: [`experiments/second-pdk`](../experiments/second-pdk/README.md), 2026-12-11 — on today's RTL ASAP7 −11.7 ps (9 %), nangate45 −54.5 ps (17 %), sign held, within that platform's floor; 2026-12-14, Firn (ASAP7's twin) reg → reg −3.8 ps (3 %), within its 22.5 ps floor, area −3.4 % |
| **I8** | `6a30642` | D-0025: `SETUP_SLACK_MARGIN 10`, `set_max_fanout 32`, no full-adder cells; **target 166.7 ps** (clause, SDC, `clock-ns`) | 166.7 (SDC) | **164.12 (+2.58 ps on `rst`), closes**; reg → reg +10.66, Fmax 6408.42 MHz | 597 | 759 routed (1050 synthesis) | 6 | 15.3 / 2.55 | kept | [D-0025](../ndf/decisions/D-0025.md), runs `status_fir10ghz_a864385`, `…_6c1b4ff` (power); insertion TT 68.55–74.12, FF 52.23–56.82 ps; clock sweep 190 → 145 ps at `6a30642` (wall ~157–159 ps); the no-full-adder part re-run on two more PDKs (nangate45, Firn): [`experiments/second-pdk`](../experiments/second-pdk/README.md) |
| I9a | `b3a6738` | probe: I8 with the `rst` port a two-cycle path (D-0026, IO-RST-001: `set_multicycle_path -setup 2` / `-hold 1` from `rst`) | 166.7 (SDC); explored 153, 154 | 166.7: 155.79 (+10.91, the first product stage; `rst` +89.50). 153: 156.33 (−3.33). 154: 155.73 (−1.73) | 591 (608 / 609 at 153 / 154) | 759 routed (1050 synthesis) | 6 | not run | probe-only | [D-0026](../ndf/decisions/D-0026.md), runs `status_fir10ghz_e15c17c`, `…_clk153ps_e15c17c`, `…_clk154ps_e15c17c`; insertion TT 63.40–73.60, FF 51.59–60.39 ps |
| I10a | `d57ee14` | probe: the first product stage's 3:2 sum takes the rows' signs as one parity held with the coefficient (15 bits a cell) | 153 | 146.84 (+6.16, the `c_shift` port; reg → reg +8.34, the output adder stage 1; first product stage +9.58) | 613 | 777 routed (1068 synthesis) | 6 | not run | probe-only (taken as I10) | `flow.sh --clock-ns 0.153 --from pnr --to pnr`, run `status_fir10ghz_clk153ps_6ec49f1`; insertion TT 64.35–74.15, FF 52.24–60.60 ps |
| I10b | `d57ee14` | probe: the same | 154 | 146.75 (+7.25, the second stage; first product stage +8.72) | 612 | 777 routed (1068 synthesis) | 6 | not run | probe-only (taken as I10) | `flow.sh --clock-ns 0.154 --from pnr --to pnr`, run `status_fir10ghz_clk154ps_6ec49f1`; insertion TT 63.80–75.72, FF 52.04–61.98 ps |
| **I10** | `fc103b9` | D-0027: the first product stage's signs as one held parity; **target 153.8 ps** (clause, SDC, `clock-ns`), the `rst` port a two-cycle path (D-0026) | 153.8 (SDC) | **144.28 (+9.52 ps, the first product stage), closes**; Fmax 6931.11 MHz | 612 | 777 routed (1068 synthesis) | 6 | 16.7 / 2.57 | kept | [D-0027](../ndf/decisions/D-0027.md), run `status_fir10ghz_5660b45`; insertion TT 62.99–73.82, FF 51.38–60.67 ps; clock sweep 175 → 138 ps at `b1c6e7b` (measured on its branch; wall ~145–147 ps) |
| I11a | `92b056e` | probe: D-0028 — the accumulator pairs, each cell's sample and stage registers, the output adder's and the output register without reset (pyCircuit `no_reset`); coefficients and the valid pipeline keep theirs | 153.8 (SDC) | 142.59 (+11.21, the `c_shift` port → a coefficient register; reg → reg Fmax 7067.98 MHz) | 553 | 777 routed (1068 synthesis) | 6 | not run | probe-only (taken as I11) | run `status_fir10ghz_63e87cd_dirty5637a8cf1781` (`--to pnr`) |
| I11b | `92b056e` | probe: the same | 145 | 137.84 (+7.16, `c_shift` → a coefficient register; reg → reg Fmax 7347.96 MHz) | 561 | 777 | 6 | not run | probe-only | `flow.sh --clock-ns 0.145 --from pnr --to pnr` |
| I11c | `92b056e` | probe: the same | 140 | 136.71 (+3.29, cell 0's pair → the output adder's first stage; Fmax 7314.95 MHz) | 569 | 777 | 6 | not run | probe-only | `flow.sh --clock-ns 0.140 --from pnr --to pnr` |
| I11d | `92b056e` | probe: the same | 135 | 135.49 (−0.49, one endpoint: cell 0's pair → the output adder's first stage; Fmax 7380.79 MHz) | 582 | 777 | 6 | not run | probe-only | `flow.sh --clock-ns 0.135 --from pnr --to pnr` |
| I11e | `92b056e` | probe: the same | 130 | 133.75 (−3.75, 28 endpoints: a coefficient register → the first product stage; Fmax 7476.56 MHz) | 587 | 777 | 6 | not run | probe-only | `flow.sh --clock-ns 0.130 --from pnr --to pnr` |
| **I11** | `1492d380` | D-0028: the accumulator pairs, each cell's sample and stage registers, the output adder's and the output register without reset (pyCircuit `1afc298a`, `no_reset`); the first `TAPS - 1` results after a reset undefined, a drain for a zero-padded start; target unchanged | 153.8 (SDC) | **142.59 (+11.21 ps, the `c_shift` port), closes**; reg → reg Fmax 7067.98 MHz | 553 | 773 routed (1068 synthesis) | 6 | 14.6 / 2.25 | kept | [D-0028](../ndf/decisions/D-0028.md), runs `status_fir10ghz_de960d4_moved_clean_3e9378df1417` (renamed: the surface map moved under it, the RTL did not) and `status_fir10ghz_4a2cb9f` (`--reuse`, `params`/`unit`/`impl-gate` green); sweep I11b–I11e: closes 145 / 140, wall ~134–136 ps |
| **I12** | `e2ee59a7` | D-0029: the coefficient registers without reset too, every stimulus loads a set (zeros for the zero filter) after a reset; **target 140 ps** (clause, SDC, `clock-ns`), the user's | 140 (SDC) | **134.16 (+5.84 ps, cell 1's second stage → its sum register), closes**; reg → reg Fmax 7453.79 MHz | 564 | 773 routed (1068 synthesis) | 6 | 16.7 / 2.34 | kept | [D-0029](../ndf/decisions/D-0029.md), run `status_fir10ghz_7ba89ed_moved_313b4a0d0a68_756c74611879` (renamed: the clauses moved under it, the RTL did not) and its `--reuse` at the commit; insertion TT 64.66–73.99 ps |
| I13a | `a70fb93` | probe: none — I12's netlist re-routed asked for less | 138 | +0.005 ns in `pnr.txt` (reg → reg Fmax 7516.67 MHz) | 568 | 773 | 6 | not run | probe-only | `flow.sh --clock-ns 0.138 --from pnr --to pnr` |
| I13b | `a70fb93` | probe: the same | 136 | −0.000 ns in `pnr.txt` (under 0.5 ps), one endpoint; Fmax 7333.15 MHz | 571 | 773 | 6 | not run | probe-only | `flow.sh --clock-ns 0.136 --from pnr --to pnr` |
| I13c | `a70fb93` | probe: the same | 134, 132, 130 | −0.001, −0.002, −0.003 ns (1, 5, 18 endpoints) | 577, 581, 586 | 773 | 6 | not run | probe-only | `flow.sh --clock-ns 0.134 / 0.132 / 0.130 --from pnr --to pnr` |
| **I13** | `824375c` | D-0030: no RTL change; **target 140 → 137 ps** (clause, SDC, `clock-ns`), the fastest that closes, the user's ask | 137 (SDC) | **135.07 (+1.93 ps, cell 4's first product stage), closes**; reg → reg Fmax 7403.54 MHz | 569 | 773 routed (1068 synthesis) | 6 | 16.8 / 2.30 | kept | [D-0030](../ndf/decisions/D-0030.md), run `status_fir10ghz_b0301f1_dirty1242bc6454bb` in worktree `todo-145`, then the whole flow on main |
| I14a | `f46ff8ed` | probe: the chain retimed one cycle a cell, the sample and the enable travelling down it, the accumulate 4:2 cut over two stages; L 6 → 12 | 125 | 131.6 (−7 ps; Fmax 7599.58 MHz); binds the first product stage −6.59, the pair's enable net −4.48, the output adder −4.18 | 681 | not recorded | 12 | not run | probe-only | `flow.sh --clock-ns 0.125 --from synth --to pnr` |
| I14b | `52766c4d` | probe: and one 3:2 layer a stage (Booth rows, then 5 → 4 → 3 → 2), two pair enables a cell, the adder in six chunks over three stages; L = 15 | 115 | 127.75 (−12.75 ps, the adder's first select stage); Fmax 7827.73 MHz | 818 | not recorded | 15 | not run | probe-only | `flow.sh --clock-ns 0.115 --from synth --to pnr` |
| I14c | `52766c4d` | probe: and the adder over four stages; L = 16 | 115 | 116.97 (−3 ps; the `y_data` port −2.51, the pair −1.97); Fmax 8549.39 MHz | 826 | not recorded | 16 | not run | probe-only | the same |
| I14d | `a383bb47` | probe: and four pair enables a cell, the output's sign in three kept copies | 115 | 116.08 (−1.08 ps, one endpoint, a Booth row); Fmax 8614.57 MHz | 824 | not recorded | 16 | not run | probe-only | the same |
| I14e | `a383bb47` | probe: the same, swept | 118, 116, 113, 112, 111, 110 | +0.002, +0.002, +0.001, −0.002, −0.004, −0.001 ns (0, 0, 0, 7, 5, 5 endpoints) | 813, 819, 833, 834, 832, 840 | not recorded | 16 | not run | probe-only | `flow.sh --clock-ns 0.<p> --from synth --to pnr` |
| **I14** | `bc0b691e` | D-0031: **the chain retimed one cycle a cell** (no broadcast; the sample and the enable travel down it; the accumulate 4:2 cut over two stages), **one 3:2 layer a stage**, four pair enables a cell, the output's sign in three kept copies, the output adder in six chunks over four stages; **L 6 → 16**; a coefficient load waits five cycles after the last sample (IO-COEF-003); **target 137 → 113 ps** | 113 (SDC) | **112.34 (+0.66 ps, a Booth row register), closes**; reg → reg Fmax 8901.54 MHz | 833 | 1528 routed (2341 synthesis) | 16 | 35.1 / 3.97 | kept | [D-0031](../ndf/decisions/D-0031.md), the whole flow at 113 ps in worktree `todo-146` |
| **I15** | `0c8a99ac` | D-0032: I14's design in pyCircuit 6 (#159b; −2.72 ps on `c_shift` → coefficient enable, 25 settings at margin 10 failing), with `c_in` and `c_shift` registered at the boundary, `c_shift` once a cell (+14 flip-flops); placement density 0.60 → 0.85 (probes 0.60–0.80 at −0.8 to −4.5 ps) | 113 (SDC) | **112.14 (+0.86 ps, a Booth row register), closes**; reg → reg Fmax 8917.12 MHz | 861 | 1542 routed (2355 synthesis) | 16 | 34.4 / 3.89 | kept | [D-0032](../ndf/decisions/D-0032.md), run `status_fir10ghz_506a3ef`; lec 16/16, conformance 19 497 077 compared, 100 % |
| I15r | `c7749ba3` | re-judged, not re-designed: a closure must clear the measured noise floor at TT, the corner that decides ([HAR-NOISE-006](../../../docs/ndf-harness/20-behavior/noise.md), [D-0050](../../../docs/ndf-harness/decisions/D-0050.md)), with the slow corner (SS) reported beside it | 113, 117, 119 | +0.001, +0.003 ns: **inside the ±0.005 ns floor, not closures**; **+0.007 ns at 119 ps (8.40 GHz), closes outside it** (Fmax 8920.37 MHz); SS, reported: −0.047, −0.043, −0.043 ns | 861, 846, 837 | not recorded | 16 | not run | 113 ps inside noise; closes outside it at 119 ps; static IR drop VDD 5.11, 4.78, 5.40 % against CON-IR-001's 5 % (problem P-0023) | `scripts/flow.sh --design fir10ghz --from pnr --relax-clock` on main at `c7749ba3`; floor ±0.005 ns over 4 permutations at `408c495f` ([noise.yaml](../noise.yaml)) |
| I15g | `d591eaef` | [D-0035](../ndf/decisions/D-0035.md): the power grid's M5/M6 straps at a 3.6 µm pitch instead of the platform's 5.4 µm, for CON-IR-001's 5 % static IR drop (problem P-0023); swept in [`experiments/pdn-straps`](../experiments/pdn-straps/README.md) | 113, 118 | +0.000 ns: **inside the ±0.005 ns floor**; **+0.007 ns at 118 ps (8.47 GHz), closes outside it** (Fmax 8991.71 MHz); SS, reported: −0.047, −0.043 ns | 861, 836 | not recorded | 16 | not run | kept; 113 ps inside noise, closes outside it at 118 ps; static IR drop VDD 2.93, 3.00 % (5.11 % at 113 ps on the platform's grid) | `scripts/flow.sh --design fir10ghz --from pnr --relax-clock` on main at `d591eaef` |

## The curves

The steps along the x-axis are the log's numbered rows, in order; the shaded band is
the fast-corner era (F1–F6), and the vertical rule is the fork. Filled marks are
kept steps; hollow marks are probes, instruments and the one reproduction (F14).
Sweeps (F6, F8, F10, F12) have no single target and appear only by their wall. A step
with no mark in a panel is one whose log cell gives no number (unmeasured, not
recorded, or an instrument that changed no design).

![Period per step: target, achieved, wall (log scale)](figures/period.svg)

The period panel shows **target against achieved**: the orange dash is the period the
step's constraint asked for, the blue circle the period it reached there, the aqua
diamond the fastest any target reached (the wall, where a record states one; F10's
bar is the carry-save route's ~351–357). The dashed lines are the four goals the
history set: 250 ps (4 GHz, `fir`'s), 181.8 ps (5.5 GHz), 166.7 ps (6 GHz, this
design's since TODO #133), and the original 100 ps (10 GHz) that I1 measured and
D-0018 withdrew. I4's circle is its SDC's 181.8 ps; I5–I7's are their 166 ps points,
the bracket below 166.7 that `--clock-ns` can state (I7 closes at 167). I2's circle is its
committed 250 ps SDC (211 ps reached); the same structure closed 190 ps (181.54) and
reached 174.67 ps when asked for 100 ps.

![Area, flip-flops, latency and energy per sample, per step](figures/cost.svg)

The values plotted, as the log writes them (the table view of both figures):

| step | commit | verdict | corner | target ps | achieved ps | closes | wall ps | area µm² | flops | L | power mW | energy pJ | Δ vs the step before |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| F1 | `33bd277` | probe | FF | 2000 | — | yes | — | 477 | 241 | 1 | — | — | — |
| F2 | `c1aa0ca` | probe | FF | 500 | 739 | no | — | — | 241 | 1 | — | — | — |
| F3 | `c1aa0ca` | kept | FF | 500 | 485 | yes | — | 348 | 153 | 1 | 2.42 | 1.21 | — |
| F4 | `c1aa0ca` | instrument | FF | 500 | — | — | — | — | — | — | — | — | — |
| F5 | `4c4e818` | instrument | FF | 500 | — | — | — | — | — | — | — | — | — |
| F6 | `4c4e818` | probe | FF | sweep | — | — | 436 | — | — | — | — | — | — |
| F7 | `45d7403` | instrument | TT | 500 | 563 | no | — | 379 | 153 | 1 | — | — | +78 ps, +31 µm² |
| F8 | `b7d7fcc` | probe | TT | sweep | — | — | ~551 | — | — | — | — | — | — |
| F9 | `b7d7fcc` | kept | TT | 600 | 585 | yes | — | 358 | 153 | 1 | 2.12 | 1.27 | +22 ps, −21 µm² |
| F10 | `9604aed` | probe | TT | sweep | — | — | ~351–357 | — | — | — | — | — | — |
| F11 | `2b5ff53` | kept | TT | 400 | 384 | yes | ~350 | 327 | 248 | 1 | 2.94 | 1.18 | −201 ps, −31 µm² |
| F12 | `64a2362` | probe | TT | sweep | — | — | ~204 | — | — | — | — | — | — |
| F13 | `1d7e6da` | kept | TT | 250 | 240 | yes | ~208 | 454 | 510 | 3 | 7.03 | 1.76 | −144 ps, +127 µm² |
| F14 | `c7719da` | reproduction | TT | 250 | — | — | — | 454 | — | 3 | 7.03 | — | — |
| I0 | `1b4b560` | kept | TT | 250 | 240.34 | yes | — | 454 | 510 | 3 | 7.03 | 1.76 | +0.34 ps (within noise), ±0 µm² (within noise) |
| I1 | `31905e9` | probe | TT | 100 | 204.70 | no | — | 534 | 510 | 3 | — | — | −35.64 ps, +80 µm² |
| I2 | `98298e3` | kept | TT | 250 | 211 | yes | ~175 | 529 | 708 | 5 | 8.84 | 2.21 | +6.3 ps, −5 µm² |
| I3 | `040e4a9` | kept | TT | 181.8 | 178.12 | yes | ~175 | 551 | 719 | 5 | 12.6 | 2.29 | −32.88 ps, +22 µm² |
| I4 | `a7d61bf` | kept | TT | 181.8 | 185.81 | no | — | 569 | 768 | 6 | — | — | +7.69 ps, +18 µm² |
| I5 | `380da37` | kept | TT | 166.7 | 173.97 | no | — | 595 | 771 | 6 | — | — | −11.84 ps, +26 µm² |
| I6 | `cef58fc` | kept | TT | 166.7 | 190.27 | no | — | 548 | 759 | 6 | — | — | +16.3 ps, −47 µm² |
| I7 | `0799a16` | kept | TT | 166.7 | 168.74 | no | — | 550 | 759 | 6 | — | — | −21.53 ps, +2 µm² (within noise) |
| I8 | `6a30642` | kept | TT | 166.7 | 164.12 | yes | ~157–159 | 597 | 759 | 6 | 15.3 | 2.55 | −4.62 ps (within noise), +47 µm² |
| I10 | `fc103b9` | kept | TT | 153.8 | 144.28 | yes | ~145–147 | 612 | 777 | 6 | 16.7 | 2.57 | −19.84 ps, +15 µm² |
| I11 | `1492d380` | kept | TT | 153.8 | 142.59 | yes | ~134–136 | 553 | 773 | 6 | 14.6 | 2.25 | −1.69 ps (within noise), −59 µm² |
| I12 | `e2ee59a7` | kept | TT | 140 | 134.16 | yes | — | 564 | 773 | 6 | 16.7 | 2.34 | −8.43 ps, +11 µm² |
| I13 | `824375c` | kept | TT | 137 | 135.07 | yes | — | 569 | 773 | 6 | 16.8 | 2.30 | +0.91 ps (within noise), +5 µm² |
| I14 | `bc0b691e` | kept | TT | 113 | 112.34 | yes | — | 833 | 1528 | 16 | 35.1 | 3.97 | −22.73 ps, +264 µm² |
| I15 | `0c8a99ac` | kept | TT | 113 | 112.14 | yes | — | 861 | 1542 | 16 | 34.4 | 3.89 | −0.2 ps (within noise), +28 µm² |

The last column is each step's change against the step before it, marked *within noise* where it is no larger than this design's measured floor: ±5 ps of setup slack and ±4 µm² of routed area, the spread over 4 name permutations of identical logic at `408c495f` (2026-12-15, [`noise.yaml`](../noise.yaml)). The floor was measured on the RTL of that commit; for the earlier structures it stands for the same tools' motion, not a measurement of theirs, and a spread of a few samples is a lower bound on the noise.

### Throughput against area

The block accepts a sample and delivers a result in every cycle
([FIR-RATE-001](../ndf/20-behavior/filter.md)), so a step that closes its target
runs at one sample per target period: throughput is 1 / target. This is the one
figure here that divides a log cell rather than quoting it. Only the steps that
closed their target at TT are on it — a step that missed has no rate it is known
to run at, and the FF-era steps (F1–F6) were measured at the wrong corner. Circles are
kept steps, joined in the order they were taken (F14, the reproduction, sits on
F13 and I0 and its cell states no target result, so it is not drawn). The dashed lines are constant throughput per area: a
step that moves up and to the right along one of them bought its speed at the
same price per sample, and one that crosses them upward bought it cheaply.

![Throughput (one sample per cycle) against area, every step that closed its target at TT](figures/throughput.svg)

| step | commit | verdict | target ps | throughput GS/s | area µm² | GS/s per 10³ µm² | L | energy pJ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F9 | `b7d7fcc` | kept | 600 | 1.67 | 358 | 4.66 | 1 | 1.27 |
| F11 | `2b5ff53` | kept | 400 | 2.50 | 327 | 7.65 | 1 | 1.18 |
| F13 | `1d7e6da` | kept | 250 | 4.00 | 454 | 8.81 | 3 | 1.76 |
| I0 | `1b4b560` | kept | 250 | 4.00 | 454 | 8.81 | 3 | 1.76 |
| I2 | `98298e3` | kept | 250 | 4.00 | 529 | 7.56 | 5 | 2.21 |
| I3 | `040e4a9` | kept | 181.8 | 5.50 | 551 | 9.98 | 5 | 2.29 |
| I8 | `6a30642` | kept | 166.7 | 6.00 | 597 | 10.05 | 6 | 2.55 |
| I10 | `fc103b9` | kept | 153.8 | 6.50 | 612 | 10.62 | 6 | 2.57 |
| I11 | `1492d380` | kept | 153.8 | 6.50 | 553 | 11.76 | 6 | 2.25 |
| I12 | `e2ee59a7` | kept | 140 | 7.14 | 564 | 12.66 | 6 | 2.34 |
| I13 | `824375c` | kept | 137 | 7.30 | 569 | 12.83 | 6 | 2.30 |
| I14 | `bc0b691e` | kept | 113 | 8.85 | 833 | 10.62 | 16 | 3.97 |
| I15 | `0c8a99ac` | kept | 113 | 8.85 | 861 | 10.28 | 16 | 3.89 |

`fir`'s carry-save step (F9 → F11) was faster *and* smaller. Its pipeline cut (F13)
bought rate with area, and at a better rate per area. From there `fir10ghz` nearly
doubled the rate for about a quarter more area, and every kept step but I2 raised
the rate per area. I11 is the only step that moved straight left: the same rate,
for less area (the data registers without reset).

## The kept steps: what bound, what changed, what bound after

**F3 (`c1aa0ca`) — 500 ps, SLVT and tapered accumulators ([D-0009](../../fir/ndf/decisions/D-0009.md)).**
*Before:* F1's critical path was "accumulator-to-accumulator inside one cell", and the
uniform RVT structure asked for 500 ps reached 739 ps (F2). *Change:* the faster,
leakier threshold flavour (SLVT) and accumulators only as wide as each tap's sum can
grow (18, 18, 18, 17, 17, 16 bits instead of 32): a shorter carry chain per cell, no
behaviour change. *After:* 485 ps (+15 ps), 348 µm², 1.21 pJ per sample — every
layout figure at FF. Its critical path was not recorded. F7 re-read it at TT:
−63 ps, 563 ps.

**F7 (`45d7403`) — the fast-corner finding ([D-0012](../../fir/ndf/decisions/D-0012.md)), an instrument.**
*Before:* the platform's default corner was FF, so no layout had been timed at TT.
*Change:* P&R setup at TT, hold at FF; no design change. *After:* the same netlist
missed 500 ps by 63 ps, and the TT clock sweep (F8) put the wall at ~551 ps: "a 150 ps
range of requests producing an 11 ps range of results".

**F9 (`b7d7fcc`) — 600 ps ([D-0013](../../fir/ndf/decisions/D-0013.md)).** *Before:* the wall at
~551 ps, set by the structure, not the constraint. *Change:* the target, relaxed to
what the structure reaches, by the user's decision; no design change. *After:* 585 ps
(+15 ps), 358 µm², 1.27 pJ. The binding path, read in F10: `x_data[2]` → cell 1's
accumulator, through the input delay (120 ps), the broadcast, the partial-product AND
(17 ps), the multiplier's adder array (215 ps), its final ripple adder (113 ps) and the
accumulate ripple adder (138 ps) — two carry-propagate adders in series, 251 ps, 40 %
of the period.

**F11 (`2b5ff53`) — carry-save accumulators, 400 ps ([D-0014](../../fir/ndf/decisions/D-0014.md)).**
*Before:* those two ripple adders in every cell. *Change:* each cell keeps its running
sum unresolved, as a (sum, carry) pair, built bit by bit from Baugh-Wooley partial
products and 3:2 compressors; one carry-propagate adder at the block's output resolves
it, so no cell carries a full adder chain any more. *After:* 384 ps (+16 ps), 327 µm²
— smaller than F9 — 1.18 pJ, `lec` proven for the first time; the binding path moved
to the output: cell 0's carry register → the output adder → `y_data[28]`. Wall ~350 ps.

**F13 (`1d7e6da`) — one tree cut and an output register, L = 3, 250 ps ([D-0015](../../fir/ndf/decisions/D-0015.md)).**
*Before:* at 250 ps the carry-save structure bound on cell 0's pair → output adder →
`y_data` port (333 ps, F12's `cs`), and the uncut tree from a register was 322 ps
(`o`). *Change:* the first latency spent: a register cut in the middle of every cell's
compressor tree and a register after the output adder, L 1 → 3 (pipeline-routes' `s2o`,
chosen by the user). *After:* 240 ps (+10 ps), 454 µm², 510 routed flip-flops,
1.76 pJ; the output adder binds, cell 0's sum register → output register, 307 ps
against 316 ps. Wall ~208 ps.

**I0 (`1b4b560`) — the fork ([D-0016](../ndf/decisions/D-0016.md)).** *Change:* none; a copy of
`fir` under a new name, measured before anything moves. *After:* +9.66 ps at 250 ps,
Fmax 4160.69 MHz, 454 µm², 7.03 mW / 1.76 pJ — F13 reproduced exactly. Its critical
path is the one the 10 GHz attempt started from: of 250 ps, the flip-flop ~45 ps
(37.7 clk-to-q + 7.2 setup), the clock tree ~1 ps net, the logic ~194 ps — a weak
half-adder at fan-out 7 (69.93 ps), the output adder's carry chain (81.27 ps), the
synchronous reset's AND (12.48 ps).

**I2 (`98298e3`) — a second tree cut and a two-stage output adder, L = 5 ([D-0017](../ndf/decisions/D-0017.md)).**
*Before (I1, at 100 ps):* the output adder (−104.70 ps) and the accumulate stage
(−103.07 ps) bound within 2 ps of each other, so "cutting only the adder would move
the wall by ~2 ps" — which probe I2b then measured. *Change:* every cell's tree cut a
second time, so each stage holds two 3:2 layers and the pair's loop is a 4:2; the output
adder split at half its width over two cycles. L 3 → 5, chosen over the other probes
by the log's rule (wall moved per cycle and per µm²: 34 ps for two cycles and 73 µm²).
*After:* the register-to-register wall from 204.70 to **174.67 ps**; 190 ps closes on
every path, ports included (+8.46 ps), at 529 µm², 708 routed flip-flops, 2.21 pJ.
Balanced at 100 ps: the first product stage −74.67, the output register −71.49, the
accumulate stage −67.56, the adder's first stage −66.62.

**I3 (`040e4a9`) — each cell's own enable register and a conditional-sum output adder ([D-0019](../ndf/decisions/D-0019.md)).**
*Before:* at the new target I2's structure missed 181 ps by 0.9 ps on the pair, from
the one `v2` register that enabled all 199 accumulator muxes (asked for 175 ps it had
reached 212.92: `v2` → one BUFx24 at fan-out 89). *Change:* (1) every cell registers
its own copy of the enable, in a module of its own so synthesis cannot merge six
identical flops back into one; (2) the output adder's carry enters as carry-in, not as
a third operand; (3) the output adder becomes a conditional-sum adder in three 6-bit
chunks, cut between its levels — the first cycle adds the low chunk and both carry
cases of the other two side by side, the second only selects. No latency: L = 5.
*After:* **+3.68 ps at 181.8 ps**, 551 µm², 719 routed flip-flops, 12.6 mW =
2.29 pJ; the accumulate stage (+3.68), the first product stage (+4.03), the adder's
first stage (+4.99) and `y_data` (+6.43) bind together. Wall ~175 ps.

**I4 (`a7d61bf`) — every cell registers the sample, L = 6 ([D-0021](../ndf/decisions/D-0021.md)).**
*Before (I4a, I3 under D-0020's port rule at 181.8 ps):* the outputs had gained the
insertion (`y_data` +6.43 → +43.43 ps) and the inputs lost it: `x_data` through the
broadcast, a `NAND2` and two 3:2 layers missed by 15.39 ps. *Change:* the sample
registered at the boundary — in every cell, in a kept `sample_reg` module, since one
register for all six cells moved the miss onto the broadcast from that register
(I4b) — and `x_valid` as the valid pipeline's new first bit; `c_in` and `c_shift`
stay direct, since the product reads the coefficient a cycle after acceptance and
IO-COEF-003 forbids the one shift that cycle could see. L 5 → 6. *After:* at 181.8 ps
every register-to-register path closes (+5.18) and `x_data` has +81.44 ps; the `rst`
port misses by 4.01. At 166 ps 179.06 ps reached, the output adder's mid chunk first
(−13.06).

**I5 (`380da37`) — the output adder in four chunks ([D-0022](../ndf/decisions/D-0022.md)).**
*Before:* the mid chunk's 7-bit `+1` add bound at 166 ps, with 21–23 ps to spare
behind the cut. *Change:* four chunks (5/4/4/5, the odd bits at the ends so the
carry-out chunks are narrow), a third 2:1 mux level behind the cut; no cycle.
*After:* the adder's first stage +10.07 at 166 ps; the wall did not follow — the
first product stage binds at −7.97, 173.97 ps reached.

**I6 (`cef58fc`) — radix-4 Booth over a coefficient held encoded ([D-0023](../ndf/decisions/D-0023.md)).**
*Before:* the first product stage, a partial-product gate and two 3:2 layers behind
the sample register. *Change:* each coefficient Booth-encoded once at `c_in` and
shifted encoded (12 bits a cell); five product rows where Baugh-Wooley has nine, so
one 3:2 layer leaves the stage register's four. Checked against `c * x` for all
65 536 int8 pairs before the RTL. No cycle, 24 more flip-flops. *After:* **every
register-to-register path closes at 166 ps** (+0.72, the pair) and the area falls to
548 µm²; the block fails only on the `rst` port (−24.27 ps).

**I7 (`0799a16`) — a fan-out limit builds the reset tree ([D-0024](../ndf/decisions/D-0024.md)).**
*Before:* `rst` drove ~1050 reset gates from one `BUFx24` at fan-out 66, and the last
gate took 93.58 ps on that slew. *Change:* `set_max_fanout 16` in the SDC, a design
rule and no timing number. *After:* `rst` −24.27 → −2.74 ps at 166; **167 ps closes
on every path** (+1.81).

**I8 (`6a30642`) — 166.7 ps closes ([D-0025](../ndf/decisions/D-0025.md)).** *Before:* stated in
the SDC itself, 166.7 ps missed by 4.10 ps on `rst` (I8a), the pair within a few
picoseconds behind it, each moving 3–5 ps from route to route. *Change:* knobs, the
structure having stopped moving: ORFS's repair aims at +10 ps
(`SETUP_SLACK_MARGIN`), the fan-out limit at 32 (16 flagged the clock tree's leaves,
which CTS builds at 18–26 sinks), and no `FAx1` cells — the 3:2 layers mapped by ABC
(the pair gains ~18 ps). And the target moves: `CON-TIME-001`, the SDC and
`clock-ns` at 166.7 ps. *After:* **+2.58 ps at 166.7 ps**, 597 µm², 15.3 mW =
2.55 pJ; register to register +10.66. Wall ~157–159 ps.

**I9a (`b3a6738`) — the `rst` port as a two-cycle path ([D-0026](../ndf/decisions/D-0026.md),
probe).** *Before:* at 166.7 ps the `rst` port bound (+2.58), and below it nothing
could cut it. *Change:* the user's reading of the reset, *"rst times can be longer"*:
`IO-RST-001` states a protocol on the environment (`rst` held at least 2 cycles,
`x_valid` and `c_shift` low for 2 cycles after it), and the SDC times the port as
`set_multicycle_path -setup 2` / `-hold 1`; N = 2 from I8's tree, 62.22–116.90 ps from
the port to a reset gate at TT. No RTL moved; the tests release reset under the
protocol, and a reset-skew harness gives every register bit its own delay. *After:*
`rst` +2.58 → +89.50 ps; the first product stage binds, 153 ps −3.33, 154 ps −1.73.

**I10 (`fc103b9`) — 153.8 ps closes ([D-0027](../ndf/decisions/D-0027.md)).** *Before:* the first
product stage, three XOR levels behind a Booth digit's select — its sign's
inversion and the 3:2 sum's two. *Change:* the sum takes the rows' signs as one
parity, computed once where the coefficient is encoded and held with it (15 bits a
cell, 18 flip-flops in all), two XOR levels behind the select; the four registered
rows are bit for bit those before. And the target moves: `CON-TIME-001`, the SDC and
`clock-ns` at 153.8 ps. *After:* the first product stage −3.33 → +9.58 ps at 153;
**+9.52 ps at 153.8 ps**, 612 µm², 16.7 mW = 2.57 pJ. Wall ~145–147 ps.

## The negative results and the probes

A step that did not help stays in the log with its numbers; these are the ones that
shaped the next decision.

- **Neither lever alone (F2, `c1aa0ca`).** SLVT and tapering were worth 1.54× and 1.53× pre-layout
  (0.834 and 0.838 ns against the uniform RVT 1.285 ns), against the 1.48× the period
  needed; post-layout optimisation does not repeat the pre-layout ratio, so D-0009
  took them as a pair. Pipelining the multiplier was rejected because it would have
  cost the one-cycle latency.
- **The constraint does not move a wall (F6 at `4c4e818`, F8 at `b7d7fcc`).** Nine targets from 1000 to 300 ps
  over one netlist: at TT nothing below the 600 ps target closes, and the wall sits at
  ~551 ps whatever is asked. Every later step changed structure, not knobs.
- **Synthesis options lose to structure (F10, `9604aed`).** Booth multipliers with a
  Han-Carlson adder (561 ps), operator swapping (568), and dropping the full-adder
  mapping (513 ps, but at 617 µm²) all against the base's 562 ps at 450; carry-save
  (`cs@400`, 382 ps) and a fused multiply-accumulate (`fused@600`, 544) were the only
  real moves. The fused route (wall 473 ps, 17 % less area) was *not taken* (#119).
- **Prefix adders are worse here (F12, `64a2362`).** A parallel-prefix output adder was 60–70 ps
  worse than `+`, because synthesis maps it onto weak half-adders; of twelve pipelining
  routes only `s3io` closed 200 ps.
- **10 GHz at the ports (I1, `31905e9`).** Unchanged, the 250 ps structure asked for 100 ps reached
  204.70 ps; every class of path missed, the output ports by 63.09 (`y_data`) and
  42.31 ps (`y_valid`) — see the next section.
- **Ten I2 probes at 100 ps (`677e427`).** The output adder alone in three stages bought 2 ps
  (`s2o_a3`, 207 ps at L = 5): the accumulate stage bound instead. Finer adders after a
  second cut bought 2–3 ps for each extra cycle (`s3o_a3` 173, `s3o_a4` 172). One 3:2
  layer per stage bought 7 ps for three to six more cycles and landed on the enable
  net's fan-out, the wall under every structure tried, at ~163–165 ps (`l4_a3`,
  `l4_a6`). Resolving the product to one row was worse (`l4c2_a3`, 191 ps). The same
  probe without a reset on the data registers (`l4c2_a3n`, 178 ps) priced pyCircuit's
  synchronous reset at ~12 ps on an adder stage — a register without reset is not
  expressible in pyCircuit today.
- **Fifteen I3 probes and three explorations at 181 ps** (at `c85e1bd` and `9365cac`; I3p–I3r at
  `99abef0`, `f694e24`, `067c51b`). One enable copy per cell
  closed 181 by +4.5 ps; twelve copies were no better (+3.6); a third adder stage
  (L = 6) added 1 ps for a cycle; the first product stage at one layer (L = 6, 1033
  flops) reached 188 ps, the output adder binding. Implemented, the per-cell register
  exposed the output adder (I3p, −9.21 ps); carry-in made it +1.85 at 181 but −0.97
  at 182 (I3q); a carry-select high half moved the bind without gaining (I3r, +0.56).
  Only the conditional-sum adder closed it. A fan-out limit on the enable net was not
  tried: the procedure takes structure before knobs.
- **Toward 6 GHz (I4a–I8g).** Under the new port rule the 5.5 GHz build missed
  181.8 ps by 15.39 ps on `x_data` (I4a, `842ade6`). One sample register for all six cells was
  worse than none (−27.34 ps at 167, I4b at `9c7fbd4`): a `DFFHQNx1` driving 48 partial-product
  gates per bit. The four-chunk adder took the adder off the critical list without
  moving the wall (I5 at `380da37`: +5.09 / −1.31 ps register to register). On the reset tree a
  fan-out limit of 10 was no better than 16 (I7a, `79a1521`), a 40 ps transition limit closed
  `rst` but cost ~42 µm² and the pair up to 10 ps (I7b, `e4061ce`), and limits of 12 and 20 at
  166.7 ps were noise (I8b at `7f57793`, I8c at `b50142f`). The repair margin alone closed `rst` and left the
  pair at −1.81 (I8e, `772d4fd`); no `FAx1` alone gave the pair +16.52 but left `rst` at −2.69
  without a fan-out limit (I8g, `44354f0`).
- **Toward 6.5 GHz (I9a–I10b).** The reset protocol alone took `rst` off the
  critical list (+89.50 ps at 166.7, I9a at `b3a6738`) and left 153 and 154 ps short by 3.33 and
  1.73 ps on the first product stage. With the held parity both close (+6.16 on the
  `c_shift` port, +7.25 on the second stage, I10a/I10b at `d57ee14`). A stream presented in the
  first cycle after `rst` falls — the protocol broken on purpose — disagrees with
  the reference on 17 of 24 layouts of a two-cycle reset tree: the quiet window is
  what makes the protocol safe.

## 10 GHz → 5.5 GHz: the decision and its evidence

The user's goal for the fork was 100 ps ([D-0016](../ndf/decisions/D-0016.md)).
`CON-TIME-001` states the I/O delays as 20 % of the period, against the ideal clock
edge at the port, while every register sees that edge one clock-tree insertion
later. I1 (`31905e9`) measured what that means at 100 ps ([Q-012](../ndf/open/Q-012.md)):

- the clock insertion at a launching flop is 72–76 ps and its clk-to-q 33–51 ps, so
  an output reaches the pin at 106–117 ps — more than the whole period, before the
  inverter and output buffer a registered output still has, and far more than the
  80 ps the 20 % output delay leaves;
- both outputs are already driven by a flip-flop, so no RTL removes it: `y_data`
  misses by 63.09 ps, `y_valid` by 42.31 ps, and they **still miss at an output delay
  of 0 %**. At 100 ps the ports fail before any logic.

Q-012 put four readings to the user — register every port and keep 20 %; state the
I/O delays against a virtual clock carrying the insertion; a stated insertion-delay
budget (recommended); or another percentage — each with its latency cost. Meanwhile
I2 (`98298e3`) showed the `s3o_a2` structure **closing 190 ps on every path, ports included**,
with the I/O delays at 20 % of 190. The user answered: *"okay, let's change to a target
frequency of 5.5 GHz"* ([D-0018](../ndf/decisions/D-0018.md)): 181.8 ps, the latency
ceiling still twenty-five, the 20 % rule kept word for word, none of the four readings
taken. At 181.8 ps the output delay leaves 145.4 ps from the ideal edge to the pad,
against the 122–143 ps I1 measured. What it did not close: the ideal-edge mismatch is
unchanged and only small enough not to bind; the four options stay recorded in Q-012
should a faster target return.

## 5.5 GHz → 6 GHz: the port rule, and what it assumes

At 181.8 ps `CON-TIME-001`'s 20 % I/O delays were still measured from the ideal edge
at the `clk` port, so the outputs paid the clock tree's ~70 ps of insertion and the
inputs were credited with it: no internal change could take the ports below
~174 ps. For 6 GHz the user took [Q-012](../ndf/open/Q-012.md)'s option 2
([D-0020](../ndf/decisions/D-0020.md), in force from I4a at `842ade6`): the 20 % is kept and measured against a
virtual clock whose **source** latency models the block's own tree — 50 ps early,
77 ps late, the span of the TT and FF trees measured on three layouts, each end used
where it is pessimistic. Network latency would not do: ORFS propagates every clock
from CTS on, and OpenSTA then drops a propagated clock's network latency from every
I/O delay without a message. The clause states what the closure now assumes: the
registers outside the block are clocked by the same distribution, and see the edge
within the same 50–77 ps.

## 6 GHz → 6.5 GHz: the reset as a protocol, and what it assumes

At 166.7 ps the `rst` port bound: every register clears on pyCircuit's synchronous
reset, and under D-0020 the reset had the period's 80 % less 77 ps of reference to
reach them all. Asked to choose between reset-less registers (a pyCircuit change)
and a register on `rst` (a move of `ARCH-RESET-001`), the user answered: *"wait, the
rst should not be used for timing optimization? rst times can be longer."*
[D-0026](../ndf/decisions/D-0026.md) (I9a, `b3a6738`) reads that as a protocol the environment keeps
— `rst` high for at least two cycles, `x_valid` and `c_shift` low for two cycles
after it — with the `rst` port timed as a two-cycle path. Under it every register
may see `rst` rise and fall at either of two edges; two cycles high put them all in
reset at one edge, and the quiet window lets the late ones leave reset while the
early ones hold the reset state, which is a fixed point of the block with
`x_valid` and `c_shift` low. What it gives up at the interface: `y_valid` and
`y_data` are undefined in the cycle after a reset's first, while the reset is still
reaching the registers. 24 layouts of a two-cycle reset tree, each register bit at
its own delay, match the reference everywhere else.

## 6.5 GHz, cheaper: the data registers without reset

I10 (`fc103b9`) left every register-to-register path ending in pyCircuit's synchronous reset
gate, 12–15 ps a stage, and pyCircuit could not emit a register without one. On
2026-10-26 the user released the accumulators' reset: *"the first outputs can be
neglected, e.g., after 6 cycles they have to be correct"* ([D-0028](../ndf/decisions/D-0028.md)).
pyCircuit gained an opt-in register without reset, and the accumulator pairs,
the sample and stage registers, the output adder's and the output register took
it; the coefficients and the valid pipeline kept theirs. What it costs the
interface: the first five results after a reset are undefined, and a stream that
needs `y[0]` exact drains the chain first — five accepted zero samples.

I11 (`1492d380`) kept the target at 153.8 ps and closed it by +11.21 ps at 553 µm² (612 at
I10) and 2.25 pJ per sample (2.57). Below the target the wall moved from
~145–147 ps to ~134–136 ps: 140 ps closes on every path. What binds at the
target is the `c_shift` port through the coefficient registers' reset gate, the
one data path D-0028 left a reset on. The target is the user's to move.

## 7.14 GHz: the coefficient registers without reset too

The user then set the target to 140 ps and released the coefficients' reset
as well, with the zeros it gave moved into the stimulus: *"let's assume, that we
load 0s in the beginning in the stimuli/expected responses creation"*
([D-0029](../ndf/decisions/D-0029.md)). What it costs the interface: after a
reset every result is undefined until a whole coefficient load, and the first
five after it until a drain; `y_valid` stays exact throughout.

I12 (`e2ee59a7`) closed 140 ps by +5.84 ps at 564 µm² and 2.34 pJ per sample. Asked for the
same 140 ps with the coefficient reset in place (I11c, `92b056e`), the build had closed by
+3.29 ps at 569 µm²: the gate was worth 2.55 ps there, and the `c_shift` port no
longer binds. What binds is the accumulate path, register to register — cell 1's
second stage into its sum register — with a 134.16 ps minimum period. 7.14 GHz
cost 4 % more energy per sample than 6.5 GHz (2.25 → 2.34 pJ).

## 7.30 GHz: the fastest the same RTL closes at

Asked for a complete flow at the fastest clock the design supports as it stands,
the sweep over I12's netlist (I13a–c, `a70fb93`) closed 138 and 137 ps and missed 136 ps on
one endpoint by under half a picosecond. I13 (`824375c`) moved the target to 137 ps with no
RTL change ([D-0030](../ndf/decisions/D-0030.md)) and closed it by +1.93 ps at
569 µm² and 2.30 pJ per sample. What binds is cell 4's first product stage,
with a 135.07 ps minimum period. The margin is the smallest this design has
carried, and smaller than the derate Q-010 says is missing.

## 7.30 GHz, register to register: where the 137 ps goes

Every endpoint of I13's layout (`824375c`), read with OpenSTA at TT and grouped by the register
it ends at (`ITERATIONS.md`, *I13, register to register*), shows a **balanced
pipeline**. Each cell has the same stages, so each slack below is the worst of the six cells:

| stage | endpoint register | worst slack ps |
| --- | --- | ---: |
| first product stage | `p0` | +1.93 |
| accumulate pair | `s` | +1.95 |
| accumulate pair | `k` | +6.78 |
| first product stage | `p1` | +7.43 |
| output adder, stage 1 | `oa_h1` | +8.24 |
| second product stage | `q0` | +8.89 |
| output register | `y_q` | +10.98 |
| port `c_shift` → coefficient | `c` | +5.49 |
| port → `y_data` | — | +19.50 |

The six in-cell stages and the output adder all bind within 9 ps of each other.
No single stage is the wall, so moving any one of them buys at most that much.
The two worst paths, term by term (ps):

| term | first product stage, cell 4 `c` → `p0` | accumulate pair, cell 2 `q0` → `s` |
| --- | ---: | ---: |
| clock-to-Q (`DFFHQNx1`) | 39.06 | 41.28 |
| logic | 84.36 | 85.41 |
| setup | 2.61 | 2.20 |
| clock skew against the path | 9.03 | 6.15 |
| slack | 1.93 | 1.95 |
| **period** | **137.00** | **137.00** |

The logic is four gates at 22–24 ps each. On the product stage these are an
inverter (13.28 ps), the Booth digit select `AO22` (22.15) and two XOR levels.
On the accumulate stage they are three `XNOR2`s and the pair's enable mux, an
`OA21` (15.28). **About 50 ps of every cycle is not logic:** clock-to-Q, setup
and skew. The clock tree's insertion is 65–75 ps. Three terms on these paths are
not arithmetic:

- the inverter behind the coefficient register, because ASAP7's `DFFHQN` has only
  an inverted output;
- the enable mux;
- the 6–9 ps of skew.

These three terms are the next steps, and none of them costs a cycle (TODO #146b). Below
them, cutting each stage to one 3:2 layer halves the logic term and leaves the
overhead, and the latency ceiling of 25 has the room for it (TODO #146c). The wall
here is this RTL's, not the node's.

## 8.85 GHz: the chain retimed one cycle a cell

At 137 ps every stage bound within 9 ps of the others, and the one that could not
be cut where it stood was the accumulate stage: in the transposed chain a partial
sum must reach the next cell in one cycle, so the upstream pair crossed a 4:2 and
the enable mux in the cycle it was read. [D-0031](../ndf/decisions/D-0031.md)
retimes the chain one cycle a cell. The sample and the enable enter cell 5 and
travel down the chain through the cells' own registers, so there is no broadcast
left, and cell `k` does everything one cycle after cell `k+1`. That lets the hop
take two registers: stage A sums the product's rows with `s[k+1]` and registers
them beside `k[k+1]`, and stage B adds those into the pair. The recurrence over
accepted samples is unchanged; what changes is the cycle each cell works in, so
the latency grows by one cycle a tap.

With the hop cut, every stage could take one level of arithmetic: the five Booth
rows registered as they are, then one 3:2 layer a stage. Four steps of probes
(I14a–d, `f46ff8ed` to `a383bb47`) found what bound next — the adder's select chain (−12.75 ps at 115 ps
over three stages), then the pair's enable buffer tree and the `y_data` port's
sign-extension fan-out — and took them out: four pair enables a cell, the
output's sign in three kept copies, the adder over four stages. The sweep
(I14e, `a383bb47`) closes 118, 116 and 113 ps and misses 112, 111 and 110 ps.

The whole flow at 113 ps (`bc0b691e`) closes by +0.66 ps, with the Booth rows, the pair and
the `c_shift` port within 4 ps of each other. What it cost is in the throughput
figure above: the point moves up and to the right, below the line I13 sat on —
833 µm² against 569 µm², 1528 routed flip-flops against 773, and 3.97 pJ per
sample against 2.30 pJ, most of it the added registers and their clock. The
user also accepted an interface change: a coefficient load now waits five
cycles after the last accepted sample, because cell 0 multiplies a sample five
cycles after cell 5 does. The 137 ps design is kept as the git tag
`fir10ghz-137ps`.

## What 4 GHz → 5.5 GHz → 6 GHz → 6.5 GHz cost, and what it bought

| | I0 — `fir` as forked, 4 GHz, `1b4b560` | I3 — closed at 5.5 GHz, `040e4a9` | I8 — closed at 6 GHz, `6a30642` | I10 — closed at 6.5 GHz, `fc103b9` |
| --- | ---: | ---: | ---: | ---: |
| target ps | 250 | 181.8 | 166.7 | 153.8 |
| achieved ps | 240.34 | 178.12 | 164.12 | 144.28 |
| area µm² | 454 | 551 | 597 | 612 |
| flip-flops (routed) | 510 | 719 | 759 | 777 |
| latency L, cycles | 3 | 5 | 6 | 6 |
| power mW | 7.03 | 12.6 | 15.3 | 16.7 |
| energy pJ per sample | 1.76 | 2.29 | 2.55 | 2.57 |

**4 GHz → 5.5 GHz bought** (I3, `040e4a9`) a target 1.38× faster than `fir`'s 250 ps (D-0018's figure), the design
reaching 178.12 ps at its constraint against I0's 240.34, with the wall moved from
~208 ps (F13's sweep) to ~175 ps. Two kept steps did it, and only the first spent
latency.

**It cost** two cycles of latency (3 → 5), flip-flops from 510 to 719 and area from
454 to 551 µm², and energy per sample from 1.76 to 2.29 pJ — power from 7.03 to
12.6 mW, the block retiring one sample per cycle at the higher clock. Energy per
sample is nearly flat across I3's own sweep (2.22 pJ at 209 ps, 2.30–2.40 pJ at the
wall), so the energy step is the structure's — the extra registers and the clock they
load — rather than the period's.

**5.5 GHz → 6 GHz bought** (I8, `6a30642`) 166.7 ps met at its constraint (164.12 ps reached) under a
port rule that no longer credits the inputs or charges the outputs with the clock's
insertion, and moved the register-to-register wall from ~175 to ~156 ps. **It cost**
one cycle (5 → 6), 46 µm² (551 → 597), 40 routed flip-flops (719 → 759), and energy
per sample from 2.29 to 2.55 pJ (+11 %; power 12.6 → 15.3 mW). The Booth rows paid
for themselves (595 → 548 µm² at I6); the cells ABC maps the 3:2 layers onto cost
~45 µm² back, and raised the independent DRC count from 30 to 85 in the same rule
families.

**6 GHz → 6.5 GHz bought** (I10, `fc103b9`) 153.8 ps met at its constraint (144.28 ps reached) and
the wall moved from ~157–159 to ~145–147 ps. **It cost** no cycle, 15 µm²
(597 → 612), 18 routed flip-flops (759 → 777), 2.55 → 2.57 pJ per sample (power
15.3 → 16.7 mW), and an assumption on the environment: the closure rests on its
holding `rst` for two cycles and the block idle for two after, as it rests on
D-0020's clock.

**The remaining walls.**

- **Register to register, ~145–147 ps.** At 153.8 ps (I10, `fc103b9`) the first product stage
  (+9.52), the pair (+10.18), the output adder's first stage (+11.09) and the output
  register (+11.33) lie within 2 ps of each other, with the second stage at +14.06;
  the `c_shift` port (+10.08) among them. Every one of those paths ends in
  pyCircuit's synchronous reset gate. Dropping the reset from the stage, sample and
  output registers — which `ARCH-RESET-001` allows — buys back the ~12 ps a stage
  that gate costs (I2j, `677e427`), and needs pyCircuit to emit a register without one: the
  user's.
- **The reset protocol is an assumption.** The `rst` port has +97.79 ps as a
  two-cycle path; as a single-cycle path it would miss.
- **The margin rests partly on knobs.** The closure keeps D-0025's three
  implementation settings beside the structure.
- **The latency budget is not the limit.** L = 6 of twenty-five: the walls above are
  set by the flip-flop, the reset and the port rule, not by how many cycles may be
  spent.

## Gaps the reader should know about

- **F1–F6 are at FF**, whatever their records say (D-0012); F3's 485 ps (`c1aa0ca`) was never a
  TT figure.
- **Unmeasured power** for F1, F2, F10, F12 and every lettered probe; F7's base layout
  was not run through power.
- **No flip-flop count per point** in F10; F14's count is not stated. The flops panel
  plots routed counts where the log gives both (F11 on), else the one count it gives.
- **Not recorded:** hold before F7, critical paths for F2, F3 and F7, F2's post-route
  area. F1 (`33bd277`) states its slack (+774 ps) and Fmax (815 MHz) but no achieved period, so it
  has no blue circle.

## Sources, and how to regenerate

- The log: [`designs/fir10ghz/ITERATIONS.md`](../ITERATIONS.md).
- `fir`'s records: [D-0009](../../fir/ndf/decisions/D-0009.md),
  [D-0012](../../fir/ndf/decisions/D-0012.md) … [D-0015](../../fir/ndf/decisions/D-0015.md);
  experiments [`clock-sweep`](../../fir/experiments/clock-sweep/README.md),
  [`arith-routes`](../../fir/experiments/arith-routes/README.md),
  [`pipeline-routes`](../../fir/experiments/pipeline-routes/README.md).
- `fir10ghz`'s records: [D-0016](../ndf/decisions/D-0016.md),
  [D-0017](../ndf/decisions/D-0017.md), [D-0018](../ndf/decisions/D-0018.md),
  [D-0019](../ndf/decisions/D-0019.md), [D-0020](../ndf/decisions/D-0020.md) …
  [D-0028](../ndf/decisions/D-0028.md), [Q-012](../ndf/open/Q-012.md); experiments
  [`deep-routes`](../experiments/deep-routes/README.md),
  [`clock-sweep`](../experiments/clock-sweep/README.md).

```sh
designs/fir10ghz/report/build.py           # this file and figures/, from the log
designs/fir10ghz/report/build.py --check   # what scripts/tests/test_fir10ghz_report.py runs
```
