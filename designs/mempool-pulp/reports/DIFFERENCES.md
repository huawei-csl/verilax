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

| Edition | Date | Session | Records |
| --- | --- | --- | --- |
| 1 (first) | 2026-10-28 | 25f6d47b | [`paper/data/mempool_runs.json`](paper/data/mempool_runs.json): the mempool variant's 56 RTL runs (commit `035d026`, 2026-10-28 10:40 UTC), snapshot at `81167fe`. [`paper/data/isa_delta.json`](paper/data/isa_delta.json): this variant's own analysis of which of them transfer (2026-10-28 10:55 UTC) |

**Changes since the last edition:** none. This is the first edition, so no
placeholder was filled and no number moved. On 2026-10-29 the paper's base text
moved from the IEEE PDF to the arXiv version (see **Source** below); no paper
value and no number of ours moved.

## This variant has no RTL

`designs/mempool-pulp/` is a specification of **four replaced clauses** over the
paper-only tree: CORE-OPEN-001, ISA-XPULP-001, DMA-SW-001 and DMA-BE-001. Every
other clause is inherited. Its RTL is to fork from the mempool variant's once
that variant's #141c and #141d are done ([`ndf/README.md`](../ndf/README.md)).
So every measured number below is a run of the **mempool variant's RTL**, and it
appears only where this variant's deltas cannot change it. That is decided per
program from the binaries, not assumed
([`paper/scripts/isa_delta.py`](paper/scripts/isa_delta.py)), and
`make_figures.py` re-checks it at every build:

| Measurement | Transfers? | Why |
| --- | --- | --- |
| Zero-load latency, address map | **yes** | The interconnect, banks and scrambler are inherited unchanged. |
| The five kernels (Table 1, Fig. 13, Fig. 14) | **yes** | No divide in timed code: each binary has 4 divides, 2 in `_start` and 2 in `report()`. The MAC's encoding differs but its timing does not (2 pipelined IPU stages in both trees). The post-increment word accesses have the same encodings in both trees. |
| Double-buffered kernels (Fig. 15, §8.2.1) | no | [DMA-BE-001](../ndf/20-behavior/dma.md): 2 outstanding transactions and realignment, against the mempool backend's 4 bursts. Every transfer's time changes. |
| Applications (§8.2.2) | no | [CORE-OPEN-001](../ndf/20-behavior/core.md): the early-exit divider. Ray tracing, BFS and histogram equalization have 14, 6 and 10 static divides in timed code: their own arithmetic and the OpenMP static-schedule set-up. |
| The routed tile (§6) | no | The IPU gains the 16×16 MAC, ALU and clip groups and an early-exit divider ([D-0002](../ndf/decisions/D-0002.md), [D-0003](../ndf/decisions/D-0003.md)), so area and paths change. |

