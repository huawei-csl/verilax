# MemPool-PULP (`mempool-pulp`): how this repository's results differ from the paper's

TODO #R9, task 2, variant `mempool-pulp`: the paper plus the Snitch, DMA-engine and
CV32E40P sources ([D-0001](../ndf/decisions/D-0001.md)). This file is the
companion of the paper with our data: the original's own text, figures and
tables with this repository's results put in, changed only where they need it.
Since that text is the paper's own (arXiv 2303.17742v2, under arXiv's
non-exclusive licence, not a CC one), it lives in the private repo, at
`docs/reports-internal/mempool-paper/mempool-pulp/` (`paper.pdf`, and
`paper-marked.pdf` with its text coloured by its relation to the original); its
Makefile draws every figure and number with
[`paper/scripts/make_figures.py`](paper/scripts/make_figures.py). Once TODO #141h's reproduction report exists, this file becomes its
weekly refresh rather than a second copy.

| Edition | Date | Commit | Records |
| --- | --- | --- | --- |
| 1 (first) | 2026-10-28 | 9903a905 | [`paper/data/mempool_runs.json`](paper/data/mempool_runs.json): the mempool variant's 56 RTL runs (commit `b0d8a3e`, 2026-10-28 10:40 UTC), snapshot at `b8f52db`. [`paper/data/isa_delta.json`](paper/data/isa_delta.json): this variant's own analysis of which of them transfer (2026-10-28 10:55 UTC) |
| 2 | 2026-11-03 | 61e3d579 | [`paper/data/runs.json`](paper/data/runs.json): **this variant's own RTL**, 56 runs on the three 16-core reduced clusters (commit `afd1454`, 2026-11-03 16:19 UTC, [`paper/scripts/measure.py`](paper/scripts/measure.py)). Beside it, snapshot at `afd1454`: [`paper/data/mempool_runs.json`](paper/data/mempool_runs.json), the mempool variant's 56 runs (commit `1aa214f`, 2026-10-30 16:26 UTC), and [`paper/data/mempool_net.json`](paper/data/mempool_net.json), its network study |
| 3 | 2026-11-06 | e584eca5 | [`paper/data/runs256.json`](paper/data/runs256.json): **this variant's RTL at 256 cores**, 20 runs on `g4t16c4` (commit `901ea43`, 2026-11-04 15:46 UTC, `make measure256`, #148f). Beside it, [`paper/data/mempool_runs256_precounter.json`](paper/data/mempool_runs256_precounter.json), the mempool variant's (`3647355`). The 16-core records stay those of edition 2 |
| 4 | 2026-11-08 | cfe344c1 | [`paper/data/axi.json`](paper/data/axi.json): **§5.5 on this variant's RTL**, 27 runs of 27 on `g4t16c4`, nine AXI variants (commit `d4f8af9`, 2026-11-06 16:06 UTC, `make axi`, #148f). Beside it, [`paper/data/mempool_axi.json`](paper/data/mempool_axi.json), the mempool variant's (`d58f580`). Every other record stays that of edition 3 |
| 5 | 2026-11-09 | 594dcc87 | [`paper/data/dma.json`](paper/data/dma.json): **Fig. 10 on this variant's RTL**, five 256-core models, one per backend count, four line requests per backend (commit `9a4c37e`, 2026-11-08, `make dma`, #148f, [D-0008](../ndf/decisions/D-0008.md)). Re-run on that DMA (#148f): [`paper/data/runs.json`](paper/data/runs.json) (`9a4c37e`), [`paper/data/axi.json`](paper/data/axi.json) (`1bdcf6b`), [`paper/data/runs256.json`](paper/data/runs256.json) (`1bb276f`). Beside it, [`paper/data/mempool_dma.json`](paper/data/mempool_dma.json) |
| 5, refreshed | 2026-11-15 | 01841eef | no new record; the group's floorplan (D-0009) and placement setting (D-0010) noted, and that the mempool variant's D-0039 is not in this variant's RTL |
| 5, refreshed | 2026-11-18 | 4c50920a | no new record; the mempool variant's D-0040 (its group's channels widened to 60/150 µm) noted against D-0009 |
| 5, refreshed | 2026-11-20 | cb4f5eb6 | no new record; D-0007's RO-cache SRAM macro added to the deviations table, which still called the array behavioural |
| 5, refreshed | 2026-11-24 | 4f8f9904 | no new record; the mempool variant's tile power (its #141q, D-0041, D-0042) noted beside Table 1 and Fig. 17, not transferred |

