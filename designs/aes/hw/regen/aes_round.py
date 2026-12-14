"""One round of AES-128 and one step of its key schedule — the two combinational
parts of ARCH-BLOCK-001, each instantiated exactly once by `aes128_top`.

    RoundFunction(state, round_key, final)
        = ShiftRows(SubBytes(state))              XOR round_key    final = 1   (round 10)
        = MixColumns(ShiftRows(SubBytes(state)))  XOR round_key    final = 0   (rounds 1 .. 9)

    KeyStep(rkey, j)
        = w[4j] .. w[4j+3] from w[4j-4] .. w[4j-1] = rkey              (ARCH-KEY-001)

**The layout every slice below uses.** A 128-bit value carries sixteen bytes,
byte `n` at port bits `[127-8n : 120-8n]` (DEF-BLOCK-001) — pyCircuit's
`value[120-8n : 128-8n]`, bit 0 being the least significant. The state holds
`s[r][c] = byte r+4c` (AES-STATE-001), so a column of the state is a 32-bit
word, bytes `4c .. 4c+3`, row 0 most significant (DEF-STATE-001), and a round
key is the four words `w[4j] .. w[4j+3]` with `w[4j]` most significant
(AES-ARK-001). Nothing below re-orders bytes except ShiftRows, which is the one
place the standard does.

**Why every byte is a named statement.** Capture parses this file and runs
none of it (`toolchains/pycircuit6/docs/development/agent-frontend-guide.md`),
and each Module call site is one instance, so the sixteen S-boxes of SubBytes
and the four of the key step are written as twenty call sites rather than built
by a loop. The ShiftRows permutation is then the order the sixteen results are
concatenated in — wiring, no logic (AES-SHIFT-001).

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, `designs/aes/build/` is where generated files go,
and `hdl/scripts/gen-rtl.sh --design aes` is what compiles it.
"""

import pycircuit as ac

from aes_sbox import SBox

BLOCK_W = 128       # IO-SIG-001: key, pt and ct are 128 bits (CHR-INTENT-001: Nb = 4 words)


# ── The field, AES-GF-001 ─────────────────────────────────────────────────

def xtime(b: ac.u8) -> ac.u8:
    """`{02}·b`: a left shift by one bit, then an XOR with {1b} when the bit
    shifted out was 1 (AES-GF-001; {1b} is m(x) = x^8+x^4+x^3+x+1 without x^8)."""
    shifted: ac.u8 = b << 1
    reduced: ac.u8 = shifted ^ (0x1B if b[7:8] else 0)
    return reduced


def mix_column(col: ac.bits[32]) -> ac.bits[32]:
    """One column times AES-MIX-001's matrix. `{03}·a` is `{02}·a + a`
    (AES-GF-001), so each output byte is five terms XORed:

        s'0 = {02}a0 + {03}a1 +     a2 +     a3
        s'1 =     a0 + {02}a1 + {03}a2 +     a3
        s'2 =     a0 +     a1 + {02}a2 + {03}a3
        s'3 = {03}a0 +     a1 +     a2 + {02}a3
    """
    a0 = col[24:32]
    a1 = col[16:24]
    a2 = col[8:16]
    a3 = col[0:8]
    x0 = xtime(a0)
    x1 = xtime(a1)
    x2 = xtime(a2)
    x3 = xtime(a3)
    m0 = x0 ^ x1 ^ a1 ^ a2 ^ a3
    m1 = a0 ^ x1 ^ x2 ^ a2 ^ a3
    m2 = a0 ^ a1 ^ x2 ^ x3 ^ a3
    m3 = x0 ^ a0 ^ a1 ^ a2 ^ x3
    return ac.concat(m0, m1, m2, m3)


# ── The round function, ARCH-ROUND-001 ────────────────────────────────────

