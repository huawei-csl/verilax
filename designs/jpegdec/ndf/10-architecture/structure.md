# Structure

Two parts and the one block that passes between them ([[D-0010]]). Every
storage element is a flip-flop: the implementation language admits no memory
macro.

## Structure {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=DEC-PROC-001 -->

The decoder MUST consist of exactly two parts, connected only as shown:

```text ndf:normative
front end   bytes in; marker segments, tables, entropy decoding, DC prediction,
            dequantisation; writes one coefficient at a time      ARCH-FE-001
transform   the coefficient buffer of one block, the inverse DCT, the output
            register; rows of samples out                         ARCH-XF-001

front end -> transform   coefficient write (position, value), block complete
                         (component, block origin, plane size), abort
transform -> front end   buffer free, idle
```

It MUST hold no line store and no frame store: no storage whose size depends on
the image's dimensions ([[CON-SIZE-001]]). At most one block's coefficients are
held. The front end MUST NOT write a coefficient of the next block until the
transform has read the last column of the previous one; once it has, the front
end decodes the next block while the transform finishes the rows of the last.

## The front end {#ARCH-FE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001 depends-on=DEC-HUFF-001,DEC-SCOPE-001,CON-RATE-001 -->

The front end MUST accept at most one byte per cycle, and in the entropy-coded
data MUST consume at most one bit per cycle ([[D-0009]]). It holds the tables
of [[DEC-SCOPE-001]] in this form:

```text ndf:normative
quantisation   4 tables x 64 entries x 8 bits, in zig-zag order
symbols        one store of 348 bytes: DC0 at 0..11, DC1 at 12..23,
               AC0 at 24..185, AC1 at 186..347
code limits    per table t and length l = 1..16, written as the counts arrive:
                 end[t][l] = first code of length l + L[l]                 17 bits
                 off[t][l] = (base of t + symbols shorter than l
                              - first code of length l) mod 512             9 bits
```

A Huffman code MUST be decoded one bit per cycle, comparing against one stored
limit per cycle:

```text ndf:normative
code = 0
for l = 1 .. 16:                      one cycle each
    code = 2 code + next bit
    if code < end[t][l]:  symbol = symbols[(code + off[t][l]) mod 512], stop
no match at l = 16: the stream is refused                         DEC-ERR-001
```

This is [[DEC-HUFF-001]]: a code that failed at every shorter length is at
least the first code of its length, so `code < end` alone places it in the
range assigned at that length, and the symbol index is below 348, so arithmetic
modulo 512 loses nothing. A coefficient MUST be dequantised by one multiplier,
the predicted or decoded value times its table entry, checked against
[[DEC-RANGE-001]], and written at its zig-zag position.

## The transform {#ARCH-XF-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001 depends-on=DEC-IDCT-001,DEC-RANGE-001,IO-OUT-001 -->

The transform MUST compute [[DEC-IDCT-001]] with one unit that performs one
one-dimensional pass on eight values, used sixteen times per block:

```text ndf:normative
coefficient buffer   64 x 12 bits, zig-zag order, and a 64-bit written mask;
                     an unwritten position reads as zero; cleared when read
pass unit            two pipeline stages: the input sums and the twelve
                     constant products, then the combination and rounding
                     shift; arithmetic modulo 2^33, the rounding constant
                     2^(s-1) added into e0 and e1
pass 1               column u = 0..7 per cycle, inputs 12 bits, s = 11,
                     outputs the 17-bit values g[0..7][u]
transposition array  8 rows x 8 values x 17 bits; pass 1 shifts each row by
                     one value and inserts g[y][u] at its end; pass 2 reads
                     row 0 and shifts every row up by one
pass 2               row y = 0..7 per cycle, inputs 17 bits, s = 18; the
                     15-bit result p, sample = min(255, max(0, p + 128))
output register      one row of eight samples and its tags     IO-OUT-001
```

The widths are exact for every block within [[DEC-RANGE-001]] ([[D-0011]]):
with every input in -2048..2047 no output of the first pass, before its shift,
exceeds 28 signed bits, and no output of the second exceeds 33, so computing
modulo 2^33 and keeping the shifted bits loses nothing. Pass 1 of a block MUST
NOT start before pass 2 of the block before it has read its last row; pass 2
MUST hold, and not overwrite, a row the output register cannot yet take.

## Reset {#ARCH-RESET-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001 depends-on=IO-SIG-001 -->

`rst` is synchronous and active high, and one cycle of it is enough. After it
the decoder MUST be looking for an SOI marker, with no row presented, no table
defined, no frame header and no pulse on `frame_done` or `frame_error`. The
table contents, the coefficient values and the transposition array MAY keep
any value across a reset: each is written before it is read, and whether it
has been is held in state that reset clears.
