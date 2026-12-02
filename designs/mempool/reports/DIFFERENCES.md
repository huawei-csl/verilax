# MemPool (`mempool`): how this repository's results differ from the paper's

TODO #R9, task 2, variant `mempool` (the paper alone: the article and its arXiv source, [D-0001](../ndf/decisions/D-0001.md)).
This file is the companion of the paper with our results put in: the original's
text, figures and tables with this repository's numbers, kept in the private repo at
`docs/reports-internal/mempool-paper/mempool/` (`paper.pdf`, and `paper-marked.pdf`
with its changes marked) because the text is the paper's own (arXiv 2303.17742v2, under arXiv's
non-exclusive licence, not a CC one). Its figures, tables and numbers
are drawn here, in [`paper/`](paper/), by `paper/scripts/make_figures.py`. Once TODO #141h's reproduction report exists, this file
becomes its weekly refresh rather than a second copy.

| Edition | Date | Session | Records |
| --- | --- | --- | --- |
| 1 (first) | 2026-10-28 | 25092a20 | [`paper/data/runs.json`](paper/data/runs.json) (56 RTL runs, commit `035d026`, 2026-10-28 10:40 UTC), [`paper/data/tile.json`](paper/data/tile.json) (the tile routed 2026-10-24) |
| 2 | 2026-11-03, refreshed 2026-11-04 | 522db49a (the refresh) | adds [`paper/data/net.json`](paper/data/net.json), [`paper/data/dma.json`](paper/data/dma.json), [`paper/data/axi.json`](paper/data/axi.json), [`paper/data/runs256.json`](paper/data/runs256.json) |
| 3 | 2026-11-07 | 978eeb96 | adds [`paper/data/gaps256.json`](paper/data/gaps256.json) (commit `911c62c`, 2026-11-06 21:07 UTC) |
| 3, refreshed | 2026-11-14 | f4b995a4 | no new record; D-0039's AXI slices noted as postdating every record |
| 3, refreshed | 2026-11-19 | 105f8004 | no new record; D-0040's wider group channels added as a deviation |
| 3, refreshed | 2026-11-21 | 6695f256 | no new record; D-0031's tile-macro group and D-0036's RO-cache macro carried into the deviations table |
| 3, refreshed | 2026-11-22 | verilax-R9 | no new record; D-0041's power method (the routed tile inside the RTL cluster) added as a deviation |
| 4 | 2026-11-23 | verilax-R9 | adds [`paper/data/power_tile.json`](paper/data/power_tile.json) (#141q, commit `f84f1a8`, 2026-11-22 11:19 UTC) and [`paper/data/power_tile_breakdown.json`](paper/data/power_tile_breakdown.json) (D-0042, 2026-11-22 12:52 UTC): Table 1's power columns and Fig. 17 for one tile |

**Changes since the last edition:** none. This is the first edition, so no
placeholder was filled and no number moved. Later on 2026-10-28 (TODO #141j) the
placeholders of Figs. 1, 2, 3, 8 and 9 were replaced by diagrams drawn for this
implementation; no number moved. On 2026-10-30 (TODO #141k) Figs. 4 and 5 were
run at 256 traffic generators, recorded in [`paper/data/net.json`](paper/data/net.json)
and drawn; their rows below have verdicts. On 2026-11-02 (TODO #141p) Table 1,
Figs. 13–15 and §8.2.2 got the 256-core cluster's record,
[`paper/data/runs256.json`](paper/data/runs256.json) (20 RTL runs on `g4t16c4`, commit
`051cd9b`, 2026-10-30 17:58 UTC; it predates #141s's class counters), drawn as the
`*_256` figures and tables; those rows now carry verdicts, the 16c values beside them. On 2026-11-03 (TODO #141h) Fig. 15's DMA-setup row got its number from #141n's [`paper/data/dma.json`](paper/data/dma.json): 32 cycles in, `deviates` by two. On 2026-10-29 the paper's base text moved from
the IEEE PDF to the arXiv version (see **Source** below); no paper value and no
number of ours moved.

**Edition 3 (2026-11-07), against edition 2's refresh:** no placeholder was filled
and no figure moved; the paper's text took two records of #141h's. The original's
split of the applications' losses is back in §8.2.2 with our numbers (ray tracing
6.7 % imbalance and 0.8 % scheduling; BFS 18.6 % imbalance and −0.1 % extra
instructions), and the sentences that replaced it say what is left: 49 % slower
work for ray tracing, 50 % waiting on a serial reset for BFS. Edition 2 said ray
tracing's loss was "neither the imbalance nor OpenMP's scheduling"; imbalance is
6.7 %, so that overstated it. The paper's "at most five cycles" stays the original's
sentence, now with VER-LAT-001's 16 384-load sweep behind it, quoted on the first page.

## How to read the verdicts

- **Source.** Since 2026-10-29 the paper's text is the arXiv version, 2303.17742v2
  (28 Nov 2023), from its LaTeX source at
  `docs/reports-internal/papers/arxiv-2303.17742v2/src/main.tex`, published as IEEE TC
  72(12), 2023, `tc23`, DOI 10.1109/TC.2023.3307796. Section and table numbers are
  arXiv's (§8.2.1, Table 1), not the IEEE PDF's roman ones (§VIII-B-1, Table I); every
  paper value quoted here is the same in both, the plotted ones checked against the
  arXiv source's own figures.
  Its values here are the ones restated in
  [`ndf/50-verification/acceptance.md`](../ndf/50-verification/acceptance.md). A
  `≈` marks a value read off a plot.
- **Ours.** Every number comes from the two records above, through
  `paper/scripts/make_figures.py` (`paper/data/derived.json` holds the derived
  values).
  - **Reduced clusters.** Results marked *16c* come from RTL simulation of the
    three 16-core reduced clusters `g4t2c2`, `g1t4c4` and `g2t2c4`, weak-scaled
    so that each core does one 256-core core's work ([D-0027](../ndf/decisions/D-0027.md)).
    A range spans the three clusters.
  - **The full cluster.** Results marked *256c* come from RTL simulation of the
    paper's 256-core cluster `g4t16c4` (TODO #141p), condensed into
    `paper/data/derived256.json`. A 256c value gives the verdict.
  - **Comparison.** Per-core values are set against the paper's divided by 256.
    Speed-ups are compared as a fraction of ideal.
- **Normalisation** follows [D-0020](../ndf/decisions/D-0020.md). Cycle-derived
  values are compared directly. Frequency is in FO4 gate delays per cycle, area
  in kGE and shares, and power and energy as shares and ratios to `add`.
- **Verdicts.** They are VER-TOL-001's four, as fixed by
  [D-0021](../ndf/decisions/D-0021.md): `reproduced`, `deviates`,
  `not reproduced` and `not run`.
  - Every paper criterion is about the 256-core cluster. A 16-core result can
    therefore only *indicate* a verdict, and the verdict column says
    **`not run`** until the 256-core run exists (TODO #141g; for Table 1 and
    Figs. 13–15 it does, #141p).
  - The indication comes after the arrow, for example `not run → indicates deviates`.
- **ASAP7 against 22FDX is a known limitation.** Absolute mm², W, MHz and
  GOPS/W are never judged ([D-0020](../ndf/decisions/D-0020.md), "What was spent").

## Per figure, table and headline claim

### Headline claims (abstract, §1, §10)

| Claim | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| L1 within at most 5 cycles at zero load | 1 / 3 / 5 cycles | **1 / 3 / 5** at 256c, every core to one bank of every tile with one request in the system: 16 384 loads, min = max in each class. Every core reads all 1 024 banks correctly | exact | `reproduced` | D-0003, D-0014 |
| 600 MHz at TT = 60 gate delays | 60 | the stale tile: 339 MHz at TT = **≈150 FO4** (FO4 = 19.6 ps, read from the ASAP7 TT library). The cluster has not been routed | gate delays (FO4) per cycle, ±25 % | `not run` (the cluster is owed by #141f). The tile alone indicates `deviates`, about 2.5× | D-0006, D-0020 |
| 229 GOPS, 180 GOPS/W (2dconv double-buffered) | 229 GOPS, 180 GOPS/W | not yet (needs post-layout power) | GOPS/W → OP per add-equivalent | `not run` (#141e, #141f, #141g) | D-0020 |
| IPC 0.96 / "up to 96 %" utilisation (§1, §10; the double-buffered runs) | 0.96 | double-buffered whole-run IPC **0.32–0.62** (256c; 16c 0.37–0.79) | direct, ±5 % | `deviates` (the steady rounds are 82–100 % compute, so the loss is the kernels' own issue rate, Fig. 14) | D-0021 item 4, D-0028 |
| Memory stalls "< 2 %" (abstract) / "4 %" (§1, §10) | ≤ 4 % (D-0021 item 3) | all stalls together **12–46 %** of core-cycles (16c). Memory stalls cannot yet be split from RAW and instruction-path stalls | share of cycles | not a criterion. Our number is **not consistent** with the paper's, even as an upper bound | D-0021 item 3 |
| 12.8 mm², 482 MHz worst case (§6.2) | 12.8 mm² | not yet (no cluster layout) | kGE; SS period as the 482/600 ratio | `not run` (#141f) | D-0020 |

### Fig. 1, 2, 3, 8, 9: architecture diagrams

These are drawings, not results. Since 2026-10-28 (TODO #141j) each is drawn for
this implementation by `paper/scripts/draw_diagrams.py` (TikZ), which reads the
counts and widths from the RTL's defaults (`mempool_cluster.sv`, `mp_group.sv`,
`mp_dma.sv`, `mempool_pkg.sv`'s directions) and stops if they disagree with the
NDF's `PRM-*` defaults; a changed parameter redraws them. Where ours differs, the
caption says so. The verdict judges the structure drawn against the paper's.

| Figure | What is drawn | Differs from the paper's figure | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Fig. 1, hierarchy | tile (4 cores, L0 4×256 b, L1 I$ 2 KiB 2-way, 16 banks, 9×16 tile crossbar, 4 remote ports), group (16 tiles, local/E/N/NE 16×16 crossbars, AXI node with RO cache, 4 DMA backends), cluster (4 groups, g⊕1/2/3 links), system | the system (L2, control registers, boot ROM) is a simulation model; the DMA frontend, splitter and top distributor are drawn in the cluster | `reproduced` | D-0003, D-0005, D-0008, D-0022 |
| Fig. 2, topologies | Top1, Top4, TopH, sized from the parameters | only TopH is built; its tile crossbar is 9×16, with the DMA port. Top1 and Top4 exist in simulation, as configurations of the same tile joined by butterflies | `reproduced` | D-0003, D-0032 |
| Fig. 3, scrambling | the bit fields at `s` = 6, `t` = 6, `b` = 4; the map in 64 B cells for all 64 tiles | the paper draws four tiles at word granularity; ours all 64 at one tile row per cell | `reproduced` | D-0012 |
| Fig. 8, AXI tree | radix 16, one 8 KiB RO cache (crossbar, cache, bypass, mux), outer node | the DMA backends join after the cache, on its bypass side, not as leaves beside the tiles; no cluster-level node, the four group ports go to the system crossbar | `deviates` | D-0005, D-0019 item 2, D-0023 |
| Fig. 9, DMA | frontend (queue of 2), splitter (4 KiB lines), cluster distributor 1:4, group distributor 1:4, 4 backends of 4 tiles each | the frontend's registers and the backend's four slots are this tree's own design, in 64 B units | chain `reproduced`; internals `deviates` | D-0015, D-0025 |

### Fig. 4: topology study (VER-NET-001)

256 traffic generators in place of the cores, on TopH as built and on Top1 and
Top4 as configurations of the same tile; λ = 0.01–0.50 in steps of 0.01, each
point 10 000 cycles after 1 000 of warm-up. Latency is counted from generation,
as the paper's plot data shows Fig. 4 counts it
([D-0032](../ndf/decisions/D-0032.md)). The paper's values are its text's; its
plot data, in the arXiv source, agrees with them.

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Saturation, TopH | 0.40 req/core/cycle | **0.392** | `reproduced` (−2 %) | D-0014, D-0032 |
| Saturation, Top4 | ≈0.37 | **0.300** | `deviates` (−19 %): our butterfly switches are unbuffered but for the midway register, so a blocked head blocks its input. The paper does not say what its switches buffer | D-0032 |
| Saturation, Top1 | 0.10 | **0.085** | `deviates` (−15 %), the same cause | D-0032 |
| Ranking TopH > Top4 > Top1; TopH's latency below Top4's at every load | (text) | **holds** at every load | `reproduced` | D-0032 |
| Zero-load average latency, TopH / Top4 / Top1 | 4.47 / 4.93 / 4.95 (plot data) | **4.49 / 4.96 / 5.04** | `reproduced` (±5 % of the 20-cycle axis) | D-0014 |
| TopH average latency ≤ 6 cycles up to λ = 0.35 | 6 (6.11 in its data) | **7.1** (5.5 counted from issue) | `deviates` (+18 %): the queueing at the port, presumably D-0014's two-class bank arbiter | D-0014, D-0032 |
| VER-NET-001 as a whole | | | `deviates` | |

### Fig. 5: hybrid addressing under load (VER-HYB-001)

TopH with 256 generators. A request goes uniformly into the generator's own
tile's 4 KiB sequential region with probability `p_local`, and otherwise
uniformly over every other SPM word. λ = 0.01–1.00 in steps of 0.01.

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Saturation at p_local = 0 / 25 / 50 / 75 / 100 % | ≈0.40 / 0.52 / 0.65 / 0.77 / 0.92 (plot data 0.401 / 0.514 / 0.641 / 0.756 / 0.906) | **0.391 / 0.466 / 0.600 / 0.765 / 0.907** | `deviates`: 0, 75 and 100 % are inside ±0.05 (5 % of the axis), while 25 % (−0.054) and 50 % (−0.050) sit at the edge or just past it. Mixed traffic is where D-0014's arbiter favours incoming remote requests over the tile's own | D-0012, D-0014, D-0032 |
| Zero-load latency falls with p_local | 4.47 / 3.59 / 2.75 / 1.87 / 1.00 (plot data) | **4.49 / 3.63 / 2.75 / 1.87 / 1.01** | `reproduced` | D-0032 |
| "25 % stack accesses gain up to 27 %" | 27 % | **+19 %** (saturation at 25 % over 0 %; no program on cores, D-0032 item 6) | `deviates`, the same cause | D-0012, D-0032 |
| VER-HYB-001 as a whole | | | `deviates` | |
| The address map is a bijection, and sequential regions stay in their tile (VER-ADDR-001) | (the design's claim) | **passes** for every legal `s` (`tests/test_addressing.py`) | `reproduced` (functional) | D-0012 |

### Fig. 6, Fig. 7, §4.2: instruction-cache ablation (VER-IC-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Areas: Baseline / 2-Way / L1-Tag Latch / L1-All Latch / L1-Tag+L0 Latch / Serial L1 | 149 / 163 / 161 / 217 / 153 / 123 kGE | not yet: only Serial L1 is built, with flip-flops in place of latches | `not run` (#141g, #141f) | D-0004, D-0026 |
| Power saved per tile, small / big kernel | −5.9 mW (−75 %) / −4.4 mW (−48 %) | not yet (the `power` stage runs for the routed tile since 2026-11-22, D-0041, but the ablation's variants are not built) | `not run` (#141e, #141f, #141g) | D-0020 |
| Performance, final vs baseline | +2 % | not yet | `not run` (#141g) | D-0024 |
| Tile energy, small / big | ≈ −28 % / ≈ −24 % | not yet | `not run` | — |

### §5.5: AXI radix and RO cache (VER-AXI-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Radix 8 / radix 16 over flat, cacheless (cold *matmul*, 256 × 256, 256 cores) | 1.59× / 1.54× | 1.01× / 1.01× (timed region; whole program 1.01× / 1.01×); radix 4 1.02× | `not reproduced` — the size is out of ±5 % and the ranking is not radix 8 first; cause: the cold start costs 716 cycles, 0.5 % of the 146 k-cycle region on the cacheless tree (cold pass minus warm), so no tree can gain more, and every variant falls within 1.00–1.02×, inside the run-to-run spread | D-0034, D-0005, D-0019, D-0023 |
| RO cache best with a line ≥ the tile cache's (256 bit) | direction | 128 / 256 / 512 / 1024 bit at radix 16: 1.01 / 1.00 / 1.01 / 1.02× — no line-width effect beyond the spread | `not reproduced` — same cause | D-0034 |
| DMA performance independent of the radix | direction | 16 / 64 / 256 KiB in: 129–135 / 325–331 / 1108–1114 cycles over radix 4, 8, 16 and cacheless; out the same within 6 cycles | `reproduced` | D-0034, D-0019 item 2 |

### Fig. 10: DMA backend count (VER-DMA-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Utilisation 8 KiB → 512 KiB, 1, 2, 4 backends | ≈53 → ≈99 % | **L2 → SPM: 50 → 96.6 %** at each count (within 3 points everywhere). SPM → L2: 49 → 93 % (1), 48 → 88 % (2), 45 → 79 % (4): one `AW` cycle per write burst at the outer node (P-0008) | in `reproduced`; out `deviates` | D-0025, D-0033 |
| Utilisation, 8 backends | ≈50 → ≈98 % | L2 → SPM: 50 → 96.6 % (within 1.7 points); SPM → L2: 40.5 → 66.0 % (2-beat bursts) | in `reproduced`; out `deviates` | D-0033 |
| Collapse at 16 backends | ≈35 → ≈50 % | **SPM → L2: 33.7 → 49.6 %** (within 1.3 points): single-beat bursts, one `AW` cycle each. L2 → SPM does not collapse (50 → 95.6 %): the L2 model takes an `AR` every cycle | out `reproduced`; in `deviates` | D-0033, Q-014 |
| How measured | not stated | the 256-core model per backend count (`NumDmaBackends`), each transfer alone, window from the frontend's `START` to its `DONE`, bytes over 64 B × 4 ports × window; `paper/data/dma.json` (`measure_dma.py`), Fig. 10 drawn by `make_figures.py` | — | Q-014, D-0033 |

### Fig. 11, Fig. 12: floorplan and area (VER-AREA-001)

| | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| Group and cluster die shots | a group and the cluster | only **one tile** is routed (ORFS image in the paper as its own figure), and it is stale | — | `not run` (#141f) | D-0006 |
| Tile area | 699 kGE, of which 265 kGE are SPM banks | stale tile: **267 kGE** of standard cells, plus 17 FakeRAM macros of 5 425 µm². That is **329 kGE** with the macros counted as area. Correcting for flip-flops instead of latches subtracts 9.8 kGE | kGE (NAND2x1 = 0.08748 µm²), ±25 % | `not run`. The tile alone indicates `deviates`, at 0.47× | D-0006, D-0020, D-0026 |
| Group 12 MGE; cluster 12.8 mm² | 12 MGE / 12.8 mm² | not yet; the group is sixteen hardened tile macros plus the glue, not flat (D-0031), so it pays a halo per tile and routes the remote interconnects around the tiles; its die is 1733 × 1733 µm (3.00 mm²) by D-0044's channels and margins, chosen for routability, so its area is not a minimum | kGE | `not run` (#141f) | D-0031, D-0040, D-0044 |
| Shares (tiles, interconnect, DMA; cores, banks, I$ within a tile) | Fig. 12 | not yet: no hierarchical area report | ±10 points | `not run` (#141f) | — |

### Table 1: kernels (VER-KERN-001)

| Kernel | IPC: paper / ours 256c (16c) | OP/cycle/core: paper ÷ 256 / ours 256c (16c) | Power, GOPS/W | Verdict (IPC; OP/cycle) | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul | 0.88 / **0.77** (0.80–0.86) | 1.113 / **0.910** (0.92–0.98) | tile **38.9 mW**, **31** GOPS/W (paper: cluster 1.67 W, 103); not judged | `deviates` (−12 %; −18 %) | D-0027, D-0018 |
| 2dconv | 0.87 / **0.58** (0.49–0.52) | 1.312 / **0.344** (0.41–0.43) | tile **38.4 mW**, **12** GOPS/W (paper: cluster 1.27 W, 159); not judged | `deviates` (−34 %; −74 %) | D-0027 |
| dct | 0.93 / **0.64** (0.64–0.66) | 0.656 / **0.322** (0.32–0.33) | tile **39.0 mW**, **11** GOPS/W (paper: cluster 1.09 W, 92); not judged | `deviates` (−31 %; −51 %) | D-0027 |
| axpy | 0.76 / **0.52** (0.58–0.59) | 0.352 / **0.213** (0.23–0.26) | tile **37.1 mW**, **8** GOPS/W (paper: cluster 1.51 W, 36); not judged | `deviates` (−31 %; −40 %) | D-0027 |
| dotp | 0.74 / **0.52** (0.64–0.68) | 0.359 / **0.269** (0.34–0.35) | tile **36.4 mW**, **10** GOPS/W (paper: cluster 1.50 W, 37); not judged | `deviates` (−30 %; −25 %) | D-0027 |

IPC here counts barrier sleep (D-0021 item 4). It is measured with `minstret`
in an instrumented copy of the kernels (`paper/scripts/measure.py`). Power and
GOPS/W are one routed tile's, from [`paper/data/power_tile.json`](paper/data/power_tile.json)
(#141q, D-0041): the tile at 333 MHz, ASAP7 TT, its activity from the 256-core RTL
run, and its GOPS/W its 1/64 of the kernel's operations over its own power. They
omit the group, cluster and L2 power, so they bound the cluster's from above, and
D-0020 never judges absolute power or GOPS/W; the normalised form (OP per
add-equivalent) needs Fig. 16's `add` energy (#141r). The tile draws 36.4–39.0 mW
whatever the kernel: its SRAM macros' 17.4 mW (45 % on matmul) and its clock
tree's 8.1 mW (21 %) do not move with the workload (FakeRAM's flat per-edge energy,
an ungated clock). 64 such tiles alone would draw 2.49 W on matmul, against the
paper's 1.67 W for the whole cluster. At 256 cores IPC falls against 16c for matmul, axpy and dotp:
the barrier's sleep, which counts as zero issue, grows with the core count (Fig. 14).

### Fig. 13: scaling (VER-SCALE-001)

As a fraction of ideal, with the barrier / without it. D-0021 item 5 defines
the idealized core: one core alone on its share of the problem, running the
parallel run's own binary. Until TODO #149 it ran a separately compiled one,
whose loop sat elsewhere in the L0; that put axpy at 99–105 % of ideal and
moved dct and dotp by under a point. Code placement still moves a run by
a few percent (matmul on `g4t2c2` gained 3 % when the instrumentation
changed, and lost 5 % when #141s's counter reads went in, D-0035), now the
same way in both runs of a bar.

| Kernel | Paper (256c, ≈) | Ours 256c (16c) | Tolerance ±5 points of axis | Verdict |
| --- | --- | --- | --- | --- |
| matmul | 88 / 90 % | **85 / 87 %** (83–91 / 85–95 %) | inside | `reproduced` |
| 2dconv | 91 / 100 % | **75 / 79 %** (73–86 / 79–89 %) | outside, lower | `deviates` (lower) |
| dct | 92 / 100 % | **98 / 99 %** (99–100 / 99–100 %) | with the barrier, outside (higher) | `deviates` (better) |
| axpy | 76 / 100 % | **85 / 100 %** (97 / 99 %) | with the barrier, outside (higher) | `deviates` (better) |
| dotp | 74 / 96 % | **78 / 98 %** (95–97 / 98–100 %) | inside | `reproduced` |
| Text claim: memory-bound kernels reach at least 75 % | ≥ 75 % | axpy **85 %**, dotp **78 %** | direction | `reproduced` |
| Text claim: about 10 % is lost to synchronisation in compute-bound kernels | ≈ 10 % | **0.6–4.3 %** of cycles asleep at the barrier (≤ 7.5 % at 16c) | direction | `reproduced` (a smaller loss) |

### Fig. 14: cycle breakdown (VER-BRK-001)

| Kernel | Paper: compute+control / sync / stalls (I$+LSU+RAW), % | Ours: issue (IPC) / sync / stalls together, %, 256c (16c) | Verdict |
| --- | --- | --- | --- |
| matmul | 88 / 3 / 9 | **77 / 3 / 20** (80–86 / 1–4 / 13–17) | `deviates` (issue −11 points, stalls +11) |
| 2dconv | 88 / 10 / 2 | **58 / 4 / 38** (49–52 / 3–7 / 44–46) | `not reproduced` (the paper's text says stalls are negligible) |
| dct | 93 / 3 / 4 | **63 / 1 / 36** (64–66 / 0.1 / 34–36) | `not reproduced` |
| axpy | 75 / 25 / 0 | **52 / 15 / 33** (58–59 / 2 / 39–40) | `not reproduced` |
| dotp | 74 / 22 / 4 | **53 / 21 / 26** (64–68 / 3 / 29–34) | `not reproduced` (synchronisation reproduced) |

"Stalls together" is 1 − IPC − sleep. The six classes of VER-CNT-001, counted
in the core (D-0035, #141s), split it; `paper/figures/fig14_breakdown.pdf`
draws them at 16 cores and `paper/figures/fig14_breakdown_256.pdf` at 256, from
the re-run of `make measure256` (2026-11-03, #141s):

| Kernel | Paper: compute / control / sync / I$ / LSU / RAW, % | Ours 256c (16c), % | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| matmul | 56 / 32 / 3 / 0 / 8 / 1 | **45 / 32 / 3 / 1 / 9 / 11** (46–49 / 34–36 / 1–4 / 0–1 / 4–14 / 3–9) | `deviates` (compute −11 points, RAW +10; control, sync, I$ and LSU inside) | D-0035 |
| 2dconv | 66 / 22 / 10 / 2 / 0 / 0 | **24 / 33 / 4 / 3 / 1 / 35** (21 / 28–30 / 3–7 / 1 / 0 / 43–45) | `not reproduced` (RAW 35 points; a load per MAC) | D-0035 |
| dct | 65 / 28 / 3 / 2 / 1 / 1 | **18 / 45 / 0 / 3 / 1 / 32** (18 / 46–48 / 0 / 1–3 / 0–1 / 32–33) | `not reproduced` (RAW 31 points; compute counts only register-register arithmetic) | D-0035 |
| axpy | 17 / 58 / 25 / 0 / 0 / 0 | **16 / 35 / 7 / 3 / 1 / 37** (12–13 / 44–45 / 2 / 2–7 / 0 / 35–39) | `not reproduced` (RAW, not control or synchronisation) | D-0035 |
| dotp | 18 / 56 / 22 / 1 / 3 / 0 | **20 / 31 / 9 / 4 / 5 / 30** (17–18 / 43–48 / 1–2 / 2–3 / 0–1 / 30–34) | `not reproduced` (RAW, not control or synchronisation) | D-0035 |

What the split shows: the stalls the three-part reading could not place are
**RAW**, almost all of them — a load's consumer waiting for its data (the
core has no forwarding and 1/3/5-cycle loads, D-0007, D-0010), and a MAC's
consumer waiting for the IPU. The paper's RAW is about 1 % everywhere. The
memory-bound kernels' missing synchronisation is the barrier: at 16 cores
every core finishes within a few cycles of the others, where the paper's
256 lose a quarter of the time there. At 256 cores the barrier's cost appears,
but split: the counters put a core's wait for its arrival `amoadd`, queued
with 255 others on the counter's bank, in RAW (D-0035 item 4), and only the
sleep after it in synchronisation. So axpy counts 7 % synchronisation where
the sleep reading (from each core's finish) gives 15 %, dotp 9 % against 21 %;
the gap, about 285 and 335 cycles per core, is the order of that queue
(inferred, not traced).

### Fig. 15, §8.2.1: double-buffered kernels (VER-DBUF-001)

| Kernel | Paper, steady rounds | Ours 256c (16c) | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| matmul | IPC 0.94; 306 OP/cycle = 1.195 per core | whole-run IPC **0.60** (0.69–0.79); steady **0.703** OP/cycle/core (0.81–0.95); computing **99.7 %** of each steady round (99 %) | `deviates` | D-0028 |
| 2dconv | IPC 0.98; 381 OP/cycle = 1.488 per core | **0.46** (0.46–0.50); **0.410** (0.41–0.43); **98 %** (99 %) | `deviates` | D-0028 |
| dct | IPC 0.99; 178 OP/cycle = 0.695 per core | **0.62** (0.63–0.65); **0.318** (0.32–0.33); **99.6 %** (100 %) | `deviates` | D-0028 |
| axpy | compute phases 35 % of a steady round | computing **82 %** of a steady round (65–93 %) | `deviates` (more of each round spent computing) | D-0028 |
| dotp | compute phases 51 % of a steady round | **94 %** (72–93 %) | `deviates` | D-0028 |
| Text claim: double buffering beats single rounds | higher | **lower** (matmul IPC 0.60 against 0.77 single-round; 16c 0.69–0.79 against 0.80–0.87) | `not reproduced` | D-0028 |
| DMA setup ≈ 30 cycles; L2 at 12 cycles | 30 / 12 | a transfer's fixed cost (`START`→`DONE` less its bytes at 256 B/cycle) **32** cycles in, at 8 and 16 KiB with four backends (`dma.json`, 256c; 31–33 at every count), of which 13 are the L2's (12, +1 from D-0030's registered adapter); outbound 39 at four backends (P-0008) | `deviates` — two cycles over ±5 % of a rounded value whose span the paper does not give | D-0013, D-0030, D-0033 |

### §8.2.2: applications (VER-APP-001)

| Application | Paper, % of ideal (256c) | Ours 256c: speed-up of 256 (% of ideal); 16c: of 16 | Tolerance | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| ray tracing | 91 % | **114.4× (45 %)**; 16c 15.0–15.3× (94–96 %) | ±5 % | `deviates` (lower, −51 %) | D-0029 (invented scene, 16 pixels per core) |
| BFS | 51 % | **28.1× (11 %)**; 16c 7.4–8.6× (46–53 %) | ±5 % | `deviates` (lower, −78 %) | D-0029 (8 192 vertices at 256c) |
| histogram equalization | 40 % | **18.1× (7 %)**; 16c 4.5–4.7× (28–29 %) | ±5 % | `deviates` (lower, −82 %) | D-0029 (Halide through its C backend, eight partial histograms) |

The applications are where 16 cores misled: all three lose most of their
efficiency between 16 and 256 cores. Per-pixel, per-level and per-stage
`rdcycle` stamps at 256 cores (2026-11-03) name the causes; none is the
runtime's lock.

- **Ray tracing** reads its `const` sphere table from L2, where the link script
  puts `.rodata`. At 256 cores that read is contended: each pixel takes 2.1× the
  serial run's cycles (1.0× at 16). With the table copied into L1 the run takes
  109 k cycles, 93 % of ideal.
- **BFS** opens its timed region with core 0 resetting two flags for each of the
  8 192 vertices: about 45 k of its 82 k cycles. The search itself is 25 % of
  ideal, since four of its six frontiers (1, 16, 249 and 12 vertices) are
  narrower than the core count.
- **Histogram equalization** is bound by its schedule (D-0029). The histogram
  stage is eight tasks, one per partial histogram: 49 % of the run with 248
  cores idle. The serial parts (buffer checks, zeroing and merging the partials, the CDF scan)
  are 21 %. The output's 64 four-row strips are the rest. One-row strips help
  little, because the stage then runs at 4.7× the serial per-pixel cost
  (unconfirmed: hot CDF bins of the skewed image).

The paper's split of the losses, as shares of the parallel run's core-cycles
(D-0037, our reading: the paper defines none of them):

| Loss | Paper | Ours 256c | Tolerance | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| ray tracing, imbalance | 3 % | **6.7 %** | ±5 points | `reproduced` | D-0029, D-0037 |
| ray tracing, dynamic scheduling | 6 % | **0.8 %** | ±5 points | `deviates` (a dispatch is ~93 cycles against 6 342 per serial pixel; inferred) | D-0029, D-0037 |
| BFS, imbalance | 17 % | **18.6 %** | ±5 points | `reproduced` | D-0029, D-0037 |
| BFS, extra instructions for shared structures | 32 % | **−0.1 %** | ±5 points | `not reproduced` (1 032 470 instructions parallel, 1 038 906 serial) | D-0029, D-0037 |

The two `reproduced` rows are not the paper's story. Ray tracing's largest loss
is 49 % slower work, the sphere table in L2; BFS's is 50 % of core-cycles with
the workers idle during core 0's serial reset, and its imbalance also counts
frontiers narrower than the team, as D-0037 notes.

### Fig. 16: energy per instruction (VER-EPI-001)

| | Paper | Ours | Normalisation | Verdict |
| --- | --- | --- | --- | --- |
| add / mul / mac / local lw / remote lw | 5.73 / 9.66 / 9.87 / 6.98 / 12.71 pJ | not yet (the tile's power stage exists, D-0041; the micro-benchmarks are #141r's) | ratio to `add` | `not run` (#141e, #141f, #141g) |
| remote/local 1.8×; remote lw 29 % above a MAC; MAC +0.2 pJ over mul | 1.8×, 29 %, 0.2 pJ | not yet | ±15 % | `not run` |

### Fig. 17: power breakdown (VER-POW-001)

| | Paper | Ours | Verdict |
| --- | --- | --- | --- |
| Cluster: cores 56 %, SPM interconnect 30 %, banks 7 % (matmul) | as stated | not yet: no group or cluster layout | `not run` (#141f) |
| Tile, matmul: cores ×4 / SPM interconnect / SPM banks / I$ / AXI | 23.7 mW: 61 / 26 / 8 / 4 / 1 % | **38.9 mW**: **23 / 6 / 50 / 19 / 1 %** (9.1 / 2.5 / 19.6 / 7.4 / 0.3 mW), the clock tree shared out by each component's clock sinks | `deviates` on four of five shares (±10 points); AXI `reproduced` |
| Core, matmul: Snitch (with the rest) / IPU | 3.6 mW: 75 / 25 % | **2.3 mW**: **78 / 22 %** | `reproduced` (±10 points) |
| Ranking: computation first, the interconnect second | as stated | banks first, cores second, the I$ third, the interconnect fourth | `deviates` |

Fig. 17 is drawn for one tile, `paper/figures/fig17_power_tile.pdf`, from
[`paper/data/power_tile_breakdown.json`](paper/data/power_tile_breakdown.json)
(D-0042). The routed tile is flat, so 165 k of its 199 k cells keep no name; they
are given a component by the cones they sit between, and the uncertain rules
decide 9.5 % of matmul's power (7–11 % over the five kernels). Three causes, two
of them ours, explain the deviation: FakeRAM's macros charge a flat energy per
clock edge, accessed or not (D-0041), which inflates the banks; the L0 lines are
flip-flops on an ungated clock instead of latches (D-0026), which inflates the
I$; and the interconnect's share is a lower bound, since a crossbar cell next to
a core's registers can be counted as the core's (D-0042). The core-level split,
where none of the three applies, agrees. Absolute mW are ASAP7's and not judged
(D-0020).

### Table 2: related work

The rows for other systems are the paper's statements about them, unchanged
and not re-checked. Our row: 32-bit RISC-V; 256 cluster PEs and 256 total at
the design point, elaborated but not simulated (the measurements are at 16);
independent PEs; a low-latency interconnect, measured 1/3/5 at 16c; open
source.

**Edition 3, refreshed 2026-11-14, against edition 3:** no paper record landed,
so no placeholder was filled, no number moved and the paper's text is unchanged.
One deviation is new: the group's first placement to pass CTS failed setup by
7 ns on a combinational AXI ready chain from the group port into every tile, and
on the user's choice the group now registers each tile's five AXI channels
(D-0039, table below; TODO #141f). Every record in [`paper/data/`](paper/data/) was
made on the RTL before it, so the results that include I$ refills or L2 accesses
(the kernels' cold start, the applications' L2 reads, §5.5, Fig. 10's L2 side and
the future I$ study) would shift by up to two cycles per round trip if re-run;
SPM latency (1/3/5) and the bank-level results do not move. The records stay as
they are until a run re-makes them; the edition that uses one says which. The
group's placement setting is `rtoff` (D-0038), which is a flow choice and not a
deviation from the paper.

**Edition 3, refreshed 2026-11-19, against the 2026-11-14 refresh:** no paper
record landed, so no placeholder was filled, no number moved and the paper's text
is unchanged. One deviation is new: the group's first global route (cluster job
6189755) did not converge in 30 µm channels at 82 % utilisation, so on the user's
choice the channels between tiles are now 60 µm and the central area 150 µm
(D-0040, table below; TODO #141f). The group's die grows from 1483 × 1443 µm to
1573 × 1553 µm (2.44 mm², +14 %); the room for the glue from about 0.55 to
0.85 mm². This changes no record in [`paper/data/`](paper/data/) and no
cycle count: it is a floorplan choice. It will show in Figs. 11 and 12 once the
group is routed (#141f): the group's area against the paper's 12 MGE then
includes channels sized for routability, not for density, and the comparison
says so.

**Edition 3, refreshed 2026-11-21, against the 2026-11-19 refresh:** no paper
record landed, so no placeholder was filled, no number moved and the paper's text
is unchanged. Two decisions that predate this file's last editions were never
carried into it, and are now: D-0031 (2026-10-29), the group built from sixteen
hardened tile macros plus the glue rather than flat, and D-0036 (2026-11-05), the
RO cache's data array as one FakeRAM macro rather than a behavioural array. The
deviations table and Figs. 11/12's group row said otherwise; both are corrected.
Neither changes a record in [`paper/data/`](paper/data/) or a cycle count: both
are physical choices, and the cache's line-at-a-time behaviour is unchanged. D-0031 will show in Fig. 11/12's group area (a halo per tile, the remote
interconnects routed around the tiles, so the paper's claim for the flat group is
not tested), and D-0036 in the glue's share once the group is routed (#141f).
D-0002 and the superseded D-0009 need no row.

**Edition 3, refreshed 2026-11-22, against the 2026-11-21 refresh:** no paper
record landed, so no placeholder was filled, no number moved and the paper's text
is unchanged. The `power` stage now runs (TODO #141q, `0af4047`), and its method
is a decision of its own, D-0041 (the user's choice, 2026-11-22): the routed tile
(`6_final.v`, the 2026-11-03 layout) stands in for global tile 1 of the 256-core
RTL cluster, in simulation only, so its banks carry all 256 cores' traffic, and
the trace covers only the kernel's measured region. The paper does not say how its
tile's activity was obtained, so this is a deviation in method, now in the table
below. Two things it fixes for every later power number here: one worker tile
stands for all 64 (the tile holding core 0 is not measured), and the SRAM banks'
power is FakeRAM's flat per-edge model, which on the first run (dotp, 36.4 mW)
puts the macros at 48 % of the tile against the paper's 8 % SPM share. Fig. 17's
banks share and Table 1's GOPS/W will carry that caveat. The five kernels' tile
power is not yet a record in [`paper/data/`](paper/data/); #141q folds it in.

**Edition 4, 2026-11-23, against the 2026-11-22 refresh:** #141q's two power
records landed (`be4d818`, `009e000`), so Table 1's power and GOPS/W columns and
Fig. 17 are filled, for one tile: `make_figures.py` writes
`generated/tab_power_256.tex`, `generated/macros_power.tex` and
`figures/fig17_power_tile.pdf`. In the paper, Table 1 gains the original's two
columns as a second tabular (ours per tile in mW and GOPS/W, the paper's per
cluster), §8.1's text says what one tile draws and why it does not vary, the
methodology says how the tile's power is obtained, Fig. 17's placeholder is the
tile and core breakdown beside the paper's rows, and §8.2.4's text is rewritten:
our tile's power goes to the banks first (50 %), not to the cores (23 %, paper
61 %). Placeholders left: Figs. 6, 7 (#141l), 12 (#141o), 16 (#141r), and
Fig. 17's group and cluster levels (#141f). No cycle count moved.

## Architectural deviations from the paper

Each of these is declared in its decision record. The verdicts above already
account for them.

| Deviation | What the paper has | What this implementation has | Record |
| --- | --- | --- | --- |
| Implementation language and flow | Fusion Compiler, flat group hardened, then the cluster | hand-written SystemVerilog through ORFS; the **tile hardened on its own**, and the group assembled from sixteen tile macros plus the glue, **not flat** (being routed, #141f); a flat group is left as a later attempt | D-0006, D-0031 |
| Technology | GF 22FDX, commercial SRAM | **ASAP7** RVT with **FakeRAM2.0** macros (fixed 218 ps access, plausible but uncharacterised area) | D-0006, D-0020 |
| Latch arrays | L0 lines and L1 tags in latch SCMs | **flip-flops** (+9.8 kGE per tile, subtracted for area; power not corrected) | D-0026 |
| Core | Snitch, extended | a core **designed here** from the paper's properties: single stage, scoreboard, 8 outstanding, **no forwarding**, iterative divide, illegal instruction halts | D-0010 |
| Xpulpimg | the full extension | only MAC (`p.mac`, plus this tree's `p.msu`) and post-increment loads and stores, in custom-opcode encodings | D-0011 |
| Sequential region | open in the paper | `s = 6`, 4 KiB per tile | D-0012 |
| Interconnect internals | open in the paper | skid-buffer registers at tile and group boundaries, 9×16 and 21×9 tile crossbars, **two-class** bank arbitration | D-0014, D-0030 |
| LR/SC | standard, with forward progress | **one owned reservation per bank**. It livelocks under contention (Q-013, open), so the runtime uses AMOs only | D-0016, D-0030 |
| L2, control registers, boot ROM | the SoC around the cluster | a **simulation model** in the testbench. The boot ROM holds two instructions | D-0013, D-0022 |
| RO cache | outlined | 512-bit, 2-way, 64 sets, 4 misses (interim), flip-flop tags, the data array as **one FakeRAM macro** `fakeram7_128x512m` (128 × 512 bit, byte write mask, 66.5 × 53.2 µm, in the group's left strip), a stricter ordering rule | D-0017, D-0023, D-0036 |
| DMA | modular engine, its interface not described | own 1-D frontend (6 polled registers); 64-byte transfers; four slots shared by both directions; queue of 2, 4 bursts (interim) | D-0015, D-0025 |
| Tile AXI adapter | not described | registered request (+1 cycle to L2) | D-0019, D-0030 |
| AXI tree registers | the tree's radix and RO cache only; where it is registered is not said | a two-entry skid register on each of a tile's five AXI channels, between the tile and the tree (`AxiTileCut`, since 2026-11-13): +1 cycle each way on refills, L2, peripheral and RO-cache round trips; SPM, DMA and the L2's own 12 cycles unchanged; ≈38 k flip-flops per group. **Not in any record yet** (below) | D-0039 |
| Group floorplan dimensions | the shape only (tiles 4×4, central interconnect, AXI tree and RO cache on one edge); no channel widths | 90 µm channels between tiles, a 200 µm central area, a 120 µm left strip, an 80 µm margin on the right and top edges where the remote ports leave: die 1733 × 1733 µm (3.00 mm²), about 1.41 mm² around the tiles for the glue; widened from 30/100 µm after the first global route stalled at 82 % utilisation (D-0040), then from 60/150 µm and a 10 µm margin after the second plateaued at ~35k overflow over four repair rounds (D-0044) | D-0040, D-0044 |
| Power measurement | post-layout power with simulated activity (CON-METH-001); how a tile's activity was obtained is not said | the **routed tile** swapped in for global tile 1 of the **256-core RTL cluster** (simulation only, `MP_GATE_TILE`), traced over the kernel's region; TT, RVT, 3000 ps, routed SPEF; one worker tile stands for 64; the SRAM banks' energy is FakeRAM's flat per-edge model, so the banks' share is inflated (macros 45 % of matmul's 38.9 mW; banks with their logic 50 %, against the paper's 8 %); not signoff (one corner, no IR drop); the flat netlist's unnamed cells given a component by their fan-in and fan-out cones | D-0041, D-0042 |
| L1 I$ refill | not described | one refill in flight (interim) | D-0017 |
| Compiler | GCC and LLVM extended, latency-aware scheduling | **unmodified Clang -O3**, Xpulpimg by inline assembly, the GNU linker | D-0018, D-0027 |
| Kernels | the paper's own, tuned | written here from outlines, **untuned**, weak-scaled | D-0027, D-0028 |
| Double-buffer handover | the first core of the next round checks the DMA | the **last core** of the round programs it and waits | D-0028 |
| OpenMP | own runtime | own runtime on Clang's `__kmpc` ABI, one spin lock for every critical section | D-0029 |
| Halide | the LLVM RISC-V backend | the **C backend** (Halide 18's RISC-V backend demands RVV) | D-0029 |
| Application inputs | not given | invented or resized: 64×64 rays, 8 192 BFS vertices, a 256×256 image (at 256 cores) | D-0018, D-0029 |
| Evaluation size | 256 cores in RTL simulation | 256 cores in RTL simulation for Table 1, Figs. 13–15 and §8.2.2 (#141p) and Figs. 4, 5, 10 (#141k, #141n); the 16-core reduced clusters for the rest | D-0006, D-0027 |

## Where the story changed

1. **Per-core efficiency is well below the paper's, while scaling is not.**
   The paper's story is near-ideal scaling *and* high IPC with very few stalls.
   Ours at 256 cores scales near-ideally on the kernels (75–98 % of ideal with
   the barrier), but issues only 0.52–0.77 IPC, with 19–38 % of core-cycles
   stalled (16c: 0.49–0.86 IPC, 13–46 %). The
   paper's "less than 2 %" or "4 %" of memory stalls is not consistent with
   that. VER-CNT-001's classification (D-0035, #141s) says which of three
   candidates dominates:
   - RAW stalls from the latency-unaware compiler and the core without
     forwarding (D-0010, D-0018): **11–37 %** of core-cycles at 256 cores
     (3–45 % at 16), the bulk everywhere but matmul;
   - bank conflicts, which the core sees as refused requests (LSU): 0.6–1.4 %
     in conv2d, dct and axpy, 5 % in dotp and 9 % in matmul at 256 cores (the
     paper's own Fig. 14 gives matmul 8 %);
   - the instruction path (I$): **0.8–4.2 %** at 256 cores.

   So the memory stalls the paper counts are within its 4 % outside matmul and dotp;
   the gap is the core's RAW waits, which the paper's Snitch hides.
2. **Double buffering does not pay off here.** The paper's steady
   double-buffered rounds outperform single runs, through fused rounds and
   drifting cores. Ours underperform their single-round versions on every
   compute-bound kernel. Transfers are hidden, though: 99–100 % of each steady
   round is compute, so the loss is in the compute phases themselves. D-0028's
   choices are candidates, none confirmed:
   - matmul keeps B resident, with smaller buffers;
   - 2dconv streams its halo rows twice;
   - the last core does the DMA handover.
3. **The barrier is not what limits the memory-bound kernels.** In the paper,
   axpy and dotp lose about 25 % to the final barrier. At 16 cores they lose
   2–4 %, and their losses are stalls instead. This is likely a scale effect
   (16 cores, short barrier). The 256-core run confirms it: there dotp sleeps
   21 % at the barrier (the paper's 22 %) and axpy 15 % (25 %).
4. **Code placement moves a run by a few percent.** axpy once ran above
   ideal (104 %) on `g1t4c4` and `g2t2c4`. It was not the lone core: the
   single-core baseline was then a separately compiled binary, whose loop
   spanned four 32-byte lines, the L0's whole capacity, instead of three.
   Every other iteration then missed (TODO #149). Both runs of a bar now share
   one binary, and no kernel exceeds ideal. The same sensitivity remains in
   absolute cycles; it is a property of a four-line L0 under -O3.
5. **Histogram equalization parallelises worse** at 16 cores (28–29 %) than the
   paper's at 256 (40 %), although Amdahl's law favours the smaller count.
   The cause is Amdahl's law all the same. The pipeline's serial parts take
   65 k of the 94 k cycles at 16 cores: 34 k of buffer checks and zeroing the
   eight partial histograms, and 31 k to merge them and scan the CDF. Neither shrinks with the
   core count (§8.2.2).
6. **The clock is bound by the core, not the interconnect.** The paper's
   limiting path is the group-to-group interconnect, and its deepest logic path
   is in the IPU. The only layout here is a tile, whose limiting path is the
   single-stage core's own fetch → L0 → decode → address → bank-decode →
   crossbar → bank write-enable (D-0006), at about 150 FO4.
   - D-0020 notes that FO4 may differ from the paper's "gate delay" by a factor
     of 1.5–2.
   - The tile is stale against the current RTL, which TODO #141c changed.
7. **Synchronisation primitives changed.** The paper offers LR/SC for mutexes.
   Here LR/SC livelocks under contention with one owned reservation per bank,
   and the runtime and BFS were moved to AMOs (D-0030, Q-013 open). Three
   contention hangs were found and fixed on the way, in the bank's turn flag,
   the tile's AXI adapter and the runtime's LR/SC (#141i). The paper reports
   none.

## What this edition could not do

- The six cycle classes and the application loss split at 256 cores: the
  256-core record predates the counters (#141s).
- Power for the group and the cluster, and so Fig. 17's upper levels and a
  cluster-level Table 1 (#141f). Energy per instruction (Fig. 16, #141r), and so
  any normalised power. The tile's power is in (Table 1, Fig. 17); a better SRAM
  energy model than FakeRAM's flat one is #141q's.
- None of the topology, hybrid-addressing-under-load, I$, AXI or DMA studies.
  They need traffic generators, alternative configurations and bus monitors
  (#141g).
- No re-hardened tile. The routed tile is from 2026-10-24 and predates #141c's
  RTL (#141f).
