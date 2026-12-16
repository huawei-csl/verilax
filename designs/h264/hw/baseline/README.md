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

**What is not known yet:** whether it decodes. The compiler warns that it
resolved conflicts between rules of `mkPrediction` by urgency (G0010, G0117);
whether the 2007 compiler resolved them the same way is not recorded anywhere
upstream left. A first Bluesim run on a corpus stream stopped decoding in the
deblocking filter, so this is not yet a working baseline ([`Q-002`](../../ndf/open/Q-002.md)).
Its `$display` traces print several lines a cycle; filter the output before it
reaches a disk.
