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


def test_the_constants_are_the_clauses():
    # DEC-IDCT-001 states these twelve; each is round(c * 2^13) for the c in its name.
    want = {"0_298631336": 2446, "0_390180644": 3196, "0_541196100": 4433,
            "0_765366865": 6270, "0_899976223": 7373, "1_175875602": 9633,
            "1_501321110": 12299, "1_847759065": 15137, "1_961570560": 16069,
            "2_053119869": 16819, "2_562915447": 20995, "3_072711026": 25172}
    for name, value in want.items():
        assert getattr(m, "K_" + name) == value == round(float(name.replace("_", ".")) * 8192)
    assert (m.CONST_BITS, m.PASS1_BITS) == (13, 2)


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
    assert total / n < 0.27, total / n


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
                f[0][0] = rng.randint(-51, 51)         # x 40 stays inside DEC-RANGE-001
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


def _with_segment(stream: bytes, segment: bytes) -> bytes:
    """`stream` with one more marker segment just before its scan header."""
    at = stream.index(b"\xFF\xDA")
    return stream[:at] + segment + stream[at:]


def _dht(tc: int, bits: list[int], vals: list[int]) -> bytes:
    body = bytes([tc << 4]) + bytes(bits) + bytes(vals)
    return b"\xFF\xC4" + (len(body) + 2).to_bytes(2, "big") + body


def test_tables_larger_than_their_alphabet_are_refused():
    """VER-STREAM-001, DEC-SCOPE-001: a DC table of 13 symbols, an AC table of 163."""
    rng = random.Random(SEED)
    stream, want = _case(rng, 16, 16, GREY, 0)
    assert m.decode(_with_segment(stream, _dht(0, js.DC_BITS, js.DC_VALS))).planes[0].rows == want[0]
    dc13 = [0, 0, 0, 13] + [0] * 12
    with pytest.raises(m.StreamError):
        m.decode(_with_segment(stream, _dht(0, dc13, list(range(13)))))
    ac163 = [0] * 7 + [163] + [0] * 8
    with pytest.raises(m.StreamError):
        m.decode(_with_segment(stream, _dht(1, ac163, js.AC_VALS + [0x0B])))


def _two_blocks(second_dc: int, ac: int, q1: int) -> bytes:
    """A 16 x 8 grey frame: DC +-1024 then `second_dc` at a table entry of 1, and
    one AC value `ac` at zig-zag position 1 under a table entry of `q1`. The
    first block keeps every DC difference within category 11."""
    q = [1, q1] + [1] * 62
    a = [[0] * 8 for _ in range(8)]
    b = [[0] * 8 for _ in range(8)]
    a[0][0], b[0][0], b[0][1] = (1024 if second_dc >= 0 else -1024), second_dc, ac
    return js.build(16, 8, GREY, [[[a]], [[b]]], {0: q})


@pytest.mark.parametrize("second_dc, ac, q1, inside", [
    (2047, 0, 1, True), (2048, 0, 1, False),
    (-2048, 0, 1, True), (-2049, 0, 1, False),
    (0, 682, 3, True), (0, 683, 3, False),
    (0, -682, 3, True), (0, -683, 3, False),
])
def test_coefficients_one_past_the_range_are_refused(second_dc, ac, q1, inside):
    """VER-STREAM-001, DEC-RANGE-001: -2048..2047 decodes, one past either end does not."""
    stream = _two_blocks(second_dc, ac, q1)
    if inside:
        frame = m.decode(stream)
        f = [[0] * 8 for _ in range(8)]
        f[0][0], f[0][1] = second_dc, ac * q1
        assert [row[8:] for row in frame.planes[0].rows] == m.idct_block(f)
    else:
        with pytest.raises(m.StreamError):
            m.decode(stream)


def test_the_oracle_imports_no_implementation_and_no_image_library():
    tree = ast.parse(Path(m.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported == {"__future__", "dataclasses"}, imported


# ---------------------------------------------------------------- VER-XDEC-001

def _pictures():
    """Three small RGB pictures, as bytes: a ramp, noise, and hard edges."""
    rng = random.Random(SEED + 1)
    w, h = 41, 27                           # not a multiple of any MCU size
    ramp = bytes(c for y in range(h) for x in range(w)
                 for c in (x * 255 // w, y * 255 // h, (x + y) * 5 % 256))
    noise = bytes(rng.randrange(256) for _ in range(w * h * 3))
    edges = bytes(255 * ((x // 5 + y // 3) % 2) for y in range(h) for x in range(w)
                  for _ in range(3))
    return (w, h), {"ramp": ramp, "noise": noise, "edges": edges}


@pytest.mark.parametrize("quality", [10, 75, 100])
@pytest.mark.parametrize("form", ["grey", "444", "422", "420"])
def test_every_sample_equals_an_independent_decoder(form, quality):
    """VER-XDEC-001: an encoder's own streams, decoded by a libjpeg-based decoder.

    The library is a second decoder and not the oracle: the model imports none
    of it. Luma is compared in every format; chroma where the library returns
    it as decoded, which is 4:4:4 only — elsewhere it upsamples first.
    """
    image = pytest.importorskip("PIL.Image")
    import io
    (w, h), pictures = _pictures()
    for name, rgb in pictures.items():
        im = image.frombytes("RGB", (w, h), rgb)
        buf = io.BytesIO()
        if form == "grey":
            im.convert("L").save(buf, "JPEG", quality=quality)
        else:
            im.save(buf, "JPEG", quality=quality, subsampling={"444": 0, "422": 1, "420": 2}[form])
        data = buf.getvalue()
        ref = image.open(io.BytesIO(data))
        if form != "grey":
            ref.draft("YCbCr", ref.size)    # the component values, no colour conversion
            assert ref.mode == "YCbCr"
        frame = m.decode(data)
        assert (frame.width, frame.height) == (w, h)
        bands = ref.split()
        for ci in range(3 if form == "444" else 1):
            want = list(bands[ci].tobytes())
            got = [s for row in frame.planes[ci].rows for s in row]
            assert got == want, (name, form, quality, ci)
