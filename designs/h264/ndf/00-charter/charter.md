# Charter — H.264 Baseline Decoder (MIT CSAIL, Bluespec)

Intent and boundary. The sources are vendored; nothing has compiled them yet
([[Q-001]]).

## Decoder intent {#CHR-INTENT-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The design MUST be the H.264 baseline-profile decoder MIT CSAIL published as an
open source hardware design, at the one version of its Bluespec sources vendored
under `hw/upstream/` ([[VER-PIN-001]]): a
coded video bitstream in, decoded frames out, with prediction from previously
decoded frames.

## Block boundary {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The boundary is the upstream design's own top level, the module `mkH264`
([[ARCH-TOP-001]], [[IO-SIG-001]]). This tree MUST NOT add to it, remove from it or re-partition it;
where the flow needs something upstream does not provide — a memory in the
target technology, a wrapper — that is a recorded patch beside the sources and a
decision record here, never an edit to a clause's subject.

## The tree projects; it does not generate {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

Every microarchitectural clause this tree comes to hold MUST be read from the
pinned sources and labelled with how it was read (`origin-status=`). A clause
MUST NOT be written from the authors' description, from the standard's general
shape of a decoder, or from memory of either; a fact the sources do not settle
is an open question. No hardware description is generated from these clauses:
the implementation is the Bluespec, compiled.
