# Behavior — the distributed DMA (deltas)

Replaces two clauses of the mempool tree's `20-behavior/dma.md`; the chain,
the splitter and the one-engine contract are inherited.

## One engine, the whole SPM — inherited {#DMA-ARCH-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1 tracks=ndf://mempool/DMA-ARCH-001 -->

Inherited unchanged: this tree states it as `mempool:DMA-ARCH-001` does. It stands
here only so that the clauses replaced under it have a parent to refine.

## The chain: frontend, splitter, distributors, backends — inherited {#DMA-CHAIN-001}
<!-- ndf: kind=info layer=L2 status=draft since=0.1 tracks=ndf://mempool/DMA-CHAIN-001 refines=DMA-ARCH-001 -->

Inherited unchanged: this tree states it as `mempool:DMA-CHAIN-001` does. It stands
here only so that the clauses replaced under it have a parent to refine.

## Setup cost and completion {#DMA-SW-001}
<!-- ndf: kind=req level=should layer=L2 status=draft since=0.1 origin=idma#II-A origin-status=paraphrase refines=DMA-ARCH-001 tracks=ndf://mempool/DMA-SW-001 -->

Setting up a new transfer SHOULD take about **30 cycles** (`tc23` §VIII-B-1),
and software MUST program it through the DMA engine paper's register frontend
at `0x4000_1000` ([[D-0004]]):

```text ndf:normative
0x00  src_address      RW  source byte address
0x04  dst_address      RW  destination byte address
0x08  transfer_length  RW  length in bytes
0x0C  status           R   the id of the last transfer completed
0x10  configuration    RW  no option yet; reads 0
0x14  transfer_id      R   reading it launches the transfer and returns its id,
                           incrementing from 1 at reset
```

Transfers are one-dimensional and byte-granular: any source, destination and
length, one side in the SPM's interleaved range and the other outside the SPM
([[D-0005]]). Completion is found by polling `status`.

## The backend {#DMA-BE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=idma#II-C origin-status=interpretation refines=DMA-CHAIN-001 tracks=ndf://mempool/DMA-BE-001 -->

Each group MUST have four backends, each owning four tiles' SPM, as in
`mempool:DMA-BE-001`, each built as the DMA engine paper's backend
([[D-0004]]):

```text ndf:normative
legalizer        splits at 4 KiB and at 256 beats; a 256-byte line share lies in
                 at most five 512-bit beats, one burst, or two across a 4 KiB page
transport        read and write decoupled; two outstanding line requests per
                 backend (interim until VER-DMA-001)
dataflow         realigns the byte stream to bus boundaries at both ends: byte
                 enables on the tiles' words, strobes on the AXI beats
latency          2 cycles from a 1-D transfer to its read request, +1 per midend
```

How the share's bytes map to beats, and what the two outstanding
transactions count, are [[D-0005]]'s.
