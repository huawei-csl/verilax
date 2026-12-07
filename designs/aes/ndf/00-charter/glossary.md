# Glossary — AES-128 Encryption Accelerator

Definitions of the terms of art the rest of the tree uses. Where FIPS 197 defines
the term, the definition here is the standard's.

## Block, key and byte order {#DEF-BLOCK-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=fips-197#3.1 origin-status=interpretation -->

A **block** is a sequence of 16 bytes, numbered 0 to 15; the **key** is likewise
16 bytes. The standard numbers the bytes of a sequence in the order they are
written; what it does not fix is how that sequence sits on a 128-bit port, and
this tree fixes it:

```text ndf:normative
byte n of a 16-byte sequence = port bits [127 - 8n : 120 - 8n]      n = 0 .. 15
```

Byte 0 is the most significant byte of the port, so a block or key written as a
string of 32 hexadecimal digits in the standard reads, digit for digit, as the
128-bit port value. Within a byte the most significant bit is the coefficient of
`x^7` ([[AES-GF-001]]).

## XOR {#DEF-XOR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

**XOR** is the bitwise exclusive OR of two values of equal width. It is addition
in the field ([[AES-GF-001]]) applied to every byte at once, which is why the
standard writes key addition and this tree's datapath clauses write XOR for the
same operation.

## State {#DEF-STATE-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=fips-197#3.4 origin-status=paraphrase -->

The **state** is the 16-byte intermediate value of the cipher, arranged as four
rows and four columns of bytes: `s[r][c]`, row `r = 0..3`, column `c = 0..3`. A
block enters and leaves the state column by column ([[AES-STATE-001]]). A
**column** of the state is also a 32-bit **word**, its row-0 byte most
significant.

## Round and round key {#DEF-ROUND-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=fips-197#5.1 origin-status=paraphrase -->

The cipher applies an initial key addition and then ten **rounds**, numbered 1 to
10. **Round key** `j`, for `j = 0..10`, is the four key-schedule words
`w[4j] .. w[4j+3]` ([[KEY-EXP-001]]); round key 0 is the key itself and is the
one the initial addition uses. Round 10 is the **final round** and differs from
the others in omitting one transformation ([[AES-CIPHER-001]]).

## Request, result, busy {#DEF-REQ-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

A **request** is one key and one plaintext block presented together. A request
is **accepted** in a cycle in which `in_valid` and `in_ready` are both high
([[IO-IN-001]]); the request index `n` counts accepted requests from 0. The
**result** of request `n` is its ciphertext block. The block is **busy** from the
cycle after a request is accepted until the cycle before its result is presented
— ten cycles — and is **idle** otherwise ([[AES-LAT-001]]).
