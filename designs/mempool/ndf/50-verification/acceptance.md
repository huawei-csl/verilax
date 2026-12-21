# Verification / Acceptance Criteria

Two kinds of criteria. The **functional** ones check that the cluster is
correct. The **reproduction** ones restate, figure by figure, every result the
paper reports, so that "the paper's results are replicated" is a checklist
rather than an impression. Nothing runs yet; every criterion is
`status=draft` until something executes it.

Numbers read off a plot rather than out of the text are marked `≈` and carry
`origin-status=interpretation`: the reading's precision is this tree's, not the
paper's. How close a reproduced number has to be is [[VER-TOL-001]]'s
([[D-0021]]), and how a technology-bound one is normalized [[D-0020]]'s. What does the measuring is in
[`model.md`](model.md).

## Functional

### ISA conformance, per core {#VER-ISA-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ISA-CONF-001,ISA-SET-001,CORE-PE-001 -->

For every instruction of [[ISA-SET-001]] — RV32IMA and every Xpulpimg
instruction of [[ISA-XPULP-001]] — a differential test MUST run a core and the
golden model ([[VER-MODEL-001]]) from the same state and compare every
retired instruction's register write, including both writes of a
post-increment load, and every store. It MUST include loads whose responses
return out of order ([[CORE-OOO-001]]), from banks at all three distances, with
dependent instructions in flight, and MUST check that no instruction observes a
register before its load has written it. It covers the mechanisms under
[[CORE-PE-001]] — [[CORE-SB-001]], [[CORE-OOO-001]], [[CORE-RF-001]] — and
[[ISA-XPULP-001]].

### Memory model and atomics {#VER-MM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=SYNC-MM-001,ICN-ORD-001 -->

A multi-core test suite MUST show: (a) all 256 cores applying each AMO to one
word ends in the exact value the operations imply, with every returned old
value distinct where the operation makes them so; (b) LR/SC-based increments
from all cores lose no update; (c) the RVWMO litmus shapes — message passing
with and without `fence`, store buffering, load buffering — never show an
outcome RVWMO forbids, over SPM words at all three distances; (d) a core's own
store to a bank is visible to its next load of that word. It covers
[[BANK-AMO-001]], [[BANK-LRSC-001]] and [[SYNC-BAR-001]].

### Zero-load latency {#VER-LAT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ICN-LAT-001,ICN-REACH-001 -->

With one request in the system, a test MUST measure the round-trip latency from
every core to one bank in every tile, and MUST find exactly 1 cycle to its own
tile, 3 to the other 15 tiles of its group, and 5 to the 48 tiles of other
groups. Every core MUST reach every bank. It covers [[ICN-TOP-001]],
[[ICN-TILE-001]], [[ICN-REM-001]] and [[ICN-DIR-001]].

### Address map {#VER-ADDR-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=ADDR-VIEW-001 -->

For every legal `s`, an exhaustive test over all 2^18 word offsets MUST show the
map to (tile, bank, row) is a bijection; that below `2^(t+s+b+2)` each tile's
`2^(s+b+2)` bytes are contiguous and all in that tile; that above it
consecutive words walk banks then tiles; and that every core sees the same map.
It covers [[ADDR-INT-001]], [[ADDR-HYB-001]] and [[ADDR-BIJ-001]].

## Reproduction — the L1 interconnect

### The topology study {#VER-NET-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit origin=tc23#III-C-1 origin-status=interpretation verifies=ICN-THR-001,PRM-TOPO-001 -->

With traffic generators in place of the cores ([[VER-TG-001]]) and uniformly
random bank destinations, sweeping the load λ from 0 to 0.5 req/core/cycle,
the three topologies MUST reproduce Fig. 4:

```text ndf:normative
topology  saturation throughput          average latency
Top1      congested at 0.10 req/core/c   explodes near 0.1
Top4      ≈ 0.37 req/core/cycle          explodes near 0.37
TopH      ≈ 0.40 req/core/cycle          ≤ 6 cycles up to λ = 0.35;
                                         below Top4's at every load
```

TopH's throughput MUST exceed Top4's, and its average latency MUST be lower
than Top4's thanks to its 3-cycle group-local access.

### The hybrid addressing scheme under load {#VER-HYB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit origin=tc23#fig5 origin-status=interpretation verifies=ADDR-USE-001 -->

With TopH and generators sending a fraction `p_local` of requests uniformly
into their own tile's sequential region and the rest uniformly elsewhere, the
saturation throughput MUST rise with `p_local` as in Fig. 5:

