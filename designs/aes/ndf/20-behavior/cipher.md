# Behaviour — the cipher

FIPS-197's Cipher and KeyExpansion for a 128-bit key, restated in full so that an
implementation can be built from this tree with the standard closed. Every
clause that restates carries its `origin=`; where one disagrees with the
standard, the clause is wrong. The latency clause at the end is this tree's own.

## The field GF(2^8) {#AES-GF-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=fips-197#4 origin-status=paraphrase -->

A byte `b7 b6 … b0` is the polynomial `b7·x^7 + … + b1·x + b0` with coefficients
in GF(2), and is written as two hexadecimal digits in braces, `{b7…b4 b3…b0}`.

```text ndf:normative
addition          a + b  =  a XOR b, bit by bit
multiplication    a · b  =  the polynomial product, reduced modulo
                            m(x) = x^8 + x^4 + x^3 + x + 1        ({01}{1b})
inverse           a^-1   =  the b with a · b = {01}, for a != {00}
```

Multiplication by `x`, `{02}`, is a left shift by one bit followed by an XOR with
`{1b}` when the bit shifted out was 1. Every product this tree needs is a sum of
such steps: `{03}·a = {02}·a + a`.

## The S-box {#AES-SBOX-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=AES-GF-001 origin=fips-197#5.1.1 origin-status=paraphrase -->

The S-box MUST be the function of one byte that takes the multiplicative inverse
in the field, with `{00}` mapped to itself, and then applies an affine
transformation over GF(2) to the bits `b0..b7` of the result:

```text ndf:normative
b'[i] = b[i] XOR b[(i+4) mod 8] XOR b[(i+5) mod 8] XOR b[(i+6) mod 8]
             XOR b[(i+7) mod 8] XOR c[i]            i = 0 .. 7,  c = {63}

S({00}) = {63}      S({53}) = {ed}      S({ff}) = {16}
```

The three values are the definition evaluated, given so that a transcription can
be checked at a glance; the definition is the two lines above them. The S-box is
a permutation of the 256 byte values ([[VER-SBOX-001]]).

## State layout {#AES-STATE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=DEF-BLOCK-001,DEF-STATE-001 origin=fips-197#3.4 origin-status=paraphrase -->

The plaintext block MUST enter the state, and the ciphertext block MUST leave
it, column by column:

```text ndf:normative
s[r][c]       = in[r + 4c]         r = 0 .. 3,  c = 0 .. 3
out[r + 4c]   = s[r][c]
```

`in[n]` and `out[n]` are byte `n` of the block ([[DEF-BLOCK-001]]). Column `c` of
the state is therefore bytes `4c .. 4c+3` of the block, and port bits
`[127 - 32c : 96 - 32c]`.

## SubBytes {#AES-SUB-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=AES-CIPHER-001 depends-on=AES-SBOX-001 origin=fips-197#5.1.1 origin-status=paraphrase -->

SubBytes MUST replace every byte of the state by its S-box value, each byte
independently of the other fifteen: `s'[r][c] = S(s[r][c])`.

## ShiftRows {#AES-SHIFT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=AES-CIPHER-001 origin=fips-197#5.1.2 origin-status=paraphrase -->

ShiftRows MUST rotate row `r` of the state left by `r` byte positions:

```text ndf:normative
s'[r][c] = s[r][(c + r) mod 4]          r = 0 .. 3,  c = 0 .. 3
```

Row 0 does not move. It is a permutation of byte positions and contains no
logic.

## MixColumns {#AES-MIX-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=AES-CIPHER-001 depends-on=AES-GF-001 origin=fips-197#5.1.3 origin-status=paraphrase -->

MixColumns MUST transform each column of the state independently, as a
multiplication in the field by a fixed matrix:

