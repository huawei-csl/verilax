# NDF — Baseline JPEG Decoder

This folder will be the normative description of a hardware decoder for baseline
JPEG: a compressed image stream in, decoded samples out, one frame after
another. A sequence of independently coded frames is Motion-JPEG, which is the
sense in which this is a video decoder — the intra-only one.

**It specifies the decoding and not yet the decoder.** What a stream decodes to
is stated exactly, down to the arithmetic of the inverse DCT, and a golden model
computes it ([[DEC-PROC-001]], [[DEC-IDCT-001]], [[VER-MODEL-001]]). The
hardware — ports, structure, timing — is four placeholder clauses and one open
question ([[Q-001]]).

## Authority

1. **ITU-T T.81** (ISO/IEC 10918-1), the baseline sequential DCT-based process —
   external and normative for the stream syntax and the decoding process.
2. **This tree**, for everything the standard leaves to a decoder: the inverse
   DCT's arithmetic, the output format, the interfaces, the timing.

Nothing is projected. The clauses are the design, as they are for
[`../../aes/`](../../aes/ndf/README.md), and a reference decoder is something to
measure beside, not a source ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  placeholder
  20-behavior/
    decoding.md         DEC-*   the streams decoded, the process, the integer IDCT
  30-interfaces/        IO-*    placeholder
  40-constraints/       CON-*   placeholder
  50-verification/
    model.md            VER-*   the golden model
    acceptance.md       VER-*   what holds the model to its clauses
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). `origin=t81#<clause>` names a
clause of the Recommendation. **No groups.**

## Status

Baseline `spec-v0.1`, `status=draft`. The golden model exists and passes its own
criteria, and it agrees sample for sample with a common software decoder, whose
integer inverse DCT the tree adopts ([[D-0004]], [[VER-XDEC-001]]). No
interface, structure or timing clause exists, and no implementation.

The user reviewed the decisions on 2026-12-08: [[D-0001]] and [[D-0003]] were
confirmed, [[D-0002]] was replaced by [[D-0004]], and the hardware is to be
written from these clauses ([[D-0005]]). What that hardware is remains open
([[Q-001]]).
