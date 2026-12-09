"""VER-KAT-001 item 4: the oracle against NIST's AESAVS known-answer vectors.

Items 1-3 are test_aes_model.py's. This file checks the corpus itself — that it
is the transcription `aesavs_fetch.py` made and has the shape each AESAVS set
is defined by — and then that the golden model reproduces every vector in it.
A vector the oracle gets wrong would make every later comparison against it
worthless, so this runs in the `unit` stage, before anything is built.
"""
from __future__ import annotations

import aes_kat
import aes_model


def test_the_corpus_is_the_pinned_transcription():
    assert aes_kat.corpus_digest() == aes_kat.CORPUS_SHA256, (
        "data/aesavs_ecb128.tsv changed; re-derive it with aesavs_fetch.py --write "
        "and pin the new digest in aes_kat.py, or restore it")


def test_every_aesavs_set_is_there_and_numbered_from_zero():
    by_set: dict[str, list[int]] = {}
    for v in aes_kat.aesavs():
        name, count = v.name.split("/")
        by_set.setdefault(name, []).append(int(count))
    assert tuple(by_set) == aes_kat.AESAVS_SETS
    for name, counts in by_set.items():
        assert counts == list(range(len(counts))), name


def test_each_set_has_its_defining_shape():
    # GFSbox: key zero, plaintext varied. KeySbox: plaintext zero, key varied.
    # VarTxt / VarKey: the other operand zero and this one i+1 leading ones,
    # for every i -- one vector per bit position of the 128.
    sets: dict[str, list[aes_kat.Vector]] = {}
    for v in aes_kat.aesavs():
        sets.setdefault(v.name.split("/")[0], []).append(v)
    assert all(v.key == 0 for v in sets["GFSbox"])
    assert all(v.pt == 0 for v in sets["KeySbox"])
    lead = [((1 << (i + 1)) - 1) << (127 - i) for i in range(128)]
    assert [(v.key, v.pt) for v in sets["VarTxt"]] == [(0, x) for x in lead]
    assert [(v.key, v.pt) for v in sets["VarKey"]] == [(x, 0) for x in lead]


def test_the_oracle_reproduces_every_aesavs_vector():
    wrong = [v.name for v in aes_kat.aesavs() if aes_model.encrypt(v.key, v.pt) != v.ct]
    assert not wrong, f"{len(wrong)} AESAVS vectors disagree with the oracle: {wrong[:8]}"


def test_the_standards_examples_are_read_from_their_clause():
    # aes_kat reads AES-CIPHER-001's block; test_aes_model.py holds the same two
    # examples as literals. The two must agree, or one of them is a typo.
    import test_aes_model
    assert [(v.key, v.pt, v.ct) for v in aes_kat.fips197()] == test_aes_model.EXAMPLES
