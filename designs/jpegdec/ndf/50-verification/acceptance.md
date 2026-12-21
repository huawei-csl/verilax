# Verification — acceptance criteria

The criteria that hold the golden model to its clauses, and those that hold an
implementation to the model through its ports.

## The integer transform against the real one {#VER-IDCT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-IDCT-001 -->

The model's inverse DCT MUST be checked against a floating-point evaluation of
T.81's formula, clamped the same way, over at least 400 pseudo-random blocks
spanning coefficient magnitudes from 8 to 1023: no sample a whole level or more
from the real value, and a mean absolute difference below 0.27. The twelve
multipliers MUST be compared with [[DEC-IDCT-001]]'s and with their constants
scaled by 2^13, and a block that is zero or DC-only MUST give the flat block the
formula gives.

## Every sample against an independent decoder {#VER-XDEC-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-IDCT-001,DEC-PROC-001,DEC-OUT-001 depends-on=VER-MODEL-001 -->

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
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-PROC-001,DEC-SCOPE-001,DEC-HUFF-001,DEC-COEF-001,DEC-DC-001,DEC-ZZ-001,DEC-OUT-001,DEC-RANGE-001 depends-on=VER-MODEL-001 -->

The model MUST decode streams built from chosen quantised coefficients — by a
builder that shares no code with it, the zig-zag order included — to exactly the
planes those coefficients define, for: one component and each of the four
sampling formats of [[DEC-SCOPE-001]]; image sizes that are and are not
multiples of the MCU; restart intervals of none, one MCU and three. And it MUST
refuse a truncated stream, one whose frame header is not `SOF0`, one with a DC
table of 13 symbols or an AC table of 163, and one that codes a coefficient one
past either end of [[DEC-RANGE-001]] — and accept the same stream at the bound.

## An implementation against the model {#VER-GOLD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=CHR-SCOPE-002,DEC-PROC-001,DEC-OUT-001,IO-OUT-001,IO-STAT-001,IO-IN-001,CON-SIZE-001 depends-on=VER-MODEL-001,VER-STREAM-001 -->

The implementation's Verilog MUST be simulated on streams fed back to back as
one byte sequence, and for every stream the model accepts, the rows it
presents MUST be exactly those [[IO-OUT-001]] derives from `golden(stream)` —
every sample, coordinate, component and mask bit, in order — followed by one
`frame_done` with the frame outputs [[IO-STAT-001]] states. The streams MUST
include:

```text ndf:normative
built        every case of VER-STREAM-001: four formats, five sizes, three
             restart intervals
pictures     the three pictures of VER-XDEC-001, coded through the forward DCT
             by this directory's own builder, in every format at three
             qualities
extremes     a 65535 x 1 and a 1 x 65535 greyscale frame; coefficients at
             both ends of DEC-RANGE-001
syntax       fill bytes before markers, APPn and COM segments, several tables
             in one DQT or DHT segment, tables redefined before the scan
stalls       the same streams again with in_valid and out_ready each low in
             a pseudo-random third of the cycles
```

Every comparison is an equality. Streams from another encoder MAY be added
where one is installed; they are not required.

## Refused streams {#VER-ERR-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=DEC-ERR-001,DEC-SCOPE-001,DEC-RANGE-001 depends-on=VER-MODEL-001,VER-GOLD-001 -->

For each class of [[DEC-ERR-001]]'s list, at least one stream the model refuses
MUST be fed to the implementation, followed by a stream it accepts. The refused
stream MUST give exactly one `frame_error`, no `frame_done` and no row after
the `frame_error` cycle; the stream after it MUST then decode as
[[VER-GOLD-001]] requires. A stream cut short MUST give neither pulse.

## The decoding rate {#VER-RATE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=CON-RATE-001 depends-on=VER-GOLD-001 -->

Every stream of [[VER-GOLD-001]] fed without stalls MUST be decoded within
[[CON-RATE-001]]'s bound, counted as that clause counts, and the cycles per
block MUST be recorded beside the bound.

## The signal list {#VER-SIG-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-SIG-001 -->

The top module of the emitted Verilog MUST have exactly the ports of
[[IO-SIG-001]], with their directions and widths, and no others.

## Timing at the clock {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CON-TIME-001 depends-on=CON-TECH-001 -->

The routed layout MUST show no negative setup slack at [[CON-TIME-001]]'s
period, analysed with the constraints that clause states at the corner and
flavour [[CON-TECH-001]] names, and no negative hold slack at the fast corner.
