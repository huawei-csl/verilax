"""The golden model checked against its clauses, before it judges anything.

VER-KAT-001 items 1-3, VER-SBOX-001, and the three properties VER-MODEL-001
requires of an oracle. Item 4 of VER-KAT-001 (the AESAVS vectors) is owed and
is not claimed here.
"""

from __future__ import annotations

import ast
from pathlib import Path

import aes_model as m

MODEL = Path(m.__file__)

# AES-CIPHER-001's two worked examples: FIPS-197 Appendix B and Appendix C.1.
EXAMPLES = [
    (0x2B7E151628AED2A6ABF7158809CF4F3C, 0x3243F6A8885A308D313198A2E0370734,
     0x3925841D02DC09FBDC118597196A0B32),
    (0x000102030405060708090A0B0C0D0E0F, 0x00112233445566778899AABBCCDDEEFF,
     0x69C4E0D86A7B0430D8CDB78070B4C55A),
]

# FIPS-197 Appendix C.1: round[0].k_sch XOR input, then round[r+1].start for
# r = 1..9, then the output. The eleven values VER-MODEL-002 names.
C1_ROUND_STATES = [
    0x00102030405060708090A0B0C0D0E0F0,
    0x89D810E8855ACE682D1843D8CB128FE4,
    0x4915598F55E5D7A0DACA94FA1F0A63F7,
    0xFA636A2825B339C940668A3157244D17,
    0x247240236966B3FA6ED2753288425B6C,
    0xC81677BC9B7AC93B25027992B0261996,
    0xC62FE109F75EEDC3CC79395D84F9CF5D,
    0xD1876C0F79C4300AB45594ADD66FF41F,
    0xFDE3BAD205E5D0D73547964EF1FE37F1,
    0xBD6E7C3DF2B5779E0B61216E8B10B689,
    0x69C4E0D86A7B0430D8CDB78070B4C55A,
]


def test_the_standards_worked_examples():
    for key, pt, ct in EXAMPLES:
        assert m.encrypt(key, pt) == ct


def test_appendix_c1_round_by_round():
    key, pt, _ = EXAMPLES[1]
    assert m.round_states(key, pt) == C1_ROUND_STATES


def test_key_expansion_last_word_and_rcon():
    w = m.key_expansion(EXAMPLES[0][0])
    assert len(w) == 44
    assert w[43] == 0xB6630CA6
    assert [m.rcon(j) >> 24 for j in range(1, 11)] == [
        0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def test_sbox_exhaustively():
    assert sorted(m.SBOX) == list(range(256))
    assert all(m.SBOX[a] != a and m.SBOX[a] != a ^ 0xFF for a in range(256))
    assert (m.SBOX[0x00], m.SBOX[0x53], m.SBOX[0xFF]) == (0x63, 0xED, 0x16)


def test_field_inverse_is_an_inverse():
    assert m.ginv(0) == 0
    assert all(m.gmul(a, m.ginv(a)) == 1 for a in range(1, 256))


def test_byte_order_is_the_ports():
    # DEF-BLOCK-001 / AES-STATE-001: byte 0 is the top byte, s[r][c] = in[r+4c].
    s = m.to_state(0x000102030405060708090A0B0C0D0E0F)
    assert s[0] == [0x00, 0x04, 0x08, 0x0C] and s[3] == [0x03, 0x07, 0x0B, 0x0F]
    assert m.from_state(s) == 0x000102030405060708090A0B0C0D0E0F


def test_the_oracle_is_independent_holds_no_table_and_calls_no_library():
    tree = ast.parse(MODEL.read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported == {"__future__"}, imported
    # No literal sequence long enough to be an S-box, or a fragment of one.
    longest = max((len(n.elts) for n in ast.walk(tree)
                   if isinstance(n, (ast.Tuple, ast.List, ast.Set))), default=0)
    assert longest < 16, longest
