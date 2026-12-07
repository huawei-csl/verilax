# Architecture — the decoder as its top module wires it

Read from `hw/upstream/release/mkH264.bsv` and `mkTH.bsv` at the pin.

## Structure {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 origin=mit-h264#mkH264.bsv origin-status=paraphrase -->

The decoder is the module `mkH264`: six sub-modules in one pipeline, and no
memory.

```text ndf:normative
mkNalUnwrap      bytes in; removes the NAL framing            -> mkEntropyDec
mkEntropyDec     parses headers, decodes the entropy coding   -> mkInverseTrans, mkPrediction
mkInverseTrans   inverse quantisation and inverse transform   -> mkPrediction
mkPrediction     intra and inter prediction, adds the residual-> mkDeblockFilter
mkDeblockFilter  the in-loop deblocking filter                -> mkBufferControl
mkBufferControl  stores decoded frames, serves reference
                 samples to mkPrediction, emits the output    -> out
```

The connections are exactly those seven, the seventh being
`mkPrediction`'s request path back to `mkBufferControl` for reference samples.

## Memories are outside the decoder {#ARCH-MEM-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=mit-h264#mkTH.bsv origin-status=interpretation -->

`mkH264` contains no storage array: every memory it uses is reached through a
request/response interface at its boundary ([[IO-SIG-001]]), and upstream's
test harness `mkTH` supplies them — five line memories and one frame buffer.

```text ndf:normative
used by                    address bits         data bits
entropy decoding           PicWidthSz + 1 = 8      20
intra prediction           PicWidthSz + 2 = 9      68
inter prediction           PicWidthSz + 2 = 9      32
deblocking, parameters     PicWidthSz     = 7      13
deblocking, data           PicWidthSz + 5 = 12     32
frame buffer               FrameBufferSz  = 25     (two load ports, one store port)
```

`PicWidthSz = 7` is upstream's constant for the bits of a macroblock's
horizontal position. That the memories belong outside is this tree's reading of
the harness; it is what a physical flow has to honour, since it decides which
arrays become macros beside the block and not cells inside it.
