# Glossary — Baseline JPEG Decoder

## DCT, block, MCU {#DEF-DCT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=t81#A.3.3 origin-status=paraphrase -->

The **DCT** is the two-dimensional discrete cosine transform over an 8 x 8
**block** of samples; a block's 64 **coefficients** are indexed by vertical
frequency `v` and horizontal frequency `u`, and the coefficient at `(0, 0)` is
the **DC** coefficient, the other 63 the **AC** coefficients. The inverse DCT
takes coefficients back to samples ([[DEC-IDCT-001]]). An **MCU**, minimum coded
unit, is the smallest group of blocks that holds every component at its sampling
factors ([[DEC-PROC-001]]).

## Markers {#DEF-MARK-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=t81#B.1.1.2 origin-status=paraphrase -->

A **marker** is the byte `FF` followed by a code byte other than `00` and `FF`.
The ones this tree names: **SOI** (`D8`, start of image), **EOI** (`D9`, end of
image), **RSTm** (`D0`..`D7`, restart, `m` = 0..7), **SOF0** (`C0`, the baseline
frame header), **DHT** (`C4`, Huffman tables), **DQT** (`DB`, quantisation
tables), **DRI** (`DD`, restart interval), **SOS** (`DA`, scan header), **APPn**
(`E0`..`EF`) and **COM** (`FE`). Every marker but SOI, EOI and RSTm begins a
**marker segment**, whose two-byte length counts itself and the parameters
after it.

## JPEG and Motion-JPEG {#DEF-JPEG-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=t81#1 origin-status=interpretation -->

**JPEG** is the coding of ITU-T T.81 (ISO/IEC 10918-1), of which this tree
decodes the baseline process ([[DEC-SCOPE-001]]). **Motion-JPEG** is a
sequence of such images, each coded on its own and sent one after another —
video with no prediction between frames ([[CHR-INTENT-001]]).
