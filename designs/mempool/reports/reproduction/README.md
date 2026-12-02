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
record and the item that made it. **Status: draft.** Of #141g's runs (#141k–#141s), #141k (network), #141m (AXI radix),
#141n (DMA), #141p (Table 1, Figs. 13–15 at 256 cores), #141s's counters (the six classes at 256 cores too) and this item's own
`gaps256.json` (VER-LAT-001's all-pairs sweep, VER-APP-001's losses split) have landed;
the layout, power, energy and timing rows (#141f, #141l, #141o, #141q, #141r) are still `not run`. [`../DIFFERENCES.md`](../DIFFERENCES.md),
#R9's companion to the paper, becomes this report's weekly refresh.

| Records | Date | Commit |
| --- | --- | --- |
| [`paper/data/derived.json`](../paper/data/derived.json): 56 RTL runs on the 16-core reduced clusters | 2026-10-30 16:26 UTC | `1aa214f` (the run's own commit, not in this history) |
| [`paper/data/derived256.json`](../paper/data/derived256.json): the 256-core cluster | 2026-11-03 20:13 UTC | `9973d0e` |
| [`paper/data/gaps256.json`](../paper/data/gaps256.json): the all-pairs sweep and the applications' losses, 256c | 2026-11-06 21:07 UTC | `5433ec8` |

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
| VER-LAT-001 | Zero-load latency and reach (abstract, §1, §10) | `reproduced` | — |
| VER-NET-001 | Fig. 4: the topology study | `deviates` | — |
| VER-HYB-001 | Fig. 5: hybrid addressing under load | `deviates` | — |
| VER-IC-001 | §4, Figs. 6 and 7: the instruction-cache ablation | `not run` | #141l |
| VER-AXI-001 | §5.5: the AXI radix and the RO cache | `not reproduced` | — |
| VER-DMA-001 | Fig. 10: DMA backends per group | `deviates` | — |
| VER-KERN-001 | Table 1: kernels | `not run` | #141q (power) |
| VER-SCALE-001 | Fig. 13: scaling | `deviates` | — |
| VER-BRK-001 | Fig. 14: cycle breakdown | `deviates` | — |
| VER-DBUF-001 | Fig. 15, §8.2.1: double-buffered kernels | `not reproduced` | — |
| VER-APP-001 | §8.2.2: applications | `not reproduced` | — |
| VER-EPI-001 | Fig. 16: energy per instruction | `not run` | #141r |
| VER-AREA-001 | Figs. 11 and 12: layouts and area | `not run` | #141o |
| VER-POW-001 | Fig. 17: power breakdown | `not run` | #141q |
| VER-TIME-001 | §6.2: timing | `not run` | #141s |

## Per figure, table and headline claim

### Zero-load latency and reach (abstract, §1, §10)

Criterion verdict: **`reproduced`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| L1 latency at zero load, local / group / remote | 1 / 3 / 5 cycles | **1 / 3 / 5** (256c): every core to one bank of every tile, one request in the system, 16 384 loads with min = max in each class (256 / 3 840 / 12 288) | exact by construction | `reproduced` | D-0003, D-0014 |
| every core reaches every bank | all pairs | **256 cores × 1 024 banks**, no wrong word (256c) | exact by construction | `reproduced` | D-0014 |

### Headline claims (abstract, §1, §10)

Verdict: **`not run`** — owed by #141g

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| 600 MHz at TT = 60 gate delays | 60 | the stale tile: 339 MHz at TT = **≈150 FO4** (FO4 = 19.6 ps); no cluster routed | technology-normalised (D-0020), ±25 % | `not run` → indicates `deviates` — #141s, #141f | D-0006, D-0020 |
| 229 GOPS, 180 GOPS/W (2dconv, double-buffered) | 180 GOPS/W | not yet (needs post-layout power) | technology-normalised (D-0020), ±25 % | `not run` — #141q | D-0020 |
| IPC up to 0.96 (the double-buffered runs) | 0.96 | double-buffered whole-run IPC **0.33–0.62** (256c; 0.37–0.79 at 16c) | cycle-derived, ±5 % of the paper's | `deviates` (not the DMA: steady rounds are 76–100 % compute at 256c, so the gap is the kernels' own issue rate, the RAW stalls #141s counted (11–37 % of core-cycles at 256c) in code left untuned as D-0018 item 5 allows) | D-0021, D-0028 |
| memory stalls < 2 % (abstract) / 4 % (§1, §10) | ≤ 4 % (D-0021 item 3) | LSU (memory) stalls **0.6–1.4 %** of core-cycles in conv2d, dct and axpy, **5.0 %** in dotp, **8.9 %** in matmul (256c; mean 3.4 %); RAW 11–37 %, I$ 0.8–4.2 % | the same direction or order | `deviates` (matmul, the one kernel whose operands lie in every tile, meets bank conflicts (requests the interconnect refuses), as in the paper's own Fig. 14 (8 %, so the paper's claim does not hold per kernel either); dotp's 5 % is presumably its closing `amoadd` of 256 partial sums onto four words (unconfirmed)) | D-0021, D-0035 |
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

*matmul* (256 × 256) with a cold cache on the 256-core model, radix 16 and radix 8 (one
and three RO caches per group, `AxiRadix`, `RocEnable`) and radix 4, against the same
tree with no cache; the RO cache's line swept 128–1024 bit (`RocLineBits`); DMA transfers
of 16, 64 and 256 KiB each way on every variant
([Q-015](../../ndf/open/Q-015.md), [D-0034](../../ndf/decisions/D-0034.md)), recorded in
[`paper/data/axi.json`](../paper/data/axi.json) and condensed in
[`paper/data/derived_axi.json`](../paper/data/derived_axi.json). The baseline keeps the
tree's radix and drops the cache; a flat 64:1 single-port node (Q-015 reading 1b) is not built.

Criterion verdict: **`not reproduced`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| radix 8 / radix 16, over flat and cacheless (cold matmul, timed region) | 1.59× / 1.54× | **1.01× / 1.01×** (whole program 1.01× / 1.01×); radix 4 1.02× (256c) | cycle-derived, ±5 % of the paper's | `not reproduced` (the cold start costs 716 cycles, 0.5 % of the 146 k-cycle region on the cacheless tree (cold pass minus warm), so no tree can gain more; every variant falls within 1.00–1.02×, inside the run-to-run spread) | D-0034, D-0005, D-0019, D-0023 |
| RO cache best with a line at least the tile cache's (256 bit) | direction | 128 / 256 / 512 / 1024 bit at radix 16: **1.01 / 1.00 / 1.01 / 1.02×** — no line effect beyond the run-to-run spread (256c) | the same direction or order | `not reproduced` (the radix row's — the cold start is too small a share for any line to show) | D-0034 |
| DMA performance independent of the radix | direction | 16 / 64 / 256 KiB in: **129–135 / 325–331 / 1108–1114** cycles over radix 4, 8, 16 and cacheless; out the same within 6 cycles (256c) | the same direction or order | `reproduced` | D-0034, D-0019 |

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

Criterion verdict: **`not run`** — owed by #141q (power)

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: IPC | 0.88 | **0.77** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (bank conflicts and RAW stalls: LSU 9 % and RAW 11 % of core-cycles at 256c (#141s; 4–14 % and 3–9 % at 16c)) | D-0027, D-0018 |
| matmul: OP/cycle | 285 (= 1.113 per core) | **0.905** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's: OP per instruction is 1.18 against the paper's 1.27 (285 / 0.88 / 256)) | D-0027 |
| conv2d: IPC | 0.87 | **0.58** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (RAW stalls, 35 % of core-cycles at 256c (43–45 % at 16c) (#141s): a load's or MAC's consumer waits, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | D-0027 |
| conv2d: OP/cycle | 336 (= 1.312 per core) | **0.344** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's, and 0.60 OP per instruction against the paper's 1.51: each output pixel reloads its nine inputs (nine loads per nine MACs, no register reuse across the window), untuned as D-0018 item 5 allows) | D-0027 |
| dct: IPC | 0.93 | **0.63** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (RAW stalls, 32 % of core-cycles at 256c (32–33 % at 16c) (#141s): a load's or MAC's consumer waits, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | D-0027 |
| dct: OP/cycle | 168 (= 0.656 per core) | **0.317** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's, and 0.50 OP per instruction against the paper's 0.71: every MAC loads its coefficient from the stack beside its operand, untuned as D-0018 item 5 allows) | D-0027 |
| axpy: IPC | 0.76 | **0.52** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (RAW stalls, 37 % of core-cycles at 256c (35–39 % at 16c) (#141s): a load's or MAC's consumer waits, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); at 256c the barrier's 15 % sleep adds) | D-0027 |
| axpy: OP/cycle | 90 (= 0.352 per core) | **0.210** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's: OP per instruction is 0.41 against the paper's 0.46) | D-0027 |
| dotp: IPC | 0.74 | **0.53** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (RAW stalls, 30 % of core-cycles at 256c (30–34 % at 16c) (#141s): a load's or MAC's consumer waits, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); at 256c the barrier's 21 % sleep adds) | D-0027 |
| dotp: OP/cycle | 92 (= 0.359 per core) | **0.267** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's: OP per instruction is 0.51, the paper's 0.49) | D-0027 |
| power and GOPS/W, every kernel | Table 1 | not yet (no power stage) | technology-normalised (D-0020), ±25 % | `not run` — #141q | D-0020 |

### Fig. 13: scaling

Speed-up over the idealised single core (D-0021 item 5: one core alone on its share,
running the parallel run's own binary), as a fraction of ideal, with the final barrier
and without it.

Criterion verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: with barrier | ≈225 (= 88 % of ideal) | **85 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| matmul: without barrier | ≈231 (= 90 % of ideal) | **87 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| conv2d: with barrier | ≈234 (= 91 % of ideal) | **75 %** (256c) | plot read-off, ±5 % of the full axis | `deviates` (the baseline, not the cluster: VER-IDEAL-001's lone core is core 0, whose WPC columns include the image's border column 0, which no core computes, so its share is (WPC − 1)/WPC of every other core's: 3/4 at 256c (solo / parallel = 0.755), 7/8 on g4t2c2 (86 %) and 3/4 on the four-core-tile 16c clusters (73–76 %); scaled to a full share the cluster is at ≈100 % of ideal) | — |
| conv2d: without barrier | ≈256 (= 100 % of ideal) | **79 %** (256c) | plot read-off, ±5 % of the full axis | `deviates` (the baseline, not the cluster: VER-IDEAL-001's lone core is core 0, whose WPC columns include the image's border column 0, which no core computes, so its share is (WPC − 1)/WPC of every other core's: 3/4 at 256c (solo / parallel = 0.755), 7/8 on g4t2c2 (86 %) and 3/4 on the four-core-tile 16c clusters (73–76 %); scaled to a full share the cluster is at ≈100 % of ideal) | — |
| dct: with barrier | ≈235 (= 92 % of ideal) | **98 %** (256c) | plot read-off, ±5 % of the full axis | `deviates` (better: every dct access stays in the core's own tile and the shares are equal (D-0018 item 2), so the parallel run costs what the lone core's does (98 %) and 0.7 % of cycles sleep at the barrier) | — |
| dct: without barrier | ≈256 (= 100 % of ideal) | **99 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| axpy: with barrier | ≈195 (= 76 % of ideal) | **85 %** (256c) | plot read-off, ±5 % of the full axis | `deviates` (better: the barrier's sleep is about the paper's in cycles (≈510 per core against ≈620 implied by its 25 % of an IPC-0.76 run of our instruction count), but our run is longer by its RAW stalls, so the barrier is a smaller share (15 %)) | — |
| axpy: without barrier | ≈256 (= 100 % of ideal) | **100 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| dotp: with barrier | ≈190 (= 74 % of ideal) | **78 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| dotp: without barrier | ≈245 (= 96 % of ideal) | **98 %** (256c) | plot read-off, ±5 % of the full axis | `reproduced` | — |
| memory-bound kernels reach at least 75 % | ≥ 75 % | axpy **85 %**, dotp **78 %** of ideal with the barrier (256c) | the same direction or order | `reproduced` | — |
| about 10 % lost to synchronisation in compute-bound kernels | ≈ 10 % | matmul **2.6 %**, conv2d **4.3 %**, dct **0.6 %** of cycles asleep at the barrier (256c) | the same direction or order | `reproduced` | — |

### Fig. 14: cycle breakdown

Two readings. The first fifteen rows need no counters: issue (IPC) against the
paper's compute + control, sleep at the barrier against its synchronisation, and
1 − IPC − sleep against its I$ + LSU + RAW stalls. The thirty after them are VER-CNT-001's
classes, counted in the core (D-0035; #141s), from the 256-core re-run of 2026-11-03.
The two readings split the barrier differently: the first counts a core from its own
finish, the counters from its sleep, so the arrival `amoadd` on the shared counter is
synchronisation in the first and RAW in the second (D-0035 item 4).

Criterion verdict: **`deviates`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: compute + control | 88 % | **77 %** (256c) | share of cycles, ±5 points | `deviates` (issue is Table 1's IPC, so its cause: RAW 11 % and LSU 9 % of core-cycles stalled at 256c (#141s; LSU 4–14 % and RAW 3–9 % at 16c)) | — |
| matmul: synchronisation | 3 % | **3 %** (256c) | share of cycles, ±5 points | `reproduced` | — |
| matmul: stalls | 9 % | **20 %** (256c) | share of cycles, ±5 points | `deviates` (counted at 256c (#141s): RAW 11 %, LSU 9 %, I$ 1 % of core-cycles, against the paper's ≈1 % RAW; RAW is a load's or MAC's consumer waiting, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | — |
| conv2d: compute + control | 88 % | **58 %** (256c) | share of cycles, ±5 points | `deviates` (issue is Table 1's IPC, so its cause: RAW 35 % and LSU 1 % of core-cycles stalled at 256c (#141s; RAW 43–45 % at 16c)) | — |
| conv2d: synchronisation | 10 % | **4 %** (256c) | share of cycles, ±5 points | `deviates` (the cores' shares are equal and their run is longer by its RAW stalls, so the barrier's sleep is a smaller share) | — |
| conv2d: stalls | 2 % | **38 %** (256c) | share of cycles, ±5 points | `deviates` (counted at 256c (#141s): RAW 35 %, LSU 1 %, I$ 3 % of core-cycles, against the paper's ≈1 % RAW; RAW is a load's or MAC's consumer waiting, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | — |
| dct: compute + control | 93 % | **63 %** (256c) | share of cycles, ±5 points | `deviates` (issue is Table 1's IPC, so its cause: RAW 32 % and LSU 1 % of core-cycles stalled at 256c (#141s; RAW 32–33 % at 16c)) | — |
| dct: synchronisation | 3 % | **1 %** (256c) | share of cycles, ±5 points | `reproduced` | — |
| dct: stalls | 4 % | **36 %** (256c) | share of cycles, ±5 points | `deviates` (counted at 256c (#141s): RAW 32 %, LSU 1 %, I$ 3 % of core-cycles, against the paper's ≈1 % RAW; RAW is a load's or MAC's consumer waiting, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | — |
| axpy: compute + control | 75 % | **52 %** (256c) | share of cycles, ±5 points | `deviates` (issue is Table 1's IPC, so its cause: RAW 37 % and LSU 1 % of core-cycles stalled at 256c (#141s; RAW 35–39 % at 16c)) | — |
| axpy: synchronisation | 25 % | **15 %** (256c) | share of cycles, ±5 points | `deviates` (as Fig. 13's axpy row: about the paper's barrier in cycles, diluted by a run made longer by RAW stalls) | — |
| axpy: stalls | 0 % | **33 %** (256c) | share of cycles, ±5 points | `deviates` (counted at 256c (#141s): RAW 37 %, LSU 1 %, I$ 3 % of core-cycles, against the paper's ≈1 % RAW; RAW is a load's or MAC's consumer waiting, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | — |
| dotp: compute + control | 74 % | **53 %** (256c) | share of cycles, ±5 points | `deviates` (issue is Table 1's IPC, so its cause: RAW 30 % and LSU 5 % of core-cycles stalled at 256c (#141s; RAW 30–34 % at 16c)) | — |
| dotp: synchronisation | 22 % | **21 %** (256c) | share of cycles, ±5 points | `reproduced` | — |
| dotp: stalls | 4 % | **26 %** (256c) | share of cycles, ±5 points | `deviates` (counted at 256c (#141s): RAW 30 %, LSU 5 %, I$ 4 % of core-cycles, against the paper's ≈1 % RAW; RAW is a load's or MAC's consumer waiting, the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5)) | — |
| matmul: compute | 56 % | **45 %** (256c) | share of cycles, ±5 points | `deviates` (issue is 77 % against 88 %: the RAW and LSU stalls take the rest; of what issues, the compute share is about the paper's (59 % against its 64 %)) | D-0035 |
| matmul: control | 32 % | **32 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| matmul: synchronisation (counted) | 3 % | **3 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| matmul: I$ | 0 % | **1 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| matmul: LSU | 8 % | **9 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| matmul: RAW | 1 % | **11 %** (256c) | share of cycles, ±5 points | `deviates` (a load's or MAC's consumer waits: the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); D-0035 item 4 counts a load-use wait RAW) | D-0035 |
| conv2d: compute | 66 % | **24 %** (256c) | share of cycles, ±5 points | `deviates` (each output pixel reloads its nine inputs, so as many loads (control) issue as MACs (compute), 0.60 OP per instruction against the paper's 1.51 (Table 1), and RAW stalls take 35 %; untuned as D-0018 item 5 allows) | D-0035 |
| conv2d: control | 22 % | **33 %** (256c) | share of cycles, ±5 points | `deviates` (the conv2d compute row's: nine loads per nine MACs) | D-0035 |
| conv2d: synchronisation (counted) | 10 % | **4 %** (256c) | share of cycles, ±5 points | `deviates` (the run is longer by its RAW stalls, so the barrier's sleep is a smaller share (4 % by the sleep reading too)) | D-0035 |
| conv2d: I$ | 2 % | **3 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| conv2d: LSU | 0 % | **1 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| conv2d: RAW | 0 % | **35 %** (256c) | share of cycles, ±5 points | `deviates` (a load's or MAC's consumer waits: the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); D-0035 item 4 counts a load-use wait RAW) | D-0035 |
| dct: compute | 65 % | **18 %** (256c) | share of cycles, ±5 points | `deviates` (every MAC loads its coefficient beside its operand (control), and the fixed-point scaling `srai` counts control by D-0035 item 3; RAW stalls take 32 %) | D-0035 |
| dct: control | 28 % | **45 %** (256c) | share of cycles, ±5 points | `deviates` (the dct compute row's: a coefficient load per MAC and the scaling shifts) | D-0035 |
| dct: synchronisation (counted) | 3 % | **0 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dct: I$ | 2 % | **3 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dct: LSU | 1 % | **1 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dct: RAW | 1 % | **32 %** (256c) | share of cycles, ±5 points | `deviates` (a load's or MAC's consumer waits: the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); D-0035 item 4 counts a load-use wait RAW) | D-0035 |
| axpy: compute | 17 % | **16 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| axpy: control | 58 % | **35 %** (256c) | share of cycles, ±5 points | `deviates` (issue is 52 % against 75 %: the loads and stores wait out RAW stalls (37 %) instead of issuing; compute, which waits on them, is the paper's) | D-0035 |
| axpy: synchronisation (counted) | 25 % | **7 %** (256c) | share of cycles, ±5 points | `deviates` (the barrier's arrival: 256 `amoadd`s queue on one counter's bank and each core waits for its result, which D-0035 item 4 counts RAW, not synchronisation; the sleep reading above (finish to end) gives 15 %, and the gap, ≈285 cycles per core, is the order of that queue (inferred, not traced)) | D-0035 |
| axpy: I$ | 0 % | **3 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| axpy: LSU | 0 % | **1 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| axpy: RAW | 0 % | **37 %** (256c) | share of cycles, ±5 points | `deviates` (a load's or MAC's consumer waits: the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); D-0035 item 4 counts a load-use wait RAW; the barrier's arrival adds ≈8 points (the synchronisation row's)) | D-0035 |
| dotp: compute | 18 % | **20 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dotp: control | 56 % | **31 %** (256c) | share of cycles, ±5 points | `deviates` (issue is 53 % against 74 %: the loads wait out RAW stalls (30 %) instead of issuing; compute, which waits on them, is the paper's) | D-0035 |
| dotp: synchronisation (counted) | 22 % | **9 %** (256c) | share of cycles, ±5 points | `deviates` (the barrier's arrival: 256 `amoadd`s queue on one counter's bank and each core waits for its result, which D-0035 item 4 counts RAW, not synchronisation; the sleep reading above (finish to end) gives 21 %, and the gap, ≈335 cycles per core, is the order of that queue (inferred, not traced)) | D-0035 |
| dotp: I$ | 1 % | **4 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dotp: LSU | 3 % | **5 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0035 |
| dotp: RAW | 0 % | **30 %** (256c) | share of cycles, ±5 points | `deviates` (a load's or MAC's consumer waits: the core has no forwarding and the -O3 schedule ignores the 1/3/5-cycle loads (D-0007, D-0010, D-0018 item 5); D-0035 item 4 counts a load-use wait RAW; the barrier's arrival adds ≈12 points (the synchronisation row's)) | D-0035 |

### Fig. 15, §8.2.1: double-buffered kernels

The paper's IPC is its steady rounds'; ours is the whole run's, so it understates.
OP/cycle is the steady rounds' on both sides.

Criterion verdict: **`not reproduced`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul: IPC | 0.94 | **0.60** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the steady rounds are 98–100 % compute, so not the DMA: the compute phases issue at the single-round kernel's RAW-bound rate (Table 1), and lower still (0.60 against 0.77 single-round; candidates D-0028's smaller per-round blocks and the last core's handover, unconfirmed); ours is the whole run's IPC, the paper's the steady rounds') | D-0028 |
| matmul: OP/cycle (steady) | 306 (= 1.195 per core) | **0.703** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's: steady rounds are 99.7 % compute at the compute phase's issue rate) | D-0028 |
| conv2d: IPC | 0.98 | **0.46** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the steady rounds are 98–100 % compute, so not the DMA: the compute phases issue at the single-round kernel's RAW-bound rate (Table 1), and lower still (0.46 against 0.58; candidates D-0028's smaller per-round blocks and the last core's handover, unconfirmed); ours is the whole run's IPC, the paper's the steady rounds') | D-0028 |
| conv2d: OP/cycle (steady) | 381 (= 1.488 per core) | **0.410** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's, and Table 1's 0.60 OP per instruction (nine loads per output pixel)) | D-0028 |
| dct: IPC | 0.99 | **0.62** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the steady rounds are 98–100 % compute, so not the DMA: the compute phases issue at the single-round kernel's RAW-bound rate (Table 1), and lower still (0.62 against 0.64; candidates D-0028's smaller per-round blocks and the last core's handover, unconfirmed); ours is the whole run's IPC, the paper's the steady rounds') | D-0028 |
| dct: OP/cycle (steady) | 178 (= 0.695 per core) | **0.318** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the IPC row's, and Table 1's 0.50 OP per instruction (a coefficient load per MAC)) | D-0028 |
| axpy: compute share of a steady round | 35 % | **76 %** (256c) | share of cycles, ±5 points | `deviates` (more of each round computing: our compute phases run at about half the paper's rate (steady 0.16 OP/cycle/core against its single-round 0.35), so the transfers, at near the AXI's full rate (Fig. 10), hide behind them where the paper's rounds wait on memory) | D-0028 |
| dotp: compute share of a steady round | 51 % | **94 %** (256c) | share of cycles, ±5 points | `deviates` (more of each round computing: our compute phases run at about half the paper's rate (steady 0.22 OP/cycle/core against its single-round 0.36), so the transfers, at near the AXI's full rate (Fig. 10), hide behind them where the paper's rounds wait on memory) | D-0028 |
| double buffering beats single rounds | higher | lower (matmul IPC 0.60 against 0.77 single-round, 256c; 0.69–0.79 against 0.80–0.87 at 16c) | the same direction or order | `not reproduced` | D-0028 |
| DMA setup; L2 latency | ≈30 / 12 cycles | a transfer's fixed cost (`START`→`DONE` less its bytes at 256 B/cycle) **32** cycles in, at 8 and 16 KiB with four backends ([`dma.json`](../paper/data/dma.json), 256c; 31–33 at every count); L2 at 12 cycles by construction (+1 from the registered adapter) | cycle-derived, ±5 % of the paper's | `deviates` (by two cycles over ±5 %: our 32 include the L2's 13 (12 and D-0030's registered adapter) the other 19 are the request path and completion, not split further; the paper's ≈30 is rounded and does not say what it spans. Outbound costs more and grows with the backends (39 cycles at four, 8 KiB): P-0008's AW cycle per burst) | D-0013, D-0030, D-0033 |

### §8.2.2: applications

The losses are shares of the parallel run's core-cycles, D-0037's reading: the paper
defines none, but its shares add up with the fraction of ideal. Ours add up the same way,
with two terms the paper does not have. Ray tracing, of ideal 43.5 %: imbalance 6.7,
scheduling 0.8, alone 0.1, slower work 49.0. BFS, of ideal 11.0 %: imbalance 18.6,
scheduling 6.6, alone 49.8, extra instructions −0.1, slower instructions 14.0. Counting
changes the runs little: ray tracing's parallel cycles are 2.7 % over the uncounted run's,
BFS's 0.3 % under, so ray tracing's 43.5 % sits against the 45 % its row below reports.

Criterion verdict: **`not reproduced`**

| Quantity | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| ray tracing: fraction of ideal | 91 % | **45 %** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the scene's sphere table is `const`, so the link script puts it in L2 (`.rodata`), and every ray reads it there: at 256c each pixel takes 2.1× the serial run's cycles (54.2 M busy core-cycles against 26.0 M serial), at 16c 1.0×. With the table copied into L1 the parallel run takes 109 k cycles, 93 % of ideal; what is left is imbalance (9–24 pixels per core, the slowest core 15 % over the mean). Measured 2026-11-03 with per-pixel `rdcycle` counts) | D-0029 |
| BFS: fraction of ideal | 51 % | **11 %** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (Amdahl: the timed region opens with core 0 resetting `level` and `claimed` for all 8 192 vertices, about 45 k of the 82 k cycles (a fifth at 16c's 512); the search itself, 36 k cycles over six levels with a barrier each, is 25 % of ideal, since four frontiers (1, 16, 249 and 12 vertices) are narrower than the 256 cores. Measured 2026-11-03 with per-level `rdcycle` stamps) | D-0029 |
| histogram equalization: fraction of ideal | 40 % | **7 %** (256c) | cycle-derived, ±5 % of the paper's | `deviates` (the schedule (D-0029): the histogram stage is eight tasks, one per partial histogram, so 248 cores idle through its 154 k of the 314 k cycles (49 %); the pipeline's serial parts (its preamble of buffer checks and zeroing the partials, 34 k; merging them and the CDF scan, 31 k) are another 21 %; the output's four-row strips make 64 tasks of 1 024 pixels, 95 k. One-row strips (256 tasks) cut that stage only to 82 k, 4.7× the serial per-pixel rate (unconfirmed: the skewed image's few hot CDF bins sit in few banks). Measured 2026-11-03 with `rdcycle` stamps around each `halide_do_par_for`) | D-0029 |
| ray tracing: lost to imbalance | 3 % | **6.7 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0029, D-0037 |
| ray tracing: lost to dynamic scheduling | 6 % | **0.8 %** (256c) | share of cycles, ±5 points | `deviates` (a dispatch is cheap against a pixel here: about 93 cycles (379 k core-cycles over 4 096 `schedule(dynamic, 1)` pixels) against 6 342 serial cycles per pixel, and the pixels' doubled cost from reading the sphere table in L2 halves the share further. Inferred from those counts; the paper gives neither its scene nor its chunk size, and our scene is invented (D-0029)) | D-0029, D-0037 |
| BFS: lost to imbalance | 17 % | **18.6 %** (256c) | share of cycles, ±5 points | `reproduced` | D-0029, D-0037 |
| BFS: lost to extra instructions for shared structures | 32 % | **-0.1 %** (256c) | share of cycles, ±5 points | `not reproduced` (the claimed loss is absent: the parallel run's work executes 1 032 470 instructions to the serial run's 1 038 906, because our shared structures are one `amoswap.w` per first claim and one `amoadd.w` per queued vertex. Our BFS loses its cycles elsewhere: 49.8 % to core 0's serial reset of the flags and 14.0 % to the same instructions running slower. The paper's code is not ours (D-0029)) | D-0029, D-0037 |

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
