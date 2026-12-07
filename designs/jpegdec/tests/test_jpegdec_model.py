"""The golden model checked against its clauses, before it judges anything.

Two halves, because the model has two: the integer inverse DCT is held to the
real-valued transform T.81 defines (VER-IDCT-001), and the stream decoding is
held to streams whose every coefficient the test chose (VER-STREAM-001).
"""

from __future__ import annotations

import ast
import math
import random
from pathlib import Path

import jpeg_streams as js
import jpegdec_model as m
import pytest

SEED = 0x6A706567


def real_idct(f):
    out = [[0.0] * 8 for _ in range(8)]
    for y in range(8):
        for x in range(8):
            s = 0.0
            for v in range(8):
                for u in range(8):
                    cu = math.sqrt(0.5) if u == 0 else 1.0
                    cv = math.sqrt(0.5) if v == 0 else 1.0
                    s += (cu * cv * f[v][u] * math.cos((2 * x + 1) * u * math.pi / 16)
                          * math.cos((2 * y + 1) * v * math.pi / 16))
            out[y][x] = s / 4
    return out


def test_the_matrix_is_the_clauses():
    # DEC-IDCT-001 states these eight magnitudes; the first row and column fix the rest.
    assert [m.IDCT_M[0][u] for u in range(8)] == [2896, 4017, 3784, 3406, 2896, 2276, 1567, 799]
    assert all(m.IDCT_M[x][0] == 2896 for x in range(8))
    assert all(abs(m.IDCT_M[x][u]) in (2896, 4017, 3784, 3406, 2276, 1567, 799)
               for x in range(8) for u in range(8))
    assert (m.IDCT_SCALE_BITS, m.PASS1_SHIFT, m.PASS2_SHIFT) == (13, 11, 15)


def test_idct_against_the_real_transform():
    rng = random.Random(SEED)
    worst, total, n = 0.0, 0.0, 0
    for trial in range(400):
        lim = (8, 64, 300, 1023)[trial % 4]
        f = [[rng.randint(-lim, lim) if rng.random() < 0.4 else 0 for _ in range(8)]
             for _ in range(8)]
        got, ref = m.idct_block(f), real_idct(f)
        for y in range(8):
            for x in range(8):
                r = min(255.0, max(0.0, ref[y][x] + 128))
                e = abs(got[y][x] - r)
                worst, total, n = max(worst, e), total + e, n + 1
    assert worst < 1.0, worst              # never a whole level away from the real value
    assert total / n < 0.3, total / n


def test_idct_fixed_points():
    zero = [[0] * 8 for _ in range(8)]
    assert m.idct_block(zero) == [[128] * 8 for _ in range(8)]
    for dc in (-1024, -8, 8, 80, 1016):
        f = [row[:] for row in zero]
        f[0][0] = dc
        want = min(255, max(0, 128 + round(dc / 8)))
        assert m.idct_block(f) == [[want] * 8 for _ in range(8)], dc


def test_zigzag_is_a_permutation_and_matches_an_independent_walk():
    assert sorted(m.ZIGZAG) == [(v, u) for v in range(8) for u in range(8)]
    assert m.ZIGZAG == js.ZZ
    assert m.ZIGZAG[:6] == [(0, 0), (0, 1), (1, 0), (2, 0), (1, 1), (0, 2)]


def test_extend():
    assert [m.extend(v, 3) for v in range(8)] == [-7, -6, -5, -4, 4, 5, 6, 7]
    assert m.extend(0, 0) == 0 and m.extend(0, 1) == -1 and m.extend(1, 1) == 1


def _case(rng, width, height, comps, restart):
    hmax, vmax = max(c[1] for c in comps), max(c[2] for c in comps)
    mcux, mcuy = -(-width // (8 * hmax)), -(-height // (8 * vmax))
    qt = {tq: [rng.randint(1, 40) for _ in range(64)] for tq in {c[3] for c in comps}}
    blocks = []
    for _ in range(mcux * mcuy):
        mcu = []
        for _, h, v, _ in comps:
            cb = []
            for _ in range(h * v):
                f = [[0] * 8 for _ in range(8)]
                f[0][0] = rng.randint(-60, 60)
                for _ in range(rng.choice((0, 1, 3, 12, 63))):
                    f[rng.randrange(8)][rng.randrange(8)] = rng.randint(-30, 30)
                cb.append(f)
            mcu.append(cb)
        blocks.append(mcu)
    # The expected planes, assembled here and not by the model.
    want = []
    for ci, (_, h, v, tq) in enumerate(comps):
        buf = [[0] * (mcux * h * 8) for _ in range(mcuy * v * 8)]
        for mi, mcu in enumerate(blocks):
            my, mx = divmod(mi, mcux)
            for bi, f in enumerate(mcu[ci]):
                by, bx = divmod(bi, h)
                deq = [[f[vv][uu] * qt[tq][js.ZZ.index((vv, uu))] for uu in range(8)]
                       for vv in range(8)]
                px = m.idct_block(deq)
                for yy in range(8):
                    buf[(my * v + by) * 8 + yy][(mx * h + bx) * 8:(mx * h + bx) * 8 + 8] = px[yy]
        pw, ph = -(-width * h // hmax), -(-height * v // vmax)
        want.append([row[:pw] for row in buf[:ph]])
    return js.build(width, height, comps, blocks, qt, restart), want


GREY = [(1, 1, 1, 0)]
C444 = [(1, 1, 1, 0), (2, 1, 1, 1), (3, 1, 1, 1)]
C422 = [(1, 2, 1, 0), (2, 1, 1, 1), (3, 1, 1, 1)]
C420 = [(1, 2, 2, 0), (2, 1, 1, 1), (3, 1, 1, 1)]


@pytest.mark.parametrize("comps", [GREY, C444, C422, C420], ids=["grey", "444", "422", "420"])
@pytest.mark.parametrize("size", [(8, 8), (16, 16), (17, 9), (40, 23), (33, 49)])
@pytest.mark.parametrize("restart", [0, 1, 3])
def test_streams_decode_to_the_coefficients_that_were_coded(comps, size, restart):
    rng = random.Random(hash((SEED, len(comps), comps[0][1], comps[0][2], size, restart)) & 0xFFFFFFFF)
    stream, want = _case(rng, size[0], size[1], comps, restart)
    frame = m.decode(stream)
    assert (frame.width, frame.height) == size
    assert [(p.ident, p.h, p.v) for p in frame.planes] == [c[:3] for c in comps]
    for p, w in zip(frame.planes, want):
        assert (p.height, p.width) == (len(w), len(w[0]))
        assert p.rows == w


def test_malformed_and_out_of_scope_streams_are_refused():
    rng = random.Random(SEED)
    stream, _ = _case(rng, 16, 16, C420, 0)
    for bad in (b"", stream[2:], stream[:-2], stream[:len(stream) // 2],
                stream.replace(b"\xFF\xC0", b"\xFF\xC2", 1)):       # progressive SOF
        with pytest.raises((m.StreamError, IndexError)):
            m.decode(bad)


def test_the_oracle_imports_no_implementation_and_no_image_library():
    tree = ast.parse(Path(m.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported == {"__future__", "math", "dataclasses"}, imported
