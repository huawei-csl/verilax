"""The golden model of AES-128 encryption — VER-MODEL-001, VER-MODEL-002.

    golden(key, pt) -> ct          key, pt, ct  128-bit ints, DEF-BLOCK-001's byte order
    round_states(key, pt) -> [11]  the state after the AddRoundKey of rounds 0 .. 10

A direct transcription of the cipher clauses of `designs/aes/ndf/20-behavior/
cipher.md` and nothing else: the field (AES-GF-001), the S-box from its
definition (AES-SBOX-001), the state layout (AES-STATE-001), the four
transformations (AES-SUB-001, AES-SHIFT-001, AES-MIX-001, AES-ARK-001), the
sequence (AES-CIPHER-001) and the key schedule (KEY-EXP-001, KEY-RCON-001).

The three properties VER-MODEL-001 asks of an oracle, and how each holds here:

1. **Independence.** This file imports the standard library and nothing else:
   no module of the implementation, no generated Verilog, no simulation. It
   lives under `designs/aes/hw/regen/tests/` because that is where this
   regeneration's tests go, which the clause's wording ("no import that
   resolves under designs/aes/hw/") did not anticipate — Q-005.
2. **No table.** The S-box is computed from the inverse and the affine map at
   import time; the 256 values appear nowhere in this file as literals. The
   three values AES-SBOX-001 states are checked by `test_aes_model.py`, not
   used here.
3. **No library.** No cryptographic library is called. `test_aes_kat.py` uses
   one as a second opinion on this model, which is exactly what VER-MODEL-001
   allows a library to be.

The state is kept the way the standard keeps it — `s[r][c]`, four rows of four
bytes — rather than as a 128-bit integer, so that each transformation reads as
its clause does and a transcription error cannot hide in a shift amount.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

NK = 4      # CHR-INTENT-001: key length, 32-bit words
NB = 4      # CHR-INTENT-001: block size, 32-bit words
NR = 10     # CHR-INTENT-001: rounds

# AES-GF-001: m(x) = x^8 + x^4 + x^3 + x + 1, {01}{1b}; the low byte {1b} is
# what is XORed in after a shift that carries out of x^7.
REDUCE = 0x1B

# AES-SBOX-001: the affine constant c = {63}.
AFFINE_C = 0x63


# ── The field GF(2^8), AES-GF-001 ─────────────────────────────────────────

def xtime(a: int) -> int:
    """`{02}·a`: a left shift by one bit, then XOR {1b} if the bit shifted out was 1."""
    shifted = (a << 1) & 0xFF
    return shifted ^ REDUCE if a & 0x80 else shifted


def gf_mul(a: int, b: int) -> int:
    """`a · b`, as a sum of `xtime` steps: the polynomial product reduced mod m(x)."""
    product = 0
    for bit in range(8):
        if b & (1 << bit):
            product ^= a
        a = xtime(a)
    return product


def gf_inv(a: int) -> int:
    """`a^-1`: the b with a · b = {01}, for a != {00}; {00} maps to itself (AES-SBOX-001).

    Found by trying every b, which is the definition read literally.
    """
    if a == 0:
        return 0
    for b in range(1, 256):
        if gf_mul(a, b) == 1:
            return b
    raise AssertionError(f"{a:#04x} has no inverse: gf_mul is not a field multiplication")


# ── The S-box, AES-SBOX-001 ──────────────────────────────────────────────

def sbox_from_definition(a: int) -> int:
    """The inverse, then the affine map over GF(2):

        b'[i] = b[i] ^ b[(i+4)%8] ^ b[(i+5)%8] ^ b[(i+6)%8] ^ b[(i+7)%8] ^ c[i]
    """
    b = gf_inv(a)
    out = 0
    for i in range(8):
        bit = ((b >> i) ^ (b >> ((i + 4) % 8)) ^ (b >> ((i + 5) % 8))
               ^ (b >> ((i + 6) % 8)) ^ (b >> ((i + 7) % 8)) ^ (AFFINE_C >> i)) & 1
        out |= bit << i
    return out


# Computed once, from the definition — the only form in which the S-box exists here.
SBOX = [sbox_from_definition(a) for a in range(256)]


# ── Byte order and the state, DEF-BLOCK-001 / AES-STATE-001 ──────────────

def to_bytes16(value: int) -> list[int]:
    """Byte n of a 16-byte sequence is port bits [127-8n : 120-8n] (DEF-BLOCK-001)."""
    assert 0 <= value < 1 << 128
    return [(value >> (120 - 8 * n)) & 0xFF for n in range(16)]


def from_bytes16(seq: list[int]) -> int:
    value = 0
    for byte in seq:
        value = (value << 8) | byte
    return value


def to_state(block: int) -> list[list[int]]:
    """s[r][c] = in[r + 4c] (AES-STATE-001)."""
    b = to_bytes16(block)
    return [[b[r + 4 * c] for c in range(NB)] for r in range(4)]


def from_state(s: list[list[int]]) -> int:
    """out[r + 4c] = s[r][c] (AES-STATE-001)."""
    out = [0] * 16
    for r in range(4):
        for c in range(NB):
            out[r + 4 * c] = s[r][c]
    return from_bytes16(out)


# ── The four transformations ─────────────────────────────────────────────

def sub_bytes(s: list[list[int]]) -> list[list[int]]:
    """AES-SUB-001: s'[r][c] = S(s[r][c])."""
    return [[SBOX[s[r][c]] for c in range(NB)] for r in range(4)]


