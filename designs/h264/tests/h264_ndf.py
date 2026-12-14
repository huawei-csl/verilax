"""This design's tables, read out of its NDF tree.

The golden model and VER-TAB-001 both need the standard's code tables and
threshold tables. The tree states them once, in the normative blocks of its
clauses, and this module is the one reader of those blocks: nothing else
transcribes a table, so a clause edit reaches every user of it.

Stdlib only. Reads designs/h264/ndf/; imports nothing.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

NDF = Path(__file__).resolve().parents[1] / "ndf"


@lru_cache(maxsize=None)
def blocks(clause: str) -> tuple[str, ...]:
    """The ```text ndf:normative blocks of one clause, in order."""
    for path in sorted(NDF.rglob("*.md")):
        text = path.read_text()
        m = re.search(r"^#+ .*\{#" + re.escape(clause) + r"\}\s*$", text, re.M)
        if not m:
            continue
        rest = text[m.end():]
        nxt = re.search(r"^#+ .*\{#[A-Z]", rest, re.M)
        body = rest[:nxt.start()] if nxt else rest
        return tuple(re.findall(r"```text ndf:normative\n(.*?)```", body, re.S))
    raise LookupError(clause)


def _pairs(text: str) -> dict[str, int]:
    """'v:code v:code ...' -> {code: v}."""
    return {c: int(v) for v, c in re.findall(r"(\d+):([01]+)", text)}


def _rows(block: str, head: str) -> dict[str, str]:
    """Lines that start with `head`, with their indented continuation lines,
    keyed by the token after `head` ('7', or '>6')."""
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


@lru_cache(maxsize=None)
def coeff_token() -> dict[str, dict[str, tuple[int, int]]]:
    """DEC-CT-001, per column '0', '2', '4', '8', '-1' (nC 0..1, 2..3, 4..7,
    >= 8, -1): {code: (TrailingOnes, TotalCoeff)}."""
    lines = blocks("DEC-CT-001")[0].splitlines()
    if lines[0].split()[:2] != ["T1", "TC"]:
        raise ValueError("DEC-CT-001: the table's header moved")
    cols = ["0", "2", "4", "8", "-1"]
    out: dict[str, dict[str, tuple[int, int]]] = {c: {} for c in cols}
    for line in lines[1:]:
        f = line.split()
        t1, tc = int(f[0]), int(f[1])
        for col, code in zip(cols, f[2:]):
            out[col][code] = (t1, tc)
    return out


@lru_cache(maxsize=None)
def total_zeros() -> dict[tuple[int, int], dict[str, int]]:
    """DEC-TZ-001: {(16 or 4, TotalCoeff): {code: total_zeros}}; 16 stands for
    blocks of 16 and of 15 coefficients."""
    four, dc = blocks("DEC-TZ-001")
    out = {(16, int(k)): _pairs(t) for k, t in _rows(four, "TC").items()}
    out.update({(4, int(k)): _pairs(t) for k, t in _rows(dc, "TC").items()})
    return out


@lru_cache(maxsize=None)
def run_before() -> dict[int, dict[str, int]]:
    """DEC-RB-001: {zerosLeft 1..14: {code: run_before}}."""
    rows = {k: _pairs(t) for k, t in _rows(blocks("DEC-RB-001")[0], "zerosLeft").items()}
    return {zl: rows[str(zl) if zl <= 6 else ">6"] for zl in range(1, 15)}


@lru_cache(maxsize=None)
def coded_block_pattern() -> dict[str, tuple[int, ...]]:
    """DEC-CBP-001: {'intra': cbp by codeNum 0..47, 'inter': ...}."""
    intra, inter = re.split(r"^inter", blocks("DEC-CBP-001")[0], flags=re.M)
    return {"intra": tuple(int(x) for x in re.findall(r"\d+", intra.replace("Intra_4x4", ""))),
            "inter": tuple(int(x) for x in re.findall(r"\d+", inter))}


@lru_cache(maxsize=None)
def deblocking() -> tuple[tuple[int, ...], tuple[int, ...], tuple[tuple[int, int, int], ...]]:
    """DEC-DBT-001: (alpha', beta', tC0 as (bS 1, 2, 3)), each by index 0..51."""
    block = blocks("DEC-DBT-001")[0]
    a: list[int] = []
    b: list[int] = []
    head, tail = block.split("T[index]", 1)
    for line in head.splitlines():
        f = line.split()
        if f and f[0] == "A":
            a += [int(x) for x in f[1:]]
        if f and f[0] == "B":
            b += [int(x) for x in f[1:]]
    alpha = (a[0],) * 16 + tuple(a[1:])            # the first column is indices 0..15
    beta = (b[0],) * 16 + tuple(b[1:])
    tc = {}
    for m in re.finditer(r"(\d+)(?:\.\.(\d+))?\s+(\d+) (\d+) (\d+)", tail.split("\n", 1)[1]):
        for i in range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1):
            tc[i] = (int(m.group(3)), int(m.group(4)), int(m.group(5)))
    if len(alpha) != 52 or len(beta) != 52 or sorted(tc) != list(range(52)):
        raise ValueError("DEC-DBT-001: a table is not 52 entries")
    return alpha, beta, tuple(tc[i] for i in range(52))


@lru_cache(maxsize=None)
def qpc() -> tuple[int, ...]:
    """DEC-QP-001: QPC by qPI 0..51."""
    qpi, row = blocks("DEC-QP-001")[0].splitlines()[:2]
    if qpi.split()[:3] != ["qPI", "<", "30"] or row.split()[:3] != ["QPC", "=", "qPI"]:
        raise ValueError("DEC-QP-001: the table's header moved")
    if [int(x) for x in qpi.split()[3:]] != list(range(30, 52)):
        raise ValueError("DEC-QP-001: the qPI row is not 30..51")
    return tuple(range(30)) + tuple(int(x) for x in row.split()[3:])


@lru_cache(maxsize=None)
def block_positions() -> dict[str, tuple[tuple[int, int], ...]]:
    """DEF-MB-001: {'luma': (x, y) of luma4x4BlkIdx 0..15, 'chroma': of 0..3}."""
    out = {}
    for para in blocks("DEF-MB-001")[0].strip().split("\n\n"):
        rows = {f[0]: [int(v) for v in f[1:]] for f in (l.split() for l in para.splitlines())}
        name = "luma" if "luma4x4BlkIdx" in rows else "chroma"
        idx = rows.get("luma4x4BlkIdx") or rows.get("chroma4x4BlkIdx")
        if idx != list(range(len(idx))):
            raise ValueError("DEF-MB-001: the block index row moved")
        out[name] = tuple(zip(rows["x"], rows["y"]))
    return out


@lru_cache(maxsize=None)
def zigzag() -> tuple[int, ...]:
    """DEF-MB-001: 4r + c of zig-zag position k = 0..15."""
    k, pos = blocks("DEF-MB-001")[1].splitlines()[:2]
    if [int(v) for v in k.split()[1:]] != list(range(16)) or not pos.startswith("4r + c"):
        raise ValueError("DEF-MB-001: the zig-zag rows moved")
    order = tuple(int(v) for v in pos.split()[3:])
    if sorted(order) != list(range(16)):
        raise ValueError("DEF-MB-001: the zig-zag order is not a permutation")
    return order


@lru_cache(maxsize=None)
def dequant_v() -> tuple[tuple[int, int, int], ...]:
    """DEC-DQ-001: v by m = 0..5 as (both even, both odd, otherwise)."""
    rows = {}
    for line in blocks("DEC-DQ-001")[0].splitlines():
        m = re.match(r"(m|r, c both even|r, c both odd|otherwise)\s+(.*)", line)
        if m:
            rows[m.group(1)] = [int(v) for v in m.group(2).split()]
    if rows["m"] != list(range(6)):
        raise ValueError("DEC-DQ-001: the m row moved")
    return tuple(zip(rows["r, c both even"], rows["r, c both odd"], rows["otherwise"]))
