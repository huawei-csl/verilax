# Behaviour — prediction and reconstruction

How a macroblock's samples are computed from what was parsed: the residual
(dequantisation and the inverse transforms), intra prediction, inter prediction,
and their sum. Every operation is on integers; `>>` is an arithmetic shift,
`Clip1(v) = min(255, max(0, v))`.

## Reconstruction of a macroblock {#DEC-RECON-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEC-DQ-001,DEC-IT-001,DEC-I4-001,DEC-I16-001,DEC-ICH-001,DEC-MC-001 origin=h264#8.3,8.4,8.5 origin-status=paraphrase -->

Each sample of a macroblock MUST be, before deblocking:

```text ndf:normative
I_PCM          the sample as read                                  DEC-MBL-001
otherwise      Clip1( prediction + residual )
  prediction   Intra_4x4: DEC-I4-001, block by block in luma4x4BlkIdx order, each
                 block's prediction reading the reconstructed samples of the
                 blocks before it
               Intra_16x16: DEC-I16-001;  any intra macroblock's chroma: DEC-ICH-001
               P macroblocks, P_Skip included: DEC-MC-001
  residual     DEC-IT-001 of the block's coefficients, dequantised DEC-DQ-001;
               0 for P_Skip and for every block read as all zero
```

## Quantisation parameters {#DEC-QP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-MBL-001 origin=h264#8.5.8 origin-status=verbatim -->

The luma residual of a macroblock MUST be dequantised with `qP = QPY`
([[DEC-MBL-001]]), and both chroma planes with `qP = QPC`, from
`qPI = min(51, max(0, QPY + chroma_qp_index_offset))`:

```text ndf:normative
qPI   < 30   30  31  32  33  34  35  36  37  38  39  40  41  42  43  44  45  46  47  48  49  50  51
QPC   = qPI  29  30  31  32  32  33  34  34  35  35  36  36  37  37  37  38  38  38  39  39  39  39
```

## Dequantisation {#DEC-DQ-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-QP-001,DEC-CAVLC-001 origin=h264#8.5.9,8.5.10,8.5.11,8.5.12.1 origin-status=paraphrase -->

With the flat scaling the profile implies, let `v(m, r, c)` be, for
`m = qP mod 6` and the coefficient at row `r`, column `c` of a 4x4 block:

```text ndf:normative
m                0    1    2    3    4    5
r, c both even  10   11   13   14   16   18
r, c both odd   16   18   20   23   25   29
otherwise       13   14   16   18   20   23
```

and `k = qP / 6`. The coefficients `c[r][c]` (each block's list placed by its
zig-zag order, [[DEF-MB-001]]) MUST be dequantised as:

```text ndf:normative
4x4 coefficient      d[r][c] = (c[r][c] x v(m, r, c)) << k
                     except position (0, 0) of an Intra_16x16 luma block and of
                     every chroma block, which is the DC value below
luma DC (Intra_16x16)
                     f = H c H,   H = [ 1  1  1  1 ;  1  1 -1 -1 ;  1 -1 -1  1 ;  1 -1  1 -1 ]
                     dcY[r][c] = ( f[r][c] x v(m, 0, 0) x 2^(k + 4) + 32 ) >> 6
                     becomes d[0][0] of the 4x4 block at x = 4c, y = 4r
chroma DC (each plane)
                     c = [ c0  c1 ; c2  c3 ],   f = [ 1 1 ; 1 -1 ] c [ 1 1 ; 1 -1 ]
                     dcC[r][c] = ( f[r][c] x v(m, 0, 0) x 2^k ) >> 1
                     becomes d[0][0] of chroma4x4BlkIdx 2r + c
```

These are the standard's formulas with the weight 16 of its flat matrix folded
in: every one is the same integer as the standard's for every input.

## The inverse transform {#DEC-IT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-DQ-001 origin=h264#8.5.12.2 origin-status=paraphrase -->

Each 4x4 block of dequantised values `d` MUST become its residual by one pass
over every row, then one over every column of the result, each pass taking four
values `x0..x3` to four:

```text ndf:normative
e0 = x0 + x2          e1 = x0 - x2
e2 = (x1 >> 1) - x3   e3 = x1 + (x3 >> 1)
out = ( e0 + e3,  e1 + e2,  e1 - e2,  e0 - e3 )

residual[r][c] = ( h[r][c] + 32 ) >> 6        h = the result of both passes
```

