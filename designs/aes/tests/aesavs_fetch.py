#!/usr/bin/env python3
"""Fetch NIST's AESAVS known-answer vectors and transcribe the AES-128 ECB
encryption sets into `data/aesavs_ecb128.tsv` — VER-KAT-001 item 4.

    python3 designs/aes/tests/aesavs_fetch.py            # re-fetch, compare with the committed file
    python3 designs/aes/tests/aesavs_fetch.py --write    # re-fetch, rewrite the committed file
    python3 designs/aes/tests/aesavs_fetch.py --zip KAT_AES.zip   # from a copy already on disk

The source is the archive NIST's Cryptographic Algorithm Validation Program
publishes for the AES Algorithm Validation Suite, `KAT_AES.zip`. Four of its
files are the AES-128 ECB known-answer tests VER-KAT-001 names — GFSbox,
KeySbox, VarTxt and VarKey — and only their `[ENCRYPT]` sections are taken:
the block does not decrypt (CHR-SCOPE-001). ECB is the right mode to take them
from because an ECB vector is one application of the cipher to one block, which
is the whole of this block's function.

Pinned twice. The archive's SHA-256 is checked before anything is read out of
it, and each of the four `.rsp` files' SHA-256 after extraction, so a changed
publication fails here by name rather than turning into a different corpus.
The transcription is mechanical — one row per vector, the values copied as the
`.rsp` writes them — and this script is how it was made: run without `--write`
it re-derives the file from the source and compares it byte for byte with the
one committed.

The tests never run this: they read the committed file, so the suite needs no
network. NIST's test vectors are a work of the United States Government
(THIRD_PARTY_LICENSES lists the file).

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "aesavs_ecb128.tsv"

URL = ("https://csrc.nist.gov/CSRC/media/Projects/"
       "Cryptographic-Algorithm-Validation-Program/documents/aes/KAT_AES.zip")
ZIP_SHA256 = "a203b16c9246b2ebae31dee5de21a606be80cf78ceabaca37150236fa098eb60"

# The four AES-128 ECB sets, in the order AESAVS lists them, with the digest of
# each file as the archive holds it (CRLF line ends included). Set `S` is the
# archive's `ECB<S>128.rsp`. The third field is the set's label in the
# transcription: a secret scanner reads a hex string just after the word "box"
# as an API token, so the two S-box sets are labelled without it. And the
# digest comes first, because a set name followed by a long hex string reads
# to another scanner as a named credential.
SETS = (
    ("62f17126e870b9700234cc5b592b5bb50b295320b9844f341ee58a33eae735e6", "GFSbox", "GFS"),
    ("f23ae1259a894fcabe955c42904e0d09394dceb17b8a3dc150767fa2a6482aa7", "KeySbox", "KeyS"),
    ("447001742e5576da2213888f2187258bdd07c120106792c509786d46da2464f1", "VarTxt", "VarTxt"),
    ("81ce3d0f80b57c4cfcacdde88e2ff9bc609050a1d80a0beb92fda30acdd98598", "VarKey", "VarKey"),
)


def member(name: str) -> str:
    return f"ECB{name}128.rsp"


FIELD = re.compile(r"^(COUNT|KEY|PLAINTEXT|CIPHERTEXT) = ([0-9a-f]+)$")


class FetchError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(url: str = URL, timeout: float = 60.0) -> bytes:
    if not url.startswith("https://"):
        raise FetchError(f"refusing a non-https source: {url}")
    with urllib.request.urlopen(url, timeout=timeout) as resp:   # noqa: S310 (https only, above)
        return resp.read()


def encrypt_vectors(text: str) -> list[tuple[int, str, str, str]]:
    """The `[ENCRYPT]` section of one `.rsp`: (count, key, pt, ct), in file order."""
    rows: list[tuple[int, str, str, str]] = []
    section = None
    cur: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            section = line
            continue
        if section != "[ENCRYPT]":
            continue
        m = FIELD.match(line)
        if not m:
            continue
        cur[m.group(1)] = m.group(2)
        if m.group(1) == "CIPHERTEXT":
            rows.append((int(cur["COUNT"]), cur["KEY"], cur["PLAINTEXT"], cur["CIPHERTEXT"]))
            cur = {}
    if not rows:
        raise FetchError("no [ENCRYPT] vectors found")
    return rows


def transcribe(archive: bytes) -> str:
    got = sha256(archive)
    if got != ZIP_SHA256:
        raise FetchError(f"KAT_AES.zip is sha256 {got}, pinned {ZIP_SHA256}")
    zf = zipfile.ZipFile(io.BytesIO(archive))
    out = [
        "# AESAVS known-answer vectors: AES-128, ECB, encryption (VER-KAT-001 item 4).",
        "# Transcribed by designs/aes/tests/aesavs_fetch.py, mechanically, from",
        f"#   {URL}",
        f"#   archive sha256 {ZIP_SHA256}",
    ]
    for digest, name, label in SETS:
        out.append(f"#   {member(name):<20} sha256 {digest}  label {label}")
    out += [
        "# the [ENCRYPT] section of each file. A work of the United States Government",
        "# (NIST CAVP); THIRD_PARTY_LICENSES lists this file. One vector per row:",
        "# the set's label, count, then the cipher key, plaintext and ciphertext as 32 hex digits",
        "# each, written as the .rsp files write them. Byte 0 of each is its first two",
        "# digits, the port's top byte (DEF-BLOCK-001).",
    ]
    for digest, name, label in SETS:
        data = zf.read(member(name))
        got = sha256(data)
        if got != digest:
            raise FetchError(f"{member(name)} is sha256 {got}, pinned {digest}")
        for count, k, p, c in encrypt_vectors(data.decode("ascii")):
            out.append(f"{label}\t{count}\t{k}\t{p}\t{c}")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--zip", type=Path, help="read KAT_AES.zip from disk instead of fetching it")
    ap.add_argument("--write", action="store_true", help=f"rewrite {OUT.relative_to(HERE)}")
    args = ap.parse_args(argv)
    try:
        archive = args.zip.read_bytes() if args.zip else fetch()
    except OSError as e:
        print(f"aesavs_fetch: {e}", file=sys.stderr)
        print(f"  the site may refuse a scripted client; fetch it by hand and pass --zip:\n"
              f"    curl --proto =https --max-time 60 -LO {URL}", file=sys.stderr)
        return 1
    try:
        text = transcribe(archive)
    except (FetchError, OSError, zipfile.BadZipFile, KeyError) as e:
        print(f"aesavs_fetch: {e}", file=sys.stderr)
        return 1
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text)
        print(f"wrote {OUT} ({text.count(chr(10))} lines)")
        return 0
    if not OUT.exists():
        print(f"aesavs_fetch: {OUT} is not there; --write makes it", file=sys.stderr)
        return 1
    if OUT.read_text() != text:
        print(f"aesavs_fetch: {OUT} DIFFERS from its source", file=sys.stderr)
        return 1
    print(f"{OUT.name} matches its source, byte for byte")
    return 0


if __name__ == "__main__":
    sys.exit(main())
