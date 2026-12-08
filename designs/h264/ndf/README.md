# NDF — H.264 Baseline Decoder (MIT CSAIL, Bluespec)

This folder will be the normative description of the H.264 baseline-profile
decoder published by MIT CSAIL's Computation Structures Group among its open
source hardware designs: written in Bluespec SystemVerilog, described by its
authors as decoding 1080p at 60 frames per second, under the MIT licence. It is
the inter-frame video decoder beside [`../../jpegdec/`](../../jpegdec/ndf/README.md),
the intra-only one.

**The sources are vendored and nothing has run.** The 53 Bluespec files are
under [`../hw/upstream/`](../hw/README.md) at a pinned digest, and the tree's
structure and interface clauses are read from them. No Bluespec compiler is
carried here, so there is no Verilog, and no stream has been decoded by the
design or by its oracle ([[Q-001]]).

## Authority

This tree **projects**: it will describe a design other people wrote, as
[`../../xiangshan/`](../../xiangshan/ndf/README.md) does.

1. **ITU-T H.264**, baseline profile — external and normative for the bitstream
   and the decoding process.
2. **The vendored Bluespec sources at the pin** — for the microarchitecture.
   A clause is read from them and says how (`origin=mit-h264#<file>`,
   `origin-status=`); it is never written from a description of the design
   ([[CHR-SCOPE-002]]).

## Layout

```text
ndf/
  ndf.yaml              manifest
  NDF_changes.md        change log
  00-charter/           CHR-*   intent and boundary
  10-architecture/      ARCH-*  the six modules; the memories outside them
  20-behavior/          DEC-*   what is decoded, as upstream states it
  30-interfaces/        IO-*    the top module's interface
  40-constraints/       CON-*   placeholder
  50-verification/      VER-*   the pin check, the oracle, a placeholder
  decisions/            D-*     decision records
  open/                 Q-*     open questions
```

## Conventions

Identical to [`../../NDF.md`](../../NDF.md). **No groups.**

## Status

Baseline `spec-v0.1`, `status=draft`. The resolution and frame-rate figures in
the first paragraph, and everything [[DEC-PROC-001]] says, are the authors'
published description and not anything measured here.

The user reviewed the tree on 2026-12-08 and confirmed [[D-0001]] and the
oracle of [[VER-MODEL-001]]. Neither is exercised yet: the oracle's driver has
not decoded a stream, and nothing compiles the sources ([[Q-001]]).