The rule is static and conservative. For bfs and histeq, `-gline-tables-only`
moved Clang's register allocation, so their divides are attributed to function
symbols, and every divide in `main` counts as timed. A dynamic count of the
divides executed, with their operands, could still show that an application's
cycles do not move. It is owed to the next edition.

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
- **Ours.** Every number comes from the two records above, through
  `paper/scripts/make_figures.py` (`paper/data/derived.json` holds the derived
  values).
  - **Transferred** marks a mempool-variant measurement that holds for this
    variant by the table above.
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
    **`not run`** until the 256-core run exists (TODO #141g).
  - The indication comes after the arrow, for example `not run → indicates deviates`.
- **ASAP7 against 22FDX is a known limitation.** Absolute mm², W, MHz and
  GOPS/W are never judged (mempool D-0020, "What was spent").
- **D-\* references.** A bare D-/Q- number is this tree's
  ([`ndf/decisions/`](../ndf/decisions/)). "mempool D-" is the paper-only tree's.
  This tree's D-0001…D-0004 are not the mempool tree's D-0001…D-0004.

## Per figure, table and headline claim

### Headline claims (abstract, §1, §10)

| Claim | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| L1 within at most 5 cycles at zero load | 1 / 3 / 5 cycles | **1 / 3 / 5** on all three 16c clusters (`g1t4c4` has no remote group), transferred | exact | `reproduced` at 16c; the 256-core all-pairs sweep of VER-LAT-001 is still owed (#141g) | mempool D-0003, D-0014 (inherited) |
| 600 MHz at TT = 60 gate delays | 60 | not yet: no RTL of this variant, so no layout. The mempool variant's tile is not this variant's (larger IPU) | gate delays (FO4) per cycle, ±25 % | `not run` (RTL fork, then #141f) | D-0002, D-0003, mempool D-0020 |
| 229 GOPS, 180 GOPS/W (2dconv double-buffered) | 229 GOPS, 180 GOPS/W | not yet | GOPS/W → OP per add-equivalent | `not run` (RTL fork, #141e, #141f, #141g) | DMA-BE-001, mempool D-0020 |
| IPC 0.96 / "up to 96 %" utilisation (the double-buffered runs) | 0.96 | not yet: the double-buffered runs rest on the DMA backend this variant replaces | direct, ±5 % | `not run` | D-0004 |
| Memory stalls "< 2 %" (abstract) / "4 %" (§1, §10) | ≤ 4 % (mempool D-0021 item 3) | all stalls together **12–46 %** of core-cycles in the single-round kernels (16c, transferred). Memory stalls cannot yet be split from RAW and instruction-path stalls | share of cycles | not a criterion. Our number is **not consistent** with the paper's, even as an upper bound | mempool D-0021 item 3 |
| 12.8 mm², 482 MHz worst case (§6.2) | 12.8 mm² | not yet | kGE; SS period as the 482/600 ratio | `not run` (RTL fork, #141f) | mempool D-0020 |

### Fig. 1, 2, 3, 8, 9: architecture diagrams

These are drawings, not results. None is redrawn in this edition, so the paper
keeps a placeholder for each. The architecture they show is the mempool tree's,
with this variant's DMA in Fig. 9: the DMA engine paper's register frontend,
`mp_split` and `mp_dist` midends, and its backend ([D-0004](../ndf/decisions/D-0004.md)).
No #141 item owns the diagrams; the next #R9 edition should generate them.

### Fig. 4: topology study (VER-NET-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Saturation, Top1 / Top4 / TopH | 0.10 / ≈0.37 / ≈0.40 req/core/cycle | not yet: no traffic generator (VER-TG-001), no Top1 or Top4 model | `not run` (#141g) | mempool D-0003, D-0014 (inherited) |
| TopH average latency ≤ 6 cycles up to λ = 0.35 | ≤ 6 | not yet | `not run` (#141g) | mempool D-0014 |

When it runs on the mempool RTL, this study transfers: traffic generators
replace the cores, and the interconnect is inherited.

### Fig. 5: hybrid addressing under load (VER-HYB-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Throughput at p_local = 0 / 25 / 50 / 75 / 100 % | ≈0.40 / 0.52 / 0.65 / 0.77 / 0.92 | not yet | `not run` (#141g) | mempool D-0012 (s = 6) |
| "25 % stack accesses gain up to 27 %" | 27 % | not yet | `not run` (#141g) | mempool D-0012 |
| The address map is a bijection, and sequential regions stay in their tile (VER-ADDR-001) | (the design's claim) | **passes** for every legal `s` (the mempool tree's `tests/test_addressing.py`), transferred: the scrambler is inherited | `reproduced` (functional) | mempool D-0012 |

### Fig. 6, Fig. 7, §4.2: instruction-cache ablation (VER-IC-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Areas: Baseline / 2-Way / L1-Tag Latch / L1-All Latch / L1-Tag+L0 Latch / Serial L1 | 149 / 163 / 161 / 217 / 153 / 123 kGE | not yet. The tile's area includes the cores, and this variant's IPU differs, so even the cache-only shares need this variant's tile | `not run` (RTL fork, #141f, #141g) | mempool D-0004, D-0026 |
| Power saved per tile, small / big kernel | −5.9 mW (−75 %) / −4.4 mW (−48 %) | not yet (no power stage) | `not run` (#141e, #141f, #141g) | mempool D-0020 |
| Performance, final vs baseline | +2 % | not yet | `not run` (#141g) | mempool D-0024 |
| Tile energy, small / big | ≈ −28 % / ≈ −24 % | not yet | `not run` | — |

### §5.5: AXI radix and RO cache (VER-AXI-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Radix 8 / radix 16 over flat, cacheless | 1.59× / 1.54× | not yet: only radix 16 is built (in the mempool RTL). A cold-cache matmul divides nowhere in timed code, so the study will transfer once it runs | `not run` (#141g) | mempool D-0005, D-0019, D-0023 |

### Fig. 10: DMA backend count (VER-DMA-001)

| | Paper | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| Utilisation 8 KiB → 512 KiB, 1–8 backends | ≈53 → ≈99 % | not yet. This variant's backend (2 outstanding, realigning) is not in any RTL, so the mempool variant's study will not transfer | `not run` (RTL fork, then #141g) | D-0004, DMA-BE-001 |
| Collapse at 16 backends | ≈35–50 % | not yet | `not run` | D-0004 |

The same study also settles DMA-BE-001's interim outstanding count of two.

### Fig. 11, Fig. 12: floorplan and area (VER-AREA-001)

| | Paper | Ours | Normalisation | Verdict | Rests on |
| --- | --- | --- | --- | --- | --- |
| Group and cluster die shots | a group and the cluster | nothing of this variant is laid out | — | `not run` (RTL fork, #141f) | — |
| Tile area | 699 kGE, of which 265 kGE are SPM banks | not yet. For reference only, *not ours*: the mempool variant's stale tile has 267 kGE of standard cells and 329 kGE with its macros counted. This variant's IPU is larger ([D-0003](../ndf/decisions/D-0003.md), "What was spent"), so that is at best a lower bound | kGE (NAND2x1 = 0.08748 µm²), ±25 % | `not run` | D-0002, D-0003, mempool D-0006 |
| Group 12 MGE; cluster 12.8 mm² | 12 MGE / 12.8 mm² | not yet | kGE | `not run` (#141f) | — |
| Shares (tiles, interconnect, DMA; cores, banks, I$ within a tile) | Fig. 12 | not yet. The IPU's share is where this variant should differ most from the mempool one | ±10 points | `not run` (#141f) | D-0003 |

### Table 1: kernels (VER-KERN-001)

All values below are transferred from the mempool variant's runs (see "This
variant has no RTL").

| Kernel | IPC: paper / ours (16c) | OP/cycle/core: paper ÷ 256 / ours (16c) | Power, GOPS/W | Verdict (IPC; OP/cycle) | Rests on |
| --- | --- | --- | --- | --- | --- |
| matmul | 0.88 / **0.81–0.84** | 1.113 / **0.93–0.97** | not yet | `not run` → indicates `deviates` (−4 to −8 %; −13 to −17 %) | mempool D-0027, D-0018 |
| 2dconv | 0.87 / **0.49–0.51** | 1.312 / **0.41–0.43** | not yet | `not run` → indicates `deviates` (≈ −42 %; ≈ −68 %) | mempool D-0027 |
| dct | 0.93 / **0.65** | 0.656 / **0.32–0.33** | not yet | `not run` → indicates `deviates` (−30 %; −50 to −51 %) | mempool D-0027 |
| axpy | 0.76 / **0.59–0.61** | 0.352 / **0.25–0.26** | not yet | `not run` → indicates `deviates` (−20 %; −27 %) | mempool D-0027 |
| dotp | 0.74 / **0.63–0.67** | 0.359 / **0.34–0.36** | not yet | `not run` → indicates `deviates` for IPC (−10 to −15 %); OP/cycle sits at the ±5 % edge (−0.5 to −5 %) | mempool D-0027 |

IPC here counts barrier sleep (mempool D-0021 item 4). Power and GOPS/W need
this variant's RTL, then #141e and #141f, and the 256-core sizes need #141g.
This variant's larger Xpulpimg could move these numbers only through software
that uses it. Clang 18 accepts `xcvalu`, `xcvmac` and `xcvmem` but emits **0**
CORE-V instructions for the five kernels ([`paper/generated/tab_xcv.tex`](paper/generated/tab_xcv.tex)), so the kernels stay
as inherited.

### Fig. 13: scaling (VER-SCALE-001)

As a fraction of ideal, with the barrier / without it, transferred. D-0021
item 5 (mempool) defines the idealized core: one core alone on its share of
the problem.

| Kernel | Paper (256c, ≈) | Ours (16c) | Tolerance ±5 points of axis | Verdict |
| --- | --- | --- | --- | --- |
| matmul | 88 / 90 % | **83–93 / 85–96 %** | inside | `not run` → indicates `reproduced` |
| 2dconv | 91 / 100 % | **74–87 / 79–89 %** | outside on all but `g4t2c2` with the barrier | `not run` → indicates `deviates` (lower) |
| dct | 92 / 100 % | **99–100 / 99–100 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| axpy | 76 / 100 % | **99–104 / 100–106 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| dotp | 74 / 96 % | **96–97 / 100 %** | with the barrier, outside (higher) | `not run` → indicates `deviates` (better) |
| Text claim: memory-bound kernels reach at least 75 % | ≥ 75 % | ≥ 96 % | direction | indicates `reproduced` |
| Text claim: about 10 % is lost to synchronisation in compute-bound kernels | ≈ 10 % | ≤ 7.4 % of cycles asleep at the barrier | direction | indicates `reproduced` (a smaller loss, at 16 cores) |

### Fig. 14: cycle breakdown (VER-BRK-001)

| Kernel | Paper: compute+control / sync / stalls (I$+LSU+RAW), % | Ours (16c, transferred): issue (IPC) / sync / stalls together, % | Verdict |
| --- | --- | --- | --- |
| matmul | 88 / 3 / 9 | **81–84 / 1–3 / 12–18** | `not run` → indicates `deviates` (stalls +3 to +9 points) |
| 2dconv | 88 / 10 / 2 | **49–51 / 3–7 / 44–46** | `not run` → indicates `not reproduced` (the paper's text says stalls are negligible) |
| dct | 93 / 3 / 4 | **65 / 0.1 / 35** | `not run` → indicates `not reproduced` |
| axpy | 75 / 25 / 0 | **59–61 / 2 / 37–39** | `not run` → indicates `not reproduced` |
| dotp | 74 / 22 / 4 | **63–67 / 3–4 / 30–34** | `not run` → indicates `not reproduced` |

The compute/control split and the I$/LSU/RAW split need VER-CNT-001's
classification (#141g). "Stalls together" is 1 − IPC − sleep. This split is
also what would close [Q-001](../ndf/open/Q-001.md): it shows whether the
control instructions a left-out CORE-V group (hardware loops) would remove are
a large share.

### Fig. 15, §8.2.1: double-buffered kernels (VER-DBUF-001)

| Kernel | Paper, steady rounds | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| matmul | IPC 0.94; 306 OP/cycle = 1.195 per core | not yet (DMA backend) | `not run` | D-0004 |
| 2dconv | IPC 0.98; 381 OP/cycle = 1.488 per core | not yet | `not run` | D-0004 |
| dct | IPC 0.99; 178 OP/cycle = 0.695 per core | not yet | `not run` | D-0004 |
| axpy | compute phases 35 % of a steady round | not yet | `not run` | D-0004 |
| dotp | compute phases 51 % of a steady round | not yet | `not run` | D-0004 |
| Text claim: double buffering beats single rounds | higher | not yet | `not run` | D-0004 |
| DMA setup ≈ 30 cycles; L2 at 12 cycles | 30 / 12 | L2 at 12 cycles by construction (inherited, +1 cycle from mempool D-0030's registered adapter); DMA setup not measured. The register frontend needs the same four accesses (three writes, one launching read) as the mempool one | `not run` | DMA-SW-001, mempool D-0013 |

The double-buffered kernels also need porting to this variant's register map
(launch by reading `transfer_id` at 0x14, completion by polling `status` at
0x0C) before they can run on its RTL.

### §8.2.2: applications (VER-APP-001)

| Application | Paper, % of ideal (256c) | Ours | Verdict | Rests on |
| --- | --- | --- | --- | --- |
| ray tracing | 91 % | not yet: 14 divides in timed code | `not run` | CORE-OPEN-001, D-0002 |
| BFS | 51 % | not yet: 6 divides in timed code (symbol-level, conservative) | `not run` | CORE-OPEN-001 |
| histogram equalization | 40 % | not yet: 10 divides in timed code (symbol-level, conservative) | `not run` | CORE-OPEN-001 |
| The losses split (imbalance, scheduling, extra instructions) | 3 / 6 %, 32 / 17 % | not yet | `not run` (#141g) | — |

The early-exit divider can only shorten a divide (at most 32 cycles, against
the mempool core's fixed 32). The mempool variant's speed-ups are therefore not
a bound on this variant's: the serial and the parallel runs both get faster,
by amounts that depend on the operands.

### Fig. 16: energy per instruction (VER-EPI-001)

| | Paper | Ours | Normalisation | Verdict |
| --- | --- | --- | --- | --- |
| add / mul / mac / local lw / remote lw | 5.73 / 9.66 / 9.87 / 6.98 / 12.71 pJ | not yet | ratio to `add` | `not run` (RTL fork, #141e, #141f, #141g) |
| remote/local 1.8×; remote lw 29 % above a MAC; MAC +0.2 pJ over mul | 1.8×, 29 %, 0.2 pJ | not yet. The larger IPU means not even the ratios transfer from the mempool variant | ±15 % | `not run` |

### Fig. 17: power breakdown (VER-POW-001)

| | Paper | Ours | Verdict |
| --- | --- | --- | --- |
| Cores 56 %, SPM interconnect 30 %, banks 7 % (matmul) | as stated | not yet | `not run` (RTL fork, #141e, #141f, #141g) |

### Table 2: related work

The rows for other systems are the paper's statements about them, unchanged
and not re-checked. Our row: 32-bit RISC-V; 256 cluster PEs and 256 total at
the design point, specified but with no RTL of this variant; independent PEs;
a low-latency interconnect, 1/3/5 cycles transferred from the mempool variant at
16c; open source.

## Architectural deviations from the paper

This variant inherits every deviation of the mempool variant's list
([`../../mempool/reports/DIFFERENCES.md`](../../mempool/reports/DIFFERENCES.md),
"Architectural deviations from the paper") except the four rows it replaces.
They are restated here in full so that this file stands alone.

| Deviation | What the paper has | What this variant specifies | Record |
| --- | --- | --- | --- |
| Implementation | Fusion Compiler, flat group hardened, then the cluster | **no RTL yet**; to fork from the mempool variant's hand-written SystemVerilog through ORFS | D-0001, mempool D-0006 |
| Technology | GF 22FDX, commercial SRAM | **ASAP7** RVT with **FakeRAM2.0** macros (fixed 218 ps access, plausible but uncharacterised area) | mempool D-0006, D-0020 |
| Latch arrays | L0 lines and L1 tags in latch SCMs | **flip-flops** (+9.8 kGE per tile, subtracted for area; power not corrected) | mempool D-0026 |
| Core *(replaced)* | Snitch, extended | Snitch's paper admitted: the mempool design confirmed (single stage, scoreboard, 8 outstanding, write-back priority), **no forwarding** still, and an **early-exit** bit-serial divider (≤ 32 cycles). Snitch's in-order loads, fire-and-forget stores, single write port and per-Hive multiplier are **not** taken: the MemPool paper overrides each | D-0002, CORE-OPEN-001 |
| Xpulpimg *(replaced)* | the full extension, defined by a thesis | a **CORE-V subset** with the manual's encodings: post-increment and indexed loads/stores, 32×32 and 16×16 MAC families, ALU (abs, slt, min/max, extensions, clips). Hardware loops, SIMD, bit manipulation and immediate branches are left out. **Interim**: the thesis is not admitted | D-0003, Q-001, ISA-XPULP-001 |
| Sequential region | open in the paper | `s = 6`, 4 KiB per tile | mempool D-0012 |
| Interconnect internals | open in the paper | skid-buffer registers at tile and group boundaries, 9×16 and 21×9 tile crossbars, **two-class** bank arbitration | mempool D-0014, D-0030 |
| LR/SC | standard, with forward progress | **one owned reservation per bank**. It livelocks under contention (mempool Q-013, open), so the runtime uses AMOs only | mempool D-0016, D-0030 |
| L2, control registers, boot ROM | the SoC around the cluster | a **simulation model** in the testbench. The boot ROM holds two instructions | mempool D-0013, D-0022 |
| RO cache | outlined | 512-bit, 2-way, 64 sets, 4 misses (interim), flip-flop tags, a behavioural data array, a stricter ordering rule | mempool D-0017, D-0023 |
| DMA frontend *(replaced)* | modular engine, its interface not described | the engine paper's **register frontend**: src, dst, length, `status` (last completed id), `configuration`, `transfer_id` (read to launch) at 0x4000_1000; 1-D | D-0004, DMA-SW-001 |
| DMA backend *(replaced)* | the engine's backend, not described | the engine paper's backend: legalizer at 4 KiB and 256 beats, decoupled read/write, **realignment**, **two outstanding** transactions (interim); `mp_split` and `mp_dist` midends; 5 cycles launch-to-request | D-0004, DMA-BE-001 |
| Tile AXI adapter | not described | registered request (+1 cycle to L2) | mempool D-0019, D-0030 |
| L1 I$ refill | not described | one refill in flight (interim) | mempool D-0017 |
| Compiler | GCC and LLVM extended, latency-aware scheduling | **unmodified Clang -O3**, Xpulpimg by inline assembly, the GNU linker. Clang 18 knows the CORE-V extensions but emits none of them for the kernels | mempool D-0018, D-0027 |
| Kernels | the paper's own, tuned | the mempool variant's, written from outlines, **untuned**, weak-scaled; they use only the MAC of this variant's Xpulpimg | mempool D-0027, D-0028 |
| Double-buffer handover | the first core of the next round checks the DMA | the **last core** of the round programs it and waits; to be ported to this variant's register frontend | mempool D-0028 |
| OpenMP | own runtime | own runtime on Clang's `__kmpc` ABI, one spin lock for every critical section | mempool D-0029 |
| Halide | the LLVM RISC-V backend | the **C backend** (Halide 18's RISC-V backend demands RVV) | mempool D-0029 |
| Application inputs | not given | invented or resized: 64×64 rays, 8 192 BFS vertices, a 256×256 image (at 256 cores) | mempool D-0018, D-0029 |
| Evaluation size | 256 cores in RTL simulation | the mempool variant's 16-core reduced clusters, transferred where the deltas allow | D-0001, mempool D-0006 |

An encoding detail found by this edition: the mempool variant's post-increment
word load and store (`custom-0`/`custom-1`, `funct3 = 010`, immediate form)
already sit where CORE-V puts `cv.lw` and `cv.sw`. Its MAC does not: it is
`custom-2`, `funct3 = 000`, where `cv.mac` is `custom-1`, `funct3 = 011`,
`funct7 = 1001000`. The fork needs to re-encode only the MAC (and `msu`) in
the existing software.

## Where the story changed

Against the paper, every story change the mempool variant reports for its
single-round kernels holds here too, because those numbers transfer:

1. **Per-core efficiency is well below the paper's, while scaling is not.**
   74–104 % of ideal with the barrier, but 0.49–0.84 IPC with 12–46 % of
   core-cycles stalled. The paper's "less than 2 %" or "4 %" of memory stalls
   is not consistent with that. This variant cannot yet say which cause
   dominates: RAW stalls from the latency-unaware compiler and the core
   without forwarding (D-0002 keeps it), bank conflicts, or the instruction
   path.
2. **The barrier is not what limits the memory-bound kernels.** axpy and dotp
   lose 2–4 % to it at 16 cores, where the paper reports about 25 %; their
   losses are stalls instead.
3. **Some single-core runs are slower than their parallel share** (axpy above
   ideal on `g1t4c4` and `g2t2c4`), not confirmed in cause.
4. **Synchronisation primitives changed**: LR/SC livelocks with one owned
   reservation per bank, so the runtime uses AMOs (mempool D-0030, Q-013).

Where this variant's own story differs from the mempool variant's:

5. **The admitted Snitch paper changes almost nothing.** Of the core's
   internals the paper-only tree designed blind, Snitch's paper confirms the
   issue model, the scoreboard and the write-back priority, and is silent on
   forwarding, CSRs, sleep and traps. Four of its properties lose to the
   MemPool paper. The one behaviour that changes is the divider, and no
   kernel's timed code divides. The clean room cost nothing measurable on the
   kernels.
6. **Admitting the CORE-V manual buys nothing without a compiler.** The larger
   Xpulpimg subset is reachable only by inline assembly: upstream Clang 18
   assembles the extensions but selects none of them. The kernels use one
   instruction of it, the MAC.
7. **The DMA is where the two variants will differ.** The register frontend
   agrees with the paper-only design almost one for one (four accesses to
   launch a transfer). The backend does not: two outstanding transactions
   against four bursts, plus realignment. The double-buffered results, the
   mempool variant's most striking departure from the paper (double buffering
   does not pay off there), are therefore open again for this variant.
8. **The applications are open too**, because they divide. The mempool
   variant's ray tracing, BFS and histogram-equalization speed-ups are its own,
   not this variant's.

## What this edition could not do

- Anything this variant's RTL would measure: it has none. The fork waits on the
  mempool variant's #141c and #141d (`ndf/README.md`).
- Nothing at 256 cores, no power, energy or post-layout figure (#141e, #141f,
  #141g), and none of the topology, hybrid-addressing-under-load, I$, AXI or
  DMA studies, as for the mempool variant.
- The double-buffered kernels and the applications, which this variant's
  deltas change (above).
- A dynamic count of executed divides and their operands, which could release
  some applications from their placeholders. Static analysis cannot.
- Fig. 14's six-way split (#141g), which also bears on Q-001.
- No architecture diagrams. Fig. 1, 2, 3, 8 and 9 are placeholders; the next
  #R9 edition should generate them.