Inside the boundary every intermediate value fits 16 signed bits (a constraint
the standard places on conforming streams); the decoder MAY rely on that, and a
stream that breaks it is outside the boundary.

## Intra 4x4 prediction modes {#DEC-I4MODE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-I4-001 depends-on=DEF-NB-001,DEC-MBL-001 origin=h264#8.3.1.1 origin-status=paraphrase -->

The mode of each Intra_4x4 block MUST be derived in luma4x4BlkIdx order from
the blocks A at `(x - 1, y)` and B at `(x, y - 1)` ([[DEF-NB-001]]):

```text ndf:normative
dcOnly     A or B is not available, or its macroblock is inter and
           constrained_intra_pred_flag = 1
modeN      2 if dcOnly or N's macroblock is not Intra_4x4, else N's mode
pred       min(modeA, modeB)
mode       pred                                if prev_intra4x4_pred_mode_flag
           rem_intra4x4_pred_mode              if it is < pred
           rem_intra4x4_pred_mode + 1          otherwise
```

## Samples available to intra prediction {#DEC-IAVAIL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEF-NB-001 origin=h264#8.3.1.2,8.3.3,8.3.4 origin-status=paraphrase -->

A neighbouring sample is available to intra prediction exactly when its location
is available by [[DEF-NB-001]] and, if `constrained_intra_pred_flag = 1`, its
macroblock is intra. For an Intra_4x4 block the samples above right,
`p[4..7, -1]`, are moreover not available for luma4x4BlkIdx 3, 7, 11, 13 and
15; when they are not available and `p[3, -1]` is, they MUST be taken as
`p[3, -1]`. A mode whose formula reads a sample that is not available refuses
the stream; DC never does. Prediction MUST read samples before deblocking.

## Intra 4x4 prediction {#DEC-I4-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-I4MODE-001,DEC-IAVAIL-001 origin=h264#8.3.1.2 origin-status=paraphrase -->

With `p[i, -1]` the samples above the block (`i = -1 .. 7`, -1 the corner) and
`p[-1, j]` those to its left (`j = 0 .. 3`), the prediction `pred[x, y]`,
`x, y = 0 .. 3`, MUST be, by mode:

```text ndf:normative
0 vertical         p[x, -1]
1 horizontal       p[-1, y]
2 DC               (S_top + S_left + 4) >> 3   both available
                   (S_left + 2) >> 2           only left;   (S_top + 2) >> 2   only top
                   128                         neither      (S = the sum of four)
3 down left        x = y = 3:  (p[6,-1] + 3 p[7,-1] + 2) >> 2
                   otherwise:  (p[x+y,-1] + 2 p[x+y+1,-1] + p[x+y+2,-1] + 2) >> 2
4 down right       x > y:  (p[x-y-2,-1] + 2 p[x-y-1,-1] + p[x-y,-1] + 2) >> 2
                   x < y:  (p[-1,y-x-2] + 2 p[-1,y-x-1] + p[-1,y-x] + 2) >> 2
                   x = y:  (p[0,-1] + 2 p[-1,-1] + p[-1,0] + 2) >> 2
5 vertical right   z = 2x - y
                   z even, >= 0:  (p[x-(y>>1)-1,-1] + p[x-(y>>1),-1] + 1) >> 1
                   z odd,  >  0:  (p[x-(y>>1)-2,-1] + 2 p[x-(y>>1)-1,-1] + p[x-(y>>1),-1] + 2) >> 2
                   z = -1:        (p[-1,0] + 2 p[-1,-1] + p[0,-1] + 2) >> 2
                   z < -1:        (p[-1,y-1] + 2 p[-1,y-2] + p[-1,y-3] + 2) >> 2
6 horizontal down  z = 2y - x
                   z even, >= 0:  (p[-1,y-(x>>1)-1] + p[-1,y-(x>>1)] + 1) >> 1
                   z odd,  >  0:  (p[-1,y-(x>>1)-2] + 2 p[-1,y-(x>>1)-1] + p[-1,y-(x>>1)] + 2) >> 2
                   z = -1:        (p[-1,0] + 2 p[-1,-1] + p[0,-1] + 2) >> 2
                   z < -1:        (p[x-1,-1] + 2 p[x-2,-1] + p[x-3,-1] + 2) >> 2
7 vertical left    y even:  (p[x+(y>>1),-1] + p[x+(y>>1)+1,-1] + 1) >> 1
                   y odd:   (p[x+(y>>1),-1] + 2 p[x+(y>>1)+1,-1] + p[x+(y>>1)+2,-1] + 2) >> 2
8 horizontal up    z = x + 2y
                   z even, < 5:   (p[-1,y+(x>>1)] + p[-1,y+(x>>1)+1] + 1) >> 1
                   z odd,  < 5:   (p[-1,y+(x>>1)] + 2 p[-1,y+(x>>1)+1] + p[-1,y+(x>>1)+2] + 2) >> 2
                   z = 5:         (p[-1,2] + 3 p[-1,3] + 2) >> 2
                   z > 5:         p[-1,3]
```

