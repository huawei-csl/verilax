# Behaviour — the residual, entropy-coded

CAVLC, the one entropy coding inside the boundary: in which order a
macroblock's residual blocks are read, how one block's coefficients are read,
and the four code tables. The tables are the standard's; [[VER-TAB-001]] holds
each against the vendored design's own transcription ([[D-0008]]).

## The residual of a macroblock {#DEC-CAVLC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MBL-001 depends-on=DEC-NC-001,DEC-BLK-001 origin=h264#7.3.5.3 origin-status=paraphrase -->

A macroblock's residual MUST be read as these blocks, in this order, each by
[[DEC-BLK-001]] with the coefficient count and context given:

```text ndf:normative
Intra_16x16 only    the luma DC block                  16 coefficients, nC of block 0
luma4x4BlkIdx 0..15 when bit (luma4x4BlkIdx / 4) of CodedBlockPatternLuma is set:
                      Intra_16x16: the AC block        15 coefficients
                      otherwise:   the 4x4 block       16 coefficients
                    when it is clear: every coefficient 0, TotalCoeff 0
CodedBlockPatternChroma >= 1:
                    the Cb DC block, then the Cr DC block    4 coefficients, nC = -1
CodedBlockPatternChroma = 2:
                    Cb chroma4x4BlkIdx 0..3, then Cr 0..3, AC blocks   15 coefficients
                    (otherwise every chroma AC coefficient 0, TotalCoeff 0)
```

A block's list is in zig-zag order ([[DEF-MB-001]]). An AC block's 15 entries
are zig-zag positions 1..15 of its 4x4 block, whose position 0 is filled from
the DC block. A DC block's 4 entries are the chroma DC values `c[0..3]` in
chroma4x4BlkIdx order; the luma DC block's 16 are the DC values of the 16 luma
4x4 blocks, in zig-zag order of a 4x4 matrix whose row `r`, column `c` is the
4x4 block at `x = 4c, y = 4r`.

## One block of coefficients {#DEC-BLK-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-CAVLC-001 depends-on=DEC-CT-001,DEC-LVL-001,DEC-TZ-001,DEC-RB-001 origin=h264#7.3.5.3.2,9.2 origin-status=paraphrase -->

A block of `n` coefficients (16, 15 or 4) MUST be read as:

```text ndf:normative
coeff_token                 ce(v)  -> TrailingOnes, TotalCoeff     DEC-CT-001
                                      TotalCoeff <= n
for i = 0 .. TotalCoeff - 1:
    i < TrailingOnes:       trailing_ones_sign_flag  u(1);  level[i] = 1 - 2 flag
    otherwise:              level[i] by DEC-LVL-001
if TotalCoeff < n:          total_zeros    ce(v)                    DEC-TZ-001
                            TotalCoeff + total_zeros <= n
else:                       total_zeros = 0
zerosLeft = total_zeros
for i = 0 .. TotalCoeff - 2:
    if zerosLeft > 0:       run_before     ce(v)  <= zerosLeft      DEC-RB-001
    else:                   run_before = 0
    run[i] = run_before;  zerosLeft = zerosLeft - run_before
run[TotalCoeff - 1] = zerosLeft
pos = -1
for i = TotalCoeff - 1 down to 0:
    pos = pos + run[i] + 1;  coefficient[pos] = level[i]
every other coefficient is 0
```

The levels are read highest frequency first, so `level[0]` lands at the highest
position.

## The context nC {#DEC-NC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-CAVLC-001 depends-on=DEF-NB-001 origin=h264#9.2.1 origin-status=paraphrase -->

`coeff_token` MUST be read with the table column chosen by `nC`. For a chroma DC
block `nC = -1`. For any other block, take the 4x4 block to its left (A) and the
one above (B) — luma blocks for a luma or luma DC block, blocks of the same
chroma plane for a chroma AC block — by the locations `(x - 1, y)` and
`(x, y - 1)` of [[DEF-NB-001]], where `(x, y)` is the block's top left (block 0
for the luma DC block). For each that is available, `nN` is:

```text ndf:normative
its macroblock is P_Skip                            0
its macroblock is I_PCM                             16
otherwise                                           the TotalCoeff its coeff_token gave,
                                                    0 if the block was not read
                                                    (an Intra_16x16 4x4 block: its AC block's)
nC = (nA + nB + 1) >> 1   both available
     nA or nB             only one available
     0                    neither
```

