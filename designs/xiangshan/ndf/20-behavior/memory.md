# Memory Subsystem

The load and store pipelines, the queues behind them, the store buffer, the data
cache, address translation and the two cache levels behind the L1s — at the
configuration of record ([[CHR-SCOPE-003]]).

## Load and store pipelines {#MEM-LSU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARCH-CORE-001
     origin=xiangshan:src/main/scala/xiangshan/Parameters.scala#L166,xiangshan:src/main/scala/top/Configs.scala#L77
     origin-status=paraphrase -->

The memory block MUST provide the pipeline widths the defaults declare, because
the configuration of record overrides none of them:

```text ndf:normative
load pipelines          3     Parameters.scala:166   inherited
store pipelines         2     Parameters.scala:167   inherited
vector load pipelines   2     Parameters.scala:168   inherited
vector store pipelines  2     Parameters.scala:169   inherited
```

This is the one part of the memory subsystem `MinimalConfig` leaves alone: the
*width* of the memory path is the default's, while every *queue* behind it is
cut ([[MEM-LQ-001]], [[MEM-SQ-001]], [[MEM-SBUF-001]]). A clause about this
design's memory behavior MUST therefore not reason from "a scaled-down memory
system" — it is a full-width memory system with shallow queues, and the two have
different failure modes under load.

## The load queues {#MEM-LQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L88,xiangshan:src/main/scala/xiangshan/Parameters.scala#L101
     origin-status=verbatim -->

The load side MUST provide five separately-sized structures:

```text ndf:normative
virtual load queue       24    Configs.scala:88   default 120
read-after-read queue    24    Configs.scala:89   default 96
read-after-write queue   12    Configs.scala:90   default 56
replay queue             24    Configs.scala:91   default 120
uncached buffer           8    Configs.scala:92   default 16
write banks               4    Configs.scala:93   must divide the three queues above
rollback group size       8    Configs.scala:94
```

The write-bank count is a divisibility constraint and not a free parameter: the
source states that `LoadQueue{RAR, RAW, Replay}Size` must each be divisible by
it, and 24, 12 and 24 are. A clause proposing a different depth for any of the
three MUST preserve that property ([[PRM-CONFIG-001]]).

Every one of these is between a fifth and a quarter of its default. Against three
load pipelines ([[MEM-LSU-001]]) and a 48-entry retirement window
([[BE-ROB-001]]), a 24-entry virtual load queue is the structure most likely to
be the binding constraint on this configuration's memory-level parallelism — and
nothing in this project has measured which structure actually binds
([[Q-005]]).

## The store queue {#MEM-SQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L95,xiangshan:src/main/scala/xiangshan/Parameters.scala#L796
     origin-status=interpretation -->

The store queue's entry count MUST be read as a product and not as a single
parameter:

```text ndf:normative
physical size            16    Configs.scala:95    default 64
multiple                  2    Configs.scala:96    default 2
entries                  32    Parameters.scala:796  physical size x multiple
snapshot interval         1    Configs.scala:97
```

`StoreQueueSize` is defined as `StoreQueuePhysicalSize * StoreQueueMultiple`, so
the configuration of record holds **32** stores and the default holds 128
([[CFG-DIVERGE-001]]). A clause — or a comparison — that took
`StoreQueuePhysicalSize` for the queue depth would understate it by half, which
is why [[VER-PARAM-001]]'s reader computes the product out of the source rather
than reading a single field.

## The store buffer {#MEM-SBUF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L163,xiangshan:src/main/scala/xiangshan/Parameters.scala#L176
     origin-status=verbatim -->

The store buffer MUST hold **4** entries and MUST begin draining into the data
cache at a threshold of **3**:

```text ndf:normative
store buffer entries      4    Configs.scala:163   default 16
drain threshold           3    Configs.scala:164   default 9
```

Four entries is the most aggressive cut in the memory subsystem — a quarter of
the default — and the threshold is cut in the same proportion, so the buffer
drains when three of its four entries are occupied. A retired store therefore
reaches the data cache after at most three further retired stores, which bounds
how long this design may hold a write out of the cache ([[MEM-DC-001]]).

## The L1 data cache {#MEM-DC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L80,xiangshan:src/main/scala/top/Configs.scala#L186
     origin-status=interpretation -->

The L1 data cache MUST have a capacity of **32 KiB** with 64-byte lines, and MUST
carry single-error-correcting double-error-detecting protection on both its tag
and its data arrays.

```text ndf:normative
capacity            32 KiB     both candidate parameter blocks agree
line size           64 bytes   shared with the instruction cache and the L2
tag ECC             secded     Configs.scala:189 and Configs.scala:80
data ECC            secded     Configs.scala:190 and Configs.scala:80
replacement         setplru    both
cache control       0x38022000, 0x7f bytes   both
```

The capacity, the line size, the ECC scheme, the replacement policy and the cache
control address are stated here because **both** candidate parameter blocks agree
on them ([[CFG-PREC-001]]). What they do not agree on is the geometry that
reaches that capacity and the depth of the miss machinery, and that disagreement
is [[MEM-DC-002]].

## The data cache's contested parameters {#MEM-DC-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-DC-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L80,xiangshan:src/main/scala/top/Configs.scala#L186
     origin-status=verbatim -->

The L1 data cache MUST be **128 sets of 4 ways**, with **16** miss entries, **8**
probe entries, **18** release entries and at most **6** prefetch entries in
flight:

```text ndf:normative
sets                128        elaborated: DCacheSets, and 128-deep tag/data arrays
ways                4          elaborated: DCacheWays
miss entries        16         MissEntry instances under DCache
probe entries       8          ProbeEntry instances
release entries     18         WritebackEntry instances
prefetch entries    6          elaborated: DcacheMaxPrefetchEntry
```

These were contested, and the contest is worth keeping. `MinimalConfig` sets
`dcacheParametersOpt` **twice**, in two terms of the same composition:

```text
term 3   WithNKBL1D(32, ways = 4)     Configs.scala:80    128 sets, 4 ways, 16 / 8 / 18 / 6
term 4   BaseConfig(n).alter(...)     Configs.scala:186    64 sets, 8 ways,  4 / 4 /  8 / 2
```

Both reach 32 KiB, which is why [[MEM-DC-001]] could state the capacity before
anything else. [[CFG-PREC-001]] said term 3 should win and the explanatory
`alter` block should be dead, and this clause stayed `level=tbd` until that
rule was checked against a structure rather than a library. The elaboration of
2026-10-05 ([[D-0007]]) checked it: the generator's own configuration dump and
the netlist's instance counts both give term 3, so [[Q-001]] is closed and the
rule held.

The factor of four in the miss machinery is what made the question matter: it
is how much memory-level parallelism the data cache can expose, on a design
whose load queues are already the shallow part ([[MEM-LQ-001]]).

## Address translation {#MEM-TLB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L199,xiangshan:src/main/scala/xiangshan/Parameters.scala#L222
     origin-status=verbatim -->

Six first-level TLBs MUST be provided, each **4**-way at the configuration of
record against a default of 48, with a shared second-level TLB behind them:

```text ndf:normative
itlb   instruction    4 ways    Configs.scala:203   default 48
ldtlb  load           4 ways    Configs.scala:207   default 48
sttlb  store          4 ways    Configs.scala:215   default 48
hytlb  hypervisor     4 ways    Configs.scala:223   default 48
pftlb  prefetch       4 ways    Configs.scala:231   default 48
btlb   block          4 ways    Configs.scala:239   default 48
```

A twelvefold cut is the largest proportional reduction of any structure in this
configuration. The *presence* of six separate first-level TLBs is architectural —
a hypervisor TLB exists because the H extension is implemented
([[ISA-BASE-001]]) — while the depth is entirely the configuration's, and no
clause here may reason about this design's translation reach from the default
([[PRM-CONFIG-001]]).

The second-level TLB and the page-table walker behind these are upstream's and
are not projected ([[CHR-SCOPE-002]]).

## The L2 cache {#MEM-L2-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARCH-TILE-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L79
     origin-status=verbatim -->

The tile's L2 MUST be **128 KiB**, inclusive, in **one** bank, with the tile's
prefetcher-to-L2 path disabled:

```text ndf:normative
capacity      128 KiB       Configs.scala:79
inclusive     true          Configs.scala:79
banks         1             Configs.scala:79
temporal prefetch  false    Configs.scala:79 (tp = false)
```

Inclusivity is the property a clause about coherence would rest on, and it is
stated in the configuration rather than inherited. The L2 is **inside** the tile
([[ARCH-TILE-001]]), so it is inside this tree's boundary, and the last-level
cache behind it is not ([[MEM-LLC-001]]).

## The last-level cache {#MEM-LLC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L78
     origin-status=verbatim -->

The SoC MUST provide a **4 MiB** CHI-side last-level cache, 8 ways, 4 banks,
outside the tile:

```text ndf:normative
capacity      4 MiB    Configs.scala:78
ways          8        Configs.scala:78
banks         4        Configs.scala:78
project       OpenLLC, reached because the configuration is CHI-side
```

This is the row that most changes what a measurement of this design means, and
the reason is a ratio rather than an absence. `DefaultConfig` carries 32 MiB
here, so this level is cut eightfold like the rest of the configuration — but it
is cut from something enormous, and what is left sits behind a 48-entry
retirement window ([[BE-ROB-001]]) and a 24-entry load queue ([[MEM-LQ-001]]).

A per-clock figure measured on this design is therefore a figure for a small core
with three cache levels and a 4 MiB last-level cache, and comparing it against a
core with one cache level and no L2 measures the hierarchies as much as the
pipelines ([[CON-IPC-001]], [[CON-SAME-001]], [[Q-005]]).

The cache is outside the tile and therefore outside [[CHR-SCOPE-001]]'s boundary.
It is projected here because the measurement of record depended on it, which is
exactly the ground [[CHR-SCOPE-001]] admits context on.

## Vector memory buffering {#MEM-VEC-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=MEM-LSU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L99
     origin-status=verbatim -->

The vector load and store merge buffers MUST be:

```text ndf:normative
vector load merge buffer    16 entries    Configs.scala:99
vector store merge buffer    8 entries    Configs.scala:100
micro-op writeback width     2            Configs.scala:101
```

These are the structures a vector memory instruction's micro-operations are
gathered in before they retire as one instruction. They are stated for
completeness of the configuration and **not** because anything has exercised
them: the measured workload is scalar integer CoreMark ([[CON-IPC-001]]), so no
number in this tree rests on the vector memory path ([[ISA-CONF-002]]).