```text ndf:normative
p_local     0 %     25 %    50 %    75 %    100 %
throughput  ≈0.40   ≈0.52   ≈0.65   ≈0.77   ≈0.92   req/core/cycle
```

and zero-load average latency MUST fall with it. On a program, an application
making 25 % of its accesses to the stack MUST gain up to 27 % performance from
enabling the scheme, unchanged in code (text, verbatim).

## Reproduction — the instruction path, AXI tree and DMA

### The instruction-cache ablation {#VER-IC-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#IV-B origin-status=verbatim verifies=IC-001,PRM-L0-001,PRM-L1I-001 -->

Building the six configurations of the paper's Section IV-A and running the
*small* (fits the L0) and *big* (never fits) kernels, a reproduction MUST
recover:

```text ndf:normative
config            area      change
Baseline          149 kGE   L0 4×128-bit regs; L1 2 KiB 4-way, parallel, SRAM tags
2-Way             163 kGE   256-bit lines, 2-way                perf +2 % small, +5 % big
L1-Tag Latch      161 kGE   L1 tags in latch SCM
L1-All Latch      217 kGE   L1 data in latch SCM too            discarded, area
L1-Tag+L0 Latch   153 kGE   L0 in latches instead of registers
Serial L1         123 kGE   serial lookup, one merged data bank perf +2 % vs baseline
                                                                 (big: 5 % -> 2 %)
power per tile    small −5.9 mW (−75 %), big −4.4 mW (−48 %), final vs baseline
                  (§IV-B also: −6.2 mW and −4.5 mW; see IC-COST-001)
                  big kernel L1 power −45 % from 2-Way, serial lookup −36 % more
full cluster      −378 mW small, −282 mW big
tile energy       ≈ −28 % small, ≈ −24 % big (Fig. 7); cache area −17 %
```

Fig. 6's per-component bars (≈ 8.2/9.2 mW baseline down to ≈ 2.1/4.8 mW)
and Fig. 7's normalized energy SHOULD match in shape.

### The AXI radix and the RO cache {#VER-AXI-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#V-E origin-status=verbatim verifies=AXI-TREE-001,PRM-AXIR-001,PRM-ROC-001 -->

Running *matmul* with a cold cache, against a non-hierarchical AXI
interconnect with no cache, a reproduction MUST find: the RO cache performs
best with a line at least the tile cache's; radix 8 (three RO caches per group)
speeds up by 1.59×; radix 16 (one RO cache) by 1.54×; the DMA's performance is
independent of the radix.

### DMA backend count {#VER-DMA-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=review origin=tc23#fig10 origin-status=interpretation verifies=DMA-ARCH-001,PRM-DMABE-001 -->

Measuring the utilization of the four group AXI master ports for transfers of
8 KiB to 512 KiB, a reproduction MUST recover Fig. 10:

```text ndf:normative
backends/group   8     16    32    64    128   256   512 KiB
1, 2, 4          ≈53   ≈70   ≈82   ≈90   ≈95   ≈97   ≈99 %
8                ≈50   ≈67   ≈80   ≈89   ≈94   ≈97   ≈98 %
16               ≈35   ≈41   ≈45   ≈47   ≈48   ≈49   ≈50 %
```

— about 53 % even for the smallest transfer (text), little difference up to 8
backends, and a collapse at 16 because no backend can burst.

## Reproduction — the benchmarks

### Kernel performance and power {#VER-KERN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#tab1 origin-status=verbatim verifies=RT-KERN-001,RT-TOOL-001,CORE-PE-001 -->

Each kernel of [[RT-KERN-001]], data in the SPM, on all 256 cores at the
typical corner, MUST reproduce Table I:

```text ndf:normative
kernel   size         IPC    power   OP/cycle   GOPS/W
matmul   256 × 256    0.88   1.67 W  285        103
2dconv   96 × 1024    0.87   1.27 W  336        159
dct      192 × 1024   0.93   1.09 W  168         92
axpy     98 304       0.76   1.51 W   90         36
dotp     98 304       0.74   1.50 W   92         37
```

Cycle-derived columns (IPC, OP/cycle) compare directly, IPC counting barrier
sleep ([[D-0021]] item 4); power as add-equivalents per core-cycle and GOPS/W
as OP per add-equivalent ([[D-0020]]).

### Scaling {#VER-SCALE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#fig13 origin-status=interpretation verifies=RT-KERN-001,RT-BM-001 -->

