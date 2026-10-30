# MemPool (`mempool`): the reproduction report

TODO #141h. For every figure, table and headline claim of the MemPool paper
(arXiv 2303.17742v2, published as IEEE TC 72(12), 2023, DOI 10.1109/TC.2023.3307796),
this report gives the paper's value, ours, the normalisation, the verdict and the
decisions (`D-*`) it rests on. The criteria are the reproduction clauses of
[`ndf/50-verification/acceptance.md`](../../ndf/50-verification/acceptance.md).

This file is generated: `python3 make_report.py` writes it from
[`ledger.yaml`](ledger.yaml) and the paper's records below. The records are
produced by `paper/scripts/measure.py` and condensed by `paper/scripts/make_figures.py`.
A row whose measurement exists in those records gets its value and verdict from them.
Every other row says what owes it; a row stating ours at 256 cores restates the run's own
record and the item that made it. **Status: draft.** Of #141g's runs (#141k–#141s) only
#141k's network study has landed, so most verdicts are still `not run`. [`../DIFFERENCES.md`](../DIFFERENCES.md),
#R9's companion to the paper, becomes this report's weekly refresh.

| Records | Date | Commit |
| --- | --- | --- |
| [`paper/data/derived.json`](../paper/data/derived.json): 56 RTL runs on the 16-core reduced clusters | 2026-10-30 16:26 UTC | `1aa214f` |
| `paper/data/derived256.json`: the 256-core cluster | not yet (TODO #141p) | |

## How to read it

- **Paper.** The values restated in `acceptance.md`, section and table numbers as in arXiv.
  `≈` marks a value read off a plot.
- **Ours.** *256c* is the paper's 256-core cluster (`g4t16c4`, TODO #141p). *16c* is the
  range over the three 16-core reduced clusters `g4t2c2`, `g1t4c4` and `g2t2c4`, weak-scaled
  so that each core does one 256-core core's work ([D-0027](../../ndf/decisions/D-0027.md)).
  Per-core quantities are compared against the paper's value divided by 256.
- **Normalisation.** The tolerance kinds of VER-TOL-001, with technology-bound numbers
  normalised by [D-0020](../../ndf/decisions/D-0020.md): area in kGE, period in FO4 gate
  delays, power and energy as shares and ratios to `add`. Absolute mm², W, MHz and GOPS/W
  are never judged (ASAP7 against 22FDX).
- **Verdicts.** VER-TOL-001's four, fixed by [D-0021](../../ndf/decisions/D-0021.md):
  `reproduced`, `deviates` (a number outside its tolerance, the same direction, its
  cause named), `not reproduced` (a direction, ranking or claim differs) and `not run`
  (naming what owes it). Every criterion is about the 256-core cluster, so a 16-core result
  only *indicates* a verdict, after the arrow. A criterion's verdict is its worst row's.

## Per criterion

| Criterion | Figures and tables | Verdict | Owed by |
| --- | --- | --- | --- |
| VER-LAT-001 | Headline claims (abstract, §1, §10) | `not run` | #141g |
| VER-NET-001 | Fig. 4: the topology study | `deviates` | — |
| VER-HYB-001 | Fig. 5: hybrid addressing under load | `deviates` | — |
| VER-IC-001 | §4, Figs. 6 and 7: the instruction-cache ablation | `not run` | #141l |
| VER-AXI-001 | §5.5: the AXI radix and the RO cache | `not run` | #141m |
| VER-DMA-001 | Fig. 10: DMA backends per group | `deviates` | — |
| VER-KERN-001 | Table 1: kernels | `not run` | #141p (performance), #141q (power) |
| VER-SCALE-001 | Fig. 13: scaling | `not run` | #141p |
| VER-BRK-001 | Fig. 14: cycle breakdown | `not run` | #141p (256c), #141s (the six classes) |
| VER-DBUF-001 | Fig. 15, §8.2.1: double-buffered kernels | `not run` | #141p |
| VER-APP-001 | §8.2.2: applications | `not run` | #141p |
| VER-EPI-001 | Fig. 16: energy per instruction | `not run` | #141r |
| VER-AREA-001 | Figs. 11 and 12: layouts and area | `not run` | #141o |
| VER-POW-001 | Fig. 17: power breakdown | `not run` | #141q |
| VER-TIME-001 | §6.2: timing | `not run` | #141s |

## Per figure, table and headline claim

### Headline claims (abstract, §1, §10)

Criterion verdict: **`not run`** — owed by #141g

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| L1 latency at zero load, local / group / remote | 1 / 3 / 5 cycles | **1 / 3 / 5** on all three 16c clusters (`g1t4c4` has no remote group) | exact by construction | `not run` → indicates `reproduced` — #141g, VER-LAT-001's 256-core all-pairs sweep | D-0003, D-0014 |
| 600 MHz at TT = 60 gate delays | 60 | the stale tile: 339 MHz at TT = **≈150 FO4** (FO4 = 19.6 ps); no cluster routed | technology-normalised (D-0020), ±25 % | `not run` → indicates `deviates` — #141s, #141f | D-0006, D-0020 |
| 229 GOPS, 180 GOPS/W (2dconv, double-buffered) | 180 GOPS/W | not yet (needs post-layout power) | technology-normalised (D-0020), ±25 % | `not run` — #141q | D-0020 |
| IPC up to 0.96 (the double-buffered runs) | 0.96 | double-buffered whole-run IPC **0.37–0.79** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` — #141p | D-0021, D-0028 |
| memory stalls < 2 % (abstract) / 4 % (§1, §10) | ≤ 4 % (D-0021 item 3) | LSU (memory) stalls **0–1.3 %** of core-cycles outside matmul, **4–14 %** in it (16c); RAW 3–45 %, I$ 0.3–7 % | the same direction or order | `not run` → indicates `deviates` — #141s, VER-CNT-001 | D-0021, D-0035 |
| 12.8 mm², 482 MHz worst case (§6.2) | 12.8 mm²; SS/TT = 482/600 | not yet (no cluster layout) | technology-normalised (D-0020), ±25 % | `not run` — #141f, #141o | D-0020 |

### Figs. 1, 2, 3, 8, 9: architecture diagrams

Drawings, not results: each is drawn for this implementation by
`paper/scripts/draw_diagrams.py` from the RTL's parameters (TODO #141j). The verdict
judges the structure drawn against the paper's.

Verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| Fig. 1, the hierarchy: tile, group, cluster | as drawn | the same hierarchy; the system around it is a simulation model | the same direction or order | `reproduced` | D-0003, D-0005, D-0008, D-0022 |
| Fig. 2, TopH | as drawn | TopH, its tile crossbar 9×16 with the DMA port | the same direction or order | `reproduced` | D-0003 |
| Fig. 2, Top1 and Top4 | as drawn | drawn; built in simulation only, as configurations of the same tile joined by butterflies (#141k) | the same direction or order | `reproduced` | D-0003, D-0032 |
| Fig. 3, address scrambling at s = 6 | as drawn | the same bit fields, drawn for all 64 tiles | the same direction or order | `reproduced` | D-0012 |
| Fig. 8, the AXI tree | DMA backends as leaves beside the tiles | radix 16 with one RO cache; the DMA backends join on the cache's bypass side, no cluster-level node | the same direction or order | `deviates` (D-0023's placement of the backends) | D-0005, D-0019, D-0023 |
| Fig. 9, the DMA chain | frontend, splitter, two distributors, backends | the same chain; the frontend's registers and the backend's slots are this tree's own | the same direction or order | `reproduced` | D-0015, D-0025 |

### Fig. 4: the topology study

256 traffic generators in place of the cores (VER-TG-001), on TopH as built and on
Top1 and Top4 as configurations of the same tile (TODO #141k); λ = 0.01–0.50, each point
10 000 cycles after 1 000 of warm-up, recorded in
[`paper/data/net.json`](../paper/data/net.json). Latency is counted from generation, as
the paper's plot data shows Fig. 4 counts it ([D-0032](../../ndf/decisions/D-0032.md)).

Criterion verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| saturation, TopH | 0.40 req/core/cycle | **0.392** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | D-0014, D-0032 |
| saturation, Top4 | ≈0.37 req/core/cycle | **0.300** (256c), −19 % | plot read-off, ±5 % of the full axis | `deviates` (our butterfly switches are unbuffered but for the midway register, so a blocked head blocks its input; the paper does not say what its switches buffer) | D-0032 |
| saturation, Top1 | 0.10 req/core/cycle | **0.085** (256c), −15 % | plot read-off, ±5 % of the full axis | `deviates` (the same unbuffered butterfly switches) | D-0032 |
| ranking TopH > Top4 > Top1; TopH's latency below Top4's at every load | (text) | **holds** at every load (256c) | the same direction or order | `reproduced` | D-0032 |
| zero-load average latency, TopH / Top4 / Top1 | 4.47 / 4.93 / 4.95 cycles (plot data) | **4.49 / 4.96 / 5.04** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | D-0014 |
| TopH average latency up to λ = 0.35 | ≤ 6 cycles (6.11 in its plot data) | **7.1** (256c; 5.5 counted from issue), +18 % | plot read-off, ±5 % of the full axis | `deviates` (the queueing at the port, presumably D-0014's two-class bank arbiter) | D-0014, D-0032 |

### Fig. 5: hybrid addressing under load

TopH with 256 generators (TODO #141k). A request goes uniformly into the generator's own
tile's 4 KiB sequential region with probability `p_local`, and otherwise uniformly over
every other SPM word; λ = 0.01–1.00.

Criterion verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| saturation at p_local = 0 / 25 / 50 / 75 / 100 % | ≈0.40 / 0.52 / 0.65 / 0.77 / 0.92 (plot data 0.401 / 0.514 / 0.641 / 0.756 / 0.906) | **0.391 / 0.466 / 0.600 / 0.765 / 0.907** (256c) | plot read-off, ±5 % of the full axis | `deviates` (0, 75 and 100 % are inside ±0.05, while 25 % (−0.054) and 50 % (−0.050) sit at the edge or just past it; mixed traffic is where D-0014's arbiter favours incoming remote requests over the tile's own) | D-0012, D-0014, D-0032 |
| zero-load latency falls with p_local | 4.47 / 3.59 / 2.75 / 1.87 / 1.00 cycles (plot data) | **4.49 / 3.63 / 2.75 / 1.87 / 1.01** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | D-0032 |
| 25 % stack accesses gain up to 27 % | 27 | **+19 %** (256c; saturation at 25 % over 0 %, no program on the cores, D-0032 item 6) | cycle-derived, ±5 % of the paper's | `deviates` (the same arbitration of mixed traffic) | D-0012, D-0032 |
| the map is a bijection; sequential regions stay in their tile (VER-ADDR-001) | the design's claim | **passes** for every legal `s` (`tests/test_addressing.py`) | the same direction or order | `reproduced` | D-0012 |

### §4, Figs. 6 and 7: the instruction-cache ablation

Criterion verdict: **`not run`** — owed by #141l

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| tile area, Baseline / 2-Way / L1-Tag Latch / L1-All Latch / L1-Tag+L0 Latch / Serial L1 | 149 / 163 / 161 / 217 / 153 / 123 kGE | only Serial L1 is built, with flip-flops for latches | technology-normalised (D-0020), ±25 % | `not run` — #141l | D-0004, D-0026 |
| power saved per tile, small / big kernel | −75 % / −48 % | not yet | technology-normalised ratio (D-0020), ±15 % | `not run` — #141l, #141q | D-0020 |
| performance, final against baseline | +2 % | not yet | cycle-derived, ±5 % of the paper's | `not run` — #141l | D-0024 |
| tile energy, small / big kernel | ≈ −28 % / ≈ −24 % | not yet | technology-normalised ratio (D-0020), ±15 % | `not run` — #141l, #141q | — |

### §5.5: the AXI radix and the RO cache

Criterion verdict: **`not run`** — owed by #141m

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| radix 8 / radix 16, over flat and cacheless | 1.59× / 1.54× | only radix 16 is built | cycle-derived, ±5 % of the paper's | `not run` — #141m | D-0005, D-0019, D-0023 |

### Fig. 10: DMA backends per group

The 256-core model with 1, 2, 4, 8 and 16 backends per group (`NumDmaBackends`; four is
the design's own), each transfer alone, 8–512 KiB in each direction; utilisation is the
bytes over 64 B × 4 ports × the window from the frontend's `START` to its `DONE`
([Q-014](../../ndf/open/Q-014.md), [D-0033](../../ndf/decisions/D-0033.md)), recorded in
[`paper/data/dma.json`](../paper/data/dma.json). The paper does not say which direction it
measured: inbound reproduces its 1–8 curves, outbound its 16.

Criterion verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| utilisation 8 KiB → 512 KiB, 1, 2, 4 backends, L2 → SPM | ≈53 → ≈99 % | **50 → 96.6 %** at each count (256c), within 3 points | plot read-off, ±5 % of the full axis | `reproduced` | D-0025, D-0033 |
| utilisation 8 KiB → 512 KiB, 8 backends, L2 → SPM | ≈50 → ≈98 % | **50 → 96.6 %** (256c), within 1.7 points | plot read-off, ±5 % of the full axis | `reproduced` | D-0033 |
| utilisation at 512 KiB, 1 / 2 / 4 / 8 backends, SPM → L2 | ≈99 / ≈99 / ≈99 / ≈98 % | **92.8 / 87.7 / 79.0 / 66.0 %** (256c) | plot read-off, ±5 % of the full axis | `deviates` (the group's outer AXI node takes no new AW until the last W of the previous burst, one cycle per write burst: b-beat bursts cap at b/(b+1) (P-0008)) | D-0025, D-0033 |
| collapse at 16 backends, SPM → L2 | ≈35 → ≈50 % | **33.7 → 49.6 %** (256c), within 1.3 points | plot read-off, ±5 % of the full axis | `reproduced` | D-0033 |
| collapse at 16 backends, L2 → SPM | ≈35 → ≈50 % | **50 → 95.6 %** (256c): no collapse | plot read-off, ±5 % of the full axis | `deviates` (the bench's L2 takes an AR every cycle, so a single-beat read burst costs no extra cycle; what the paper's system charges per burst is not stated (Q-014)) | D-0033 |

### Figs. 11 and 12: layouts and area

Criterion verdict: **`not run`** — owed by #141o

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| tile area | 699 kGE (265 kGE of SPM banks) | the stale tile: **329 kGE** with the FakeRAM macros counted (267 kGE of cells) | technology-normalised (D-0020), ±25 % | `not run` → indicates `deviates` — #141f, #141o | D-0006, D-0020, D-0026 |
| group / cluster | 12 MGE / 12.8 mm² | not yet | technology-normalised (D-0020), ±25 % | `not run` — #141f, #141o | D-0020 |
| shares (tiles, interconnect, DMA; cores, banks, I$ in a tile) | Fig. 12 | not yet | share of area or power, ±10 points | `not run` — #141o | — |

### Table 1: kernels

IPC counts barrier sleep (D-0021 item 4), measured with `minstret` in an
instrumented copy of the kernels.

Criterion verdict: **`not run`** — owed by #141p (performance), #141q (power)

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: IPC | 0.88 | **0.80–0.86** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `reproduced` on `g2t2c4` only — #141p | D-0027, D-0018 |
| matmul: OP/cycle | 285 (= 1.113 per core) | **0.922–0.982** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| conv2d: IPC | 0.87 | **0.49–0.52** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| conv2d: OP/cycle | 336 (= 1.312 per core) | **0.413–0.429** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| dct: IPC | 0.93 | **0.64–0.66** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| dct: OP/cycle | 168 (= 0.656 per core) | **0.320–0.332** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| axpy: IPC | 0.76 | **0.58–0.59** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| axpy: OP/cycle | 90 (= 0.352 per core) | **0.234–0.257** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| dotp: IPC | 0.74 | **0.64–0.68** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0027 |
| dotp: OP/cycle | 92 (= 0.359 per core) | **0.341–0.353** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `reproduced` — #141p | D-0027 |
| power and GOPS/W, every kernel | Table 1 | not yet (no power stage) | technology-normalised (D-0020), ±25 % | `not run` — #141q | D-0020 |

### Fig. 13: scaling

Speed-up over the idealised single core (D-0021 item 5: one core alone on its share,
running the parallel run's own binary), as a fraction of ideal, with the final barrier
and without it.

Criterion verdict: **`not run`** — owed by #141p

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: with barrier | ≈225 (= 88 % of ideal) | **83–91 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` — #141p | — |
| matmul: without barrier | ≈231 (= 90 % of ideal) | **85–95 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` on `g4t2c2`, `g2t2c4` only — #141p | — |
| conv2d: with barrier | ≈234 (= 91 % of ideal) | **73–86 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` on `g4t2c2` only — #141p | — |
| conv2d: without barrier | ≈256 (= 100 % of ideal) | **79–89 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `deviates` (lower) — #141p | — |
| dct: with barrier | ≈235 (= 92 % of ideal) | **99–100 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `deviates` (higher) — #141p | — |
| dct: without barrier | ≈256 (= 100 % of ideal) | **99–100 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` — #141p | — |
| axpy: with barrier | ≈195 (= 76 % of ideal) | **97 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `deviates` (higher) — #141p | — |
| axpy: without barrier | ≈256 (= 100 % of ideal) | **99 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` — #141p | — |
| dotp: with barrier | ≈190 (= 74 % of ideal) | **95–97 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `deviates` (higher) — #141p | — |
| dotp: without barrier | ≈245 (= 96 % of ideal) | **98–100 %** (16c) | plot read-off, ±5 % of the full axis | `not run` → indicates `reproduced` — #141p | — |
| memory-bound kernels reach at least 75 % | ≥ 75 % | ≥ 95 % (16c) | the same direction or order | `not run` → indicates `reproduced` — #141p | — |
| about 10 % lost to synchronisation in compute-bound kernels | ≈ 10 % | ≤ 7.5 % of cycles asleep at the barrier (16c) | the same direction or order | `not run` → indicates `reproduced` — #141p | — |

### Fig. 14: cycle breakdown

Two readings. The first fifteen rows need no counters: issue (IPC) against the
paper's compute + control, sleep at the barrier against its synchronisation, and
1 − IPC − sleep against its I$ + LSU + RAW stalls. The thirty after them are VER-CNT-001's
classes, counted in the core (D-0035; #141s); a record made before the counters (the
256-core run of #141p) has the first reading only.

Criterion verdict: **`not run`** — owed by #141p (256c), #141s (the six classes)

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: compute + control | 88 % | **80–86 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g2t2c4` only — #141p | — |
| matmul: synchronisation | 3 % | **1–4 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141p | — |
| matmul: stalls | 9 % | **13–17 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g4t2c2`, `g2t2c4` only — #141p | — |
| conv2d: compute + control | 88 % | **49–52 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| conv2d: synchronisation | 10 % | **3–8 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g2t2c4` only — #141p | — |
| conv2d: stalls | 2 % | **44–46 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | — |
| dct: compute + control | 93 % | **64–66 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| dct: synchronisation | 3 % | **0 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141p | — |
| dct: stalls | 4 % | **34–36 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | — |
| axpy: compute + control | 75 % | **58–59 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| axpy: synchronisation | 25 % | **2 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| axpy: stalls | 0 % | **39–40 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | — |
| dotp: compute + control | 74 % | **64–68 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| dotp: synchronisation | 22 % | **3 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141p | — |
| dotp: stalls | 4 % | **29–34 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | — |
| matmul: compute | 56 % | **46–49 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| matmul: control | 32 % | **34–36 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| matmul: synchronisation (counted) | 3 % | **1–4 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| matmul: I$ | 0 % | **0–1 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| matmul: LSU | 8 % | **4–14 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g4t2c2`, `g2t2c4` only — #141s | D-0035 |
| matmul: RAW | 1 % | **3–9 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g1t4c4`, `g2t2c4` only — #141s | D-0035 |
| conv2d: compute | 66 % | **21 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| conv2d: control | 22 % | **28–30 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |
| conv2d: synchronisation (counted) | 10 % | **3–7 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g2t2c4` only — #141s | D-0035 |
| conv2d: I$ | 2 % | **1 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| conv2d: LSU | 0 % | **0 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| conv2d: RAW | 0 % | **43–45 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |
| dct: compute | 65 % | **18 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| dct: control | 28 % | **46–48 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |
| dct: synchronisation (counted) | 3 % | **0 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dct: I$ | 2 % | **1–3 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dct: LSU | 1 % | **0–1 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dct: RAW | 1 % | **32–33 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |
| axpy: compute | 17 % | **12–13 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g4t2c2` only — #141s | D-0035 |
| axpy: control | 58 % | **44–45 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| axpy: synchronisation (counted) | 25 % | **2 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| axpy: I$ | 0 % | **2–7 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` on `g4t2c2` only — #141s | D-0035 |
| axpy: LSU | 0 % | **0 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| axpy: RAW | 0 % | **35–39 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |
| dotp: compute | 18 % | **17–18 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dotp: control | 56 % | **43–48 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| dotp: synchronisation (counted) | 22 % | **1–2 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (lower) — #141s | D-0035 |
| dotp: I$ | 1 % | **2–3 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dotp: LSU | 3 % | **0–1 %** (16c) | share of cycles, ±5 points | `not run` → indicates `reproduced` — #141s | D-0035 |
| dotp: RAW | 0 % | **30–34 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141s | D-0035 |

### Fig. 15, §8.2.1: double-buffered kernels

The paper's IPC is its steady rounds'; ours is the whole run's, so it understates.
OP/cycle is the steady rounds' on both sides.

Criterion verdict: **`not run`** — owed by #141p

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: IPC | 0.94 | **0.69–0.79** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| matmul: OP/cycle (steady) | 306 (= 1.195 per core) | **0.814–0.951** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| conv2d: IPC | 0.98 | **0.46–0.50** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| conv2d: OP/cycle (steady) | 381 (= 1.488 per core) | **0.409–0.426** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| dct: IPC | 0.99 | **0.63–0.65** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| dct: OP/cycle (steady) | 178 (= 0.695 per core) | **0.322–0.328** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0028 |
| axpy: compute share of a steady round | 35 % | **65–93 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | D-0028 |
| dotp: compute share of a steady round | 51 % | **72–93 %** (16c) | share of cycles, ±5 points | `not run` → indicates `deviates` (higher) — #141p | D-0028 |
| double buffering beats single rounds | higher | lower (matmul IPC 0.69–0.79 against 0.80–0.87 single-round, 16c) | the same direction or order | `not run` → indicates `not reproduced` — #141p | D-0028 |
| DMA setup; L2 latency | ≈30 / 12 cycles | L2 at 12 cycles by construction (+1 from the registered adapter); setup not measured | cycle-derived, ±5 % of the paper's | `not run` — #141n | D-0013, D-0030 |

### §8.2.2: applications

Criterion verdict: **`not run`** — owed by #141p

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| ray tracing: fraction of ideal | 91 % | **94–96 %** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `reproduced` on `g1t4c4` only — #141p | D-0029 |
| BFS: fraction of ideal | 51 % | **46–53 %** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `reproduced` on `g4t2c2` only — #141p | D-0029 |
| histogram equalization: fraction of ideal | 40 % | **28–29 %** (16c) | cycle-derived, ±5 % of the paper's | `not run` → indicates `deviates` (lower) — #141p | D-0029 |
| the losses split (imbalance, scheduling, extra instructions) | 3 / 6 %, 32 / 17 % | not yet | share of cycles, ±5 points | `not run` — #141p | — |

### Fig. 16: energy per instruction

Criterion verdict: **`not run`** — owed by #141r

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| add / mul / mac / local lw / remote lw, as ratios to add | 5.73 / 9.66 / 9.87 / 6.98 / 12.71 pJ | not yet | technology-normalised ratio (D-0020), ±15 % | `not run` — #141r | D-0020 |
| remote/local 1.8×; remote lw 29 % above a MAC | 1.8×, 29 % | not yet | technology-normalised ratio (D-0020), ±15 % | `not run` — #141r | — |

### Fig. 17: power breakdown

Criterion verdict: **`not run`** — owed by #141q

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| cores / SPM interconnect / banks (matmul) | 56 / 30 / 7 % | not yet (the tile's default-activity estimate is not CON-METH-001's measurement) | share of area or power, ±10 points | `not run` — #141q | D-0020 |

### §6.2: timing

Criterion verdict: **`not run`** — owed by #141s

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| period at TT | ≈60 gate delays | the stale tile: **≈150 FO4**, bound by the core's own path | technology-normalised (D-0020), ±25 % | `not run` → indicates `deviates` — #141s | D-0006, D-0020 |
| limiting path's class | group-to-group interconnect | the tile's single-stage core (fetch → L0 → decode → bank → crossbar) | the same direction or order | `not run` → indicates `not reproduced` — #141s | D-0006 |

## Where the story changed

[`../DIFFERENCES.md`](../DIFFERENCES.md) tells it at 16 cores: near-ideal scaling but well
under the paper's IPC, double buffering not paying off, the clock bound by the core rather
than the interconnect. This section is rewritten from the 256-core verdicts once #141g's
runs are in.
