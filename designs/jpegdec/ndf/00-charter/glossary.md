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
