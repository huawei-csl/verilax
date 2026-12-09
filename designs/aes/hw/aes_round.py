"""One round of the cipher and one step of the key schedule, combinational —
ARCH-ROUND-001's round function and ARCH-KEY-001's key step.

Every value here is a 128-bit block in the port's byte order (DEF-BLOCK-001):
byte `n` of a block is bits `[127 - 8n : 120 - 8n]`, written `x[120 - 8n:128 - 8n]`
in pyCircuit's half-open slice, and the state byte `s[r][c]` is block byte
`r + 4c` (AES-STATE-001). So column `c` is bytes `4c .. 4c+3`, one 32-bit word
with row 0 on top, and a round key — four words `w[4j] .. w[4j+3]`, `w[4j]`
most significant — lies on the state column for column (AES-ARK-001).

Nothing here runs as Python: pyCircuit captures these helpers and inlines them,
so each byte, word and column is written out rather than built by a loop over
a list. That is why the sixteen S-box calls, the sixteen ShiftRows moves and
the four MixColumns columns appear as sixteen and four lines. It also captures
an expression as it is written: `a ^ b ^ c` is a chain, not a tree, so the
XORs on the critical path (CON-TIME-001) are parenthesised into balanced trees.

Written for `scripts/ndf2rtl.py`'s gate from `designs/aes/ndf/`. Committed
source, not a build artifact: nothing in the flow regenerates this file,
`designs/aes/build/` is where generated files go, and `scripts/flow.sh --design
aes impl-gate` is the stage that re-measures it.
"""

import pycircuit as ac

from aes_sbox import sbox


def xtime(b: ac.u8) -> ac.u8:
    """AES-GF-001: {02}·b — shift left one bit, and XOR {1b} when the bit
    shifted out was 1."""
    red: ac.u8 = 0x1B if b[7:8] else 0
    out: ac.u8 = (b << 1) ^ red
    return out


def mix_column_add(col: ac.bits[32], k: ac.bits[32]) -> ac.bits[32]:
    """AES-MIX-001 on one column, then AES-ARK-001's XOR with the round-key word
    `k` for that column, row 0 in the top byte of each:

        s'0 = {02}s0 + {03}s1 + s2 + s3 + k0        {03}a = {02}a + a
        s'1 = s0 + {02}s1 + {03}s2 + s3 + k1
        s'2 = s0 + s1 + {02}s2 + {03}s3 + k2
        s'3 = {03}s0 + s1 + s2 + {02}s3 + k3

    Each byte is one six-input XOR, written as a balanced tree. Python's `^`
    associates to the left, so `a ^ b ^ c ^ d` would be captured as a chain
    four deep; the parentheses make it three, and the round-key byte (which
    itself arrives one XOR after an S-box, ARCH-KEY-001) enters at the second
    level rather than the last.
    """
    s0: ac.u8 = col[24:32]
    s1: ac.u8 = col[16:24]
    s2: ac.u8 = col[8:16]
    s3: ac.u8 = col[0:8]
    d0 = xtime(s0)
    d1 = xtime(s1)
    d2 = xtime(s2)
    d3 = xtime(s3)
    k0: ac.u8 = k[24:32]
    k1: ac.u8 = k[16:24]
    k2: ac.u8 = k[8:16]
    k3: ac.u8 = k[0:8]
    r0 = ((d0 ^ d1) ^ (s1 ^ s2)) ^ (s3 ^ k0)
    r1 = ((s0 ^ d1) ^ (d2 ^ s2)) ^ (s3 ^ k1)
    r2 = ((s0 ^ s1) ^ (d2 ^ d3)) ^ (s3 ^ k2)
    r3 = ((d0 ^ s0) ^ (s1 ^ s2)) ^ (d3 ^ k3)
    out: ac.bits[32] = ac.concat(r0, r1, r2, r3)
    return out