@ac.module
def RoundFunction(state: ac.bits[BLOCK_W], round_key: ac.bits[BLOCK_W],
                  final: ac.u1) -> ac.bits[BLOCK_W]:
    """The state after round `j`, from the state after round `j-1` and round key `j`.

    `final` is high in round 10 only, which omits MixColumns (AES-CIPHER-001).
    """
    # SubBytes (AES-SUB-001): sixteen S-boxes, one per byte n of the state,
    # each independent of the other fifteen. sb<n> = S(byte n).
    sb0 = SBox(state[120:128])
    sb1 = SBox(state[112:120])
    sb2 = SBox(state[104:112])
    sb3 = SBox(state[96:104])
    sb4 = SBox(state[88:96])
    sb5 = SBox(state[80:88])
    sb6 = SBox(state[72:80])
    sb7 = SBox(state[64:72])
    sb8 = SBox(state[56:64])
    sb9 = SBox(state[48:56])
    sb10 = SBox(state[40:48])
    sb11 = SBox(state[32:40])
    sb12 = SBox(state[24:32])
    sb13 = SBox(state[16:24])
    sb14 = SBox(state[8:16])
    sb15 = SBox(state[0:8])

    # ShiftRows (AES-SHIFT-001): s'[r][c] = s[r][(c+r) mod 4], so output byte
    # r+4c is input byte r + 4((c+r) mod 4). Column c of the result, rows 0..3:
    #   c=0: bytes  0  5 10 15     c=1: bytes  4  9 14  3
    #   c=2: bytes  8 13  2  7     c=3: bytes 12  1  6 11
    col0 = ac.concat(sb0, sb5, sb10, sb15)
    col1 = ac.concat(sb4, sb9, sb14, sb3)
    col2 = ac.concat(sb8, sb13, sb2, sb7)
    col3 = ac.concat(sb12, sb1, sb6, sb11)
    shifted = ac.concat(col0, col1, col2, col3)

    # MixColumns (AES-MIX-001), each column independently.
    mixed = ac.concat(mix_column(col0), mix_column(col1), mix_column(col2), mix_column(col3))

    # AddRoundKey (AES-ARK-001): one 128-bit XOR with w[4j] .. w[4j+3]. Round
    # 10 takes the ShiftRows result, rounds 1..9 the MixColumns one.
    body = shifted if final else mixed
    return body ^ round_key


# ── The key step, ARCH-KEY-001 ────────────────────────────────────────────

def rcon_byte(j: ac.u4) -> ac.u8:
    """`x^(j-1)` in the field, the leading byte of Rcon[j] (KEY-RCON-001), for
    j = 1 .. 10. The other codes of the 4-bit `round` (0, 11 .. 15) never reach
    an edge that loads `rkey` (ARCH-KEY-001, ARCH-CTRL-001); zero is what they
    give here."""
    value: ac.u8 = 0
    match j:
        case 1:
            value = 0x01
        case 2:
            value = 0x02
        case 3:
            value = 0x04
        case 4:
            value = 0x08
        case 5:
            value = 0x10
        case 6:
            value = 0x20
        case 7:
            value = 0x40
        case 8:
            value = 0x80
        case 9:
            value = 0x1B
        case 10:
            value = 0x36
    return value


@ac.module
def KeyStep(rkey: ac.bits[BLOCK_W], j: ac.u4) -> ac.bits[BLOCK_W]:
    """Round key `j` from round key `j-1`: KEY-EXP-001's recurrence four times.

        w[4j]   = w[4j-4] ^ SubWord(RotWord(w[4j-1])) ^ Rcon[j]
        w[4j+k] = w[4j+k-4] ^ w[4j+k-1]                  k = 1, 2, 3
    """
    w0 = rkey[96:128]
    w1 = rkey[64:96]
    w2 = rkey[32:64]
    w3 = rkey[0:32]

    # RotWord([a0, a1, a2, a3]) = [a1, a2, a3, a0], then SubWord: four S-boxes,
    # the last four of CON-RES-001's twenty.
    t0 = SBox(w3[16:24])
    t1 = SBox(w3[8:16])
    t2 = SBox(w3[0:8])
    t3 = SBox(w3[24:32])

    # Rcon[j] = [x^(j-1), {00}, {00}, {00}] touches the leading byte only.
    temp = ac.concat(t0 ^ rcon_byte(j), t1, t2, t3)

    # The chain of four word XORs (ARCH-KEY-001).
    n0 = w0 ^ temp
    n1 = w1 ^ n0
    n2 = w2 ^ n1
    n3 = w3 ^ n2
    return ac.concat(n0, n1, n2, n3)
