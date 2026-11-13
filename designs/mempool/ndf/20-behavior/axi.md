# Behavior — the AXI tree and its read-only cache

Every tile has one AXI master port. Routing 64 of them to the cluster edge is
not feasible, so they merge in a tree, one per group, with a read-only cache
where the tree is narrowest. The instruction refills and the DMA both use it.

## One AXI master port per tile {#AXI-TILE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-A origin-status=paraphrase refines=AXI-TREE-001 -->

Each tile MUST have one AXI master port, 512 bits wide ([[PRM-AXIW-001]]),
shared by its four cores and its L1 instruction-cache refill. Through it the
cores reach L2, peripherals and control registers ([[SYS-EVAL-001]]) — every
address outside the SPM. The port SHOULD allow multiple outstanding
transactions — this tree's requirement, since the paper does not say it and
the eight-outstanding core ([[CORE-SB-001]]) would otherwise serialize on it.

How the cores' 32-bit accesses and the cache's refills share the port —
arbitration, AXI IDs, whether core accesses may burst — is not stated. In this
tree the requests leave through one register; every transaction is
single-beat; the AXI ID is `{refill, core, tag}`; reads alternate between the
cores and the refill, the cores round-robin among themselves; and an AMO
outside the SPM is issued as a plain read ([[D-0019]], closing [[Q-012]]).

## The tree {#AXI-TREE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#V-A origin-status=paraphrase refines=CHR-SCOPE-001 -->

The tiles and DMA backends MUST be the leaves of a configurable AXI tree in
which, at each level, neighboring children merge into one AXI bus, and which
keeps a configurable number of master ports at the top. The design point MUST
have:

```text ndf:normative
radix                     16 — one node merges a group's 16 tiles   PRM-AXIR-001
top-level master ports    1 per group, 4 per cluster
data width                512 bit
RO caches                 1 per group, at that node                 ROC-CACHE-001
system bandwidth          4 × 64 B = 256 B/cycle
```

The four group ports leave the cluster to the system's AXI crossbar
([[ARCH-SYS-001]]).

Where the tree is registered, the paper does not state. In this tree each
tile's five channels pass through one full-throughput register slice between
the tile and the first node, so no valid or ready crosses a tile's AXI
boundary combinationally. That adds a cycle each way between a tile and the
group port ([[D-0039]]).

Where each group's four DMA backends join the tree, and whether their traffic
passes through the RO cache or its bypass, the paper draws but does not state.
Fig. 8 draws DMAs as leaves beside tiles and the RO cache with a bypass; this
tree joins the DMA backends at the group node on the bypass side of the RO
cache's crossbar, because the paper says DMA transfers are rarely cached, and
the node merges its sixteen tile ports round-robin, prepending the tile index
to the ID ([[D-0019]], closing [[Q-012]]).

## Read-only cache {#ROC-CACHE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-B origin-status=paraphrase refines=AXI-TREE-001 depends-on=PRM-ROC-001 -->

Each group MUST have one read-only cache of **8 KiB** on its AXI tree
([[PRM-ROC-001]]), with a crossbar in front that sends cacheable reads to the
cache and everything else down a bypass, and a multiplexer behind that merges
the two onto the node's upstream port. It MUST:

- serve reads only — it has no write path, so no coherence protocol exists;
- be **software-managed**: the cached address regions and a flush are set by
  software through the control registers ([[SYS-CTRL-001]]), which is how the
  runtime caches the binary and read-only data at boot;
- be **fully pipelined** and allow multiple outstanding requests;
- coalesce requests to a line in flight, so a miss already being refilled is
  not requested twice;
- have a line at least as wide as the tile instruction cache's, 256 bit — the
  paper finds it performs best when its line is at least that wide.

Its depth and width are design parameters; beyond the 8 KiB capacity, the
paper does not give their values. In this tree ([[D-0017]], closing
[[Q-010]]):

```text ndf:normative
line          512 bit, the bus's width
organization  2-way, 64 sets, 128 lines; an invalid way first, else per-set round-robin
misses        four outstanding (interim until VER-AXI-001), requests to a line in
              flight joined to its miss
cacheable     a read inside one of the four regions of SYS-CTRL-001;
              writes, other reads and all DMA backend traffic take the bypass
```

## Read-only cache stages {#ROC-PIPE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-B origin-status=paraphrase refines=ROC-CACHE-001 -->

The RO cache MUST be organized as a pipeline of these stages:

1. **AXI to cache** — breaks an AXI burst into single cache requests, keeps
   each burst's metadata, and reassembles AXI responses from cache responses;
2. **lookup**;
3. **handler** — on a hit, returns data to stage 1; on a miss, joins an
   in-flight refill for the same line or issues a new one.

4. **refill** — the miss's request toward the upstream port and the line's
   return.

The paper says "four stages" and names three; the fourth is this tree's
([[D-0017]], closing [[Q-010]]).

## AXI ordering through the cache {#ROC-ORD-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-B origin-status=verbatim refines=ROC-CACHE-001 -->

Responses to requests with the same AXI ID MUST return in order. Because a hit
can overtake an earlier miss, a hit MUST be stalled while a miss issued earlier
by the same master with the same ID is still pending.