Availability here is the macroblock's alone ([[DEF-NB-001]]);
`constrained_intra_pred_flag` does not change it.

## coeff_token {#DEC-CT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-BLK-001 origin=h264#9.2.1 origin-status=verbatim -->

`coeff_token` MUST be decoded by this prefix code, read most significant bit
first, in the column `nC` selects; a bit string that is no code of its column
refuses the stream. `TrailingOnes` (T1) and `TotalCoeff` (TC):

```text ndf:normative
T1 TC  0 <= nC < 2        2 <= nC < 4      4 <= nC < 8   8 <= nC   nC = -1
 0  0  1                  11               1111          000011    01
 0  1  000101             001011           001111        000000    000111
 1  1  01                 10               1110          000001    1
 0  2  00000111           000111           001011        000100    000100
 1  2  000100             00111            01111         000101    000110
 2  2  001                011              1101          000110    001
 0  3  000000111          0000111          001000        001000    000011
 1  3  00000110           001010           01100         001001    0000011
 2  3  0000101            001001           01110         001010    0000010
 3  3  00011              0101             1100          001011    000101
 0  4  0000000111         00000111         0001111       001100    000010
 1  4  000000110          000110           01010         001101    00000011
 2  4  00000101           000101           01011         001110    00000010
 3  4  000011             0100             1011          001111    0000000
 0  5  00000000111        00000100         0001011       010000
 1  5  0000000110         0000110          01000         010001
 2  5  000000101          0000101          01001         010010
 3  5  0000100            00110            1010          010011
 0  6  0000000001111      000000111        0001001       010100
 1  6  00000000110        00000110         001110        010101
 2  6  0000000101         00000101         001101        010110
 3  6  00000100           001000           1001          010111
 0  7  0000000001011      00000001111      0001000       011000
 1  7  0000000001110      000000110        001010        011001
 2  7  00000000101        000000101        001001        011010
 3  7  000000100          000100           1000          011011
 0  8  0000000001000      00000001011      00001111      011100
 1  8  0000000001010      00000001110      0001110       011101
 2  8  0000000001101      00000001101      0001101       011110
 3  8  0000000100         0000100          01101         011111
 0  9  00000000001111     000000001111     00001011      100000
 1  9  00000000001110     00000001010      00001110      100001
 2  9  0000000001001      00000001001      0001010       100010
 3  9  00000000100        000000100        001100        100011
 0 10  00000000001011     000000001011     000001111     100100
 1 10  00000000001010     000000001110     00001010      100101
 2 10  00000000001101     000000001101     00001101      100110
 3 10  0000000001100      00000001100      0001100       100111
 0 11  000000000001111    000000001000     000001011     101000
 1 11  000000000001110    000000001010     000001110     101001
 2 11  00000000001001     000000001001     00001001      101010
 3 11  00000000001100     00000001000      00001100      101011
 0 12  000000000001011    0000000001111    000001000     101100
 1 12  000000000001010    0000000001110    000001010     101101
 2 12  000000000001101    0000000001101    000001101     101110
 3 12  00000000001000     000000001100     00001000      101111
 0 13  0000000000001111   0000000001011    0000001101    110000
 1 13  000000000000001    0000000001010    000000111     110001
 2 13  000000000001001    0000000001001    000001001     110010
 3 13  000000000001100    0000000001100    000001100     110011
 0 14  0000000000001011   0000000000111    0000001001    110100
 1 14  0000000000001110   00000000001011   0000001100    110101
 2 14  0000000000001101   0000000000110    0000001011    110110
 3 14  000000000001000    0000000001000    0000001010    110111
 0 15  0000000000000111   00000000001001   0000000101    111000
 1 15  0000000000001010   00000000001000   0000001000    111001
 2 15  0000000000001001   00000000001010   0000000111    111010
 3 15  0000000000001100   0000000000001    0000000110    111011
 0 16  0000000000000100   00000000000111   0000000001    111100
 1 16  0000000000000110   00000000000110   0000000100    111101
 2 16  0000000000000101   00000000000101   0000000011    111110
 3 16  0000000000001000   00000000000100   0000000010    111111
```

The `8 <= nC` column is a 6-bit fixed-length code: `000011` for TC = 0, else
`(TC - 1) << 2 | T1`.