**Edition 5, refreshed 2026-11-24, against the 2026-11-20 refresh:** no paper record
of this variant landed, so no placeholder was filled, no number moved and the paper's
text is unchanged. The mempool variant now has power for one routed tile (its #141q,
D-0041 and D-0042, landed 2026-11-22; ASAP7 TT, 333 MHz): 36.4–39.0 mW over the five
kernels, about the same whatever the kernel, and for matmul banks 50 %, cores 23 %, I$
19 %, SPM interconnect 6 %, AXI 1 %, where the paper has 8 / 61 / 4 / 26 / 1 %. None of
it is transferred here. Unlike the cycle counts, power has no `isa_delta.py`-style
argument that this variant's four replaced clauses leave it unchanged: its IPU is
larger (Xpulpimg, D-0003), its DMA has four line requests per backend (D-0008) and
its tile is a different netlist. Its own power needs the same stage on its own tile:
`power.sh` serves the mempool variant through a program-driven bench of that tree, and
this variant's `design.yaml` still marks `power` `unserved` (#148e). The mempool
variant's figures are quoted beside [Table 1](#table-1-kernels-ver-kern-001)
and [Fig. 17](#fig-17-power-breakdown-ver-pow-001) as its own, not ours, and so are
not judged here. The group (#148e, job 6132887) placed and passed CTS but its global
route had not converged after 11 days on 2026-11-22; the user waits on the mempool
variant's group job before deciding, so Figs. 11, 12 and 17's group level stay
`not run`.

**Edition 5, refreshed 2026-11-20, against the 2026-11-18 refresh:** no paper record
landed, so no placeholder was filled, no number moved and the paper's text is unchanged.
One decision of this tree was missing from this file: D-0007 (2026-11-04) stores the
group's RO-cache lines in one FakeRAM macro, `fakeram7_128x512m` (128 × 512 bit, byte
write mask, 66.5 × 53.2 µm) in the group's left strip, where the deviations table below
still said "a behavioural data array". Simulation keeps the array behavioural
(`MP_BEHAV_SRAM`), so no cycle count moves; the macro counts in the group's area and
power once Figs. 11, 12 and 17 are run (#148e). The table's row is corrected.

**Edition 5, refreshed 2026-11-18, against the 2026-11-15 refresh:** no paper record
landed, so no placeholder was filled, no number moved and the paper's text is unchanged.
One fact from the mempool variant changes what the refresh below says of it. Its group's
global route stalled the same way as this variant's first run, so its channels are now
60 µm between tiles and 150 µm in the centre (its D-0040, decided 2026-11-15, landed 2026-11-18; die 2.14 →
2.44 mm², +14 %; its job 6294333 re-runs from synthesis). "The mempool tree's group keeps
the narrower channels" below no longer holds: the two groups now share the 60 µm
channels and differ only in the centre, 200 µm here against 150 µm there, so this
variant's die is 0.13 mm² (5 %) larger. Neither group is hardened yet (this variant's
job 6132887 is at 7 d 12 h), so Figs. 11 and 12 stay `not run` on both sides.

**Edition 5, refreshed 2026-11-15, against edition 5:** no paper record landed,
so no placeholder was filled, no number moved and the paper's text is unchanged.
Two decisions on the group's physical build are new (#148e), both on the user's
choice. The group's first run ran out of its 3-day limit in global route with the
overflow flat at about 36 000 gcells, so the channels between the tile macros are
doubled, 30 → 60 µm, and the central one 100 → 200 µm: the group's die grows from
2.18 to **2.57 mm² (+18 %)**, all of it glue channel (D-0009). The run on that floorplan
diverged in global placement under routability mode, so placement now runs without it
(D-0010). That run (cluster job 6132887) then spent 20 days in global route on the same
plateau, as the mempool variant's group did, so the group takes the mempool variant's
D-0044 floorplan: channels 90 µm, the central one 200 µm, an 80 µm margin on the right and
top edges where the remote ports leave; the die grows to **3.05 mm² (+19 %)** (D-0011).
That did not route either (job 6544366), and the reason was placement, not the channels.
At ORFS's density addon the glue was placed at 0.19 and spread over every channel, so its
wires crossed the tiles; the channels themselves held ~4 % of the overflow. The group now
places at a fixed density of 0.35, which cuts the overflow before repair from 2.6 M to
0.56 M on the same floorplan (D-0012). The mempool variant's group keeps the addon.
These bear on Figs. 11 and 12 once the group is hardened:
the paper does not give the group's floorplan, so whether its channels are as wide is
not known, and this variant's group and cluster area include the extra channel
([§ Fig. 11, Fig. 12](#fig-11-fig-12-floorplan-and-area-ver-area-001), deviations table).
The mempool tree's group keeps the narrower channels and has since come to the same
placement setting by itself (its D-0038, `rtoff`).
Conversely, the mempool variant's D-0039 (a two-entry skid register on each tile's five
AXI channels, since 2026-11-13) came after this variant's fork at `fd9265f` and is **not**
in its RTL, so this variant's AXI round trips are a cycle shorter each way than the
mempool tree's would be on a re-run; none of the records on either side includes D-0039.

**Changes since the last edition (4 → 5).** Fig. 10 is this variant's own, and every
record that runs the DMA is the four-slot re-run (private repo `366a2a0`; #148f's `9a4c37e`,
`1bdcf6b`, `1bb276f`).

- **Filled:** Fig. 10, drawn with the mempool edition's text and this variant's numbers:
  L2 → SPM 96–97 % at 512 KiB for every backend count and 48 % at 8 KiB; SPM → L2 66–93 %
  for one to eight backends and 33–50 % at 16 ([§ Fig. 10](#fig-10-dma-backend-count-ver-dma-001)).
  Two sentences are new: why each backend keeps four line requests (with two, the base
  configuration, the large inbound transfers stop short, D-0008), and that the mempool tree's
  sweep is within 2.9 points everywhere and within one from 128 KiB
  (`make_figures.py`'s new `generated/macros_vs_dma.tex`).
- **Moved** (two → four slots): §5.3's backend now keeps four line requests outstanding, not
  two. The double-buffered kernels: at 256 cores axpy_db 0.31 → **0.32** IPC, its steady
  rounds 75 → **81 %** compute, its gap to the mempool tree +3.0 → **+0.5 %**, so §8.2.1 no
  longer singles it out; conv2d_db −0.9 → 0.0 %, dotp_db +0.2 → +0.9 %, matmul_db
  −10.8 → −10.9 %. At 16 cores matmul's double-buffered IPC 0.68–0.79 → **0.69–0.80**, the
  other kernels' IPCs within 0.01. §5.5's DMA rows 0–7 % faster in (spread across radices 3.7 → 4.6 %); every
  speed-up and verdict as before.
- **Left:** Figs. 1–3, 8, 9 (diagrams), 6, 7 (the I$ ablation), 11, 12, 16, 17 and the power
  columns (#148e, #141e).

**Changes from edition 3 to 4.** §5.5's AXI radix and RO-cache study is
now this variant's own (private repo `7766221`; #148f's `be11931`).

- **Filled:** §5.5. On 256 cores, radix 8 with three RO caches gains **1.01×**, radix 16
  with one **1.01×**, radix 4 **0.99×** over the flat, cacheless tree (the paper's 1.59× and
  1.54×), with no effect of the RO cache's line. The cold start costs 711 cycles, 0.5 %
  of matmul's 135 k-cycle region, so no instruction path can gain more. The mempool
  variant's study gives the same (1.01 / 1.01 / 1.02×, 716 cycles), although this
  variant's matmul needs 7.7 % fewer cycles. The paper's text takes the mempool
  edition's sentence with this variant's numbers, plus one on the mempool tree.
- **Still a placeholder:** Fig. 10. Its backend count is a parameter now (`ad1e87d`),
  but the first sweep failed on `dma.c`'s own overrun at 64 tiles (`ac84224`) and is
  being re-run under #148f. The placeholder's text says so.
- **Moved:** nothing. No other record changed since edition 3.
- **New:** `make_figures.py` writes `generated/macros_vs_axi.tex`, the mempool tree's
  §5.5 numbers beside this one's, so the paper's sentence on it is drawn, not typed.

**Changes from edition 2 to 3.** The paper's Table 1, Figs. 13–15 and
§8.2.2 now give this variant's 256-core runs instead of its 16-core ones (private
repo `dfbf3c9`).

- **Filled:** nothing that was a placeholder. Figs. 1–3, 6–12, 16, 17, §5.5 and
  the power columns stay placeholders; Fig. 10 and §5.5 are #148f's live study slice.
- **Moved, 16c → 256c:** IPC 0.49–0.87 → **0.49–0.72**; stalls 12–46 % → **23–38 %**;
  speed-up with the barrier 73–100 % → **75–98 %** of ideal; matmul's steady OP/cycle
  per core 0.87–1.00 → **0.80**.
- **The barrier appears:** at most 7.4 % of the cycles at 16c, **23.9 %** at 256c
  (dotp, the paper's 22 %; axpy 15.5 %, the paper's 25 %).
- **The applications collapse:** ray tracing 94–96 % → **44 %**, BFS 46–53 % → **11 %**,
  histogram equalization 25–26 % → **6 %** of ideal. The 16-core rows' `reproduced`
  indications for ray tracing and BFS do not survive.
- **Paper text:** "no clear distinction" between compute and memory-bound kernels
  is now "only in part": their IPCs separate at 256c (0.58–0.72 against 0.49–0.50),
  which they did not at 16c.
- **Newly visible, not traced:** axpy and dotp reach 101 and 102 % of ideal without
  the barrier. The mempool variant's reach 100 and 98 %.

**Changes from edition 1 to 2.** This variant has RTL now: #148a
forked it from the mempool variant's at `fd9265f`, and #148b–d built its three
deltas (the early-exit divider, Xpulpimg with the kernels rewritten to use
it, the iDMA-style DMA). Edition one's premise, that every number is a
mempool run this variant's deltas cannot move, no longer holds: the kernels
now use `cv.mac` and post-incrementing loads, so their cycles changed. Every
run is now this variant's own.

- **Filled:** Fig. 4 and Fig. 5 (the network study, run on the mempool RTL,
  whose interconnect this variant inherits unchanged); Fig. 15 and §8.2.1 (the
  double-buffered kernels on this variant's DMA); §8.2.2's speed-ups (the
  applications on this variant's divider).
- **Moved** (now this variant's own runs, 16c): Table 1's IPC for matmul
  0.81–0.84 → **0.82–0.87**, axpy 0.59–0.61 → **0.57–0.58**, dotp 0.63–0.67 →
  **0.62–0.63**; OP/cycle per core for matmul 0.93–0.97 → **1.01–1.07**, axpy
  0.25–0.26 → **0.27**, dotp 0.34–0.36 → **0.38**. Against the mempool tree's
  current record, matmul takes **8–10 %**, axpy **5–12 %** and dotp **7–9 %** fewer
  cycles; 2dconv (−0.2 to +0.1 %) and dct (−1.6 to +2.6 %) barely move. Fig. 13:
  axpy's 99–104 % with the barrier is now **97–98 %**: since mempool #149 the
  single-core baseline runs the same binary, so no kernel exceeds its ideal.
- **Still placeholders:** Figs. 1, 2, 3, 8, 9 (diagrams), Figs. 6, 7 (I$
  ablation), §5.5 (the AXI study: the mempool RTL ran it, but this variant's
  kernels and RTL lack its study parameters), Fig. 10 (this variant's DMA
  backend count is not yet a parameter), Figs. 11, 12, 16, 17 and the power
  columns (#148e, #148f, with #141e).

## What is measured where

`designs/mempool-pulp/` replaces **four clauses** of the paper-only tree:
CORE-OPEN-001, ISA-XPULP-001, DMA-SW-001 and DMA-BE-001. Every other clause is
inherited. Its RTL is the mempool variant's at `fd9265f` with those four built
(#148a–d); the mempool tree's later additions (the study parameters of #141m,
#141n and VER-NET-001, and #141s's class counters) are not in it.

| Measurement | Run on | Why |
| --- | --- | --- |
| Zero-load latency, Table 1, Figs. 13–15, applications, at 16 and 256 cores | **this variant's RTL** ([`paper/scripts/measure.py`](paper/scripts/measure.py), the mempool paper's `measure.py` at `bbbb66c` without the class counters) | Its own core, Xpulpimg, kernels and DMA. |
| Figs. 4 and 5 (network study) | the mempool variant's RTL, with traffic generators in the cores' place | The tile, group and cluster interconnect is inherited unchanged: `mp_tile` and `mp_group` differ from the mempool tree's only by the study parameters added after the fork, at their defaults. |
| Beside ours: the paper-only tree's kernel and application cycles | the mempool variant's record | To say what this variant's deltas change (the `Vs…`, `DbVs…`, `AppPar…` and `AppSer…` macros). |

The figure code shared by both papers (network, double-buffering and
application metrics and plots) is the mempool paper's `make_figures.py`,
imported read-only; facts flow from the mempool tree to this one only.

## How to read the verdicts

- **Source.** Since 2026-10-29 the paper's text is the arXiv version, 2303.17742v2
  (28 Nov 2023), from its LaTeX source at
  `docs/reports-internal/papers/arxiv-2303.17742v2/src/main.tex`, published as IEEE TC
  72(12), 2023, `tc23`, DOI 10.1109/TC.2023.3307796. Section and table numbers are
  arXiv's (§8.2.1, Table 1), not the IEEE PDF's roman ones (§VIII-B-1, Table I); every
  paper value quoted here is the same in both (the mempool edition checked them, the
  plotted ones against the arXiv source's own figures).
  Its values here are the ones restated in the mempool tree's
  [`acceptance.md`](../../mempool/ndf/50-verification/acceptance.md), which this
  tree inherits. A `≈` marks a value read off a plot.
- **Ours.** Every number comes from the records of the latest edition above,
  through `paper/scripts/make_figures.py` (`paper/data/derived.json` holds the
  derived values). It is this variant's own RTL's unless marked otherwise.
  - **Transferred** marks a mempool-variant measurement that holds for this
    variant by the table above (since edition two, only Figs. 4 and 5).
  - **Reduced clusters.** Results marked *16c* come from RTL simulation of the
    three 16-core reduced clusters `g4t2c2`, `g1t4c4` and `g2t2c4`, weak-scaled
    so that each core does one 256-core core's work (mempool
    [D-0027](../../mempool/ndf/decisions/D-0027.md)). A range spans the three
    clusters.
  - **Comparison.** Per-core values are set against the paper's divided by 256.
    Speed-ups are compared as a fraction of ideal.
- **Normalisation** follows mempool [D-0020](../../mempool/ndf/decisions/D-0020.md),
  inherited. Cycle-derived values are compared directly. Frequency is in FO4
  gate delays per cycle, area in kGE and shares, and power and energy as shares
  and ratios to `add`.
- **Verdicts.** They are VER-TOL-001's four, as fixed by mempool
  [D-0021](../../mempool/ndf/decisions/D-0021.md): `reproduced`, `deviates`,
  `not reproduced` and `not run`.
  - Every paper criterion is about the 256-core cluster. A 16-core result can
    therefore only *indicate* a verdict, and the verdict column says
    **`not run`** in the per-figure tables for Table 1 and Figs. 13–15 and §8.2.2 below, which
    state the 16-core values; the verdicts on those are in
    [§ 256 cores](#256-cores-this-variant-beside-the-mempool-variant).
  - The indication comes after the arrow, for example `not run → indicates deviates`.
- **ASAP7 against 22FDX is a known limitation.** Absolute mm², W, MHz and
  GOPS/W are never judged (mempool D-0020, "What was spent").
- **D-\* references.** A bare D-/Q- number is this tree's
  ([`ndf/decisions/`](../ndf/decisions/)). "mempool D-" is the paper-only tree's.
  This tree's D-0001…D-0004 are not the mempool tree's D-0001…D-0004.

## 256 cores: this variant beside the mempool variant

TODO #148f's RTL slice: `make measure256` on `g4t16c4`, 4 groups × 16 tiles × 4 cores,
at `901ea43` (20 runs, 0 failed, 7 hours), re-run at `1bb276f` on the four-slot DMA (D-0008; 20 of 20, only the double-buffered kernels moved, below). Every number here is in
[`paper/data/derived256.json`](paper/data/derived256.json) under `vs_mempool`, and the
table is [`paper/generated/tab_vs_256.tex`](paper/generated/tab_vs_256.tex). Figs. 6 and 7
still need their study parameters in this tree (Fig. 10 and §V-E are done, below);
power, area and Figs. 11, 12, 16
and 17 wait on #148e and #141e.

**The baseline is the mempool variant's record from before its class counters**
(`3647355`), not its latest (`75f2e48`). #141s's instrumentation adds instructions to
the timed region, which moves code: that alone changed the mempool variant's own
kernels by up to 2.8 % (axpy_db −2.8 %, dct +1.6 %). This variant has no counters, so its
runs are instrumented as that older record's are. The counters do not change timing:
the applications, which the instrumentation does not touch, take the same cycles in both
records, and `import_records.py` refuses the baseline if that stops holding. Against the
latest record dct would show −1.6 %, a gap with no delta behind it. **The 16-core "same
code" spread below (dct −1.6 to +2.6 %) is this same effect:** those rows compare against
the mempool variant's current record.

| Program | mempool, cycles | this variant, cycles | Δ cycles | Δ instructions | Delta behind the gap |
| --- | ---: | ---: | ---: | ---: | --- |
| matmul | 144,103 | 143,172 | −0.6 % | −7.3 % | Xpulpimg; the cycles are far short of the instructions (below) |
| conv2d | 19,630 | 19,630 | 0.0 % | 0.0 % | none: cycle for cycle |
| dct | 76,232 | 76,232 | 0.0 % | 0.0 % | none: cycle for cycle |
| axpy | 3,611 | 3,374 | **−6.6 %** | −11.0 % | Xpulpimg (D-0003) |
| dotp | 2,860 | 2,626 | **−8.2 %** | −13.6 % | Xpulpimg (D-0003) |
| matmul_db | 186,084 | 165,841 | **−10.9 %** | −7.4 % | Xpulpimg, and mostly L0 placement in the *mempool* binary (below) |
| conv2d_db | 35,756 | 35,773 | 0.0 % | 0.0 % | none |
| dct_db | 158,860 | 158,923 | 0.0 % | 0.0 % | none |
| axpy_db | 12,324 | 12,383 | +0.5 % | 0.0 % | none since D-0008: setup +2, compute +48, copy and sync −8 cycles (with two slots +3.0 %: +118, −106, +367, the DMA) |
| dotp_db | 9,029 | 9,114 | +0.9 % | 0.0 % | none named: same instructions, under the instrumentation's reach |
| raytrace, parallel / serial | 227,032 / 25,975,897 | 226,968 / 25,804,778 | 0.0 / −0.7 % | | the divider (D-0002) |
| bfs, parallel / serial | 82,432 / 2,317,046 | 82,432 / 2,317,046 | 0.0 / 0.0 % | | none |
| histeq, parallel / serial | 317,305 / 5,739,927 | 315,394 / 5,012,880 | −0.6 / **−12.7 %** | | the divider (D-0002) |

**matmul_db is mostly L0 placement, which answers #148c's open question.** The L0 is four
lines of 32 bytes. The mempool variant's inner loop is 27 instructions, 108 bytes, so it
fits in four lines only if it starts at a line offset of at most 20 bytes; this variant's
is 25 instructions, 100 bytes, which always fits. The mempool binaries that overflow are
exactly the outliers:

| Cluster | mempool matmul_db: loop offset, L0 lines | this variant: L0 lines | Δ cycles |
| --- | ---: | ---: | ---: |
| `g4t2c2` | 28, **5** | 4 | **−19 %** |
| `g4t16c4` | 24, **5** | 4 | **−10.9 %** |
| `g1t4c4` | 16, 4 | 4 | −6.1 % |
| `g2t2c4` | 16, 4 | 4 | −5.0 % |

The gap is all compute (163,449 against 183,668 cycles; its copy and sync are under 1 %
of the run), so it is not the DMA. This is read from the disassembly of the four pairs
of binaries and matches on all four clusters; no run has moved the loop to confirm it.
Without the placement the gain would be about the −5 to −6 % of the other two clusters. The
16-core binaries and deltas are `build/sim/<cluster>/kernels` and `reports/cycles/`'s. The
256-core ones are the instrumented `r9-paper` builds, the mempool variant's with #141s's
counters, under which its matmul_db takes the same 186,084 cycles. So the −10.9 % is not a
design gain to credit to Xpulpimg, and the mempool variant's matmul_db at 256 cores
(IPC 0.60, Fig. 15) is itself held back by it.

**Still not traced:** plain matmul retires 7.3 % fewer instructions but saves only 0.6 %
of its cycles at 256 cores, and 0.9 % on the solo baseline, where no other core
contends. Its loop fits in four lines on both variants; this variant's ends exactly on
a line boundary.

**The DMA, #148d's and this file's open question, does not show at 256 cores with four
slots.** The double-buffered rows are the four-slot runs (`runs256.json` at `1bb276f`,
20 of 20, [D-0008](../ndf/decisions/D-0008.md)); four of the five stay within 1 %, and
matmul_db is the placement. With two slots (`901ea43`) axpy_db, the one kernel whose steady
rounds are not compute-bound, took 3.0 % longer: its two steady rounds waited about 200
cycles longer for the copy (623 and 679 cycles against 410 and 489). Four slots remove
that: its copy and sync now take 8 cycles fewer than the mempool variant's, and its steady
rounds are 81 % compute (75 % with two).

**Verdicts at 256 cores** (the scale of mempool D-0021, the same tolerances as
#141h's report). None differs from the mempool variant's; the deltas do not change a
verdict.

| Criterion | Paper | mempool (`3647355`) | this variant | Verdict |
| --- | --- | --- | --- | --- |
| IPC (VER-KERN-001): matmul / conv2d / dct / axpy / dotp | 0.88 / 0.87 / 0.93 / 0.76 / 0.74 | 0.77 / 0.58 / 0.64 / 0.52 / 0.52 | **0.72 / 0.58 / 0.64 / 0.50 / 0.49** | `deviates`, all five (±5 %) |
| OP/cycle: the same | 285 / 336 / 168 / 90 / 92 | 233 / 88 / 83 / 54 / 69 | **234 / 88 / 83 / 58 / 75** | `deviates`, all five (±5 %) |
| Speed-up with the barrier (VER-SCALE-001), % of ideal | ≈88 / 91 / 92 / 76 / 74 | 85 / 75 / 98 / 86 / 78 | **85 / 75 / 98 / 86 / 78** | `reproduced` for matmul and dotp, `deviates` for the others (±5 points) |
| Applications (VER-APP-001), % of ideal: raytrace / BFS / histeq | 91 / 51 / 40 | 45 / 11 / 7 | **44 / 11 / 6** | `deviates`, all three (±5 %) |

The rest of what the mempool variant judges at 256 cores, given this variant's numbers.
Without the barrier, dotp's 102 % is outside the ±5 points on the paper's ≈96 %, where the
mempool variant's 98 % is inside; that row's verdict is on the barrier as above.

| Criterion | Paper | this variant, 256c | Verdict |
| --- | --- | --- | --- |
| Speed-up without the barrier, % of ideal | ≈90 / 100 / 100 / 100 / 96 | **90 / 79 / 99 / 101 / 102** | conv2d lower, dotp higher; the others inside |
| Memory-bound kernels reach at least 75 % | ≥ 75 % | axpy **86 %**, dotp **78 %** | `reproduced` |
| About 10 % lost to synchronisation, compute-bound | ≈ 10 % | **0.7–5.2 %** of cycles asleep | `reproduced` (a smaller loss) |
| Fig. 14, matmul: issue / sync / stalls, % | 88 / 3 / 9 | **72 / 5 / 23** | `deviates` |
| Fig. 14, conv2d | 88 / 10 / 2 | **58 / 4 / 38** | `not reproduced` |
| Fig. 14, dct | 93 / 3 / 4 | **64 / 1 / 35** | `not reproduced` |
| Fig. 14, axpy | 75 / 25 / 0 | **50 / 15 / 35** | `not reproduced` |
| Fig. 14, dotp | 74 / 22 / 4 | **49 / 24 / 27** | `not reproduced` (synchronisation reproduced) |
| Fig. 15, matmul: whole-run IPC; steady OP/cycle/core; compute share | IPC 0.94; 1.195 | **0.62; 0.80; 99.6 %** | `deviates` |
| Fig. 15, conv2d | IPC 0.98; 1.488 | **0.47; 0.41; 98 %** | `deviates` |
| Fig. 15, dct | IPC 0.99; 0.695 | **0.62; 0.32; 99.6 %** | `deviates` |
| Fig. 15, axpy / dotp: compute share of a steady round | 35 / 51 % | **75 / 95 %** | `deviates` (more of each round spent computing) |
| Double buffering beats single rounds | higher | **lower** (matmul IPC 0.62 against 0.72) | `not reproduced` |

Xpulpimg lowers IPC where it removes instructions, as at 16 cores, while OP/cycle rises:
axpy +7 %, dotp +9 %. **The applications collapse here too:** the 256-core collapse is
not something these deltas touch. The early-exit divider lowers histogram equalization's
speed-up further (18.1× → 15.9×), because it helps the serial baseline (−12.7 %) far more
than the parallel run (−0.6 %).

## Per figure, table and headline claim

### Headline claims (abstract, §1, §10)

| Claim | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| L1 within at most 5 cycles at zero load | 1 / 3 / 5 cycles | **1 / 3 / 5** on all three 16c clusters of this variant's RTL (`g1t4c4` has no remote group) | exact | `reproduced` at 16c; the 256-core all-pairs sweep of VER-LAT-001 is still owed (#148f) | mempool D-0003, D-0014 (inherited) |
| 600 MHz at TT = 60 gate delays | 60 | not yet: this variant's tile is routed (#148e, job 5951036) but its timing is not collected for the paper. The mempool variant's tile is not this variant's (larger IPU) | gate delays (FO4) per cycle, ±25 % | `not run` (#148e) | D-0002, D-0003, mempool D-0020 |
| 229 GOPS, 180 GOPS/W (2dconv double-buffered) | 229 GOPS, 180 GOPS/W | not yet | GOPS/W → OP per add-equivalent | `not run` (#148e, #148f, #141e) | DMA-BE-001, mempool D-0020 |
| IPC 0.96 / "up to 96 %" utilisation (the double-buffered runs) | 0.96 | **0.32–0.62** over the whole double-buffered runs (256c; 16c 0.37–0.79) | direct, ±5 % | `deviates` (lower; the compute-bound steady rounds are 98–100 % compute, so the loss is the kernels' own issue rate) | D-0004 |
| Memory stalls "< 2 %" (abstract) / "4 %" (§1, §10) | ≤ 4 % (mempool D-0021 item 3) | all stalls together **23–38 %** of core-cycles in the single-round kernels (256c; 16c 12–46 %). Memory stalls cannot yet be split from RAW and instruction-path stalls | share of cycles | not a criterion. Our number is **not consistent** with the paper's, even as an upper bound | mempool D-0021 item 3 |
| 12.8 mm², 482 MHz worst case (§6.2) | 12.8 mm² | not yet | kGE; SS period as the 482/600 ratio | `not run` (#148e) | mempool D-0020 |

### Fig. 1, 2, 3, 8, 9: architecture diagrams

These are drawings, not results. None is redrawn in this edition, so the paper
keeps a placeholder for each. The architecture they show is the mempool tree's,
with this variant's DMA in Fig. 9: the DMA engine paper's register frontend,
`mp_split` and `mp_dist` midends, and its backend ([D-0004](../ndf/decisions/D-0004.md)).
No #141 item owns the diagrams; the next #R9 edition should generate them.

### Fig. 4: topology study (VER-NET-001)

Transferred: the mempool variant's study at full size (256 traffic generators
in the cores' place), whose interconnect this variant inherits unchanged. The
verdicts are therefore real ones, not indications.

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Saturation, TopH | 0.40 req/core/cycle | **0.392** | `reproduced` (−2 %) | mempool D-0014, D-0032 (inherited) |
| Saturation, Top4 | ≈0.37 | **0.300** | `deviates` (−19 %): the study's butterfly switches are unbuffered but for the midway register | mempool D-0032 |
| Saturation, Top1 | 0.10 | **0.085** | `deviates` (−15 %), the same cause | mempool D-0032 |
| Ranking TopH > Top4 > Top1; TopH's latency below Top4's at every load | (text) | **holds** at every load | `reproduced` | mempool D-0032 |
| Zero-load average latency, TopH / Top4 / Top1 | 4.47 / 4.93 / 4.95 (plot data) | **4.49 / 4.96 / 5.04** | `reproduced` | mempool D-0014 |
| TopH average latency ≤ 6 cycles up to λ = 0.35 | 6 | **7.1** (5.5 counted from issue) | `deviates` (+18 %): queueing at the bank's two-class arbiter | mempool D-0014 |

### Fig. 5: hybrid addressing under load (VER-HYB-001)

Transferred, as Fig. 4.

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Saturation at p_local = 0 / 25 / 50 / 75 / 100 % | ≈0.40 / 0.52 / 0.65 / 0.77 / 0.92 | **0.391 / 0.466 / 0.600 / 0.765 / 0.907** | `deviates`: 25 and 50 % sit at or just past ±0.05; mixed traffic is where the bank arbiter favours incoming remote requests | mempool D-0012, D-0014 |
| "25 % stack accesses gain up to 27 %" | 27 % | **+19 %** | `deviates`, the same cause | mempool D-0012, D-0032 |
| The address map is a bijection, and sequential regions stay in their tile (VER-ADDR-001) | (the design's claim) | **passes** for every legal `s` (the mempool tree's `tests/test_addressing.py`, and this tree's own copy), the scrambler being inherited | `reproduced` (functional) | mempool D-0012 |

### Fig. 6, Fig. 7, §4.2: instruction-cache ablation (VER-IC-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Areas: Baseline / 2-Way / L1-Tag Latch / L1-All Latch / L1-Tag+L0 Latch / Serial L1 | 149 / 163 / 161 / 217 / 153 / 123 kGE | not yet. The tile's area includes the cores, and this variant's IPU differs, so even the cache-only shares need this variant's tile | `not run` (#148e, #148f) | mempool D-0004, D-0026 |
| Power saved per tile, small / big kernel | −5.9 mW (−75 %) / −4.4 mW (−48 %) | not yet (no power stage) | `not run` (#148e, #148f, #141e) | mempool D-0020 |
| Performance, final vs baseline | +2 % | not yet | `not run` (#148f) | mempool D-0024 |
| Tile energy, small / big | ≈ −28 % / ≈ −24 % | not yet | `not run` | — |

### §5.5: AXI radix and RO cache (VER-AXI-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Radix 8 / radix 16 over flat, cacheless (cold *matmul*, 256 × 256, 256 cores) | 1.59× / 1.54× | 1.01× / 1.01× (timed region; whole program 1.01× / 1.01×); radix 4 0.99×. The mempool variant's: 1.01× / 1.01×, radix 4 1.02× | `not reproduced`, as on the mempool variant. The size is out of ±5 % and the ranking is not radix 8 first. Cause: the cold start costs 711 cycles, 0.5 % of the 135 k-cycle region on the cacheless tree (cold pass minus warm), so no tree can gain more, and every variant falls within 0.99–1.02×, inside the run-to-run spread | mempool D-0034, D-0005, D-0019, D-0023 |
| RO cache best with a line ≥ the tile cache's (256 bit) | direction | 128 / 256 / 512 / 1024 bit at radix 16: 1.00 / 1.00 / 1.01 / 1.01×. No line-width effect beyond the spread | `not reproduced`, same cause | mempool D-0034 |
| DMA performance independent of the radix | direction | 16 / 64 / 256 KiB in: 131–137 / 329–334 / 1110–1116 cycles over radix 4, 8, 16 and cacheless; out 150–154 / 392–394 / 1347–1354 (four slots, `axi.json` at `1bdcf6b`; with two, in took 136–141 / 349–353 / 1192–1204). The mempool variant's: in 129–135 / 325–331 / 1108–1114, out 144–150 / 384 / 1344–1347 | `reproduced` (at most 4.6 % apart) | mempool D-0034, D-0019 item 2; DMA-BE-001 |

### Fig. 10: DMA backend count (VER-DMA-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Utilisation 8 KiB → 512 KiB, 1, 2, 4 backends | ≈53 → ≈99 % | **L2 → SPM: 48.5 → 96.4–96.6 %** at each count. SPM → L2: 47 → 93 % (1), 46 → 88 % (2), 43 → 79 % (4), the outer node's one `AW` cycle per write burst (mempool P-0008). The mempool variant's: 50 → 96.6 %; 49 → 93, 48 → 88, 45 → 79 % | in `reproduced`; out `deviates`, as on the mempool variant | D-0004, D-0005, D-0008, mempool D-0033 |
| Utilisation, 8 backends | ≈50 → ≈98 % | L2 → SPM: 48 → 96.6 %; SPM → L2: 39 → 65.9 % (2-beat bursts). The mempool variant's: 50 → 96.6 %; 40.5 → 66.0 % | in `reproduced`; out `deviates` | mempool D-0033 |
| Collapse at 16 backends | ≈35 → ≈50 % | **SPM → L2: 32.7 → 49.6 %** (single-beat bursts). L2 → SPM does not collapse: 47 → 95.4 %. The mempool variant's: 33.7 → 49.6 %; 50 → 95.6 % | out `reproduced`; in `deviates`, as on the mempool variant | mempool D-0033, Q-014 |
| Against the mempool variant | — | within **3 points** at every count, size and direction; this variant is 1–3 points lower below 64 KiB, the three midend cycles and the realignment on every transfer ([D-0005](../ndf/decisions/D-0005.md) items 3, 5), and equal from 128 KiB | — | D-0005 |
| How measured | not stated | the 256-core model per backend count (`NumDmaBackends`), each transfer alone, window from the frontend's `START` to its `DONE`, bytes over 64 B × 4 ports × window; `dma.c` checked on each model first (all pass). [`paper/data/dma.json`](paper/data/dma.json) (`measure_dma.py`, `9a4c37e`), [`generated/tab_vs_dma.tex`](paper/generated/tab_vs_dma.tex) beside the mempool variant's `mempool_dma.json`; Fig. 10 drawn by `make_figures.py` | — | D-0008 |

**The study settled the backend's outstanding count** ([D-0008](../ndf/decisions/D-0008.md)).
With the engine paper's base configuration, two line requests per backend, L2 → SPM stopped at
67.6 % with one backend per group, 81.1 % with two and 89.1 % with four at 512 KiB: two slots
cannot cover the L2's round trip. [`paper/data/dma_ns2.json`](paper/data/dma_ns2.json) (`be11931`)
keeps that sweep. SPM → L2 did not move at four backends and above, where the `AW` cycle
limits it. The user chose four (2026-11-08), the mempool variant's count; the rows above are four.

### Fig. 11, Fig. 12: floorplan and area (VER-AREA-001)

| | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| Group and cluster die shots | a group and the cluster | this variant's tile is routed (#148e); its group and cluster are not. The group's floorplan has 60 µm channels and a 200 µm centre, 2.57 mm² of die (D-0009) | — | `not run` (#148e) | D-0009 |
| Tile area | 699 kGE, of which 265 kGE are SPM banks | not yet. For reference only, *not ours*: the mempool variant's stale tile has 267 kGE of standard cells and 329 kGE with its macros counted. This variant's IPU is larger ([D-0003](../ndf/decisions/D-0003.md), "What was spent"), so that is at best a lower bound | kGE (NAND2x1 = 0.08748 µm²), ±25 % | `not run` | D-0002, D-0003, mempool D-0006 |
| Group 12 MGE; cluster 12.8 mm² | 12 MGE / 12.8 mm² | not yet. The group's die will include 18 % more glue channel than the copied floorplan, a share of area the paper does not report | kGE | `not run` (#148e) | D-0009 |
| Shares (tiles, interconnect, DMA; cores, banks, I$ within a tile) | Fig. 12 | not yet. The IPU's share is where this variant should differ most from the mempool one | ±10 points | `not run` (#148e) | D-0003 |

### Table 1: kernels (VER-KERN-001)

All values below are this variant's own RTL's (16c). The last column of the
first table is the change in cycles against the mempool variant's current
record, the same binaries' sources before this variant's Xpulpimg.

| Kernel | IPC: paper / ours (16c) | OP/cycle/core: paper ÷ 256 / ours (16c) | Power, GOPS/W | Verdict (IPC; OP/cycle) | Cycles vs the mempool tree | Rests on |
| --- | --- | --- | --- | --- | --- | --- |
| matmul | 0.88 / **0.82–0.87** | 1.113 / **1.01–1.07** | not yet | `not run` → indicates `reproduced` for IPC (−2 to −7 %, two clusters inside ±5 %); `deviates` for OP/cycle (−4 to −9 %) | **−8.2 to −10.2 %** (`cv.mac`, post-increment) | D-0003, mempool D-0027 |
| 2dconv | 0.87 / **0.49–0.51** | 1.312 / **0.41–0.43** | not yet | `not run` → indicates `deviates` (≈ −42 %; ≈ −68 %) | −0.2 to +0.1 % (same code) | mempool D-0027 |
| dct | 0.93 / **0.65** | 0.656 / **0.32** | not yet | `not run` → indicates `deviates` (−30 %; −50 %) | −1.6 to +2.6 % (same code) | mempool D-0027 |
| axpy | 0.76 / **0.57–0.58** | 0.352 / **0.27** | not yet | `not run` → indicates `deviates` (−24 %; −23 %) | **−4.6 to −12.0 %** | D-0003, mempool D-0027 |
| dotp | 0.74 / **0.62–0.63** | 0.359 / **0.38** | not yet | `not run` → indicates `deviates` for IPC (−14 to −16 %); OP/cycle at the ±5 % edge (+5 to +6 %) | **−7.2 to −9.2 %** | D-0003, mempool D-0027 |

IPC here counts barrier sleep (mempool D-0021 item 4). Xpulpimg lowers IPC
where it removes instructions (dotp: 0.64–0.68 in the mempool tree) while the
kernel gets faster, so OP/cycle is the fairer comparison between the trees.
Power and GOPS/W need #148e, #141e and #148f. The mempool variant's tile, for
comparison only: 36.4–39.0 mW and 8–31 GOPS/W per tile (its D-0041), not transferred
(refresh of 2026-11-24).
Clang 18 still emits **0** CORE-V instructions for the five kernels by itself
([`paper/generated/tab_xcv.tex`](paper/generated/tab_xcv.tex)); the kernels
reach Xpulpimg through `runtime.h`'s intrinsics (#148c).

### Fig. 13: scaling (VER-SCALE-001)

As a fraction of ideal, with the barrier / without it. D-0021 item 5 (mempool)
defines the idealized core: one core alone on its share of the problem, the
same binary since mempool #149.

| Kernel | Paper (256c, ≈) | Ours (16c): g4t2c2 · g1t4c4 · g2t2c4 | Tolerance ±5 points of axis | Verdict |
| --- | --- | --- | --- | --- |
| matmul | 88 / 90 % | **95/96 · 85/86 · 91/93 %** | inside on `g1t4c4`, just outside (higher) on the others | `not run` → indicates `reproduced` |
| 2dconv | 91 / 100 % | **86/89 · 76/79 · 73/79 %** | outside (lower) on all but `g4t2c2` with the barrier | `not run` → indicates `deviates` (lower) |
| dct | 92 / 100 % | **100/100 · 99/99 · 99/99 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| axpy | 76 / 100 % | **97/100 · 98/100 · 98/100 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| dotp | 74 / 96 % | **97/99 · 96/100 · 96/100 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| Text claim: memory-bound kernels reach at least 75 % | ≥ 75 % | ≥ 96 % | direction | indicates `reproduced` |
| Text claim: about 10 % is lost to synchronisation in compute-bound kernels | ≈ 10 % | ≤ 7.4 % of cycles asleep at the barrier | direction | indicates `reproduced` (a smaller loss, at 16 cores) |

### Fig. 14: cycle breakdown (VER-BRK-001)

| Kernel | Paper: compute+control / sync / stalls (I$+LSU+RAW), % | Ours (16c): issue (IPC) / sync / stalls together, % | Verdict |
| --- | --- | --- | --- |
| matmul | 88 / 3 / 9 | **82–87 / 1–2 / 12–17** | `not run` → indicates `deviates` (stalls +3 to +8 points) |
| 2dconv | 88 / 10 / 2 | **49–51 / 3–7 / 44–46** | `not run` → indicates `not reproduced` (the paper's text says stalls are negligible) |
| dct | 93 / 3 / 4 | **65 / 0.1 / 35** | `not run` → indicates `not reproduced` |
| axpy | 75 / 25 / 0 | **57–58 / 2 / 40–41** | `not run` → indicates `not reproduced` |
| dotp | 74 / 22 / 4 | **62–63 / 2–4 / 32–36** | `not run` → indicates `not reproduced` |

"Stalls together" is 1 − IPC − sleep. The mempool variant splits them in six
classes since #141s (D-0035), from counters in its core added after this
variant's fork; this variant's core has none yet, so Fig. 14 stays in three
parts here. That split is also what would close [Q-001](../ndf/open/Q-001.md):
it shows whether the control instructions a left-out CORE-V group (hardware
loops) would remove are a large share.

### Fig. 15, §8.2.1: double-buffered kernels (VER-DBUF-001)

This variant's own DMA (#148d): the register frontend, two outstanding
transactions per backend until [D-0008](../ndf/decisions/D-0008.md), four since, realignment.
The 16-core rows are the four-slot runs (`runs.json` at `9a4c37e`, 56 of 56); the two-slot
ones (`afd1454`) differed by at most 1.2 %, in the double-buffered kernels only. The kernels launch by reading
`transfer_id` and poll `status`.

| Kernel | Paper, steady rounds | Ours (16c): IPC over the run; steady OP/cycle per core; compute share of a steady round | Verdict | Whole run vs the mempool tree | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul | IPC 0.94; 306 OP/cycle = 1.195 per core | **0.69–0.80; 0.89–1.01; 99 %** | `not run` → indicates `deviates` (IPC −15 to −27 %; OP/cycle −15 to −26 %) | **−4.5 to −19.7 %** | D-0003, D-0004 |
| 2dconv | IPC 0.98; 381 OP/cycle = 1.488 per core | **0.46–0.50; 0.41–0.43; 99 %** | `not run` → indicates `not reproduced` (OP/cycle −71 %) | −0.1 to 0.0 % | D-0004 |
| dct | IPC 0.99; 178 OP/cycle = 0.695 per core | **0.63–0.65; 0.32–0.33; 100 %** | `not run` → indicates `not reproduced` (OP/cycle −53 %) | 0.0 % | D-0004 |
| axpy | compute phases 35 % of a steady round | **0.37–0.49; 0.17–0.27; 65–93 %** | `not run` → indicates `deviates` (the compute phases dominate) | +0.1 % | D-0004 |
| dotp | compute phases 51 % of a steady round | **0.41–0.49; 0.25–0.34; 72–93 %** | `not run` → indicates `deviates` (the same) | 0.0 % | D-0004 |
| Text claim: double buffering beats single rounds | higher | **lower** for every kernel: matmul's IPC 0.69–0.80 against 0.82–0.87 in one round | `not run` → indicates `not reproduced` | | D-0004 |
| DMA setup ≈ 30 cycles; L2 at 12 cycles | 30 / 12 | L2 at 12 cycles by construction (+1 from the tile's registered adapter); DMA setup not measured (launch to read request: 5 cycles, #148d) | `not run` | | DMA-SW-001, mempool D-0013 |

The DMA is hidden in every compute-bound kernel (99–100 % of a steady round is
compute), so this variant's different backend barely moves the whole runs:
except matmul, within 0.15 % of the mempool tree's with four slots (1.1 % with two).
matmul's gain is its shorter loop, not the DMA. Its −19.7 % on `g4t2c2`, against −4.5 to −5.9 % on the
other two clusters and −8 to −10 % for the single-round matmul, is more than
the loop explains: in the mempool binary on `g4t2c2` that loop overflows the L0
(traced in [§ 256 cores](#256-cores-this-variant-beside-the-mempool-variant)).

### §8.2.2: applications (VER-APP-001)

| Application | Paper, % of ideal (256c) | Ours (16c), % of ideal | Verdict | Cycles vs the mempool tree, serial / parallel | Rests on |
| --- | --- | --- | --- | --- | --- |
| ray tracing | 91 % | **94–96 %** | `not run` → indicates `reproduced` | −0.8 to −0.9 % / −0.7 to −0.8 % | CORE-OPEN-001, D-0002 |
| BFS | 51 % | **46–53 %** | `not run` → indicates `reproduced` | 0.0 % / 0.0 % | CORE-OPEN-001 |
| histogram equalization | 40 % | **25–26 %** | `not run` → indicates `not reproduced` (lower) | **−13.6 to −15.2 %** / −4.0 to −4.2 % | CORE-OPEN-001, D-0002 |
| The losses split (imbalance, scheduling, extra instructions) | 3 / 6 %, 32 / 17 % | not yet | `not run` (#148f) | | — |

The early-exit divider speeds up the serial run more than the parallel one,
so it **lowers** histogram equalization's speed-up: the parallel run spends
a smaller share of its cycles dividing than the serial one, which the
divider's 13.6–15.2 % against 4.0–4.2 % shows but whose cause is not traced. Both variants'
256-core applications collapse ([§ 256 cores](#256-cores-this-variant-beside-the-mempool-variant)).

### Fig. 16: energy per instruction (VER-EPI-001)

| | Paper | Ours | Normalisation | Verdict |
| --- | --- | --- | --- | --- |
| add / mul / mac / local lw / remote lw | 5.73 / 9.66 / 9.87 / 6.98 / 12.71 pJ | not yet | ratio to `add` | `not run` (#148e, #148f, #141e) |
| remote/local 1.8×; remote lw 29 % above a MAC; MAC +0.2 pJ over mul | 1.8×, 29 %, 0.2 pJ | not yet. The larger IPU means not even the ratios transfer from the mempool variant | ±15 % | `not run` |

### Fig. 17: power breakdown (VER-POW-001)

| | Paper | Ours | Verdict |
| --- | --- | --- | --- |
| Cores 56 %, SPM interconnect 30 %, banks 7 % (matmul) | as stated | not yet | `not run` (#148e, #148f, #141e) |
| Tile, matmul: cores / SPM interconnect / banks / I$ / AXI | 23.7 mW: 61 / 26 / 8 / 4 / 1 % | not yet. The mempool variant's tile, not this one's: 38.9 mW, 23 / 6 / 50 / 19 / 1 % (its D-0042) | `not run` (#148e) |

### Table 2: related work

The rows for other systems are the paper's statements about them, unchanged
and not re-checked. Our row: 32-bit RISC-V; 256 cluster PEs and 256 total at
the design point, in this variant's RTL (simulated at 16 cores so far);
independent PEs; a low-latency interconnect, 1/3/5 cycles at 16c; open source.

## Architectural deviations from the paper

This variant inherits every deviation of the mempool variant's list
([`../../mempool/reports/DIFFERENCES.md`](../../mempool/reports/DIFFERENCES.md),
"Architectural deviations from the paper") except the four rows it replaces.
They are restated here in full so that this file stands alone.

| Deviation | What the paper has | What this variant specifies | Record |
| --- | --- | --- | --- |
| Implementation | Fusion Compiler, flat group hardened, then the cluster | the mempool variant's hand-written SystemVerilog forked at `fd9265f` with this variant's four clauses built (#148a–d), through ORFS: the tile is routed, the group and cluster are in progress (#148e); global placement without routability mode | D-0001, D-0010, mempool D-0006 |
| Group floorplan | not given | a 4 × 4 grid of tile macros with **60 µm** channels between neighbours and a **200 µm** central channel (the mempool tree's first 30 and 100 µm doubled so that the group routes): 1587.5 × 1617.5 µm, 2.57 mm², 18 % more than the copied floorplan. The mempool tree has since widened its own to 60 and 150 µm, 2.44 mm² (its D-0040), so the two now differ only in the centre | D-0009, mempool D-0031, D-0040 |
| AXI tree registers | not said | **none** between a tile and the tree beyond the adapter's registered request: the mempool variant's per-channel skid registers (its D-0039, 2026-11-13) came after the fork | mempool D-0039 (not taken) |
| Technology | GF 22FDX, commercial SRAM | **ASAP7** RVT with **FakeRAM2.0** macros (fixed 218 ps access, plausible but uncharacterised area) | mempool D-0006, D-0020 |
| Latch arrays | L0 lines and L1 tags in latch SCMs | **flip-flops** (+9.8 kGE per tile, subtracted for area; power not corrected) | mempool D-0026 |
| Core *(replaced)* | Snitch, extended | Snitch's paper admitted: the mempool design confirmed (single stage, scoreboard, 8 outstanding, write-back priority), **no forwarding** still, and an **early-exit** bit-serial divider (≤ 32 cycles). Snitch's in-order loads, fire-and-forget stores, single write port and per-Hive multiplier are **not** taken: the MemPool paper overrides each | D-0002, CORE-OPEN-001 |
| Xpulpimg *(replaced)* | the full extension, defined by a thesis | a **CORE-V subset** with the manual's encodings: post-increment and indexed loads/stores, 32×32 and 16×16 MAC families, ALU (abs, slt, min/max, extensions, clips). Hardware loops, SIMD, bit manipulation and immediate branches are left out. **Interim**: the thesis is not admitted | D-0003, Q-001, ISA-XPULP-001 |
| Sequential region | open in the paper | `s = 6`, 4 KiB per tile | mempool D-0012 |
| Interconnect internals | open in the paper | skid-buffer registers at tile and group boundaries, 9×16 and 21×9 tile crossbars, **two-class** bank arbitration | mempool D-0014, D-0030 |
| LR/SC | standard, with forward progress | **one owned reservation per bank**. It livelocks under contention (mempool Q-013, open), so the runtime uses AMOs only | mempool D-0016, D-0030 |
| L2, control registers, boot ROM | the SoC around the cluster | a **simulation model** in the testbench. The boot ROM holds two instructions | mempool D-0013, D-0022 |
| RO cache | outlined | 512-bit, 2-way, 64 sets, 4 misses (interim), flip-flop tags, a stricter ordering rule; the data array is **one FakeRAM macro** of its own geometry (`fakeram7_128x512m`, 128 × 512 bit, 66.5 × 53.2 µm, in the group's left strip), behavioural in simulation so no cycle count moves | mempool D-0017, D-0023, D-0007 |
| DMA frontend *(replaced)* | modular engine, its interface not described | the engine paper's **register frontend**: src, dst, length, `status` (last completed id), `configuration`, `transfer_id` (read to launch) at 0x4000_1000; 1-D | D-0004, DMA-SW-001 |
| DMA backend *(replaced)* | the engine's backend, not described | the engine paper's backend: legalizer at 4 KiB and 256 beats, decoupled read/write, **realignment**, **four outstanding** line requests ([D-0008](../ndf/decisions/D-0008.md), settled by Fig. 10; built with two); `mp_split` and `mp_dist` midends; 5 cycles launch-to-request | D-0004, DMA-BE-001 |
| Tile AXI adapter | not described | registered request (+1 cycle to L2) | mempool D-0019, D-0030 |
| L1 I$ refill | not described | one refill in flight (interim) | mempool D-0017 |
| Compiler | GCC and LLVM extended, latency-aware scheduling | **unmodified Clang -O3**, Xpulpimg through `runtime.h`'s intrinsics, the GNU linker. Clang 18 knows the CORE-V extensions but emits none of them by itself | D-0006, mempool D-0018, D-0027 |
| Kernels | the paper's own, tuned | the mempool variant's, written from outlines, **untuned**, weak-scaled; every MAC is `cv.mac`, and matmul, axpy and dotp post-increment their pointers (#148c) | D-0003, mempool D-0027, D-0028 |
| Double-buffer handover | the first core of the next round checks the DMA | the **last core** of the round programs it and waits, through this variant's register frontend (#148d) | mempool D-0028 |
| OpenMP | own runtime | own runtime on Clang's `__kmpc` ABI, one spin lock for every critical section | mempool D-0029 |
| Halide | the LLVM RISC-V backend | the **C backend** (Halide 18's RISC-V backend demands RVV) | mempool D-0029 |
| Application inputs | not given | invented or resized: 64×64 rays, 8 192 BFS vertices, a 256×256 image (at 256 cores) | mempool D-0018, D-0029 |
| Evaluation size | 256 cores in RTL simulation | this variant's RTL on three 16-core reduced clusters and at 256 cores (#148f; Table 1's power and the post-layout figures still owed) | D-0001, mempool D-0006 |

Edition one found that the mempool variant's MAC sat at another encoding than
CORE-V's `cv.mac`; #148c re-encoded it (D-0003, D-0006).

## Where the story changed

Against the paper, every story change the mempool variant reports for its
16-core single-round kernels holds here too, now measured on this variant's
own RTL:

1. **Per-core efficiency is well below the paper's, while scaling is not.**
   73–100 % of ideal with the barrier, but 0.49–0.87 IPC with 12–46 % of
   core-cycles stalled. The paper's "less than 2 %" or "4 %" of memory stalls
   is not consistent with that. This variant cannot yet say which cause
   dominates (it has no class counters): RAW stalls from the latency-unaware
   compiler and the core without forwarding (D-0002 keeps it), bank
   conflicts, or the instruction path.
2. **The barrier's cost is a matter of scale.** axpy and dotp lose 2–4 % to it at
   16 cores, but 15.5 % and 23.9 % at 256, where the paper reports 25 % and 22 %.
   Edition 2's reading, that the barrier does not limit them, held only at 16.
3. **Double buffering does not pay off**: every kernel's IPC is lower than in a
   single round, though the transfers hide behind the compute phases.
4. **Synchronisation primitives changed**: LR/SC livelocks with one owned
   reservation per bank, so the runtime uses AMOs (mempool D-0030, Q-013).

Where this variant's own story differs from the mempool variant's:

5. **The admitted Snitch paper changes one thing, the divider**, and it only
   matters where code divides: histogram equalization runs 13.6–15.2 % faster
   on one core and 4.0–4.2 % in parallel, ray tracing under 1 %, BFS not at
   all, the kernels not at all. Its effect on the speed-up is negative.
6. **The CORE-V manual buys 5–12 %, by hand.** With `cv.mac` and
   post-incrementing loads through intrinsics, matmul, axpy and dotp need
   7–12 % fewer cycles (axpy 4.6 % on one cluster); 2dconv and dct, unchanged
   in code, do not move. Upstream Clang 18 selects none of these instructions
   itself.
7. **The DMA, expected to be where the two variants differ, is not, at 16
   cores.** This variant's backend (four outstanding line requests since D-0008,
   realignment) leaves the double-buffered runs within 0.15 % of the mempool
   tree's (1.1 % with two), matmul aside, because the transfers are hidden behind compute.
   It holds at 256 cores too (axpy_db's +3.0 % with two slots is +0.5 % with four), and the matmul_db outlier on
   `g4t2c2` is L0 placement in the mempool binary
   ([§ 256 cores](#256-cores-this-variant-beside-the-mempool-variant)).
8. **The applications are where 16 cores misled.** Ray tracing and BFS looked
   reproduced at 16 cores (94–96 % and 46–53 %) and reach 44 % and 11 % at 256.
   The paper's text keeps the mempool variant's causes, traced there: this variant's
   parallel runs differ by at most 0.6 % in cycles, but it has not repeated the trace.

## What this edition could not do

- No power, energy or post-layout figure (#148e, #141e).
- Fig. 14's six-way split: this variant's core has no class counters (they
  came to the mempool core after the fork, #141s). That split also bears on
  Q-001.
- The I$ ablation, whose parameters this variant's RTL lacks.
- Confirming matmul_db's L0 placement with a run that moves the loop.
- Tracing why axpy and dotp exceed ideal without the barrier at 256 cores (101, 102 %).
- No architecture diagrams. Fig. 1, 2, 3, 8 and 9 are placeholders; the mempool
  paper draws its own since #141j, from its RTL's parameters, and a later
  edition should draw this variant's (Fig. 9 shows a different DMA).
