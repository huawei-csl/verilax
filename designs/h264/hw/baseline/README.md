# `designs/h264/hw/baseline/` — MIT's decoder, compiled with today's `bsc`

The vendored sources ([`../upstream/release/`](../upstream/release/)) were
written for the 2007 commercial Bluespec compiler. They compile with the
open-source `bsc` 2026.07.1 ([`hdl/scripts/bsc-toolchain.sh`](../../../../hdl/scripts/bsc-toolchain.sh))
after the patches here, applied in order to a copy under the build root. The
vendored files are never edited.

```sh
designs/h264/hw/baseline/build.sh            # Verilog: designs/h264/build/baseline/verilog/
designs/h264/hw/baseline/build.sh all        # and Bluesim: designs/h264/build/baseline/bluesim/th
```

| Patch | Hunks | What the 2007 compiler accepted and today's refuses |
| --- | ---: | --- |
| [`0001-tagged-union-constructors`](patches/0001-tagged-union-constructors.patch) | 26 | a tagged-union member with a struct payload built as `Member {…}`, without `tagged` (T0007) |
| [`0002-shift-amount-widths`](patches/0002-shift-amount-widths.patch) | 11 | a shift amount `zeroExtend(n)`, whose width is left to inference (T0035) |
| [`0003-vector-index-widths`](patches/0003-vector-index-widths.patch) | 3 | the same in a `select` / `update` index (T0035) |
| [`0004-void-member-patterns`](patches/0004-void-member-patterns.patch) | 2 | a payload bound in a pattern for a `void` member (T0142) |

None changes a value: a keyword added, an extension dropped from a shift amount
or an index (whose value is the same unsigned number either way), an unused
binding removed. Each patch states its reasoning at its head.

**Faults in upstream's source**, found by holding the decoder to the golden
model (below), are a second set, [`fixes/`](fixes/), applied after
`patches/`. These do change what the decoder computes. `build.sh` applies
them unless `H264_BASELINE_FIXES=0`, which builds upstream's decoder as
written; `sim.py` says which build it ran.

| Fix | Rule | The fault |
| --- | --- | --- |
| [`0005-interpolator-full-sample-rows`](fixes/0005-interpolator-full-sample-rows.patch) | `mkInterpolator.work2Luma` | with no vertical fraction it copied the whole 8x8 and marked it ready, though only the (sub-)partition's rows were computed: the rest of the 8x8 went out unwritten |
| [`0006-interpolator-vertical-4-wide`](fixes/0006-interpolator-vertical-4-wide.patch) | `mkInterpolator.work2Luma` | the vertical branch processed two columns for a 4-wide block; the stale one lands on the neighbouring sub-partition and is marked ready before it is computed |
| [`0007-interpolator-chroma-one-load-rows`](fixes/0007-interpolator-chroma-one-load-rows.patch) | `mkInterpolator.work1Chroma` | a 2-wide chroma sub-partition in a word's upper half with no horizontal fraction was never stored |
| [`0008-interpolator-chroma-row-slot`](fixes/0008-interpolator-chroma-row-slot.patch) | `mkInterpolator.work1Chroma` | a pair of 2-wide chroma sub-partitions, one with a vertical fraction and one without, paired rows off by one |
| [`0009-interpolator-chroma-last-load`](fixes/0009-interpolator-chroma-last-load.patch) | `mkInterpolator.work1Chroma` | the second of such a pair, needing two loads a row, overwrote the first's row with a partial result |
| [`0010-prediction-neighbour-c`](fixes/0010-prediction-neighbour-c.patch) | `mkPrediction.interProcessStep` | the vector predictor took neighbour C from the above-right macroblock for three sub-partitions below the macroblock's top row, where C is the next, undecoded macroblock and not available |

