# Behavior — the distributed DMA

One DMA from the programmer's side, many from the hardware's. The paper builds
it from a published modular DMA engine it cites and does not describe; this
file states the distribution scheme, which the paper does describe, and the
frontend and backend this tree designs without that source ([[D-0015]]).

## One engine, the whole SPM {#DMA-ARCH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#V-C origin-status=paraphrase refines=CHR-SCOPE-001 -->

Software MUST program every transfer through **one frontend** for the whole
cluster, naming any SPM range and any system-memory range, and the engine MUST
move the data between them over the AXI tree ([[AXI-TREE-001]]), never over
the cores' L1 interconnect. A transfer MUST be able to span all 1024 banks.

The paper's reasons: several DMAs owning exclusive regions complicate
programming; one DMA wired to all 1024 banks costs too much routing; reusing
the L1 interconnect would congest the cores.

## The chain: frontend, splitter, distributors, backends {#DMA-CHAIN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#fig9 origin-status=paraphrase refines=DMA-ARCH-001 -->

A request MUST pass through:

```text ndf:normative
frontend        1 per cluster   accepts a full transfer from software
splitter        1 per cluster   cuts it at L1-line boundaries into serial
                                aligned requests                   DMA-SPLIT-001
distributor     1 per cluster,  cuts each request into narrower
                1 per group     parallel requests, one per target region
backend         4 per group     moves data between L2 (over AXI) and the SPM
                                of the tiles it owns               DMA-BE-001
```

The distributors form a tree: the cluster distributor feeds the four group
distributors, each of which feeds its group's backends.

## The splitter {#DMA-SPLIT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-C origin-status=interpretation refines=DMA-CHAIN-001 depends-on=ADDR-INT-001 -->

The splitter MUST cut a transfer at every L1-line boundary ([[DEF-LINE-001]])
— every 4 KiB of interleaved SPM address space — into serial requests, each
lying within one line. Within one line, the bytes owned by each tile form one
contiguous 64-byte run (16 banks × 4 B), so each backend's share of a line is
one contiguous run of its four tiles' runs, and each distributor can split a
request by address alone.

How a transfer that touches the sequential regions ([[ADDR-HYB-001]]) is
split is not stated. In this tree the splitter and the distributors decode
interleaved addresses only, and a transfer touching an SPM address below the
sequential bound is a software error with undefined placement ([[D-0015]],
closing [[Q-006]]).

## The backend {#DMA-BE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-C origin-status=interpretation refines=DMA-CHAIN-001 depends-on=PRM-DMABE-001 -->

Each group MUST have **four** backends ([[PRM-DMABE-001]]), each owning four
tiles' SPM. A backend MUST have an AXI master port into the group's AXI tree on
one side, and a port into each of its four tiles' crossbars
([[ICN-TILE-001]]) on the other, where bandwidth is highest and interference
with the cores least. The paper says the backends "connect to the tiles' AXI
port on one side"; Fig. 8 draws them as leaves of the AXI tree beside the
tiles. The AXI master port is this tree's reading of both, joined to the
group node on the RO cache's bypass side ([[D-0019]]). Each backend moves its
256 contiguous bytes of a line as one AXI burst of four 512-bit beats, with
four bursts outstanding per direction ([[D-0015]]), a count
[[VER-DMA-001]]'s run made final ([[D-0033]]).

Four is the paper's measurement, not a free choice: with one backend per tile
each backend owns only 512 contiguous bits of a line and cannot form AXI
bursts, and the bus utilization collapses ([[VER-DMA-001]]). This tree
reproduces the collapse on the write path only ([[D-0033]]).

## Setup cost and completion {#DMA-SW-001}
<!-- ndf: kind=req level=should layer=L2 status=draft since=0.1 origin=tc23#VIII-B-1 origin-status=verbatim refines=DMA-ARCH-001 -->

Setting up a new transfer SHOULD take about **30 cycles**, and software MUST
be able to find out whether a transfer has finished: in the paper's
double-buffered kernels the first core into a round checks for completion and
the last core programs the next transfer ([[RT-DBUF-001]]).

The frontend's registers, their addresses, and the completion mechanism are not
stated. This tree's frontend is polled through six registers at `0x4000_1000`
([[D-0015]], closing [[Q-006]]), one-dimensional, one side in the SPM's
interleaved range and the other outside the SPM:

```text ndf:normative
0x00  SRC     RW  source byte address
0x04  DST     RW  destination byte address
0x08  LEN     RW  length in bytes
0x0C  START   R   launches SRC -> DST, LEN; returns the transfer's id, 1, 2, 3, ... from reset
0x10  DONE    R   the id of the last transfer completed; completion is in launch order
0x14  BUSY    R   1 while any transfer is queued or in flight
queue             two transfers (final, D-0033); a START beyond it waits
```