Under weak scaling ([[DEF-WEAK-001]]) against the idealized single core
([[VER-IDEAL-001]]), with and without the final barrier, a reproduction MUST
recover Fig. 13:

```text ndf:normative
kernel   with barrier   without barrier   (speedup, ideal 256)
matmul   ≈225           ≈231
2dconv   ≈234           ≈256
dct      ≈235           ≈256
axpy     ≈195           ≈256
dotp     ≈190           ≈245
```

and the text's reading of it: compute-bound kernels near ideal even with the
barrier; matmul's gap from conflicts; memory-bound kernels at least 75 % of
ideal; about 10 % lost to synchronization in compute-bound kernels.

### Cycle breakdown {#VER-BRK-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#fig14 origin-status=interpretation verifies=RT-KERN-001,IC-001,ICN-THR-001 -->

Classifying every core cycle as in [[VER-CNT-001]], a reproduction MUST
recover Fig. 14, in % of time:

```text ndf:normative
kernel   compute  control  sync   I$    LSU   RAW
matmul   ≈56      ≈32      ≈3     0     ≈8    ≈1
2dconv   ≈66      ≈22      ≈10    ≈2    0     0
dct      ≈65      ≈28      ≈3     ≈2    ≈1    ≈1
axpy     ≈17      ≈58      ≈25    0     0     0
dotp     ≈18      ≈56      ≈22    ≈1    ≈3    0
```

and the text: compute utilization up to 66 %; only matmul has notable LSU
stalls, plus dotp's reduction; RAW and instruction stalls negligible.

Two headline figures are **not** Fig. 14's and are not criteria here: the
per-core IPC of 0.96 (§I, §X) matches the double-buffered runs
([[VER-DBUF-001]]), not Table I's 0.74–0.93; and the memory-stall share is
"less than 2 %" in the abstract but "4 %" in §I and §X. The paper
contradicts itself on the second; [[D-0021]] item 3 says how the report
states it.

### Double-buffered kernels {#VER-DBUF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#VIII-B-1 origin-status=verbatim verifies=RT-KERN-001,DMA-ARCH-001 -->

Running [[RT-DBUF-001]]'s kernels from L2, the steady rounds MUST reproduce:

```text ndf:normative
matmul   IPC 0.94   306 OP/cycle
dct      IPC 0.99   178 OP/cycle
2dconv   IPC 0.98   381 OP/cycle  = 229 GOPS, 180 GOPS/W   (the headline)
axpy     IPC 0.97 in compute phases, which last 35 % of a steady round
dotp     IPC 0.99 in compute phases, which last 51 % of a steady round
DMA setup ≈ 30 cycles; L2 access latency 12 cycles
```

and Fig. 15's phase pattern: compute-unit utilization per round ≈ 57/59/60/55 %
(matmul), 75/74/74/67 % (2dconv), 70/70/70/68 % (dct), 23 % (axpy), 24 % then
15 % (dotp); L2 bandwidth utilization 94–99 % in transfer phases.

The paper attributes the gain over single-round runs to fused compute rounds
and smaller synchronization overhead, and the vanishing LSU stalls to cores
drifting apart so their bank accesses spread out; a reproduction SHOULD show
the same mechanism in its cycle breakdown. Its IPCs are the source of the
headline "0.96 IPC" (§X).

### Applications {#VER-APP-001}
<!-- ndf: kind=verif level=should layer=L3 status=draft since=0.1 gate=none origin=tc23#VIII-B-2 origin-status=verbatim verifies=RT-OMP-001,RT-HAL-001 -->

Against a single-core run of each, a reproduction SHOULD find: histogram
equalization at 40 % of linear speedup, near its Amdahl bound; ray tracing at
91 % of ideal, losing 3 % to imbalance and 6 % to dynamic scheduling; BFS at
51 %, losing 32 % to extra instructions for shared structures and 17 % to
imbalance.

## Reproduction — energy, area, power, timing

### Energy per instruction {#VER-EPI-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none origin=tc23#fig16 origin-status=verbatim verifies=CORE-PE-001,ADDR-USE-001 -->

With every core executing one instruction per cycle on random data, the energy
per instruction per core MUST reproduce Fig. 16 in proportion:

