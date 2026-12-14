"""The oracle against NIST's AESAVS vectors — VER-KAT-001 item 4 — and a library's second opinion.

`test_aesavs` runs on `tests/data/aesavs_ecb128.tsv`, which `aesavs.py` fetched
from NIST in round 3 of the regeneration. It FAILS if the corpus is absent
(Q-006): a pass that checked less than the clause asks would be a green gate
over a hole.

`test_library_second_opinion` is not asked for by any clause. VER-MODEL-001
names a cryptographic library as "a legitimate second opinion on the oracle", and
one is installed here, so the oracle is also compared with it over the same
kinds of input VER-GOLD-001 drives the RTL with. It is skipped, not failed, when
the library is absent, because nothing normative rests on it.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import random
import zipfile

import pytest

import aes_model
import aesavs


def test_aesavs(aesavs_vectors):
    """Item 4: every encryption vector of GFSbox, KeySbox, VarTxt and VarKey."""
    wrong = [v for v in aesavs_vectors if aes_model.golden(v.key, v.pt) != v.ct]
    assert not wrong, f"{len(wrong)} AESAVS vectors disagree, first {wrong[0]}"


def test_corpus_writer(tmp_path):
    """`aesavs.py` itself, run on a synthetic archive in AESAVS's response-file
    format, so the writer is checked without the network (Q-006). This checks the writer and the loader — the [ENCRYPT] section read, the
    [DECRYPT] one ignored, CRLF lines, the TSV round trip — and nothing about
    NIST's values, which only the real archive can supply."""
    rng = random.Random(0xC0)

    def rsp(name, rows):
        lines = [f"# AESVS {name} test data for ECB", "", "[ENCRYPT]", ""]
        for count, (key, pt) in enumerate(rows):
            ct = aes_model.golden(key, pt)
            lines += [f"COUNT = {count}", f"KEY = {key:032x}", f"PLAINTEXT = {pt:032x}",
                      f"CIPHERTEXT = {ct:032x}", ""]
        lines += ["[DECRYPT]", "", "COUNT = 0", "KEY = " + "0" * 32,
                  "CIPHERTEXT = " + "f" * 32, "PLAINTEXT = " + "e" * 32, ""]
        return "\r\n".join(lines)

    sets = {
        "GFSbox": [(0, rng.getrandbits(128)) for _ in range(3)],
        "KeySbox": [(rng.getrandbits(128), 0) for _ in range(3)],
        "VarTxt": [(0, aesavs.leading_ones(i + 1)) for i in range(128)],
        "VarKey": [(aesavs.leading_ones(i + 1), 0) for i in range(128)],
    }
    archive = tmp_path / "KAT_AES.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name, rows in sets.items():
            zf.writestr(aesavs.SETS[name], rsp(name, rows))
    out = tmp_path / "corpus.tsv"
    assert aesavs.main(["--zip", str(archive), "--out", str(out)]) == 0
    vectors = aesavs.load(out)
    assert len(vectors) == sum(len(rows) for rows in sets.values())
    assert all(aes_model.golden(v.key, v.pt) == v.ct for v in vectors)
    assert "sha256" in out.read_text().splitlines()[3]


def test_library_second_opinion():
    aes = pytest.importorskip("Crypto.Cipher.AES")
    rng = random.Random(0x5EC0)          # seed fixed in the source
    pairs = [(rng.getrandbits(128), rng.getrandbits(128)) for _ in range(2000)]
    pairs += [(0, 1 << b) for b in range(128)] + [(1 << b, 0) for b in range(128)]
    for key, pt in pairs:
        lib = aes.new(key.to_bytes(16, "big"), aes.MODE_ECB).encrypt(pt.to_bytes(16, "big"))
        assert aes_model.golden(key, pt) == int.from_bytes(lib, "big"), (hex(key), hex(pt))