def sub_shift(x: ac.bits[128]) -> ac.bits[128]:
    """AES-SHIFT-001 after AES-SUB-001, as one byte permutation of S-box outputs.

    Output byte `r + 4c` is S of input byte `r + 4((c + r) mod 4)`. The two
    commute (SubBytes is per byte, ShiftRows moves bytes), and this writes the
    move into the slice each S-box reads, so the permutation costs no logic.
    Listed output byte 0 (most significant) to 15.
    """
    out: ac.bits[128] = ac.concat(
        sbox(x[120:128]),   # out  0 = s[0][0] <- in  0
        sbox(x[80:88]),     # out  1 = s[1][0] <- in  5
        sbox(x[40:48]),     # out  2 = s[2][0] <- in 10
        sbox(x[0:8]),       # out  3 = s[3][0] <- in 15
        sbox(x[88:96]),     # out  4 = s[0][1] <- in  4
        sbox(x[48:56]),     # out  5 = s[1][1] <- in  9
        sbox(x[8:16]),      # out  6 = s[2][1] <- in 14
        sbox(x[96:104]),    # out  7 = s[3][1] <- in  3
        sbox(x[56:64]),     # out  8 = s[0][2] <- in  8
        sbox(x[16:24]),     # out  9 = s[1][2] <- in 13
        sbox(x[104:112]),   # out 10 = s[2][2] <- in  2
        sbox(x[64:72]),     # out 11 = s[3][2] <- in  7
        sbox(x[24:32]),     # out 12 = s[0][3] <- in 12
        sbox(x[112:120]),   # out 13 = s[1][3] <- in  1
        sbox(x[72:80]),     # out 14 = s[2][3] <- in  6
        sbox(x[32:40]),     # out 15 = s[3][3] <- in 11
    )
    return out


def mix_columns_add(x: ac.bits[128], k: ac.bits[128]) -> ac.bits[128]:
    """AES-MIX-001 then AES-ARK-001, on all four columns; column 0 is the top
    word of both the state and the round key."""
    out: ac.bits[128] = ac.concat(
        mix_column_add(x[96:128], k[96:128]),
        mix_column_add(x[64:96], k[64:96]),
        mix_column_add(x[32:64], k[32:64]),
        mix_column_add(x[0:32], k[0:32]),
    )
    return out


def key_step(rkey: ac.bits[128], rcon: ac.u8) -> ac.bits[128]:
    """ARCH-KEY-001's KeyStep: round key j from round key j-1 and Rcon[j].

    KEY-EXP-001's recurrence four times, with `rkey` as w[4j-4] .. w[4j-1]:

        t      = SubWord(RotWord(w[4j-1])) XOR Rcon[j]
        w[4j]   = w[4j-4] XOR t
        w[4j+i] = w[4j+i-4] XOR w[4j+i-1]           i = 1 .. 3

    Unrolled, w[4j+i] is t XOR the XOR of w[4j-4] .. w[4j-4+i]: the chain of
    four word XORs is the same function as four prefix XORs of the old words,
    each finished by one XOR with t. Written that way the prefixes are computed
    beside the S-boxes rather than after them, so the S-box output passes one
    XOR here, not four (CON-TIME-001 names this path).

    RotWord([a0, a1, a2, a3]) = [a1, a2, a3, a0], a0 the top byte; SubWord
    applies the S-box to each byte. Rcon[j] = [rcon, 00, 00, 00] (KEY-RCON-001).
    """
    w0: ac.bits[32] = rkey[96:128]
    w1: ac.bits[32] = rkey[64:96]
    w2: ac.bits[32] = rkey[32:64]
    w3: ac.bits[32] = rkey[0:32]
    t: ac.bits[32] = ac.concat(
        sbox(w3[16:24]) ^ rcon,     # a1, with Rcon's one non-zero byte
        sbox(w3[8:16]),             # a2
        sbox(w3[0:8]),              # a3
        sbox(w3[24:32]),            # a0
    )
    p1 = w0 ^ w1
    p2 = p1 ^ w2
    p3 = p2 ^ w3
    out: ac.bits[128] = ac.concat(w0 ^ t, p1 ^ t, p2 ^ t, p3 ^ t)
    return out


def rcon_of(rnd: ac.u4) -> ac.u8:
    """KEY-RCON-001: x^(j-1) in the field, for the round j the next edge computes.

    Read off the clause's table, 01 02 04 08 10 20 40 80 1b 36 for j = 1 .. 10.
    A round outside 1 .. 10 computes nothing that is kept (ARCH-CTRL-001), so
    its value is free; it is 00.
    """
    out: ac.u8 = 0
    match rnd:
        case 1:
            out = 0x01
        case 2:
            out = 0x02
        case 3:
            out = 0x04
        case 4:
            out = 0x08
        case 5:
            out = 0x10
        case 6:
            out = 0x20
        case 7:
            out = 0x40
        case 8:
            out = 0x80
        case 9:
            out = 0x1B
        case 10:
            out = 0x36
    return out
