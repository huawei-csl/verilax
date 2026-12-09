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
Huffman tables            DC and AC, destinations 0..1; a DC table of at most
                          12 symbols, an AC table of at most 162
components                1, or 3
sampling factors (H x V)  1 component:  taken as 1 x 1 whatever the header says
                          3 components: first 1x1, 2x1, 1x2 or 2x2; the other two 1x1
scans                     one, holding every component in frame-header order,
                          Ss = 0, Se = 63, Ah = Al = 0
width, height             1 .. 65535 each
coefficients              every dequantised value within DEC-RANGE-001
```

`APPn` and `COM` segments MUST be skipped without effect. The decoder MUST NOT
produce a frame for any other stream; what it does instead is
[[DEC-ERR-001]]'s. The table sizes are the two alphabets the baseline process
can decode, DC categories 0..11 and the 162 AC symbols ([[D-0008]]).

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

## The range of a coefficient {#DEC-RANGE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-SCOPE-001 depends-on=DEC-DC-001,DEC-COEF-001 -->

Every dequantised coefficient of a stream inside the boundary MUST lie in this
range; a stream that codes one outside it is outside the boundary:

```text ndf:normative
F = (quantised value) x (table entry)       -2048 <= F <= 2047
    the quantised DC value is the predicted one (DEC-DC-001)
```

No picture of 8-bit samples gives a coefficient near the bound: the forward DCT
of one is at most 1024 in magnitude, and quantisation moves it by at most half
a table entry ([[D-0011]]). The bound is what makes [[DEC-IDCT-001]]'s
arithmetic finite in hardware.

## The inverse DCT, in integers {#DEC-IDCT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-002 origin=ijg-jpeg#jidctint origin-status=paraphrase -->

The samples of a block MUST be computed from its dequantised coefficients
`F[v][u]` by exactly this arithmetic, in integers wide enough not to overflow.
One pass takes eight values `d0..d7` to eight, with a rounding shift `s`:

```text ndf:normative
even part    z  = (d2 + d6) x 4433
             e2 = z - d6 x 15137             e3 = z + d2 x 6270
             e0 = (d0 + d4) x 8192           e1 = (d0 - d4) x 8192
             a0 = e0 + e3     a1 = e1 + e2     a2 = e1 - e2     a3 = e0 - e3

odd part     z5 = (d7 + d3 + d5 + d1) x 9633
             z1 = -(d7 + d1) x 7373          z2 = -(d5 + d3) x 20995
             z3 = z5 - (d7 + d3) x 16069     z4 = z5 - (d5 + d1) x 3196
             b0 = d7 x  2446 + z1 + z3       b1 = d5 x 16819 + z2 + z4
             b2 = d3 x 25172 + z2 + z3       b3 = d1 x 12299 + z1 + z4

out0 .. out7 = ( a0+b3, a1+b2, a2+b1, a3+b0, a3-b0, a2-b1, a1-b2, a0-b3 ),
               each as  ( value + 2^(s-1) ) >> s

pass 1, each column u:   g[0..7][u] = pass( F[0..7][u] )    with s = 11
pass 2, each row y:      p[y][0..7] = pass( g[y][0..7] )    with s = 18
sample[y][x]             = min( 255, max( 0, p[y][x] + 128 ) )
```

`>>` is an arithmetic shift, rounding toward minus infinity. The twelve
multipliers are irrational constants of the transform scaled by 2^13 and
rounded; `8192` is 2^13 itself. Pass 1 keeps two fraction bits (13 - 2 = 11),
and pass 2 removes them with the transform's factor of eight (13 + 2 + 3 = 18).

This is not T.81's transform, which is defined over the reals, and it is not
this tree's invention either: it is the factorisation of Loeffler, Ligtenberg
and Moschytz with the scaling and rounding of the Independent JPEG Group's
"slow integer" inverse DCT ([[D-0004]]). A decoder built on that software
therefore produces these samples, and is the independent check of
[[VER-XDEC-001]]. An implementation MAY compute the samples by any structure —
shared multipliers, distributed arithmetic, a different factorisation —
provided every sample equals the one above for every input; "close to" is not
conformance ([[CHR-SCOPE-002]]).

The clause is defined for every integer input, and [[DEC-RANGE-001]] bounds the
inputs a stream can give it ([[D-0011]]). The equality with that software holds
inside that bound for every stream an encoder makes from a picture: its
vectorised builds use 16-bit intermediate values, and were observed to depart
from this arithmetic only once coefficient magnitudes pass those a forward DCT
of 8-bit samples can produce.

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

## Streams that are refused {#DEC-ERR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=DEC-SCOPE-001 depends-on=IO-IN-001,IO-OUT-001,IO-STAT-001 -->

A stream is refused exactly when the golden model raises an error for it
([[VER-MODEL-001]]). On the first accepted byte that makes the refusal certain
the decoder MUST, for that stream ([[D-0007]]):

```text ndf:normative
frame_error   high for exactly one cycle, with error_code set
frame_done    never
rows          none presented after the frame_error cycle
afterwards    every byte discarded up to the next SOI (FF D8), where
              decoding starts again with no table and no frame header
```

The rows of the stream taken before `frame_error` are not a frame. A stream
whose bytes simply stop is not refused; the decoder waits for more. Bytes
before an SOI — after reset, after `frame_done`, after a refusal — are
discarded the same way, and an `FF` among them may begin the SOI.

`error_code` names the class of refusal. Its values are informative, for
diagnosis, and conformance does not check them:

```text
1  a marker expected and not found, or a marker the boundary does not admit
2  a marker segment whose length disagrees with its content
3  a frame header outside DEC-SCOPE-001, or a second one
4  a quantisation or Huffman table outside DEC-SCOPE-001
5  a scan header outside DEC-SCOPE-001, or a scan before the frame header
6  no Huffman code matches 16 bits
7  a DC category above 11, or an AC symbol or run the baseline process forbids
8  a coefficient outside DEC-RANGE-001
9  entropy-coded data that ends inside an interval, or an interval followed by
   a marker other than the expected RSTm or EOI
```
