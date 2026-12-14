"""The oracle checked before it judges anything — VER-SBOX-001, VER-KAT-001 items 1-3, VER-MODEL-002.

Item 4 of VER-KAT-001, the AESAVS corpus, is `test_aes_kat.py`. The expected
values below are the standard's own worked examples, quoted from the clause that
carries them (AES-CIPHER-001, KEY-EXP-001, AES-SBOX-001) or — for Appendix C.1's
round states, which the tree cites but does not restate — from FIPS-197
Appendix C.1 itself, the authority the tree defers to (README, Authority; Q-003).

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import ast
from pathlib import Path

import aes_model

# AES-CIPHER-001: the two worked examples, (key, plaintext, ciphertext) as port values.
APPENDIX_B = (0x2B7E151628AED2A6ABF7158809CF4F3C, 0x3243F6A8885A308D313198A2E0370734,
              0x3925841D02DC09FBDC118597196A0B32)
APPENDIX_C1 = (0x000102030405060708090A0B0C0D0E0F, 0x00112233445566778899AABBCCDDEEFF,
               0x69C4E0D86A7B0430D8CDB78070B4C55A)
FIPS_EXAMPLES = (APPENDIX_B, APPENDIX_C1)

# KEY-EXP-001: for Appendix A.1's key, w[43] = b6630ca6.
W43 = 0xB6630CA6

# FIPS-197 Appendix C.1, AES-128: the state at the start of rounds 1 .. 10
# (`round[r].start`, which is the state after round r-1's AddRoundKey) and the
# output — the eleven states VER-MODEL-002 names, after the AddRoundKey of rounds 0 .. 10.
APPENDIX_C1_STATES = [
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

# AES-SBOX-001: the three values stated for a glance check.
SBOX_STATED = {0x00: 0x63, 0x53: 0xED, 0xFF: 0x16}


# ── VER-KAT-001 items 1-3 ─────────────────────────────────────────────────

def test_worked_examples():
    """Item 1: both worked examples, ciphertext for ciphertext."""
    for key, pt, ct in FIPS_EXAMPLES:
        assert aes_model.golden(key, pt) == ct


def test_appendix_c1_round_states():
    """Item 2 and VER-MODEL-002: all eleven round states of Appendix C.1."""
    key, pt, _ = APPENDIX_C1
    assert aes_model.round_states(key, pt) == APPENDIX_C1_STATES


def test_last_key_word():
    """Item 3: w[43] of KEY-EXP-001 for Appendix A.1's key."""
    w = aes_model.key_expansion(APPENDIX_B[0])
    assert len(w) == 44
    assert w[43] == W43


def test_round_states_end_in_the_ciphertext():
    """VER-MODEL-002: eleven states, the first `pt XOR key`, the last the ciphertext."""
    for key, pt, ct in FIPS_EXAMPLES:
        states = aes_model.round_states(key, pt)
        assert len(states) == 11
        assert states[0] == pt ^ key
        assert states[-1] == ct


# ── VER-SBOX-001 ──────────────────────────────────────────────────────────

def test_sbox_exhaustive():
    """All 256 inputs of the S-box computed from its definition: a permutation, no
    fixed point, no opposite fixed point, and the three values AES-SBOX-001 states."""
    table = [aes_model.sbox_from_definition(a) for a in range(256)]
    assert sorted(table) == list(range(256)), "not a permutation"
    for a, s in enumerate(table):
        assert s != a, f"fixed point at {a:#04x}"
        assert s != a ^ 0xFF, f"opposite fixed point at {a:#04x}"
    for a, s in SBOX_STATED.items():
        assert table[a] == s


def test_field_inverse():
    """AES-GF-001's inverse, which the S-box is built on: a · a^-1 = {01} for every a != {00}."""
    for a in range(1, 256):
        assert aes_model.gf_mul(a, aes_model.gf_inv(a)) == 1


# ── VER-MODEL-001: the oracle's three properties, checked on its own source ─

def test_oracle_is_independent_table_free_and_library_free():
    """Independence and No library: the model imports the standard library only.
    No table: no 256-entry run of integer literals anywhere in it."""
    source = Path(aes_model.__file__).read_text()
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= {"__future__"}, f"the oracle imports {sorted(imported)}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):
            literals = [e for e in node.elts if isinstance(e, ast.Constant)]
            assert len(literals) < 256, "the oracle carries a table of literals"
