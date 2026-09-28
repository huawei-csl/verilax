# Architecture — the hierarchy

MemPool is built bottom-up in four levels. This file says what each level
holds and how many; [`../20-behavior/`](../20-behavior/) says what each part
does. Every count here is a parameter with the paper's value as its default
([`../40-constraints/parameters.md`](../40-constraints/parameters.md)).

## Four levels, one design point {#ARCH-HIER-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=CHR-000 -->

The design point is the paper's "largest and most challenging configuration",
and the implementation MUST instantiate exactly these counts:

```text ndf:normative
level     contains                                   count in the cluster
tile      N = 4 cores, B = 16 banks of 1 KiB          64 tiles
group     T = 16 tiles                               4 groups
cluster   G = 4 groups                               1
totals    256 cores, 1024 banks, 1 MiB of SPM, banking factor 4
```

The counts are parameters ([[PRM-CORES-001]], [[PRM-BANKS-001]],
[[PRM-TILES-001]], [[PRM-GROUPS-001]]); only this combination is the design
this tree specifies, and only it is what the results in `50-verification/`
were measured on.

## The tile {#ARCH-TILE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#fig1 origin-status=paraphrase refines=ARCH-HIER-001 -->

A tile MUST contain:

```text ndf:normative
N cores, each with its IPU                                 CORE-PE-001, CORE-IPU-001
N private L0 instruction caches                            IC-L0-001
1 shared L1 instruction cache                              IC-L1-001
B SPM banks with their controllers                         BANK-001
1 fully connected tile crossbar: requesters to the B banks ICN-TILE-001
a remote interconnect: 4 outgoing request ports (L, N, NE, E)
  and 4 incoming request ports                             ICN-REM-001
1 AXI master port, shared by the cores and the L1 I$ refill AXI-TILE-001
a port into the tile crossbar for the DMA backend that
  owns this tile                                           DMA-BE-001
```

Incoming and outgoing remote ports MAY each be pipelined, trading latency for
critical path ([[ICN-PIPE-001]]).

## The group {#ARCH-GROUP-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#III-A origin-status=paraphrase refines=ARCH-HIER-001 -->

A group MUST contain:

```text ndf:normative
T = 16 tiles                                              ARCH-TILE-001
1 local 16×16 fully connected crossbar (L)                ICN-TOP-001
3 remote 16×16 fully connected crossbars (N, NE, E),
  one to each other group, carrying this group's requests ICN-DIR-001
1 AXI tree node set reducing 16 tiles and 4 DMA backends
  to 1 × 512-bit AXI master port                          AXI-TREE-001
1 read-only cache of 8 KiB on that tree                   ROC-CACHE-001
4 DMA backends, each owning 4 tiles, and 1 distributor    DMA-BE-001
```

A group is also the unit of physical implementation: it is implemented flat
and integrated into the cluster as a macro ([[CON-FLOW-001]]).

## The cluster {#ARCH-CLUSTER-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#fig1 origin-status=paraphrase refines=ARCH-HIER-001 -->

The cluster MUST contain four groups arranged 2×2 — groups 0 and 1 in the
lower row, 2 and 3 in the upper, 0 and 2 on the left
([[CON-FLOOR-001]]) — the point-to-point SPM crossbars between every ordered
pair of groups ([[ICN-TOP-001]]), the DMA frontend, splitter and top
distributor ([[DMA-ARCH-001]]), and it MUST forward the four groups' AXI master
ports to the system ([[AXI-TREE-001]]).

Twelve directed remote crossbars exist in total — three per group — which is
one per ordered pair of distinct groups.

## The system around the cluster {#ARCH-SYS-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=paraphrase refines=ARCH-HIER-001 -->

The cluster MUST be evaluated inside a system that connects its four AXI ports
through an AXI crossbar to: an L2 memory for instructions and data, the control
registers the runtime needs, and a boot ROM ([[SYS-EVAL-001]]). The L2 is
long-latency — tens to hundreds of cycles in general, 12 cycles in the
evaluated system ([[SYS-L2-001]]).
