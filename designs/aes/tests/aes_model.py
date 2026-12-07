"""The golden model of designs/aes: FIPS-197's Cipher for a 128-bit key.

A transcription of the clauses of designs/aes/ndf/20-behavior/cipher.md, one
function per clause, in unbounded Python integers and nothing else. It is the
oracle VER-MODEL-001 names: it imports no implementation, reads no generated
file, and holds no table. The S-box is computed from its definition
(AES-SBOX-001) every time the module is loaded, so a wrong entry cannot be
copied in from the thing under test.

Stdlib only.
"""

from __future__ import annotations

NB = 4            # AES-STATE-001: columns of the state
NK = 4            # KEY-EXP-001: key length in 32-bit words
NR = 10           # AES-CIPHER-001: rounds

MODULUS = 0x11B   # AES-GF-001: x^8 + x^4 + x^3 + x + 1
AFFINE_C = 0x63   # AES-SBOX-001


def xtime(b: int) -> int:
    """AES-GF-001: multiplication by x in GF(2^8)."""
    b <<= 1
    return b ^ MODULUS if b & 0x100 else b


def gmul(a: int, b: int) -> int:
    """AES-GF-001: the product of two field elements."""
    p = 0
    while b:
        if b & 1:
            p ^= a
        a = xtime(a)
        b >>= 1
    return p


def ginv(a: int) -> int:
    """AES-GF-001: the multiplicative inverse, with 0 mapped to 0."""
    if a == 0:
        return 0
    r = 1
    for _ in range(254):          # a^254 = a^-1 in a field of 256 elements
        r = gmul(r, a)
    return r


def sbox(a: int) -> int:
    """AES-SBOX-001: inversion, then the affine transformation over GF(2)."""
    b = ginv(a)
    out = 0
    for i in range(8):
        bit = (
            (b >> i) ^ (b >> ((i + 4) % 8)) ^ (b >> ((i + 5) % 8))
            ^ (b >> ((i + 6) % 8)) ^ (b >> ((i + 7) % 8)) ^ (AFFINE_C >> i)
        ) & 1
        out |= bit << i
    return out


SBOX = tuple(sbox(a) for a in range(256))


def to_state(block: int) -> list[list[int]]:
    """AES-STATE-001: s[r][c] = in[r + 4c]; in[0] is the port's top byte."""
    b = block.to_bytes(16, "big")
    return [[b[r + 4 * c] for c in range(NB)] for r in range(4)]


def from_state(s: list[list[int]]) -> int:
    """AES-STATE-001, read the other way: out[r + 4c] = s[r][c]."""
    return int.from_bytes(bytes(s[r][c] for c in range(NB) for r in range(4)), "big")


def sub_bytes(s):
    """AES-SUB-001."""
    return [[SBOX[v] for v in row] for row in s]


def shift_rows(s):
    """AES-SHIFT-001: row r rotates left by r byte positions."""
    return [[s[r][(c + r) % NB] for c in range(NB)] for r in range(4)]


def mix_columns(s):
    """AES-MIX-001: each column times {03}x^3 + {01}x^2 + {01}x + {02}."""
    out = [[0] * NB for _ in range(4)]
    for c in range(NB):
        a = [s[r][c] for r in range(4)]
        for r in range(4):
            out[r][c] = (
                gmul(2, a[r]) ^ gmul(3, a[(r + 1) % 4]) ^ a[(r + 2) % 4] ^ a[(r + 3) % 4]
            )
    return out


def add_round_key(s, words):
    """AES-ARK-001: column c is XORed with one key-schedule word."""
    return [[s[r][c] ^ ((words[c] >> (24 - 8 * r)) & 0xFF) for c in range(NB)]
            for r in range(4)]


def sub_word(w: int) -> int:
    return int.from_bytes(bytes(SBOX[b] for b in w.to_bytes(4, "big")), "big")


def rot_word(w: int) -> int:
    return ((w << 8) | (w >> 24)) & 0xFFFFFFFF


def rcon(j: int) -> int:
    """KEY-RCON-001: the word [x^(j-1), 00, 00, 00], j = 1..10."""
    v = 1
    for _ in range(j - 1):
        v = xtime(v)
    return v << 24


def key_expansion(key: int) -> list[int]:
    """KEY-EXP-001: the 44 words w[0..43] of the key schedule."""
    w = [(key >> (96 - 32 * i)) & 0xFFFFFFFF for i in range(NK)]
    for i in range(NK, NB * (NR + 1)):
        t = w[i - 1]
        if i % NK == 0:
            t = sub_word(rot_word(t)) ^ rcon(i // NK)
        w.append(w[i - NK] ^ t)
    return w


def round_states(key: int, pt: int) -> list[int]:
    """The state after AddRoundKey of round 0..10, as 128-bit integers.

    Element 0 is pt XOR key and element 10 is the ciphertext; these are the
    eleven values ARCH-ROUND-001's state register holds for one block.
    """
    w = key_expansion(key)
    s = add_round_key(to_state(pt), w[0:4])
    out = [from_state(s)]
    for rnd in range(1, NR + 1):
        s = shift_rows(sub_bytes(s))
        if rnd != NR:
            s = mix_columns(s)
        s = add_round_key(s, w[4 * rnd:4 * rnd + 4])
        out.append(from_state(s))
    return out


def encrypt(key: int, pt: int) -> int:
    """AES-CIPHER-001: golden(key, pt) -> ct."""
    if not (0 <= key < 1 << 128 and 0 <= pt < 1 << 128):
        raise ValueError("key and pt are 128-bit unsigned integers")
    return round_states(key, pt)[NR]
