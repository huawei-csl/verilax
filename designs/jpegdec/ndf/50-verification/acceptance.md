# Verification — acceptance criteria

The criteria that hold the golden model to its clauses. The criterion that will
hold an implementation to the model is a placeholder: there is no interface to
observe one at yet.

## The integer transform against the real one {#VER-IDCT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=DEC-IDCT-001 -->

The model's inverse DCT MUST be checked against a floating-point evaluation of
T.81's formula, clamped the same way, over at least 400 pseudo-random blocks
spanning coefficient magnitudes from 8 to 1023: no sample a whole level or more
from the real value, and a mean absolute difference below 0.27. The twelve
multipliers MUST be compared with [[DEC-IDCT-001]]'s and with their constants
scaled by 2^13, and a block that is zero or DC-only MUST give the flat block the
formula gives.

## Every sample against an independent decoder {#VER-XDEC-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=DEC-IDCT-001,DEC-PROC-001,DEC-OUT-001 depends-on=VER-MODEL-001 -->

The model MUST be compared, sample for sample and as an equality, with a decoder
built on the Independent JPEG Group's software or a descendant of it using the
slow integer inverse DCT, on streams an encoder produced from pictures: at
least a smooth picture, a noisy one and one of hard edges; greyscale and the
4:4:4, 4:2:2 and 4:2:0 formats; a low, a default and the highest quality
setting; and a size that is not a multiple of the MCU. The luma plane MUST be
compared in every format. A chroma plane MUST be compared wherever the other
decoder returns it as decoded, and is not comparable where that decoder
upsamples it first.

This is the only criterion in which streams and expected samples both come from
outside this tree. It checks the model, with another decoder; it does not make
that decoder the oracle ([[VER-MODEL-001]]). Where the other decoder is not
installed the check is skipped and MUST say so.

## Streams whose coefficients are known {#VER-STREAM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 verifies=DEC-PROC-001,DEC-SCOPE-001,DEC-HUFF-001,DEC-COEF-001,DEC-DC-001,DEC-ZZ-001,DEC-OUT-001 depends-on=VER-MODEL-001 -->

The model MUST decode streams built from chosen quantised coefficients — by a
builder that shares no code with it, the zig-zag order included — to exactly the
planes those coefficients define, for: one component and each of the four
sampling formats of [[DEC-SCOPE-001]]; image sizes that are and are not
multiples of the MCU; restart intervals of none, one MCU and three. And it MUST
refuse a truncated stream and one whose frame header is not `SOF0`.

## An implementation against the model {#VER-GOLD-001}
<!-- ndf: kind=verif level=tbd layer=L3 status=draft since=0.1 verifies=CHR-SCOPE-002 -->

The check that an implementation's output equals `golden(stream)` is ⟨TBD⟩: it
needs the interfaces [[Q-001]] has not decided.
