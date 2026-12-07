# Behaviour — the decoding process

What the decoder computes from a stream: the subset of ITU-T T.81 it decodes,
restated so that the golden model can be written from this file, and the one
thing T.81 does not fix — the arithmetic of the inverse DCT ([[D-0002]]).

## The streams inside the boundary {#DEC-SCOPE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=t81#B origin-status=interpretation -->

A stream is **inside the boundary** when it is, in this order: `SOI`; any number
of `DQT`, `DHT`, `DRI`, `APPn` and `COM` segments and exactly one `SOF0`; one
`SOS` followed by its entropy-coded data; `EOI`. And when ([[D-0003]]):

```text ndf:normative
sample precision          8 bits
quantisation tables       8-bit entries, destinations 0..3
Huffman tables            DC and AC, destinations 0..1
components                1, or 3
sampling factors (H x V)  1 component:  taken as 1 x 1 whatever the header says
                          3 components: first 1x1, 2x1, 1x2 or 2x2; the other two 1x1
scans                     one, holding every component in frame-header order,
                          Ss = 0, Se = 63, Ah = Al = 0
width, height             1 .. 65535 each
```

`APPn` and `COM` segments MUST be skipped without effect. The decoder MUST NOT
produce a frame for any other stream; what it does instead is not decided
([[Q-001]]).

## The decoding process {#DEC-PROC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=DEC-SCOPE-001,DEC-HUFF-001,DEC-DC-001,DEC-COEF-001,DEC-ZZ-001,DEC-IDCT-001,DEC-OUT-001 origin=t81#F.2 origin-status=paraphrase -->

For a stream inside the boundary the decoder MUST produce exactly the frame this
process defines:

```text ndf:normative
Hmax, Vmax   = the largest sampling factors in the frame
MCUs         = ceil(width / (8 Hmax))  across,  ceil(height / (8 Vmax))  down,
               coded left to right, top to bottom
one MCU      = for each component in order: its V rows of H blocks, row by row
one block    = 64 quantised coefficients: the DC value, then AC values 1..63
               in zig-zag order                          DEC-DC-001, DEC-COEF-001
coefficient  = quantised value x the table entry at the same zig-zag position
samples      = the inverse DCT of the block                       DEC-IDCT-001
```

With a restart interval of `Ri > 0` MCUs, a marker `RSTm` follows every `Ri`
MCUs but the last group, `m` counting 0..7 cyclically; the coded data before it
is padded to a byte boundary, and decoding resumes after it with every DC
prediction at zero. A byte `FF` in coded data is followed by a stuffed `00`,
which is discarded.

## Huffman codes {#DEC-HUFF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-001 origin=t81#C origin-status=paraphrase -->

A Huffman table is given as sixteen counts `L1..L16` and a list of symbols.
Codes MUST be assigned in list order, shortest length first:

```text ndf:normative
code = 0
for length = 1 .. 16:
    the next L[length] symbols take the codes code, code + 1, ...   (length bits each)
    code = (code after the last one assigned) x 2
```

Bits are read most significant first from each byte.

## Coefficient values {#DEC-COEF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-001 depends-on=DEC-HUFF-001 origin=t81#F.2.2 origin-status=paraphrase -->

A value of category `s` is `s` further bits `v`, read as an unsigned number, and
MUST decode as:

```text ndf:normative
value = v                    if v >= 2^(s-1)
value = v - 2^s + 1          otherwise                 (s = 0: value = 0)
```

An AC symbol is a byte `RRRRSSSS`: skip `RRRR` zero coefficients, then one
coefficient of category `SSSS` (1..10). `00` ends the block with every remaining
coefficient zero; `F0` skips sixteen zeros. A DC symbol is a category 0..11.

## DC prediction {#DEC-DC-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-001 depends-on=DEC-COEF-001 origin=t81#F.2.2.1 origin-status=paraphrase -->

The DC value of a block MUST be the decoded difference added to the DC value of
the previous block **of the same component**, in coding order. The prediction is
zero at the start of the scan and after every restart marker.

## Zig-zag order {#DEC-ZZ-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-PROC-001 origin=t81#A.3.6 origin-status=paraphrase -->

Position `k = 0..63` of a block's coded sequence, and of a quantisation table,
MUST map to vertical frequency `v` and horizontal frequency `u` by walking the
anti-diagonals `u + v = 0, 1, … 14` in turn, even diagonals from bottom-left to
top-right and odd ones from top-right to bottom-left:

```text ndf:normative
k        0      1      2      3      4      5      6    ...   63
(v, u)  (0,0)  (0,1)  (1,0)  (2,0)  (1,1)  (0,2)  (0,3) ...  (7,7)
```

## The inverse DCT, in integers {#DEC-IDCT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 -->

The samples of a block MUST be computed from its dequantised coefficients
`F[v][u]` by exactly this arithmetic, in integers wide enough not to overflow:

```text ndf:normative
M[x][u] = round( 2^13 x C(u)/2 x cos((2x+1) u pi / 16) )       C(0) = 1/sqrt(2), else 1

          |M| takes eight values:   u = 0     1     2     3     4     5     6     7
          M[0][u]                =  2896  4017  3784  3406  2896  2276  1567   799

pass 1, each column u:   g[y][u] = ( SUM over v of M[y][v] x F[v][u]  +  2^10 ) >> 11
pass 2, each row y:      p[y][x] = ( SUM over u of M[x][u] x g[y][u]  +  2^14 ) >> 15
sample[y][x]             = min( 255, max( 0, p[y][x] + 128 ) )
```

`>>` is an arithmetic shift, rounding toward minus infinity. The two shifts sum
to 26, twice the scale of `M`.

This is this tree's own choice and not T.81's, which defines the transform over
the reals ([[D-0002]]). An implementation MAY compute it by any structure — a
factored transform, shared multipliers, distributed arithmetic — provided every
sample equals the one above for every input; "close to" is not conformance
([[CHR-SCOPE-002]]).

## The decoded frame {#DEC-OUT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=DEC-SCOPE-001 -->

The result of decoding MUST be one plane of 8-bit samples per component, in
frame-header order, each at its own resolution:

```text ndf:normative
plane width  = ceil( width  x H / Hmax )
plane height = ceil( height x V / Vmax )
```

taken from the top-left of the component's decoded blocks; samples beyond those
dimensions are discarded. The decoder MUST NOT upsample a subsampled plane and
MUST NOT convert between colour spaces: the planes are the stream's own
components, whatever they mean ([[D-0003]]).