def shift_rows(s: list[list[int]]) -> list[list[int]]:
    """AES-SHIFT-001: s'[r][c] = s[r][(c + r) mod 4]."""
    return [[s[r][(c + r) % 4] for c in range(NB)] for r in range(4)]


def mix_columns(s: list[list[int]]) -> list[list[int]]:
    """AES-MIX-001: each column times the fixed matrix, in the field."""
    out = [[0] * NB for _ in range(4)]
    for c in range(NB):
        a0, a1, a2, a3 = s[0][c], s[1][c], s[2][c], s[3][c]
        out[0][c] = gf_mul(2, a0) ^ gf_mul(3, a1) ^ a2 ^ a3
        out[1][c] = a0 ^ gf_mul(2, a1) ^ gf_mul(3, a2) ^ a3
        out[2][c] = a0 ^ a1 ^ gf_mul(2, a2) ^ gf_mul(3, a3)
        out[3][c] = gf_mul(3, a0) ^ a1 ^ a2 ^ gf_mul(2, a3)
    return out


def add_round_key(s: list[list[int]], w: list[int], j: int) -> list[list[int]]:
    """AES-ARK-001: column c XOR w[4j + c], the word's most significant byte against row 0."""
    out = [[0] * NB for _ in range(4)]
    for c in range(NB):
        word = w[4 * j + c]
        for r in range(4):
            out[r][c] = s[r][c] ^ ((word >> (24 - 8 * r)) & 0xFF)
    return out


# ── The key schedule, KEY-EXP-001 / KEY-RCON-001 ─────────────────────────

def rcon(j: int) -> int:
    """Rcon[j] = [x^(j-1), {00}, {00}, {00}], the power taken in the field."""
    power = 1
    for _ in range(j - 1):
        power = xtime(power)
    return power << 24


def rot_word(word: int) -> int:
    """RotWord([a0, a1, a2, a3]) = [a1, a2, a3, a0]."""
    return ((word << 8) & 0xFFFFFFFF) | (word >> 24)


def sub_word(word: int) -> int:
    """SubWord([a0, a1, a2, a3]) = [S(a0), S(a1), S(a2), S(a3)]."""
    return from_bytes16([0] * 12 + [SBOX[(word >> (24 - 8 * k)) & 0xFF] for k in range(4)])


def key_expansion(key: int) -> list[int]:
    """The 44 words w[0] .. w[43]."""
    kb = to_bytes16(key)
    w = [from_bytes16([0] * 12 + kb[4 * i:4 * i + 4]) for i in range(NK)]
    for i in range(NK, NB * (NR + 1)):
        temp = w[i - 1]
        if i % NK == 0:
            temp = sub_word(rot_word(temp)) ^ rcon(i // NK)
        w.append(w[i - NK] ^ temp)
    return w


def round_key(w: list[int], j: int) -> int:
    """Round key j as a 128-bit value: w[4j] .. w[4j+3], w[4j] most significant (AES-ARK-001)."""
    return (w[4 * j] << 96) | (w[4 * j + 1] << 64) | (w[4 * j + 2] << 32) | w[4 * j + 3]


# ── The cipher, AES-CIPHER-001 ───────────────────────────────────────────

def round_states(key: int, pt: int) -> list[int]:
    """The eleven states after the AddRoundKey of rounds 0 .. 10 (VER-MODEL-002)."""
    w = key_expansion(key)
    s = to_state(pt)
    s = add_round_key(s, w, 0)
    states = [from_state(s)]
    for j in range(1, NR):
        s = add_round_key(mix_columns(shift_rows(sub_bytes(s))), w, j)
        states.append(from_state(s))
    s = add_round_key(shift_rows(sub_bytes(s)), w, NR)          # no MixColumns
    states.append(from_state(s))
    return states


def golden(key: int, pt: int) -> int:
    """ct = Cipher(pt, KeyExpansion(key)) (CHR-INTENT-001)."""
    return round_states(key, pt)[-1]
