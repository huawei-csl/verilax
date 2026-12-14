# Glossary

The words the behaviour clauses are written in. Each is H.264's own term,
restated for the subset inside the boundary (frames only, 4:2:0, 8-bit samples,
one slice group).

## Byte stream, NAL unit, RBSP {#DEF-NAL-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#B.1,7.3.1,7.4.1 origin-status=paraphrase -->

The **byte stream** is a sequence of NAL units, each preceded by the start code
`00 00 01` and any number of further zero bytes before it. A **NAL unit** is the
bytes after a start code up to, not including, the next `00 00 00` or `00 00 01`,
or the end of the stream. Its first byte is the header:

```text ndf:normative
bit 7        forbidden_zero_bit     0
bits 6..5    nal_ref_idc            0 .. 3; 0 = not used for reference
bits 4..0    nal_unit_type          0 .. 31
```

The **RBSP** is the bytes after the header with every emulation-prevention byte
removed: wherever the NAL unit holds `00 00 03`, the `03` is dropped and the
search for the next such triple resumes after it. Bits are read most significant
first. The last byte of a NAL unit is never `00`; its lowest set bit is the
**stop bit**. `more_rbsp_data()` is true exactly when the read position is
before the stop bit; `byte_aligned()` when it is at a byte boundary of the RBSP.

## Descriptors {#DEF-DESC-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#7.2,9.1 origin-status=paraphrase -->

A syntax element is read with one of these descriptors:

```text ndf:normative
u(n)    n bits, an unsigned number, most significant first
f(n)    n bits of a fixed value
ue(v)   Exp-Golomb: count leading zero bits z up to the first 1, read z more bits
        b; value = 2^z - 1 + b
se(v)   k = ue(v); value = (k + 1) / 2 for odd k, -(k / 2) for even k
te(v)   with range 0 .. cMax: cMax = 1 -> one bit b, value = 1 - b;
        cMax > 1 -> ue(v)
me(v)   k = ue(v), mapped through DEC-CBP-001
ce(v)   a CAVLC code of DEC-CT-001, DEC-TZ-001 or DEC-RB-001
```

An Exp-Golomb code with more than 31 leading zero bits is outside the boundary.

## Macroblocks and blocks {#DEF-MB-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#6.4.1,6.4.3 origin-status=paraphrase -->

A frame is `W x H` **macroblocks** (`W = pic_width_in_mbs_minus1 + 1`,
`H = pic_height_in_map_units_minus1 + 1`), numbered by **address**
`a = 0 .. W H - 1` in raster order, at column `a mod W`, row `a / W`. A
macroblock covers 16 x 16 luma samples and 8 x 8 samples of each chroma plane
(Cb, Cr). A luma sample `(x, y)` of the frame is in the macroblock at column
`x / 16`, row `y / 16`.

The 16 **luma 4x4 blocks** of a macroblock are indexed in 8x8 quadrants, raster
within each; the 4 **chroma 4x4 blocks** of each plane in raster order:

```text ndf:normative
luma4x4BlkIdx   0   1   2   3   4   5   6   7   8   9  10  11  12  13  14  15
x               0   4   0   4   8  12   8  12   0   4   0   4   8  12   8  12
y               0   0   4   4   0   0   4   4   8   8  12  12   8   8  12  12

chroma4x4BlkIdx 0   1   2   3
x               0   4   0   4
y               0   0   4   4
```

Coefficients of a 4x4 block are listed in **zig-zag order**; position `k` of the
list is the coefficient at row `r`, column `c` with `4 r + c` =

```text ndf:normative
k        0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15
4r + c   0  1  4  8  5  2  3  6  9 12 13 10  7 11 14 15
```

## Neighbours and availability {#DEF-NB-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#6.4.8,6.4.12 origin-status=paraphrase -->

The macroblocks **A** (left), **B** (above), **C** (above right) and **D** (above
left) of the macroblock at column `x`, row `y` are the ones at `(x-1, y)`,
`(x, y-1)`, `(x+1, y-1)` and `(x-1, y-1)`. A macroblock is **available** to the
current one exactly when it lies inside the frame and its address is at least
`first_mb_in_slice` of the current slice: with no slice groups and slices in
address order, that is "already decoded, in the same slice".

A luma location `(xN, yN)` relative to the current macroblock's top-left sample
falls in

```text ndf:normative
xN < 0,        yN < 0          D
xN < 0,        0 <= yN <= 15   A
0 <= xN <= 15, yN < 0          B
0 <= xN <= 15, 0 <= yN <= 15   the current macroblock
xN > 15,       yN < 0          C
xN > 15,       yN >= 0         not available
yN > 15                        not available
```

at `((xN + 16) mod 16, (yN + 16) mod 16)` inside it; a chroma location the same
way with 8 for 16. A location in the current macroblock is not available when the
block, partition or sub-partition that covers it comes later in decoding order
than the one asking.

## Pictures, slices and frame stores {#DEF-PIC-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#3,8.2 origin-status=paraphrase -->

A **picture** here is always a frame: the macroblocks `0 .. W H - 1`, coded as
one or more **slices**, each a NAL unit of type 1 or 5 covering consecutive
addresses from its `first_mb_in_slice`. An **IDR picture** is one whose slices
are of type 5. A **reference picture** is one whose `nal_ref_idc` is not 0; after
it is decoded it is marked short-term or long-term ([[DEC-REF-001]]) and stays a
reference until marked unused. A **frame store** is the region of the external
memory that holds one decoded frame ([[ARCH-FS-001]]).

## Abbreviations {#DEF-ABBR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=h264#4 origin-status=paraphrase -->

- **SPS**: sequence parameter set, a NAL unit of type 7 ([[DEC-SPS-001]]).
- **PPS**: picture parameter set, a NAL unit of type 8 ([[DEC-PPS-001]]).
- **IDR**: instantaneous decoding refresh, a picture of type-5 slices ([[DEF-PIC-001]]).
- **POC**: picture order count, a picture's place in output order ([[DEC-POC-001]]).
- **QPY**: a macroblock's luma quantisation parameter, 0 .. 51 ([[DEC-MBL-001]]).
- **QPC**: the chroma one, derived from QPY ([[DEC-QP-001]]).
- **MMCO**: a memory management control operation, 1 .. 6 ([[DEC-REF-001]]).
- **CAVLC**: context-adaptive variable-length coding ([[DEC-CAVLC-001]]).
