# NDF — MemPool

This folder is the **normative description** of MemPool: a cluster of 256
independently programmable 32-bit RISC-V cores sharing one 1 MiB, 1024-bank L1
scratchpad, reachable from every core in at most five cycles without contention,
with a per-tile instruction cache hierarchy, a hierarchical AXI tree with a
read-only cache, and a distributed DMA. The goal is to rebuild the design the
paper describes and to **reproduce the results it reports** ([[CHR-GOAL-001]]).

## Authority — one paper, a clean room, and this tree for the rest

This tree projects a design that exists elsewhere, but it may read only one
description of it. That shapes every clause.

1. **The RISC-V Unprivileged ISA** (`riscv-unpriv`) — external and normative
   for RV32IMA semantics, the fence instructions and the RVWMO memory model.
   A clause here MUST NOT redefine any of it.
2. **The paper** (`tc23`) — Riedel, Cavalcante, Andri, Benini, *"MemPool: A
   Scalable Manycore Architecture With a Low-Latency Shared L1 Memory,"* IEEE
   Trans. Computers 72(12), Dec. 2023, doi:10.1109/TC.2023.3307796. It owns
   every architectural fact and every number this tree restates, together with
   its arXiv version and the arXiv source ([[D-0001]]). Neither is copied into
   this tree, which is why no clause carries a `derived-from=` path into it: a
   clause cites the paper by `origin=tc23#<target>`.
3. **This tree**, for everything the paper leaves unstated. Each such fact is
   either a clause marked `origin-status=interpretation`, a `level=tbd` hole, or
   an `open/Q-*` — never a recollection of the reference implementation.

**The clean-room rule** ([[CHR-CLEAN-001]], [[D-0001]]). The paper's authors
published their RTL. **No repository with "mempool" in its name may be read**
— above all its upstream — nor any fork, mirror or raw file of one. The ban is
enforced for agents by `.agents/hooks/clean-room.py` against the list in
`.agents/clean-room-sources.txt`. Where the paper is silent, the gap becomes a
question here; it is never closed from that code. The papers the paper cites
(the core, the ISA extension, the DMA engine) are *not* banned by name, but this
tree does not consult them either: on the user's instruction of 2026-10-27 the
reproduction is split in two, and **this tree stays the paper alone**
(the article and its arXiv source, [[D-0001]])
([[D-0010]], [[D-0011]], [[D-0015]]). The second tree,
`designs/mempool-pulp/`, admits the Snitch paper, the DMA engine paper and the
PULP ISA manuals, so the two can be compared. Nothing derived there may be
carried here: work on this tree does not read that one.

A tie between the paper and this tree is not possible by construction: where
the paper states a fact, the clause restates it; where the tree must go further,
it says so with `interpretation`. A tie between the paper and the ISA is a
declared deviation ([[ISA-DEV-001]]).

## Layout

```text
ndf/
  ndf.yaml              manifest: ID prefixes, layers, sources, lint config
  NDF_changes.md        change log: one entry per landed change to this tree
  00-charter/
    charter.md          CHR-*    intent, scope, non-goals, the clean-room rule, results to reproduce
    glossary.md         DEF-*    the hierarchy's vocabulary and the paper's units
  10-architecture/
    hierarchy.md        ARCH-*   system, cluster, group, tile — what each level holds
  20-behavior/
    core.md             CORE-*   the processing element and its integer processing unit
    l1-interconnect.md  ICN-*    tile crossbar, TopH group crossbars, latency, ordering
    addressing.md       ADDR-*   word interleaving and the hybrid scrambler
    spm.md              BANK-*   banks, bank controllers, atomics, LR/SC
    icache.md           IC-*     private L0 and shared L1 instruction caches
    axi.md              AXI-*, ROC-*   the AXI tree and its read-only cache
    dma.md              DMA-*    frontend, splitter, distributors, backends
    sync.md             SYNC-*   fences, sleep and wake-up, barriers
  30-interfaces/
    isa.md              ISA-*    RV32IMAXpulpimg surface and declared deviations
    system.md           SYS-*    L2, control registers, boot ROM, AXI ports
    software.md         RT-*     toolchain, runtimes, and the benchmark kernels
  40-constraints/
    constraints.md      CON-*    technology, timing, area, power, floorplan
    parameters.md       PRM-*    the parametric knobs and the paper's values
  50-verification/
    acceptance.md       VER-*    the functional checks and every result to replicate
    model.md            VER-*    traffic generator, kernels, and the golden ISA model
  decisions/            D-*      decision records (the "why")
  open/                 Q-*      open questions — every fact the paper does not give
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md), except:

- **Citation shape.** A clause restating the paper carries
  `origin=tc23#<target>` with `origin-status=`. Targets: a section as the
  paper numbers it (`tc23#III-B`, `tc23#VIII-B-1`), a figure (`tc23#fig12`), a
  table (`tc23#tab1`), the abstract (`tc23#abstract`) or the conclusion
  (`tc23#X`). A number read off a plot rather than out of the text is
  `origin-status=interpretation`, because the reading has a precision the
  paper does not state; the clause says so.
- **No `derived-from=`** into the paper, for the reason under Authority.
- **No groups** — the paper evaluates one configuration.

Lint this tree with:

```sh
python3 scripts/ndf.py --design mempool check
```

## Status

Baseline `spec-v0.1`, `status=draft` throughout. The architecture is stated to
the depth the paper gives, and every results figure and table the paper reports
is a `VER-*` criterion. What the paper does not state, this tree has decided
(2026-10-27, TODO #141b): the core's internals and the Xpulpimg subset
([[D-0010]], [[D-0011]]), the sequential-region size ([[D-0012]]), the memory
map ([[D-0013]]), the interconnect's registers and arbitration ([[D-0014]]),
the DMA's interface ([[D-0015]]), LR/SC ([[D-0016]]), the cache geometries
([[D-0017]]), the software's open facts ([[D-0018]]) and the AXI sharing
([[D-0019]]) — closing [[Q-001]] to [[Q-006]] and [[Q-009]] to [[Q-012]].
Three numbers in them stay interim, each until the run that can judge it: the
L1's refills and the RO cache's misses in flight, and the applications' inputs.
The DMA's queue depth and outstanding bursts were made final by
[[VER-DMA-001]]'s run ([[D-0033]], closing [[Q-014]]). The technology and the
normalization of each kind of figure ([[D-0020]]) and what counts as a
reproduced number ([[D-0021]]) closed the last two, [[Q-007]] and [[Q-008]]
(2026-10-27, TODO #141a). `ndf.py status` lists any open question by the
clauses it blocks.

**A first implementation exists** (2026-10-23, TODO #136): parameterised
SystemVerilog under `designs/mempool/hw/rtl/`, simulated on reduced clusters
and hardened as one tile ([[D-0006]]). It built interim readings of the
questions above ([[D-0007]], [[D-0008]]), now superseded by the closing
decisions, and leaves out what [[D-0009]] lists. Since 2026-10-27 it builds
[[D-0012]]'s `s = 6` and runs in [[D-0013]]'s system, a simulation model
([[D-0022]]), with each group's RO cache ([[D-0023]]) the L0's branch-scanning
prefetch ([[D-0024]]) and the DMA ([[D-0025]]); flip-flops stand in for the latch
arrays at a quantified 9.8 kGE per tile ([[D-0026]]). The hardened tile
predates all of it.
