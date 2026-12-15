# NDF — H.264 Constrained Baseline Decoder

The normative description of a hardware decoder for H.264's Constrained
Baseline profile: a byte stream in, decoded frames in an external memory, an
announcement out for each — I and P pictures, CAVLC, up to four reference
frames, 1920 x 1088 at 30 frames per second. It is the inter-frame video decoder
beside [`../../jpegdec/`](../../jpegdec/ndf/README.md), the intra-only one.

**It specifies the decoding and the decoder.** What a stream decodes to is
stated to the bit, from the byte stream to the deblocked frame and the
reference lists, so that a golden model can be written from it
([[DEC-PROC-002]], [[VER-MODEL-002]]). The hardware — ports, units, line
buffers, frame-store layout, clock and rate — is stated beside it
([[IO-SIG-002]], [[ARCH-TOP-002]], [[ARCH-MEM-002]], [[CON-RATE-001]]), and is
to be written from these clauses ([[D-0002]]).

## Authority

1. **ITU-T H.264**, the Constrained Baseline profile — external and normative
   for the byte stream and the decoding process. `origin=h264#<clause>` names a
   subclause of the Recommendation, which is not copied here.
2. **This tree**, for everything the standard leaves to a decoder: the limits
   beyond the profile ([[D-0003]]), the order frames are announced in, the
   interfaces, the structure, the memories, the clock and the rate.

Nothing is projected. MIT CSAIL's Bluespec decoder, vendored under
[`../hw/upstream/`](../hw/README.md) at a pin, is the baseline to measure
beside and a second transcription of the standard's tables ([[CHR-SCOPE-004]],
[[D-0008]]); where it and this tree differ, this tree is the design.

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary; DEF-* the glossary
  10-architecture/      ARCH-*  units, line buffers, frame stores, write order,
                                the NAL stage, parameter sets, context, reset
  20-behavior/
    syntax.md           DEC-*   the streams decoded, the process, NAL units,
                                SPS, PPS, slice header and data, macroblock layer
    cavlc.md            DEC-*   the residual and its four code tables
    reconstruction.md   DEC-*   dequantisation, transforms, intra and inter
                                prediction, motion vectors
    deblocking.md       DEC-*   the loop filter
    pictures.md         DEC-*   order counts, marking, reference lists,
                                announcement, refusal
    decoding.md         DEC-PROC-001, superseded
  30-interfaces/        IO-*    the byte stream, the memory port, announcements,
                                errors
  40-constraints/       CON-*   technology, clock, rate, frame size, IR drop
  50-verification/
    model.md            VER-*   the golden model
    acceptance.md       VER-*   what holds the model, the hardware and the baseline
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.** The tree held a
projection until 2026-12-14; its clauses are kept, `superseded-by=` their
successors, at the foot of the files that hold them.

## Status

Baseline `spec-v0.1`, `status=draft`. The user re-scoped the tree on 2026-12-14
from a projection to a specification ([[D-0002]]) and chose its profile, rate
and memory plan ([[D-0003]], [[D-0004]], [[D-0005]]); the records of those
choices, and [[D-0006]] to [[D-0008]], await the user's review.

The golden model exists, and every frame it decodes from the vendored
archive's twelve sample streams equals ffmpeg's ([[VER-XDEC-001]]). So does
every frame of the generated corpus, which reaches every row of
[[VER-STREAM-001]] ([[Q-003]], closed); one ordering of marking operations is
read differently by the model and ffmpeg and stays out of it ([[Q-006]]). The
implementation is being written in Spire ([[D-0009]]); its first unit, the NAL
stage, equals the model's framing, and the rest is still to write. The line
buffers' macros are undecided ([[Q-004]]), and so is the inside of each unit
([[Q-005]]). The baseline does not build here ([[Q-002]]).
