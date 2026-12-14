# Behaviour — the deblocking filter

The in-loop filter over a reconstructed picture. Its result is what is
announced and what later pictures predict from.

## The filtering process {#DEC-DBF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-002 depends-on=DEC-BS-001,DEC-DBT-001,DEC-DBFL-001 origin=h264#8.7 origin-status=paraphrase -->

Once every macroblock of a picture is reconstructed, the macroblocks MUST be
filtered one at a time in address order, each edge in place on the result of
the edges before it. For each macroblock whose slice has
`disable_deblocking_filter_idc` not equal to 1:

```text ndf:normative
luma     the vertical edges x = 0, 4, 8, 12 left to right, each over 16 rows;
         then the horizontal edges y = 0, 4, 8, 12 top to bottom, each over 16 columns
chroma   each plane: the vertical edges x = 0, 4, then the horizontal edges
         y = 0, 4, each over 8 samples
edge 0   (the macroblock's left or top edge) is filtered only when
         the macroblock A (left) or B (above) exists in the frame, and, if the
         slice's disable_deblocking_filter_idc = 2, is available (DEF-NB-001)
```

Across a vertical edge the samples of a row are `p3 p2 p1 p0 | q0 q1 q2 q3`,
`p0` the one left of the edge; across a horizontal edge those of a column, `p0`
the one above. The thresholds and offsets are the current macroblock's slice's,
the macroblock that holds `q0`.

## Boundary strength {#DEC-BS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-DBF-001 origin=h264#8.7.2.1 origin-status=paraphrase -->

Each luma edge MUST be filtered in segments of four samples, the segment's `bS`
decided by the two 4x4 blocks on either side of it, the first rule that holds:

```text ndf:normative
4   edge 0, and either macroblock is intra
3   either macroblock is intra
2   either 4x4 luma block has a non-zero coefficient (TotalCoeff > 0)
1   the two blocks predict from different reference pictures, or their motion
    vectors differ by 4 or more (quarter samples) in either component
0   otherwise: the segment is not filtered
```

"Different reference pictures" compares the pictures, not their indices: two
blocks whose indices differ but name one picture predict from the same. A chroma
edge sample `k` takes the `bS` of luma edge sample `2k` of the edge at twice its
position (chroma edge 0 with luma edge 0, chroma 4 with luma 8).

## Thresholds {#DEC-DBT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-DBF-001 depends-on=DEC-QP-001 origin=h264#8.7.2.2 origin-status=verbatim -->

For each edge, with `qPp` and `qPq` the QPY of the macroblocks holding `p0` and
`q0` (0 for an I_PCM macroblock) — for a chroma edge each converted to QPC by
[[DEC-QP-001]] with the current slice's `chroma_qp_index_offset` — MUST hold:

```text ndf:normative
qPav   = (qPp + qPq + 1) >> 1
indexA = min(51, max(0, qPav + 2 slice_alpha_c0_offset_div2))
indexB = min(51, max(0, qPav + 2 slice_beta_offset_div2))
alpha  = A[indexA],  beta = B[indexB],  tC0 = T[indexA][bS - 1]  for bS 1..3

index  0..15  16  17  18  19  20  21  22  23  24  25  26  27  28  29  30  31  32  33
A         0    4   4   5   6   7   8   9  10  12  13  15  17  20  22  25  28  32  36
B         0    2   2   2   3   3   3   3   4   4   4   6   6   7   7   8   8   9   9
index     34  35  36  37  38  39  40  41  42  43  44  45  46  47  48  49  50  51
A         40  45  50  56  63  71  80  90 101 113 127 144 162 182 203 226 255 255
B         10  10  11  11  12  12  13  13  14  14  15  15  16  16  17  17  18  18

T[index] for bS = 1, 2, 3:
  0..16   0 0 0    17  0 0 1    18  0 0 1    19  0 0 1    20  0 0 1    21  0 1 1
  22  0 1 1    23  1 1 1    24  1 1 1    25  1 1 1    26  1 1 1    27  1 1 2
  28  1 1 2    29  1 1 2    30  1 1 2    31  1 2 3    32  1 2 3    33  2 2 3
  34  2 2 4    35  2 3 4    36  2 3 4    37  3 3 5    38  3 4 6    39  3 4 6
  40  4 5 7    41  4 5 8    42  4 6 9    43  5 7 10   44  6 8 11   45  6 8 13
  46  7 10 14  47  8 11 16  48  9 12 18  49  10 13 20 50  11 15 23  51  13 17 25
```

## The edge filters {#DEC-DBFL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-DBF-001 depends-on=DEC-BS-001,DEC-DBT-001 origin=h264#8.7.2.3,8.7.2.4 origin-status=paraphrase -->

A row (or column) of an edge segment with `bS > 0` MUST be filtered exactly when
`|p0 - q0| < alpha`, `|p1 - p0| < beta` and `|q1 - q0| < beta`, and then as
follows, every input being the sample before this row's filtering:

```text ndf:normative
ap = |p2 - p0|,  aq = |q2 - q0|          (luma only)

bS < 4:
  tC    = tC0 + (ap < beta) + (aq < beta)            luma
          tC0 + 1                                    chroma
  delta = min(tC, max(-tC, (((q0 - p0) << 2) + (p1 - q1) + 4) >> 3))
  p0'   = Clip1(p0 + delta),   q0' = Clip1(q0 - delta)
  luma, if ap < beta:  p1' = p1 + min(tC0, max(-tC0, (p2 + ((p0 + q0 + 1) >> 1) - (p1 << 1)) >> 1))
  luma, if aq < beta:  q1' = q1 + min(tC0, max(-tC0, (q2 + ((p0 + q0 + 1) >> 1) - (q1 << 1)) >> 1))

bS = 4, luma:
  if ap < beta and |p0 - q0| < (alpha >> 2) + 2:
      p0' = (p2 + 2 p1 + 2 p0 + 2 q0 + q1 + 4) >> 3
      p1' = (p2 + p1 + p0 + q0 + 2) >> 2
      p2' = (2 p3 + 3 p2 + p1 + p0 + q0 + 4) >> 3
  else:
      p0' = (2 p1 + p0 + q1 + 2) >> 2
  and the same for q with p and q exchanged (aq for ap)

bS = 4, chroma:
  p0' = (2 p1 + p0 + q1 + 2) >> 2,   q0' = (2 q1 + q0 + p1 + 2) >> 2
```

Samples not named keep their values.