All six concern sub-macroblock partitions (8 x 4, 4 x 8, 4 x 4), which a
Baseline stream may use anywhere. None depends on how the compiler scheduled
the rules: `mkInterpolator` has no rule conflict resolved by urgency, and each
fault is a wrong address, count or condition in one rule. Only the 32 files
`mkH264` and upstream's harness `mkTH` import are patched; the alternative
versions beside them (`mkDeblockFilter_orig.bsv`, `mkPrediction_intra8.bsv`, …)
are not compiled.

**What it emits.** `mkH264`, the decoder, is 27 Verilog modules (one per
`(* synthesize *)` module and `noinline` function), and reads under yosys with
the compiler's own primitives (`FIFO2`, `SizedFIFO`, `RegFile` from
`$BLUESPECDIR/Verilog`). Its five line-buffer memories and the frame buffer are
outside it, behind client ports: upstream's `mkTH` instantiates them
(`mkMemED`, `mkFrameBuffer`) with an input generator that reads `input.hex`
and an output that prints each decoded sample as `OUT <hex>`.

**Does it decode?** [`sim.py`](sim.py) generates streams, decodes each with
the golden model (`tests/h264_model.py`) and runs `mkTH` on it under Bluesim,
frame for frame:

```sh
designs/h264/hw/baseline/build.sh bluesim
designs/h264/hw/baseline/sim.py matrix        # 3 x 2 macroblocks, 3 pictures, 8 seeds a row
designs/h264/hw/baseline/sim.py corpus        # VER-STREAM-001's twelve corpus streams
```

| P macroblocks in the stream | equal, upstream as written | equal, with `fixes/` |
| --- | ---: | ---: |
| P_L0_16x16 | 8 of 8 | 8 of 8 |
| P_L0_L0_16x8 | 8 of 8 | 8 of 8 |
| P_L0_L0_8x16 | 8 of 8 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 8 x 8 | 8 of 8 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 8 x 4 | 0 of 8 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 4 x 8 | 0 of 8 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 4 x 4 | 0 of 8 | 8 of 8 |
| every P type, intra macroblocks and P_Skip among them | 0 of 8 | 8 of 8 |

With `fixes/` the same eight rows at 30 seeds each are 240 of 240. Upstream
as written decodes I pictures, residuals, vectors and the loop filter right
wherever no sub-macroblock partition occurs.

**A picture one macroblock wide** is still decoded wrong, the I picture
included (1 x 2 macroblocks; a 1 x 1 picture decodes). Not investigated:
upstream's smallest stated size is QCIF.

On [`VER-STREAM-001`](../../ndf/50-verification/acceptance.md)'s corpus
(`sim.py corpus`, 16 minutes), upstream as written equals the model on **none** of the twelve
streams, and says why in its own messages before the first wrong sample:

| What it prints | Streams |
| --- | --- |
| `ERROR EntropyDec: pic_parameter_set_id don't match` — a second PPS | strip-5x1, slices-4x3, intra-6x4, lowqp-5x4, motion-8x6, wrap-2x2, qcif-11x9 |
| `ERROR Prediction: I_PCM not implemented yet` | column-1x6, refs-3x2, 1080-120x68 |
| `ERROR InverseTrans: scaling index overflow` | dense-4x4 |
| `ERROR EntropyDec: not enough bits in buffer` (frame 3 on, after three equal) | tiny-1x1 |

With `fixes/` the corpus gives the same twelve verdicts and the same messages
(`sim.py corpus` on the fixed build); only dense-4x4 gets further, its first
wrong sample moving from sample 29 to sample 3088 of frame 1 before the same
QP overflow. The faults that stop the corpus are not the sub-partition
faults: they are what the baseline does not implement.

So the baseline decodes a narrower Baseline subset than the tree states: one
PPS, no I_PCM, not every QP, and no picture one macroblock wide. A comparison
of area and energy against it compares against that subset.

The harness's `$display` traces print several lines a cycle — 14 GB in a
minute of simulation. `sim.py` reads them from a pipe; never send them to a
file whole.