## Intra 16x16 prediction {#DEC-I16-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-IAVAIL-001 origin=h264#8.3.3 origin-status=paraphrase -->

With `p[i, -1]` above (`i = -1 .. 15`) and `p[-1, j]` to the left
(`j = 0 .. 15`), the prediction of the macroblock's luma MUST be, by the mode
`mb_type` gives:

```text ndf:normative
0 vertical     p[x, -1]
1 horizontal   p[-1, y]
2 DC           (S_top + S_left + 16) >> 5   both;   (S + 8) >> 4   one;   128   neither
3 plane        Hs = sum over i = 0..7 of (i + 1) (p[8+i, -1] - p[6-i, -1])
               Vs = sum over j = 0..7 of (j + 1) (p[-1, 8+j] - p[-1, 6-j])
               a = 16 (p[-1, 15] + p[15, -1]);  b = (5 Hs + 32) >> 6;  c = (5 Vs + 32) >> 6
               pred[x, y] = Clip1( (a + b (x - 7) + c (y - 7) + 16) >> 5 )
```

where `p[-1, -1]` is the corner, read by the plane mode at `i = 7` and `j = 7`.

## Intra chroma prediction {#DEC-ICH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-IAVAIL-001 origin=h264#8.3.4 origin-status=paraphrase -->

Each chroma plane of an intra macroblock MUST be predicted, 8 x 8, by
`intra_chroma_pred_mode`, with `p[i, -1]` above (`i = -1 .. 7`) and `p[-1, j]` to
the left:

```text ndf:normative
0 DC           each 4x4 block at (xO, yO), with St / Sl the sums of the four samples
               above it / left of it:
                 (0,0) and (4,4):  (St + Sl + 4) >> 3 both; (S + 2) >> 2 one; 128 neither
                 (4,0):            (St + 2) >> 2 if above; else (Sl + 2) >> 2 if left; else 128
                 (0,4):            (Sl + 2) >> 2 if left; else (St + 2) >> 2 if above; else 128
1 horizontal   p[-1, y]
2 vertical     p[x, -1]
3 plane        Hs = sum over i = 0..3 of (i + 1) (p[4+i, -1] - p[2-i, -1])
               Vs = sum over j = 0..3 of (j + 1) (p[-1, 4+j] - p[-1, 2-j])
               a = 16 (p[-1, 7] + p[7, -1]);  b = (34 Hs + 32) >> 6;  c = (34 Vs + 32) >> 6
               pred[x, y] = Clip1( (a + b (x - 3) + c (y - 3) + 16) >> 5 )
```

## Partitions and their neighbours {#DEC-PART-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MVP-001 depends-on=DEF-NB-001,DEC-MBT-001 origin=h264#6.4.11.7 origin-status=paraphrase -->

A partition or sub-partition with top-left luma location `(x, y)` in its
macroblock and prediction width `w` MUST take as its neighbours the partitions
covering these locations ([[DEF-NB-001]]):

```text ndf:normative
A   (x - 1, y)        B   (x, y - 1)        C   (x + w, y - 1)        D   (x - 1, y - 1)
w   16 for P_Skip; the sub-partition's width in P_8x8 and P_8x8ref0
    (8 for P_L0_8x4); the partition's width otherwise
```

A location in the current macroblock is not available when the partition that
covers it is decoded later (partitions in index order, the sub-partitions of one
8x8 before the next). When C is not available, D MUST be used in its place. A
neighbour that is not available, or whose macroblock is intra, has motion
vector `(0, 0)` and reference index `-1`; a P_Skip neighbour has the motion vector
[[DEC-SKIP-001]] gave it and reference index 0.

## Motion vector prediction {#DEC-MVP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MC-001 depends-on=DEC-PART-001 origin=h264#8.4.1.3 origin-status=paraphrase -->

