# Charter — MemPool

Scope, goals, non-goals, and the rule that governs where any fact in this tree
may come from. The source is one paper (`tc23`, see [`../README.md`](../README.md));
the ISA authority is the RISC-V Unprivileged ISA.

## Core intent {#CHR-000}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=tc23#II origin-status=paraphrase -->

The design is **one cluster of 256 independently programmable 32-bit RISC-V
cores** ([[DEF-PE-001]]) that all share **one physically addressed, software-
managed L1 scratchpad of 1 MiB** ([[DEF-SPM-001]]), split into 1024 banks. Every
core MUST be able to reach every bank, and MUST reach any bank within at most
five cycles in the absence of contention ([[ICN-LAT-001]]).

The cluster is built bottom-up from a four-level hierarchy — tile, group,
cluster, system ([[ARCH-HIER-001]]) — and it MUST keep every core individually
programmable: no lock-step execution, no shared instruction stream
([[CHR-SCOPE-001]]). It is an accelerator: it runs no operating system and takes
no external interrupts ([[CHR-SCOPE-002]]).

## In scope {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=tc23#II origin-status=paraphrase refines=CHR-000 -->

The design MUST include every hardware component the paper evaluates in its
final configuration, and the software without which its results cannot be
measured:

- **the processing element** — a single-stage, single-issue RV32IMAXpulpimg
  core with a scoreboard for outstanding instructions and a pipelined integer
  processing unit on its accelerator port ([[CORE-PE-001]], [[CORE-IPU-001]]);
- **the L1 data path** — 1024 SRAM banks of 1 KiB, a fully connected crossbar
  per tile, and the TopH hierarchy of 16×16 crossbars between tiles and groups
  ([[ICN-TOP-001]]), with the hybrid addressing scheme always enabled
  ([[ADDR-HYB-001]]);
- **atomics in the memory** — an ALU and a reservation register in every bank
  controller for the RISC-V `A` extension ([[BANK-AMO-001]], [[BANK-LRSC-001]]);
- **the instruction path** — a private L0 and a shared L1 instruction cache per
  tile ([[IC-L0-001]], [[IC-L1-001]]), and a read-only cache per group on the
  AXI tree ([[ROC-CACHE-001]]);
- **the system path** — a hierarchical AXI tree with one 512-bit master port
  per group ([[AXI-TREE-001]]) and a distributed DMA ([[DMA-ARCH-001]]);
- **the evaluation system** — L2 memory, control registers and a boot ROM
  ([[SYS-EVAL-001]]);
- **the software** — a toolchain that emits Xpulpimg and schedules for the L1
  latency, a bare-metal runtime, and the five benchmark kernels
  ([[RT-TOOL-001]], [[RT-BM-001]], [[RT-KERN-001]]).

## Out of scope {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CHR-000 -->

The paper excludes these on purpose, and the design MUST NOT add them:

- an operating system, external interrupts, and context switches;
- virtual memory — addressing MUST be physical throughout;
- error responses from the L1 interconnect; it never returns one;
- precise exceptions, and with them in-order retirement of loads — both are
  what the core gives up to retire out of order ([[CORE-OOO-001]]). The paper
  says a reorder buffer could restore them; its design point has none;
- a hardware cache over the L1 data memory — the SPM is software-managed;
- floating point — the design point is integer ([[ISA-SET-001]]);
- write support in the read-only cache, and with it any coherence protocol
  ([[ROC-CACHE-001]]).

What each exclusion costs is stated where it bites: [[ISA-DEV-001]] declares
the ISA consequences.

## The clean-room rule {#CHR-CLEAN-001}
<!-- ndf: kind=constraint level=must layer=L0 status=draft since=0.1 -->

Every fact in this tree MUST come from the paper `tc23`, the RISC-V ISA, or a
decision recorded in this tree. A repository whose name contains `mempool` —
in particular the authors' published repository, and any fork, mirror, archive
or raw file of one — MUST NOT be read by anyone or anything contributing to this
design, its implementation, its software or its verification ([[D-0001]]).

A fact the paper does not give MUST become an `open/Q-*`, a `level=tbd`
clause, or a clause marked `origin-status=interpretation`. It MUST NOT be
filled from memory of the reference implementation. A reference the paper
itself cites — the core, the ISA extension, the DMA engine, the emulator —
MAY be consulted only after a decision record names it as an admitted source.

## Goals — reproduce the paper's results {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 origin=tc23#abstract origin-status=paraphrase refines=CHR-000 -->

The design SHOULD, measured the way the paper measures each figure:

1. conform functionally: RV32IMA with Xpulpimg, RVWMO, every core
   independently programmable ([[ISA-CONF-001]]);
2. reproduce the L1 interconnect's zero-load latencies and its throughput and
   latency under load ([[VER-NET-001]], [[VER-HYB-001]]);
3. reproduce the benchmark results: per-kernel IPC, OP/cycle, scaling, cycle
   breakdown, and the double-buffered system figures, including the headline
   **229 GOPS** and **180 GOPS/W** ([[VER-KERN-001]], [[VER-DBUF-001]]);
4. reproduce the physical results in kind: area and power breakdowns, energy
   per instruction, timing, in the technology this repository has
   ([[VER-AREA-001]], [[VER-POW-001]], [[VER-EPI-001]], [[VER-TIME-001]]);
5. reproduce the ablations that justify each configuration choice — the
   topology study, the instruction-cache steps, the AXI radix and the DMA
   backend count ([[VER-IC-001]], [[VER-AXI-001]], [[VER-DMA-001]]).

What counts as a reproduced number is itself undecided ([[Q-008]]), and the
technology gap makes goal 4 a comparison of proportions rather than of absolute
figures until that question closes ([[Q-007]]).

## Non-goals {#CHR-NG-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 refines=CHR-000 -->

The design SHOULD NOT aim at:

- **bit-exact equivalence with the published RTL.** The clean room makes that
  unknowable, and it is not what the paper claims; conformance is to the
  paper's statements and numbers ([[CHR-CLEAN-001]]);
- **the preliminary 2020 version** the paper extends, except as the baseline
  of the instruction-cache ablation ([[VER-IC-001]]);
- **the Halide and OpenMP applications as a first deliverable.** They are
  reproduced after the kernels ([[RT-OMP-001]], [[RT-HAL-001]]);
- **the emulator** the paper mentions for software development; nothing in
  the results depends on it;
- **scaling beyond one cluster.** The paper names multi-cluster as future work.
