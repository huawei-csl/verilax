"""VER-TAB-001: this tree's H.264 tables against the vendored design's.

Every table is read out of the clause's normative block — never copied into
this file — and compared with the same table as the vendored Bluespec computes
it (h264_bsv). A disagreement means one of the two transcriptions of the
standard is wrong; which one is VER-XDEC-001's to settle.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import h264_bsv as bsv
import pytest

NDF = Path(__file__).resolve().parents[1] / "ndf"

# The two codes the vendored design decodes that the standard (and so the tree)
# does not have: VER-TAB-001 names them, and nothing else may be extra.
LENIENT_TZ = {(16, 1): {"000000000": 15}}
LENIENT_RB = {"00000000000": 14}


@lru_cache(maxsize=None)
def blocks(clause: str) -> list[str]:
    """The ```text ndf:normative blocks of one clause, in order."""
    for path in sorted(NDF.rglob("*.md")):
        text = path.read_text()
        m = re.search(r"^#+ .*\{#" + re.escape(clause) + r"\}\s*$", text, re.M)
        if not m:
            continue
        rest = text[m.end():]
        nxt = re.search(r"^#+ .*\{#[A-Z]", rest, re.M)
        body = rest[:nxt.start()] if nxt else rest
        return re.findall(r"```text ndf:normative\n(.*?)```", body, re.S)
    raise LookupError(clause)


def pairs(text: str) -> dict[int, str]:
    """'v:code v:code ...' -> {v: code}."""
    return {int(v): c for v, c in re.findall(r"(\d+):([01]+)", text)}


def rows(block: str, head: str) -> dict[str, str]:
    """Lines that start with `head`, with their indented continuation lines,
    keyed by the rest of the head token(s)."""
    out, key = {}, None
    for line in block.splitlines():
        if line.startswith(head):
            m = re.match(re.escape(head) + r"\s*(>\s*\d+|\d+)(.*)", line)
            key = m.group(1).replace(" ", "")
            out[key] = m.group(2)
        elif key is not None and line.startswith(" "):
            out[key] += " " + line
        else:
            key = None
    return out


def test_coeff_token():
    lines = blocks("DEC-CT-001")[0].splitlines()
    assert lines[0].split()[:2] == ["T1", "TC"]
    cols = ["0", "2", "4", "8", "-1"]
    tree = {c: {} for c in cols}
    for line in lines[1:]:
        f = line.split()
        t1, tc, codes = int(f[0]), int(f[1]), f[2:]
        assert len(codes) in (4, 5), line
        for col, code in zip(cols, codes):
            tree[col][code] = (t1, tc)
    assert [len(tree[c]) for c in cols] == [62, 62, 62, 62, 14]
    assert bsv.coeff_token() == tree


def test_total_zeros():
    four, dc = blocks("DEC-TZ-001")
    tree = {(16, int(k)): {c: v for v, c in pairs(t).items()} for k, t in rows(four, "TC").items()}
    tree.update({(4, int(k)): {c: v for v, c in pairs(t).items()} for k, t in rows(dc, "TC").items()})
    assert sorted(tree) == [(4, n) for n in (1, 2, 3)] + [(16, n) for n in range(1, 16)]
    for key, table in tree.items():
        assert sorted(table.values()) == list(range(len(table))), key   # one code per value
    vendored = bsv.total_zeros()
    for key in tree:
        assert vendored[key] == {**tree[key], **LENIENT_TZ.get(key, {})}, key


def test_run_before():
    table = rows(blocks("DEC-RB-001")[0], "zerosLeft")
    tree = {k: {c: v for v, c in pairs(t).items()} for k, t in table.items()}
    assert sorted(tree, key=lambda k: (len(k), k)) == ["1", "2", "3", "4", "5", "6", ">6"]
    vendored = bsv.run_before()
    for zl in range(1, 15):
        key = str(zl) if zl <= 6 else ">6"
        extra = LENIENT_RB if zl > 6 else {}
        assert vendored[zl] == {**tree[key], **extra}, zl


def test_coded_block_pattern():
    block = blocks("DEC-CBP-001")[0]
    intra, inter = re.split(r"^inter", block, flags=re.M)
    tree = {"intra": [int(x) for x in re.findall(r"\d+", intra.replace("Intra_4x4", ""))],
            "inter": [int(x) for x in re.findall(r"\d+", inter)]}
    for name, values in tree.items():
        assert sorted(values) == list(range(48)), name          # a permutation of 0..47
    assert bsv.coded_block_pattern() == tree


def test_deblocking_thresholds():
    block = blocks("DEC-DBT-001")[0]
    a, b, idx = [], [], []
    for line in block.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "index" and not idx:
            idx = f[1:]
        if f[0] == "A" and len(f) > 2:
            a += [int(x) for x in f[1:]]
        if f[0] == "B" and len(f) > 2:
            b += [int(x) for x in f[1:]]
    # the first column is indices 0..15 as one entry
    alpha = [a[0]] * 16 + a[1:]
    beta = [b[0]] * 16 + b[1:]
    assert len(alpha) == len(beta) == 52
    tc = {}
    t_part = block[block.index("T[index]"):]
    for m in re.finditer(r"(\d+)(?:\.\.(\d+))?\s+(\d+) (\d+) (\d+)", t_part.split("\n", 1)[1]):
        lo = int(m.group(1)); hi = int(m.group(2) or lo)
        for i in range(lo, hi + 1):
            tc[i] = (int(m.group(3)), int(m.group(4)), int(m.group(5)))
    assert sorted(tc) == list(range(52))
    v_alpha, v_beta, v_tc = bsv.deblocking_tables()
    assert v_alpha == alpha
    assert v_beta == beta
    assert v_tc == [tc[i] for i in range(52)]


def test_chroma_qp():
    block = blocks("DEC-QP-001")[0].splitlines()
    qpi = block[0].split()
    qpc = block[1].split()
    assert qpi[:3] == ["qPI", "<", "30"] and qpc[:3] == ["QPC", "=", "qPI"]
    tree = list(range(30)) + [int(x) for x in qpc[3:]]
    assert [int(x) for x in qpi[3:]] == list(range(30, 52))
    assert bsv.qpc() == tree


@pytest.mark.parametrize("clause", ["DEC-CT-001", "DEC-TZ-001", "DEC-RB-001", "DEC-CBP-001",
                                    "DEC-DBT-001", "DEC-QP-001"])
def test_every_table_clause_has_its_block(clause):
    assert blocks(clause), clause