```text ndf:normative
s'[0][c] = {02}·s[0][c] + {03}·s[1][c] +      s[2][c] +      s[3][c]
s'[1][c] =      s[0][c] + {02}·s[1][c] + {03}·s[2][c] +      s[3][c]
s'[2][c] =      s[0][c] +      s[1][c] + {02}·s[2][c] + {03}·s[3][c]
s'[3][c] = {03}·s[0][c] +      s[1][c] +      s[2][c] + {02}·s[3][c]
```

## AddRoundKey {#AES-ARK-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=AES-CIPHER-001 depends-on=KEY-EXP-001 origin=fips-197#5.1.4 origin-status=paraphrase -->

AddRoundKey with round key `j` MUST add, in the field, one key-schedule word to
each column of the state:

```text ndf:normative
[s'[0][c], s'[1][c], s'[2][c], s'[3][c]] = [s[0][c], s[1][c], s[2][c], s[3][c]] XOR w[4j + c]
```

with the most significant byte of the word against row 0. Laid on the port this
is one 128-bit XOR of the state with `w[4j] w[4j+1] w[4j+2] w[4j+3]`
concatenated, `w[4j]` most significant.

## The cipher {#AES-CIPHER-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=AES-STATE-001,KEY-EXP-001 origin=fips-197#5.1 origin-status=paraphrase -->

The ciphertext MUST be the result of this sequence and no other:

```text ndf:normative
state = in                                              AES-STATE-001
state = AddRoundKey(state, 0)
for j = 1 .. 9:
    state = AddRoundKey(MixColumns(ShiftRows(SubBytes(state))), j)
state = AddRoundKey(ShiftRows(SubBytes(state)), 10)     no MixColumns
out   = state
```

Two worked examples from the standard, each a complete instance of the contract
(key, plaintext, ciphertext, as port values — [[DEF-BLOCK-001]]):

```text ndf:normative
2b7e151628aed2a6abf7158809cf4f3c   3243f6a8885a308d313198a2e0370734   3925841d02dc09fbdc118597196a0b32
000102030405060708090a0b0c0d0e0f   00112233445566778899aabbccddeeff   69c4e0d86a7b0430d8cdb78070b4c55a
```

The first is the standard's Appendix B, the second its Appendix C.1.

## Key expansion {#KEY-EXP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 depends-on=AES-SBOX-001,KEY-RCON-001 origin=fips-197#5.2 origin-status=paraphrase -->

The key schedule MUST be the 44 words `w[0] .. w[43]` defined by:

```text ndf:normative
w[i] = key bytes 4i .. 4i+3, byte 4i most significant             i = 0 .. 3

w[i] = w[i-4] XOR SubWord(RotWord(w[i-1])) XOR Rcon[i/4]          i = 4 .. 43, i mod 4 = 0
w[i] = w[i-4] XOR w[i-1]                                          i = 4 .. 43, i mod 4 != 0

RotWord([a0, a1, a2, a3]) = [a1, a2, a3, a0]
SubWord([a0, a1, a2, a3]) = [S(a0), S(a1), S(a2), S(a3)]
```

`[a0, a1, a2, a3]` is a word with `a0` its most significant byte. For the key of
the standard's Appendix A.1, `2b7e1516 28aed2a6 abf71588 09cf4f3c`, the last word
is `w[43] = b6630ca6`.

## Round constants {#KEY-RCON-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=KEY-EXP-001 depends-on=AES-GF-001 origin=fips-197#5.2 origin-status=paraphrase -->

`Rcon[j]` MUST be the word `[x^(j-1), {00}, {00}, {00}]`, the power taken in the
field:

```text ndf:normative
j         1   2   3   4   5   6   7   8   9   10
x^(j-1)   01  02  04  08  10  20  40  80  1b  36
```

## Latency {#AES-LAT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 -->

The result of a request accepted in cycle `t` MUST be presented first in cycle
`t + L`, and from then until it is taken ([[IO-OUT-001]]):

```text ndf:normative
L = 11 cycles        for every key and every plaintext
```

`L` does not depend on the data. It is one cycle for the load, which is also the
initial key addition, and one for each of the ten rounds ([[ARCH-ROUND-001]],
[[D-0002]]).