The motion vector of each partition MUST be `mvp + mvd`, component by component,
with `mvd` the `mvd_l0` read ([[DEC-MBL-001]]) and `mvp` derived from the
neighbours A, B, C of [[DEC-PART-001]] and the partition's own `refIdx`:

```text ndf:normative
16x8, partition 0, refIdxB = refIdx      mvp = mvB
16x8, partition 1, refIdxA = refIdx      mvp = mvA
8x16, partition 0, refIdxA = refIdx      mvp = mvA
8x16, partition 1, refIdxC = refIdx      mvp = mvC
otherwise:
  if B and C are both not available and A is available:
                                         B and C take A's vector and index
  exactly one of refIdxA, refIdxB, refIdxC equals refIdx:
                                         mvp = that neighbour's vector
  otherwise                              mvp = the median of mvA, mvB, mvC, per component
```

"Not available" here is the partition's availability; an intra neighbour is
available, with index -1. A vector outside the range [[DEC-SCOPE-002]] states
refuses the stream.

## P_Skip {#DEC-SKIP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-MC-001 depends-on=DEC-PART-001,DEC-MVP-001 origin=h264#8.4.1.1 origin-status=paraphrase -->

A P_Skip macroblock MUST be predicted as one 16x16 partition with reference
index 0 and motion vector

```text ndf:normative
(0, 0)   when the macroblock A or B is not available, or
         refIdxA = 0 and mvA = (0, 0), or refIdxB = 0 and mvB = (0, 0)
mvp      otherwise, by DEC-MVP-001 with refIdx 0
```

with A and B the neighbours of [[DEC-PART-001]] at `(-1, 0)` and `(0, -1)`.

## Inter prediction {#DEC-MC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-RECON-001 depends-on=DEC-MVP-001,DEC-SKIP-001,DEC-RPL-001 origin=h264#8.4.2.2 origin-status=paraphrase -->

Each partition MUST be predicted from the reference picture its `refIdx` names
in RefPicList0 ([[DEC-RPL-001]]); an index naming no picture refuses the
stream. For a luma sample at frame position `(xP, yP)` and vector `(mx, my)`,
let `X = xP + (mx >> 2)`, `Y = yP + (my >> 2)`, `fx = mx & 3`, `fy = my & 3`, and
`R(i, j)` the reference sample at `(min(16W - 1, max(0, X + i)),
min(16H - 1, max(0, Y + j)))`. With the six-tap sum
`T(a..f) = a - 5b + 20c + 20d - 5e + f`:

```text ndf:normative
b1(i, j) = T( R(i-2,j) .. R(i+3,j) )          Bh(i, j) = Clip1( (b1(i, j) + 16) >> 5 )
h1(i, j) = T( R(i,j-2) .. R(i,j+3) )          Bv(i, j) = Clip1( (h1(i, j) + 16) >> 5 )
J(i, j)  = Clip1( ( T( b1(i,j-2) .. b1(i,j+3) ) + 512 ) >> 10 )
avg(u, v) = (u + v + 1) >> 1

fx \ fy  0                     1                         2                        3
0        R(0,0)                avg(R(0,0), Bv(0,0))      Bv(0,0)                  avg(Bv(0,0), R(0,1))
1        avg(R(0,0), Bh(0,0))  avg(Bh(0,0), Bv(0,0))     avg(Bv(0,0), J(0,0))     avg(Bv(0,0), Bh(0,1))
2        Bh(0,0)               avg(Bh(0,0), J(0,0))      J(0,0)                   avg(J(0,0), Bh(0,1))
3        avg(Bh(0,0), R(1,0))  avg(Bh(0,0), Bv(1,0))     avg(J(0,0), Bv(1,0))     avg(Bv(1,0), Bh(0,1))
```

A chroma sample at chroma position `(xC, yC)` of the same partition takes
`X = xC + (mx >> 3)`, `Y = yC + (my >> 3)`, `fx = mx & 7`, `fy = my & 7`, its
reference samples clipped to `8W x 8H`, and MUST be

```text ndf:normative
( (8-fx)(8-fy) R(0,0) + fx (8-fy) R(1,0) + (8-fx) fy R(0,1) + fx fy R(1,1) + 32 ) >> 6
```

The reference sample positions are clipped, so a vector MAY point outside the
picture by any amount the range allows.
