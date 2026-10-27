# Glossary

The hierarchy's vocabulary, and the units the paper reports its results in.
Each definition is the paper's where it gives one.

## Processing element (PE), core {#DEF-PE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase -->

One independently programmable 32-bit RISC-V core with its integer processing
unit ([[DEF-IPU-001]]). The paper uses *PE* and *core* interchangeably and so
does this tree. There are `N` per tile ([[PRM-CORES-001]]).

## Integer processing unit (IPU) {#DEF-IPU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase -->

The pipelined functional unit on a core's accelerator port that executes the
Xpulpimg instructions ([[DEF-XPULPIMG-001]]) ([[CORE-IPU-001]]). Whether it
also executes the `M` extension is not stated; in this tree it does
([[D-0010]]).

## Xpulpimg {#DEF-XPULPIMG-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase -->

A custom RISC-V integer extension for signal processing. The paper names two of
its instruction kinds — multiply-accumulate (MAC) and load with post-increment —
and cites a thesis for the rest. Its full instruction list is not in the paper;
this tree's is [[ISA-XPULP-001]]'s ([[D-0011]]).

## Scratchpad memory (SPM), L1 {#DEF-SPM-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II origin-status=verbatim -->

The shared L1 data memory: software-managed, physically addressed, **not a
hardware cache**. Every core sees the same contiguous address range for it
([[ADDR-VIEW-001]]). Written *L1* and *L1 SPM* in the paper.

## Bank {#DEF-BANK-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#III origin-status=paraphrase -->

One SRAM macro of the SPM with its controller: 1 KiB, one 32-bit word wide,
one access per cycle ([[BANK-001]]). *Banking factor* is banks per core — 4 in
the design point.

## Tile {#DEF-TILE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II origin-status=paraphrase -->

The first level of the hierarchy: `N` cores, `B` banks, a fully connected
crossbar between them, the tile's instruction caches, its remote request ports
and its AXI master port ([[ARCH-TILE-001]]). *Local* means in the requesting
core's own tile.

## Group {#DEF-GROUP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#III-A origin-status=paraphrase -->

The second level: `T` tiles, a local 16×16 crossbar among them, three more
16×16 crossbars to the other groups, and the group's share of the AXI tree,
read-only cache and DMA backends ([[ARCH-GROUP-001]]). A quarter of the cluster.

## Cluster, MemPool {#DEF-CLUSTER-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#II origin-status=paraphrase -->

The third level: four groups with point-to-point SPM crossbars between every
pair, forwarding the groups' AXI ports to the system ([[ARCH-CLUSTER-001]]).
*MemPool* without qualification means the cluster.

## TopH, Top1, Top4 {#DEF-TOPH-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#III-A origin-status=paraphrase -->

The three L1 interconnect topologies the paper compares. **Top1**: one remote
port per tile into a 64×64 radix-4 butterfly. **Top4**: four remote ports per
tile into four such butterflies. **TopH**: four remote ports per tile into the
group hierarchy of 16×16 crossbars — the one implemented ([[ICN-TOP-001]]).

## Local, north, northeast, east {#DEF-DIR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#fig1 origin-status=interpretation -->

The four destinations of a tile's remote ports under TopH, named for the
target group's position relative to the requester's in a 2×2 arrangement:
*local* is the requester's own group; *north*, *northeast* and *east* are the
other three. The naming is relative, so every group has all three
([[ICN-DIR-001]]).

## Sequential region, interleaved region {#DEF-SEQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#III-B origin-status=paraphrase -->

The two kinds of SPM address range under the hybrid addressing scheme. In the
**interleaved** region consecutive words fall in consecutive banks across all
tiles. In a **sequential** region consecutive addresses stay in one tile's
banks; there is one per tile ([[ADDR-HYB-001]]).

## Standard-cell memory (SCM) {#DEF-SCM-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#IV-A origin-status=paraphrase -->

A memory built from standard cells — latches or flip-flops — rather than an
SRAM macro. The instruction caches use latch-based SCM for the L0 and the L1
tags ([[IC-L0-001]], [[IC-L1-001]]).

