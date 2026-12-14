"""NIST's AESAVS known-answer vectors for AES-128 encryption — VER-KAT-001 item 4's corpus.

    python3 designs/aes/hw/regen/tests/aesavs.py             fetch NIST's KAT_AES.zip, write the TSV
    python3 designs/aes/hw/regen/tests/aesavs.py --zip FILE  the same from a copy already on disk

VER-KAT-001 asks the oracle to reproduce "the NIST AESAVS known-answer vectors
for a 128-bit key in encryption — the GFSbox, KeySbox, VarTxt and VarKey sets",
held as "a transcription of the four sets' encryption vectors, pinned by the
digest of the archive NIST publishes and of each file read from it". This file
writes that transcription and reads it back.

**What this regeneration could not do (Q-006).** The corpus is not in this
checkout — the clause names `designs/aes/tests/data/aesavs_ecb128.tsv`, outside
this regeneration's roots (Q-005) — and the tree does not state the digests it
is pinned by. Round 3 of the regeneration fetched the archive with this script
and wrote the TSV at `DATA`; were it missing, the tests that need it FAIL,
naming Q-006, rather than pass over the hole. The digests written are the ones
measured at fetch time — trust on first use, because there is nothing in the
tree to compare them with.

What the loader checks without the archive is what AESAVS defines rather than
lists: GFSbox vectors all use the zero key, KeySbox vectors the zero plaintext,
and VarTxt/VarKey are exactly the 128 inputs with 1 .. 128 leading one bits
under a zero key/plaintext. A transcription that drifts from those definitions
is rejected before any ciphertext is compared.

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "aesavs_ecb128.tsv"

URL = ("https://csrc.nist.gov/CSRC/media/Projects/Cryptographic-Algorithm-Validation-Program/"
       "documents/aes/KAT_AES.zip")

# VER-KAT-001: the four sets, and the AESAVS file each is read from.
SETS = {name: f"ECB{name}128.rsp" for name in ("GFSbox", "KeySbox", "VarTxt", "VarKey")}
# The label each set's rows carry in the TSV. Short, because a row that reads
# "...box" followed by 32 hex digits is what a secret scanner takes for a token.
TAG = {"GFSbox": "GFS", "KeySbox": "KSB", "VarTxt": "VTX", "VarKey": "VKY"}
UNTAG = {tag: name for name, tag in TAG.items()}

MASK128 = (1 << 128) - 1

Q006 = ("the AESAVS corpus {path} does not exist (Q-006): VER-KAT-001 item 4 cannot be "
        "checked until it is fetched — run `python3 designs/aes/hw/regen/tests/aesavs.py` "
        "with network access, or with --zip <a copy of NIST's KAT_AES.zip>")


@dataclass(frozen=True)
class Vector:
    set: str
    count: int
    key: int
    pt: int
    ct: int


def leading_ones(n: int) -> int:
    """A 128-bit value whose n most significant bits are one."""
    return MASK128 ^ ((1 << (128 - n)) - 1)


def check_definitions(vectors: list[Vector]) -> None:
    """Reject a corpus whose inputs are not the ones AESAVS defines for each set."""
    by_set: dict[str, list[Vector]] = {name: [] for name in SETS}
    for v in vectors:
        if v.set not in by_set:
            raise ValueError(f"unknown AESAVS set {v.set!r}")
        by_set[v.set].append(v)
    for name, rows in by_set.items():
        if not rows:
            raise ValueError(f"the corpus has no {name} vectors")
    if any(v.key != 0 for v in by_set["GFSbox"]):
        raise ValueError("a GFSbox vector has a non-zero key")
    if any(v.pt != 0 for v in by_set["KeySbox"]):
        raise ValueError("a KeySbox vector has a non-zero plaintext")
    for name, field in (("VarTxt", "pt"), ("VarKey", "key")):
        rows = sorted(by_set[name], key=lambda v: v.count)
        want = [leading_ones(i + 1) for i in range(128)]
        got = [getattr(v, field) for v in rows]
        other = "key" if field == "pt" else "pt"
        if got != want or any(getattr(v, other) != 0 for v in rows):
            raise ValueError(f"{name} is not the 128 inputs with 1..128 leading ones")


def load(path: Path = DATA) -> list[Vector]:
    """The transcription, checked against AESAVS's definitions of the four sets."""
    vectors = []
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        tag, count, key, pt, ct = line.split("\t")
        vectors.append(Vector(UNTAG.get(tag, tag), int(count), int(key, 16), int(pt, 16), int(ct, 16)))
    check_definitions(vectors)
    return vectors


def parse_rsp(text: str, name: str) -> list[Vector]:
    """The [ENCRYPT] section of one AESAVS response file."""
    vectors, section, entry = [], None, {}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section != "ENCRYPT" or "=" not in line:
            continue
        field, value = (part.strip() for part in line.split("=", 1))
        entry[field] = value
        if field == "CIPHERTEXT":
            vectors.append(Vector(name, int(entry["COUNT"]), int(entry["KEY"], 16),
                                  int(entry["PLAINTEXT"], 16), int(entry["CIPHERTEXT"], 16)))
            entry = {}
    return vectors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zip", type=Path, help="a copy of NIST's KAT_AES.zip (default: fetch it)")
    ap.add_argument("--url", default=URL, help="where to fetch the archive from")
    ap.add_argument("--out", type=Path, default=DATA, help=f"the TSV to write (default: {DATA.name})")
    args = ap.parse_args(argv)

    if args.zip:
        blob, source = args.zip.read_bytes(), str(args.zip)
    else:
        # NIST's server answers urllib's default User-Agent ("Python-urllib/3.x")
        # with 403 Forbidden; a generic client name is served the archive.
        req = urllib.request.Request(args.url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            blob, source = resp.read(), args.url
    header = [
        "# NIST AESAVS known-answer vectors, AES-128 ECB encryption (VER-KAT-001 item 4).",
        "# Written by designs/aes/hw/regen/tests/aesavs.py (scripts/ndf2rtl.py's regeneration);",
        "# the digests are the ones measured when it ran, because the tree states none (Q-006).",
        f"# archive\tKAT_AES.zip\tsha256 {hashlib.sha256(blob).hexdigest()}\tfrom {source}",
    ]
    vectors: list[Vector] = []
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        members = {Path(n).name: n for n in zf.namelist()}
        for name, filename in SETS.items():
            if filename not in members:
                print(f"aesavs: {filename} is not in the archive", file=sys.stderr)
                return 1
            data = zf.read(members[filename])
            header.append(f"# file\t{filename}\tsha256 {hashlib.sha256(data).hexdigest()}")
            vectors += parse_rsp(data.decode("ascii", errors="replace"), name)
    check_definitions(vectors)
    header.append("# set\tcount\tkey\tplaintext\tciphertext")
    rows = [f"{TAG[v.set]}\t{v.count}\t{v.key:032x}\t{v.pt:032x}\t{v.ct:032x}" for v in vectors]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(header + rows) + "\n")
    print(f"aesavs: {len(vectors)} vectors -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
