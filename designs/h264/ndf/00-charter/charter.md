# Charter — H.264 Constrained Baseline Decoder

Intent and boundary. The tree states the decoding process to the bit and the
hardware that performs it, and an implementation is written from these clauses
([[D-0002]]). The three clauses at the foot of this file are the projection this
tree held before, kept as superseded.

## Decoder intent {#CHR-INTENT-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=h264#A.2.1.1 origin-status=interpretation -->

The block MUST decode a byte stream of the Constrained Baseline profile of
ITU-T H.264 into its decoded frames, I and P pictures alike, keeping the frames
it predicts from in a memory outside itself, and MUST sustain 1920 x 1080 at 30
frames per second at the clock and the bit rate [[CON-RATE-001]] states.

## Block boundary {#CHR-SCOPE-003}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The block is one synchronous unit with a byte stream in, one port to an external
memory that holds every frame store, and an announcement out for each decoded
frame ([[IO-SIG-002]]). Its line buffers are inside it ([[ARCH-MEM-002]]). It
MUST contain none of the following:

- an encoder, or a display, scaling or colour-conversion stage;
- CABAC, B, SP or SI slices, interlaced coding, weighted prediction, the 8 x 8
  transform, scaling matrices, or any chroma format but 4:2:0 at 8 bits;
- flexible macroblock ordering, arbitrary slice order, redundant slices or data
  partitioning;
- an interpretation of SEI messages or VUI parameters;
- a reordering of frames into output order: frames are announced in decoding
  order, each with its picture order count ([[DEC-OUT-002]]).

Which streams are inside the boundary is [[DEC-SCOPE-002]]'s to state.

## What conformance is measured against {#CHR-SCOPE-004}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

H.264 defines its decoding process in exact integer arithmetic, so for a stream
inside the boundary there is one right frame. Conformance MUST be bit-exact
equality of every decoded sample, and of every announcement's fields, with a
golden model written from this tree ([[VER-MODEL-002]]). Any other conforming
decoder computes the same samples, so agreement with one is an equality too and
the independent check on the model ([[VER-XDEC-001]]). MIT CSAIL's Bluespec
decoder, vendored under `hw/upstream/`, is a baseline to measure beside and a
second transcription of the standard's tables ([[VER-TAB-001]]); it is not a
source of this tree's behaviour.

---

## Superseded: the projection

## Decoder intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=superseded-by=CHR-INTENT-002 since=0.1 -->

The design MUST be the H.264 baseline-profile decoder MIT CSAIL published as an
open source hardware design, at the one version of its Bluespec sources vendored
under `hw/upstream/` ([[VER-PIN-001]]): a
coded video bitstream in, decoded frames out, with prediction from previously
decoded frames.

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=superseded-by=CHR-SCOPE-003 since=0.1 -->

The boundary is the upstream design's own top level, the module `mkH264`
([[ARCH-TOP-001]], [[IO-SIG-001]]). This tree MUST NOT add to it, remove from it or re-partition it;
where the flow needs something upstream does not provide — a memory in the
target technology, a wrapper — that is a recorded patch beside the sources and a
decision record here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=superseded-by=CHR-SCOPE-004 since=0.1 -->

Every microarchitectural clause this tree comes to hold MUST be read from the
pinned sources and labelled with how it was read (`origin-status=`). A clause
MUST NOT be written from the authors' description, from the standard's general
shape of a decoder, or from memory of either; a fact the sources do not settle
is an open question. No hardware description is generated from these clauses:
the implementation is the Bluespec, compiled.