## Advanced eXtensible Interface (AXI) {#DEF-AXI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#V-A origin-status=paraphrase -->

The burst-based, multi-initiator on-chip bus protocol with decoupled read and
write channels, used between the tiles and the system. Its one ordering rule
that matters here: responses to requests with the same ID return in order
([[ROC-ORD-001]]).

## Read-only cache (RO cache) {#DEF-ROC-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#V-B origin-status=paraphrase -->

A software-managed cache on the AXI tree that caches reads and never writes
([[ROC-CACHE-001]]).

## Direct memory access (DMA) engine, frontend, splitter, distributor, backend {#DEF-DMA-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#V-C origin-status=paraphrase -->

The distributed data mover ([[DMA-ARCH-001]]). The **frontend** is the one
place software programs it; the **splitter** cuts a transfer at L1 line
boundaries; a **distributor** fans a request out to narrower parallel ones; a
**backend** moves the data for the tiles it owns.

## L1 line {#DEF-LINE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#V-C origin-status=interpretation -->

One row across every bank of the SPM under word interleaving: 1024 banks ×
4 B = 4 KiB of contiguous interleaved address space. The paper says the
splitter cuts at "the address boundary that spans one line of MemPool's L1
memory"; this tree reads *line* as that row ([[DMA-SPLIT-001]]).

## RVWMO {#DEF-RVWMO-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=riscv-unpriv#rvwmo origin-status=paraphrase -->

The RISC-V Weak Memory Ordering model: a hart observes its own memory
operations in program order; other harts may observe them reordered, and
`fence` instructions impose order ([[SYNC-MM-001]]).

## AMO, LR/SC {#DEF-AMO-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=riscv-unpriv#a origin-status=paraphrase -->

The RISC-V `A` extension's atomic memory operations (`amo*.w`) and its
load-reserved / store-conditional pair (`lr.w` / `sc.w`), executed here in the
bank controller rather than in the core ([[BANK-AMO-001]], [[BANK-LRSC-001]]).

## Round-trip latency {#DEF-LAT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#fig4 origin-status=interpretation -->

The cycles from a core (or traffic generator) issuing an L1 request to its
response arriving back at it. The paper's latency figures are round-trip
([[ICN-LAT-001]]); which cycle each end is counted from is not stated, and
this tree's counting is [[ICN-LAT-001]]'s ([[D-0014]]).

## Load, req/core/cycle {#DEF-LOAD-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#III-C-1 origin-status=verbatim -->

Injected L1 traffic, in requests per core per cycle — the rate λ of the
Poisson process each traffic generator draws from ([[VER-TG-001]]).

## Instructions per cycle (IPC), operation (OP), GOPS {#DEF-OP-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#tab1 origin-status=verbatim -->

**IPC** is instructions retired per core per cycle, averaged over cores; its
bound is 1. An **operation** is one 32-bit addition or multiplication, so a MAC
is two. **GOPS** is 10⁹ operations per second; **GOPS/W** divides it by power.
*Compute unit utilization* is the fraction of cycles a core retires a compute
instruction ([[VER-BRK-001]]).

## Gate equivalent (GE) {#DEF-GE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#fig12 origin-status=interpretation -->

Area normalized to one two-input NAND gate of the technology; kGE and MGE are
10³ and 10⁶ of it. The paper does not state the reference cell; NAND2 is the
field's convention ([[CON-AREA-001]]); in this tree's technology it is
`NAND2x1_ASAP7_75t_R`, and a macro's area counts in GE like any other
([[D-0020]]).

## Weak scaling {#DEF-WEAK-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=tc23#VIII-A-2 origin-status=verbatim -->

A speedup measurement in which the problem size grows with the core count; the
paper's speedups compare the 256-core cluster with an idealized, conflict-free
single core ([[VER-SCALE-001]]).

## Abbreviations {#DEF-ABBR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

The field's abbreviations, used in their ordinary sense: **RISC-V** the open
instruction set architecture; **MAC** multiply-accumulate, `rd += rs1 × rs2`;
**ALU** arithmetic logic unit; **SRAM** static random-access memory, here a
hard macro; **ROM** read-only memory; **RTL** register-transfer level, the
synthesizable hardware description.
