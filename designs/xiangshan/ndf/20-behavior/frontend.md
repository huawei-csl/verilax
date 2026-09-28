# Frontend

Prediction, fetch, buffering and decode, at the configuration of record. Every
size below is `MinimalConfig`'s ([[CHR-SCOPE-003]]); where the default it
overrides is materially different, the clause names both, because the difference
is the design point and not a detail ([[CFG-DIVERGE-001]]).

## The fetch block {#FE-WIDTH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARCH-CORE-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L106,xiangshan:src/main/scala/xiangshan/frontend/FrontendParameters.scala#L28
     origin-status=paraphrase -->

The frontend MUST predict and fetch in units of one **fetch block**:

```text ndf:normative
fetch block size      32 bytes     Configs.scala:106   the configuration of record
default               64 bytes     FrontendParameters.scala:28
minimum instruction    2 bytes     the compressed encoding is implemented
instructions per block up to 16     32 bytes / 2 bytes
```

The block size bounds everything the predictor and the fetch unit are sized in:
the number of control-flow instructions one prediction may cover, the width of a
fetch response, and the number of entries one write into the instruction buffer
may carry ([[FE-BPU-001]], [[FE-IBUF-001]]).

The configuration of record **halves** the default ([[CFG-DIVERGE-001]]). A
clause that reasoned from the 64-byte block would size the predict width, the
pre-decoder and the instruction buffer's write ports for twice the instructions
this design fetches at once.

## The prediction pipeline {#FE-BPU-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=FE-WIDTH-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L107
     origin-status=interpretation -->

Branch prediction MUST run decoupled from fetch: the prediction unit produces
fetch targets into the fetch target queue, and the fetch unit consumes them from
there ([[DEF-FTQ-001]], [[FE-FTQ-001]]). A prediction pipeline deeper than one
cycle is therefore not a fetch bubble, and a fetch stall is not a prediction
stall.

The unit MUST compose six predictors, each with its own responsibility:

```text ndf:normative
main BTB          target and presence of a taken branch in the block
micro-TAGE        a short-history direction predictor, ahead of TAGE
TAGE              the primary conditional-direction predictor
statistical corrector   overrides TAGE's direction at low confidence
ITTAGE            indirect branch targets
RAS               return targets, via a committed stack and a speculative queue
```

Their internal update policies, their confidence encodings and the arbitration
between their outputs are upstream's and are **not** projected
([[CHR-SCOPE-002]]). What this tree owns is that the six exist and how large the
configuration of record makes each ([[FE-BPU-002]]).

## Predictor table geometry {#FE-BPU-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FE-BPU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L108,xiangshan:src/main/scala/top/Configs.scala#L148
     origin-status=verbatim -->

At the configuration of record the predictor tables MUST be:

```text ndf:normative
main BTB            512 entries, 2 ways, 2 internal banks, write buffer 2   Configs.scala:109
TAGE                4 tables, each 1024 entries x 2 ways                    Configs.scala:117
TAGE histories      6, 9, 17, 31                                            Configs.scala:117
micro-TAGE          2 tables, each 512 entries                              Configs.scala:125
statistical corrector  path 128x8, global 128x8, backward 128x4             Configs.scala:131
ITTAGE              3 tables: 256, 256, 512; histories 4, 8, 16; tag 7 b    Configs.scala:142
RAS                 committed stack 8, speculative queue 16                 Configs.scala:149
```

One reading this table forecloses is worth naming, because it was current in this
project before the pin was read. The predictor is **not** the four-stage
uBTB/TAGE/SC/ITTAGE/RAS arrangement of the earlier XiangShan generations: at this
pin there is a main BTB and a micro-TAGE where a micro-BTB used to be, and the
TAGE is **four** tables of 1024 with a longest history of 31 rather than eight of
4096 reaching 130. Documentation and parameter listings describing the older
shape are describing a different generation of this design, not this one.

## The fetch target queue {#FE-FTQ-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FE-BPU-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L154,xiangshan:src/main/scala/xiangshan/frontend/ftq/FtqParameters.scala#L23
     origin-status=paraphrase -->

The fetch target queue MUST hold **8** entries at the configuration of record,
against a default of 64.

That is the largest proportional reduction anywhere in this configuration — an
eighth of the default — and it bounds the whole decoupled-frontend mechanism
[[FE-BPU-001]] exists for: prediction may run at most 8 fetch blocks ahead of
fetch, which at 32 bytes per block is at most 256 bytes of instruction stream.
Any clause reasoning about how far this design prefetches, or about how much
instruction-level parallelism the frontend can expose past a cache miss, MUST
take the bound from here and not from the default.

## The L1 instruction cache {#FE-ICACHE-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=FE-WIDTH-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L157,xiangshan:src/main/scala/xiangshan/frontend/icache/Parameters.scala#L29
     origin-status=interpretation -->

The L1 instruction cache MUST be:

```text ndf:normative
sets                 64       Configs.scala:157   overridden from the default 256
ways                  4       Parameters.scala:30 inherited
block bytes          64       Parameters.scala:32 inherited
capacity             16 KiB   64 x 4 x 64
```

Only `nSets` is overridden; the ways, the line size and the miss-unit sizing are
inherited defaults, and the source comment at the override states the resulting
capacity. A clause that named 64 KiB would be naming the inherited geometry
before the override, which is the pyCircuit set's reading ([[CFG-DIVERGE-001]]).

The line size is shared with the data cache and the L2 ([[MEM-DC-001]],
[[MEM-L2-001]]), so a clause about coherence granularity may take 64 bytes as a
property of the hierarchy rather than of one level.

## The instruction buffer {#FE-IBUF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=ARCH-CORE-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L160,xiangshan:src/main/scala/xiangshan/frontend/ibuffer/Parameters.scala#L23
     origin-status=paraphrase -->

The instruction buffer MUST hold **24** instructions at the configuration of
record, against a default of 48, and MUST be banked so that the bank count
divides its size.

24 entries against a decode width of 8 ([[FE-DEC-001]]) is three cycles of decode
in reserve. That is the buffer's whole purpose stated as a number: it absorbs the
mismatch between a fetch block arriving at once and decode consuming eight per
cycle, and at this depth it absorbs three cycles of it.

## Decode {#FE-DEC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARCH-CORE-001
     origin=xiangshan:src/main/scala/top/Configs.scala#L84,xiangshan:src/main/scala/xiangshan/Parameters.scala#L81
     origin-status=verbatim -->

The frontend MUST decode **8** instructions per cycle, which is both the
configuration of record's value and the inherited default.

`DecodeWidth` is one of only three numbers where the configuration of record, the
pin's defaults and the pyCircuit parameter set all agree ([[CFG-DIVERGE-001]]).
It is also the number that makes this design's shape legible: eight-wide decode
over a 48-entry reorder buffer is six cycles of decode to fill the retirement
window ([[BE-ROB-001]]), which is a much wider machine per entry than the default
configuration's eight-wide decode over 352 entries.

Decode width, rename width and commit width MUST be equal at the configuration of
record ([[BE-RENAME-001]], [[BE-ROB-001]]); they are separate parameters and
nothing in the design requires them to stay equal at another point
([[PRM-DECODE-001]]).