```text ndf:normative
instr       total pJ   core   interconnect   banks   remainder
add          5.73      3.1    0.4            0.3     2.0
mul          9.66      7.1    0.4            0.3     2.0
mac          9.87      7.3    0.4            0.3     1.9
local lw     6.98      2.3    1.4            1.4     1.9
remote lw   12.71      2.3    6.4            1.4     2.6
```

and its three ratios: remote/local load 1.8×; a remote load 29 % above a MAC;
MAC costs 0.2 pJ over `mul` and saves 36 % against `mul` + `add`.

### Area {#VER-AREA-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-AREA-001 -->

The routed group and cluster MUST be reported in mm² and kGE with the
hierarchical breakdown of [[CON-AREA-002]], and each component's share of its
parent compared with the paper's.

### Power {#VER-POW-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-POW-001,CON-METH-001 -->

*matmul*'s power, by [[CON-METH-001]], MUST be reported with the hierarchical
breakdown of [[CON-POW-001]] and each share compared with the paper's.

### Timing {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-TIME-001 -->

The routed cluster MUST be timed at the typical and slow corners; its period
MUST be reported in gate delays of its technology ([[D-0020]] item 4) against the paper's ≈ 60,
with the limiting path's class and wire/gate split, and the deepest logic path.

### Tolerance {#VER-TOL-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-GOAL-001 depends-on=D-0021,D-0020 -->

Every reproduced number MUST be judged against the paper's by the tolerance of
its kind, technology-bound figures in the normalized units of [[D-0020]]
([[D-0021]]):

```text ndf:normative
kind                          example                       passes when ours is
exact by construction         latency 1/3/5, every count    equal
                              of VER-STRUCT-001
text value, cycle-derived     IPC 0.88, 285 OP/cycle,       within ±5 % of the paper's
                              1.54×, 30 cycles, 91 %
plot read-off (≈)             Fig. 13 speedups, Fig. 15     within ±5 % of the plot's
                              utilizations                  full axis
share of cycles, %            Fig. 14 breakdown             within ±5 points
share of area or power, %     Fig. 12, Fig. 17 shares       within ±10 points
technology-normalized         kGE, gate delays per cycle,   within ±25 %
  absolute                    add-equivalents, OP per
                              add-equivalent
technology-normalized ratio   remote/local load 1.8×,       within ±15 %
                              Fig. 16 ratios
text claim                    "ranking", "near ideal",      the same direction or order
                              "at least 75 %"
```

Each criterion MUST carry one of four verdicts: `reproduced` (every number
inside its tolerance), `deviates` (a number outside it, same direction or
ranking, its cause named), `not reproduced` (a direction, ranking or text claim
differs), `not run` (no measurement, naming what owes it).

## The checkers, and the configuration

### Configuration and declared deviations {#VER-STRUCT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=ARCH-HIER-001,ISA-DEV-001,ICN-ERR-001,CON-TECH-001,PRM-CORES-001,PRM-BANKS-001,PRM-TILES-001,PRM-GROUPS-001,PRM-BANKSZ-001,PRM-OUTST-001,PRM-L0-001,PRM-L1I-001,PRM-AXIW-001,PRM-AXIR-001,PRM-ROC-001,PRM-DMABE-001,PRM-TOPO-001 -->

An audit of the elaborated design MUST confirm every count of
[[ARCH-HIER-001]] and every parameter default of `parameters.md` as
instantiated — cores, banks, tiles, groups, bank size, outstanding
transactions, cache geometries, AXI width and radix, RO cache size, DMA backend
count, topology. It MUST confirm that no path in the L1 interconnect can
produce an error response ([[ICN-ERR-001]]); that each deviation of
[[ISA-DEV-001]] is documented in the implementation's own documentation; and
that every reported figure names the technology and corner it was measured in
([[CON-TECH-001]]).

### The checkers are checked {#VER-SELF-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=VER-MODEL-001,VER-TG-001,VER-IDEAL-001,VER-CNT-001 -->

Before any criterion above is trusted, its checker MUST pass its own test: the
golden model ([[VER-MODEL-001]]) the RISC-V architectural tests for RV32IMA
and a directed Xpulpimg suite written from [[ISA-XPULP-001]]; the traffic
generator ([[VER-TG-001]]) an inter-arrival histogram consistent with a Poisson
process of the set λ and a destination histogram consistent with its
distribution; the idealized core ([[VER-IDEAL-001]]) zero conflict stalls by
construction; the cycle classification ([[VER-CNT-001]]) categories summing to
exactly the run's cycles on every core. A checker that agrees with the design
by construction would let every criterion report green over nothing.