## Levels {#DEC-LVL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-BLK-001 origin=h264#9.2.2 origin-status=paraphrase -->

The levels after the trailing ones MUST be decoded with a running
`suffixLength`, initially `1` when `TotalCoeff > 10` and `TrailingOnes < 3`,
else `0`. For each:

```text ndf:normative
level_prefix        the count of 0 bits before the next 1 bit (the 1 is read)
                    at most 15 inside the boundary
size                4                 if level_prefix = 14 and suffixLength = 0
                    level_prefix - 3  if level_prefix = 15
                    suffixLength      otherwise
level_suffix        u(size), 0 when size = 0
levelCode           (min(15, level_prefix) << suffixLength) + level_suffix
                    + 15  if level_prefix = 15 and suffixLength = 0
                    + 2   if this is the first level after the trailing ones and
                          TrailingOnes < 3
level               (levelCode + 2) >> 1     levelCode even
                    (-levelCode - 1) >> 1    levelCode odd
then                suffixLength = 1 if it was 0;
                    suffixLength + 1 if |level| > (3 << (suffixLength - 1)) and
                    suffixLength < 6
```

The last line uses `suffixLength` after the first of its two updates.

## total_zeros {#DEC-TZ-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-BLK-001 origin=h264#9.2.3 origin-status=verbatim -->

`total_zeros` MUST be decoded by the code its block's `TotalCoeff` (TC) selects,
`value:code`; a bit string that is no code refuses the stream. For a block of
16 or 15 coefficients:

```text ndf:normative
TC  1   0:1  1:011  2:010  3:0011  4:0010  5:00011  6:00010  7:000011  8:000010
       9:0000011  10:0000010  11:00000011  12:00000010  13:000000011  14:000000010
       15:000000001
TC  2   0:111  1:110  2:101  3:100  4:011  5:0101  6:0100  7:0011  8:0010  9:00011
       10:00010  11:000011  12:000010  13:000001  14:000000
TC  3   0:0101  1:111  2:110  3:101  4:0100  5:0011  6:100  7:011  8:0010  9:00011
       10:00010  11:000001  12:00001  13:000000
TC  4   0:00011  1:111  2:0101  3:0100  4:110  5:101  6:100  7:0011  8:011  9:0010
       10:00010  11:00001  12:00000
TC  5   0:0101  1:0100  2:0011  3:111  4:110  5:101  6:100  7:011  8:0010  9:00001
       10:0001  11:00000
TC  6   0:000001  1:00001  2:111  3:110  4:101  5:100  6:011  7:010  8:0001  9:001
       10:000000
TC  7   0:000001  1:00001  2:101  3:100  4:011  5:11  6:010  7:0001  8:001
       9:000000
TC  8   0:000001  1:0001  2:00001  3:011  4:11  5:10  6:010  7:001  8:000000
TC  9   0:000001  1:000000  2:0001  3:11  4:10  5:001  6:01  7:00001
TC 10   0:00001  1:00000  2:001  3:11  4:10  5:01  6:0001
TC 11   0:0000  1:0001  2:001  3:010  4:1  5:011
TC 12   0:0000  1:0001  2:01  3:1  4:001
TC 13   0:000  1:001  2:1  3:01
TC 14   0:00  1:01  2:1
TC 15   0:0  1:1
```

and for a chroma DC block of 4:

```text ndf:normative
TC  1   0:1  1:01  2:001  3:000
TC  2   0:1  1:01  2:00
TC  3   0:1  1:0
```

## run_before {#DEC-RB-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-BLK-001 origin=h264#9.2.3 origin-status=verbatim -->

`run_before` MUST be decoded by the code `zerosLeft` selects, `value:code`; a
bit string that is no code refuses the stream:

```text ndf:normative
zerosLeft 1     0:1  1:0
zerosLeft 2     0:1  1:01  2:00
zerosLeft 3     0:11  1:10  2:01  3:00
zerosLeft 4     0:11  1:10  2:01  3:001  4:000
zerosLeft 5     0:11  1:10  2:011  3:010  4:001  5:000
zerosLeft 6     0:11  1:000  2:001  3:011  4:010  5:101  6:100
zerosLeft > 6   0:111  1:110  2:101  3:100  4:011  5:010  6:001  7:0001  8:00001
                9:000001  10:0000001  11:00000001  12:000000001  13:0000000001
                14:00000000001
```
