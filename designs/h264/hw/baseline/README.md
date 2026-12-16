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
binding removed. Each patch states its reasoning at its head. Only the 32 files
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

**Does it decode?** Partly. [`sim.py`](sim.py) generates streams, decodes
each with the golden model (`tests/h264_model.py`) and runs `mkTH` on it under
Bluesim, frame for frame:

```sh
designs/h264/hw/baseline/build.sh bluesim
designs/h264/hw/baseline/sim.py matrix        # 3 x 2 macroblocks, 3 pictures, 8 seeds a row
designs/h264/hw/baseline/sim.py corpus        # VER-STREAM-001's twelve corpus streams
```

| P macroblocks in the stream | streams equal to the model |
| --- | ---: |
| P_L0_16x16 | 8 of 8 |
| P_L0_L0_16x8 | 8 of 8 |
| P_L0_L0_8x16 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 8 x 8 | 8 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 8 x 4 | 0 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 4 x 8 | 0 of 8 |
| P_8x8 / P_8x8ref0, sub-macroblocks 4 x 4 | 0 of 8 |
| every P type, intra macroblocks and P_Skip among them | 0 of 8 |

I pictures, residuals, motion vectors and the loop filter are right wherever
no 8 x 4, 4 x 8 or 4 x 4 sub-macroblock occurs; with one, some blocks are
predicted from the macroblock before (the residual and the vectors it prints
are the model's). Whether that is upstream's fault or a different schedule
from today's compiler is open: it warns of rule conflicts in `mkPrediction`,
`mkInterpolator` and `mkBufferControl` resolved by urgency (G0010) and of
writes one rule shadows in another's cycle (G0117), and upstream's readme says
later compilers may not build a working design ([`Q-002`](../../ndf/open/Q-002.md)).

On [`VER-STREAM-001`](../../ndf/50-verification/acceptance.md)'s corpus
(`sim.py corpus`, 16 minutes) it equals the model on **none** of the twelve
streams, and says why in its own messages before the first wrong sample:

| What it prints | Streams |
| --- | --- |
| `ERROR EntropyDec: pic_parameter_set_id don't match` — a second PPS | strip-5x1, slices-4x3, intra-6x4, lowqp-5x4, motion-8x6, wrap-2x2, qcif-11x9 |
| `ERROR Prediction: I_PCM not implemented yet` | column-1x6, refs-3x2, 1080-120x68 |
| `ERROR InverseTrans: scaling index overflow` | dense-4x4 |
| `ERROR EntropyDec: not enough bits in buffer` (frame 3 on, after three equal) | tiny-1x1 |

So the baseline decodes a narrower Baseline subset than the tree states: one
PPS, no I_PCM, and not every QP, besides the sub-8x8 fault above. A
comparison of area and energy against it compares against that subset.

The harness's `$display` traces print several lines a cycle — 14 GB in a
minute of simulation. `sim.py` reads them from a pipe; never send them to a
file whole.
