# Charter — Baseline JPEG Decoder

Intent and boundary. The decoding process below them is written; the hardware
that performs it is not ([[Q-001]]).

## Decoder intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=t81#4.5 origin-status=interpretation -->

The block MUST decode a compressed image coded with the baseline sequential
DCT-based process of ITU-T T.81 — 8-bit samples, Huffman entropy coding, one
scan pass over 8 x 8 blocks — into its image samples, and MUST do so for one
frame after another with no state carried from a frame to the next.

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block is one synchronous unit with a compressed byte stream in and decoded
samples out. It MUST contain none of the following:

- an encoder;
- the extended, progressive, hierarchical or lossless processes of the
  standard, arithmetic coding, or 12-bit samples;
- inter-frame prediction of any kind — every frame is decoded from its own
  bytes alone;
- a file-format or container parser beyond the standard's own marker segments.

Which baseline streams are inside the boundary is [[DEC-SCOPE-001]]'s to state.

## What conformance is measured against {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Conformance is an equality with a golden model, as it is for the other dataflow
designs in this repository. T.81 does not make that possible by itself: it
defines the inverse DCT as a real-valued formula and its compliance tests accept
any decoder within a tolerance, so two conforming decoders differ in the last
bit. This tree MUST therefore fix one integer inverse DCT and one rounding rule,
and conformance is bit-exact equality with a model that implements exactly
those ([[DEC-IDCT-001]], [[VER-MODEL-001]]). The transform fixed is one a widely
used software decoder already computes, so agreement with that decoder is an
equality too, and a check on the model ([[D-0004]], [[VER-XDEC-001]]); with any
other decoder it is a bounded difference.
