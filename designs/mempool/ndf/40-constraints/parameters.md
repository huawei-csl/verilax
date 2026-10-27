# Parameters

The paper calls MemPool "highly parametric" and evaluates one configuration.
Each knob it names is an option here, with the paper's value as the default.
Only the defaults together are the design this tree specifies
([[ARCH-HIER-001]]).

## Cores per tile {#PRM-CORES-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ARCH-HIER-001 unit=cores default=4 explore=2,4,8 couples-with=PRM-BANKS-001 -->

`N`. The implementation MUST use 4.

## Banks per tile {#PRM-BANKS-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ARCH-HIER-001 unit=banks default=16 explore=8,16,32 couples-with=PRM-CORES-001 -->

`B`, a power of two. The implementation MUST use 16 — a banking factor of 4
with [[PRM-CORES-001]]. It sets `b` in [[ADDR-INT-001]].

## Tiles per group {#PRM-TILES-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ARCH-HIER-001 unit=tiles default=16 explore=4,8,16 -->

`T`. The implementation MUST use 16; it sizes every group-level crossbar
(16×16).

## Groups {#PRM-GROUPS-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ARCH-HIER-001 unit=groups default=4 explore=4 -->

`G`. The implementation MUST use 4. TopH's three directions presuppose four
groups ([[ICN-DIR-001]]); another count is another topology.

## Bank size {#PRM-BANKSZ-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ARCH-HIER-001 unit=KiB default=1 explore=1,2,4 -->

The implementation MUST use 1 KiB (256 words); it sets `r` in
[[ADDR-INT-001]].

## Outstanding transactions per core {#PRM-OUTST-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=verbatim refines=CORE-PE-001 unit=transactions default=8 explore=4,8,16 -->

The implementation MUST use 8 ([[CORE-SB-001]]).

## Sequential-region size {#PRM-SEQ-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin-status=interpretation refines=ADDR-HYB-001 unit=row-bits default=6 explore=0,1,2,3,4,5,6,7 -->

`s`: each tile's sequential region is `2^s` rows of its 16 banks,
`2^(s+6)` bytes. `s = 0` gives 64 B per tile; `s = 7` gives half the SPM.
It MUST be large enough to hold four cores' stacks and the runtime's per-tile
data ([[RT-BM-001]]). The paper does not state its value; the implementation
MUST use **6** — 4 KiB per tile, 256 KiB in all, exactly what the paper's
768 KiB data sets leave of the SPM ([[D-0012]], closing [[Q-003]]).

## L0 instruction cache {#PRM-L0-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#IV-A origin-status=paraphrase refines=IC-L0-001 unit=lines×bits default=4x256 explore=4x128,4x256,8x256 -->

The implementation MUST use 4 lines of 256 bits, 32 instructions.

## L1 instruction cache {#PRM-L1I-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#IV-B origin-status=verbatim refines=IC-L1-001 unit=KiB/ways default=2/2 explore=2/2,2/4,4/2 -->

The implementation MUST use 2 KiB, 2-way, serial lookup.

## AXI data width {#PRM-AXIW-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=AXI-TREE-001 unit=bits default=512 explore=256,512 -->

The implementation MUST use 512 bits.

## AXI tree radix {#PRM-AXIR-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#V-E origin-status=verbatim refines=AXI-TREE-001 unit=children default=16 explore=4,8,16 -->

The implementation MUST use 16, with one RO cache per group ([[D-0005]]).

## Read-only cache {#PRM-ROC-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#II-B origin-status=verbatim refines=ROC-CACHE-001 unit=KiB default=8 explore=4,8,16 -->

The implementation MUST use 8 KiB per group.

## DMA backends per group {#PRM-DMABE-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#V-E origin-status=verbatim refines=DMA-BE-001 unit=backends default=4 explore=1,2,4,8,16 -->

The implementation MUST use 4 ([[D-0005]]).

## L1 topology {#PRM-TOPO-001}
<!-- ndf: kind=option level=must layer=L1 status=draft since=0.1 origin=tc23#III-C-1 origin-status=verbatim refines=ICN-TOP-001 unit=topology default=TopH explore=Top1,Top4,TopH -->

The implementation MUST use TopH ([[D-0003]]). Top1 and Top4 exist only to
reproduce the topology study ([[VER-NET-001]]); Top4 is physically infeasible
and needs to be modeled, not built.
