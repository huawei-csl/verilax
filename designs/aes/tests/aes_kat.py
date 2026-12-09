"""The known-answer corpus of VER-KAT-001, as data: every vector this
repository did not compute itself.

Two sources, both outside this repository:

* **FIPS 197's worked examples** — Appendix B and Appendix C.1, the two
  requests AES-CIPHER-001 writes into its normative block. Read out of the
  clause when this module loads, not copied here: a second copy would be a
  second authority (`designs/NDF.md`).
* **NIST's AESAVS known-answer tests** for a 128-bit key in encryption —
  GFSbox, KeySbox, VarTxt and VarKey — transcribed into
  `data/aesavs_ecb128.tsv` by `aesavs_fetch.py`, which pins the archive and
  each file it read by SHA-256 and re-derives the transcription on demand.

The transcription's own digest is pinned here too, so an edit to the data file
that `aesavs_fetch.py` did not make fails the suite by name instead of
quietly changing what "the corpus" means.

Stdlib only; imports nothing from `designs/aes/hw/` (VER-MODEL-001).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import aes_ndf

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "data" / "aesavs_ecb128.tsv"

# sha256 of data/aesavs_ecb128.tsv as aesavs_fetch.py --write leaves it.
CORPUS_SHA256 = "f4a0e504884419deaf8dbbf10c97a8025edb05357ca81473f23615f95a623944"

# The four sets VER-KAT-001 item 4 names, in its order, and the label each
# carries in the transcription (aesavs_fetch.py says why two are shortened).
AESAVS_SETS = ("GFSbox", "KeySbox", "VarTxt", "VarKey")
LABELS = {"GFS": "GFSbox", "KeyS": "KeySbox", "VarTxt": "VarTxt", "VarKey": "VarKey"}


@dataclass(frozen=True)
class Vector:
    """One known answer: the request and the ciphertext its source publishes."""
    source: str          # "FIPS-197" or "AESAVS"
    name: str            # "App. B", "GFSbox/3", ...
    key: int
    pt: int
    ct: int


def corpus_digest() -> str:
    return hashlib.sha256(CORPUS.read_bytes()).hexdigest()


def aesavs() -> list[Vector]:
    """Every AESAVS vector in the committed transcription, in file order."""
    out: list[Vector] = []
    for line in CORPUS.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        label, count, key, pt, ct = line.split("\t")
        name = LABELS[label]
        out.append(Vector("AESAVS", f"{name}/{count}", int(key, 16), int(pt, 16), int(ct, 16)))
    return out


_EXAMPLE = re.compile(r"^([0-9a-f]{32})\s+([0-9a-f]{32})\s+([0-9a-f]{32})\s*$", re.M)


def fips197() -> list[Vector]:
    """AES-CIPHER-001's two worked examples, read out of the clause's normative
    block: Appendix B first, then Appendix C.1, as the clause orders them."""
    rows = _EXAMPLE.findall(aes_ndf.normative("AES-CIPHER-001"))
    names = ("App. B", "App. C.1")
    if len(rows) != len(names):
        raise ValueError(f"AES-CIPHER-001 has {len(rows)} worked examples, expected {len(names)}")
    return [Vector("FIPS-197", n, int(k, 16), int(p, 16), int(c, 16))
            for n, (k, p, c) in zip(names, rows)]


def every() -> list[Vector]:
    """The whole of VER-KAT-001's corpus: the standard's examples, then AESAVS."""
    return fips197() + aesavs()
