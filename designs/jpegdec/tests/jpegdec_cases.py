"""The streams the implementation is judged on — VER-GOLD-001, VER-ERR-001.

Everything here is built by this directory's own builder (`jpeg_streams.py`),
from coefficients chosen here or from pictures put through a forward DCT here,
so no corpus and no other encoder is needed. Nothing here imports the golden
model except to assemble an expected frame, which the tests then compare with
what the model itself decodes.

    built       VER-STREAM-001's cases: four formats, five sizes, three restart
                intervals, coefficients drawn at random
    pictures    VER-XDEC-001's three pictures through a forward DCT and a
                quantiser of this file's own, every format, three qualities
    extremes    a 65535 x 1 and a 1 x 65535 frame; DEC-RANGE-001's bounds
    syntax      fill bytes, APPn and COM, tables merged into one segment,
                tables redefined before the scan
    refused     one stream per class of DEC-ERR-001, and a truncated one
"""

from __future__ import annotations

import math
import random
import zlib

import jpeg_streams as js

SEED = 0x6A706567

GREY = [(1, 1, 1, 0)]
C444 = [(1, 1, 1, 0), (2, 1, 1, 1), (3, 1, 1, 1)]
C422 = [(1, 2, 1, 0), (2, 1, 1, 1), (3, 1, 1, 1)]
C420 = [(1, 2, 2, 0), (2, 1, 1, 1), (3, 1, 1, 1)]
FORMATS = {"grey": GREY, "444": C444, "422": C422, "420": C420}
SIZES = [(8, 8), (16, 16), (17, 9), (40, 23), (33, 49)]
RESTARTS = [0, 1, 3]


def mcus(width: int, height: int, comps) -> tuple[int, int]:
    hmax, vmax = max(c[1] for c in comps), max(c[2] for c in comps)
    return -(-width // (8 * hmax)), -(-height // (8 * vmax))


def blocks_of(width: int, height: int, comps) -> int:
    """N of CON-RATE-001: the blocks the scan codes."""
    mx, my = mcus(width, height, comps)
    return mx * my * sum(h * v for _, h, v, _ in comps)


def coded_case(rng: random.Random, width: int, height: int, comps, restart: int):
    """A stream of random quantised coefficients, and the coefficients and
    tables it codes: (stream, blocks, qtables)."""
    mcux, mcuy = mcus(width, height, comps)
    qt = {tq: [rng.randint(1, 40) for _ in range(64)] for tq in {c[3] for c in comps}}
    blocks = []
    for _ in range(mcux * mcuy):
        mcu = []
        for _, h, v, _ in comps:
            cb = []
            for _ in range(h * v):
                f = [[0] * 8 for _ in range(8)]
                f[0][0] = rng.randint(-51, 51)          # x 40 stays inside DEC-RANGE-001
                for _ in range(rng.choice((0, 1, 3, 12, 63))):
                    f[rng.randrange(8)][rng.randrange(8)] = rng.randint(-30, 30)
                cb.append(f)
            mcu.append(cb)
        blocks.append(mcu)
    return js.build(width, height, comps, blocks, qt, restart), blocks, qt


def built() -> list[tuple[str, bytes, int]]:
    """VER-STREAM-001's sixty cases: (name, stream, blocks)."""
    out = []
    for fname, comps in FORMATS.items():
        for size in SIZES:
            for restart in RESTARTS:
                # crc32, not hash(): a str's hash changes from run to run
                rng = random.Random(SEED ^ zlib.crc32(f"{fname} {size} {restart}".encode()))
                stream, _, _ = coded_case(rng, size[0], size[1], comps, restart)
                out.append((f"{fname}-{size[0]}x{size[1]}-r{restart}", stream,
                            blocks_of(size[0], size[1], comps)))
    return out


# ── pictures through a forward DCT ────────────────────────────────────────

def _pictures():
    """VER-XDEC-001's three 41 x 27 RGB pictures: a ramp, noise, hard edges."""
    rng = random.Random(SEED + 1)
    w, h = 41, 27
    ramp = [(x * 255 // w, y * 255 // h, (x + y) * 5 % 256) for y in range(h) for x in range(w)]
    noise = [(rng.randrange(256), rng.randrange(256), rng.randrange(256))
             for _ in range(w * h)]
    edges = [(255 * ((x // 5 + y // 3) % 2),) * 3 for y in range(h) for x in range(w)]
    return (w, h), {"ramp": ramp, "noise": noise, "edges": edges}


def _ycc(rgb):
    r, g, b = rgb
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    return [min(255, max(0, round(v))) for v in (y, cb, cr)]


_COS = [[math.cos((2 * x + 1) * u * math.pi / 16) for x in range(8)] for u in range(8)]


def _fdct(block):
    """T.81 A.3.3's forward DCT of a level-shifted 8 x 8 block, in floating point."""
    out = [[0.0] * 8 for _ in range(8)]
    for v in range(8):
        for u in range(8):
            s = 0.0
            for y in range(8):
                for x in range(8):
                    s += block[y][x] * _COS[u][x] * _COS[v][y]
            cu = math.sqrt(0.5) if u == 0 else 1.0
            cv = math.sqrt(0.5) if v == 0 else 1.0
            out[v][u] = cu * cv * s / 4
    return out


def _qtable(quality: int, chroma: bool) -> list[int]:
    """A quantisation table of this file's own, in zig-zag order: entries grow
    with frequency, scaled by quality the usual way (50 -> x1, 100 -> 1)."""
    scale = 5000 // quality if quality < 50 else 200 - 2 * quality
    out = []
    for v, u in js.ZZ:
        base = 10 + 4 * (u + v) + (6 if chroma else 0) + (u * v) // 2
        out.append(min(255, max(1, (base * scale + 50) // 100)))
    return out


def picture_streams() -> list[tuple[str, bytes, int]]:
    """VER-GOLD-001's pictures: (name, stream, blocks)."""
    (w, h), pics = _pictures()
    out = []
    for pname, rgb in pics.items():
        ycc = [_ycc(p) for p in rgb]
        for fname, comps in FORMATS.items():
            for quality in (10, 75, 100):
                planes = [[[ycc[y * w + x][c] for x in range(w)] for y in range(h)]
                          for c in range(len(comps))]
                qt = {0: _qtable(quality, False), 1: _qtable(quality, True)}
                hmax = max(c[1] for c in comps)
                vmax = max(c[2] for c in comps)
                mcux, mcuy = mcus(w, h, comps)
                blocks = []
                for my in range(mcuy):
                    for mx in range(mcux):
                        mcu = []
                        for ci, (_, hh, vv, tq) in enumerate(comps):
                            cb = []
                            for by in range(vv):
                                for bx in range(hh):
                                    blk = []
                                    for yy in range(8):
                                        row = []
                                        for xx in range(8):
                                            # the component's own sample grid,
                                            # subsampled by averaging, edges repeated
                                            px = (mx * hh + bx) * 8 + xx
                                            py = (my * vv + by) * 8 + yy
                                            sx, sy = hmax // hh, vmax // vv
                                            acc = 0
                                            for dy in range(sy):
                                                for dx in range(sx):
                                                    X = min(w - 1, px * sx + dx)
                                                    Y = min(h - 1, py * sy + dy)
                                                    acc += planes[ci][Y][X]
                                            row.append(acc // (sx * sy) - 128)
                                        blk.append(row)
                                    f = _fdct(blk)
                                    q = qt[tq]
                                    cb.append([[round(f[v][u] / q[js.ZZ.index((v, u))])
                                                for u in range(8)] for v in range(8)])
                            mcu.append(cb)
                        blocks.append(mcu)
                stream = js.build(w, h, comps, blocks, qt)
                out.append((f"{pname}-{fname}-q{quality}", stream, blocks_of(w, h, comps)))
    return out


# ── extremes ──────────────────────────────────────────────────────────────

def extreme_streams() -> list[tuple[str, bytes, int]]:
    """CON-SIZE-001's widest and tallest greyscale frames, and coefficients at
    both ends of DEC-RANGE-001."""
    out = []
    rng = random.Random(SEED + 2)
    for w, h in ((65535, 1), (1, 65535)):
        n = blocks_of(w, h, GREY)
        blocks = []
        for i in range(n):
            f = [[0] * 8 for _ in range(8)]
            f[0][0] = (i * 7) % 201 - 100
            if i % 5 == 0:
                f[rng.randrange(8)][rng.randrange(8)] = rng.randint(-20, 20)
            blocks.append([[f]])
        out.append((f"grey-{w}x{h}", js.build(w, h, GREY, blocks, {0: [3] * 64}), n))
    # DEC-RANGE-001's two ends: DC at 2047 and -2048 under an entry of 1, and an
    # AC value of +-682 under an entry of 3 (2046).
    for name, dcs, ac in (("range-high", (1024, 2047), 682), ("range-low", (-1024, -2048), -682)):
        a = [[0] * 8 for _ in range(8)]
        b = [[0] * 8 for _ in range(8)]
        a[0][0], b[0][0], b[0][1] = dcs[0], dcs[1], ac
        out.append((name, js.build(16, 8, GREY, [[[a]], [[b]]], {0: [1, 3] + [1] * 62}), 2))
    return out


# ── marker-level variations of a built stream ─────────────────────────────

def segments(stream: bytes) -> tuple[list[bytes], bytes]:
    """A builder's stream split into its header marker segments (SOI excluded,
    SOS included) and everything after the SOS segment."""
    assert stream[:2] == b"\xFF\xD8"
    pos, segs = 2, []
    while True:
        marker = stream[pos + 1]
        length = (stream[pos + 2] << 8) | stream[pos + 3]
        segs.append(stream[pos:pos + 2 + length])
        pos += 2 + length
        if marker == 0xDA:
            return segs, stream[pos:]


def _seg(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body


def syntax_streams() -> list[tuple[str, bytes, int]]:
    """DEC-SCOPE-001's syntax beyond what the builder writes: fill bytes before
    markers (in the header and before RSTm and EOI), APPn and COM segments,
    all tables in one DQT and one DHT segment, and tables redefined."""
    out = []
    rng = random.Random(SEED + 3)
    stream, _, _ = coded_case(rng, 33, 17, C420, 2)
    segs, scan = segments(stream)
    n = blocks_of(33, 17, C420)
    # fill bytes before every marker, scan markers included
    filled = b"\xFF\xD8" + b"".join(b"\xFF\xFF" + s for s in segs)
    sc = bytearray()
    i = 0
    while i < len(scan):
        if scan[i] == 0xFF and i + 1 < len(scan) and scan[i + 1] != 0x00:
            sc += b"\xFF\xFF\xFF"
            i += 1
            continue
        sc.append(scan[i])
        i += 1
    out.append(("fill-bytes", filled + bytes(sc), n))
    # APPn and COM segments between every pair, including an empty one
    extra = [_seg(0xFE, b"a comment"), _seg(0xE1, bytes(range(40))), _seg(0xEF, b"")]
    out.append(("app-com", b"\xFF\xD8" + b"".join(s + extra[k % 3] for k, s in enumerate(segs[:-1]))
                + segs[-1] + scan, n))
    # every DQT in one segment, every DHT in one segment
    dqt = b"".join(s[4:] for s in segs if s[1] == 0xDB)
    dht = b"".join(s[4:] for s in segs if s[1] == 0xC4)
    rest = [s for s in segs if s[1] not in (0xDB, 0xC4)]
    merged = (b"\xFF\xD8" + _seg(0xDB, dqt) + _seg(0xC4, dht)
              + b"".join(rest) + scan)
    out.append(("merged-tables", merged, n))
    # tables defined first with other contents, then redefined
    junk_q = _seg(0xDB, bytes([0]) + bytes([77] * 64) + bytes([1]) + bytes([99] * 64))
    junk_h = _seg(0xC4, bytes([0x00]) + bytes([2] + [0] * 15) + bytes([3, 4])
                  + bytes([0x10]) + bytes([1] + [0] * 15) + bytes([0]))
    out.append(("redefined-tables", b"\xFF\xD8" + junk_q + junk_h + b"".join(segs) + scan, n))
    return out


def gold_streams() -> list[tuple[str, bytes, int]]:
    return built() + picture_streams() + extreme_streams() + syntax_streams()


# ── refused streams, one per class of DEC-ERR-001 ─────────────────────────

def _replace_seg(stream: bytes, marker: int, new: bytes) -> bytes:
    segs, scan = segments(stream)
    return b"\xFF\xD8" + b"".join(new if s[1] == marker else s for s in segs) + scan


def _scan_bits(width, height, symbols) -> bytes:
    """A greyscale stream whose entropy-coded data is the given (value, bits)
    pairs under the builder's flat tables, padded with ones."""
    base, _, _ = coded_case(random.Random(0), width, height, GREY, 0)
    segs, _ = segments(base)
    bits = js._Out()
    for value, n in symbols:
        bits.put(value, n)
    bits.flush()
    return b"\xFF\xD8" + b"".join(segs) + bytes(bits.buf) + b"\xFF\xD9"


def refused_streams() -> list[tuple[str, int, bytes]]:
    """(name, DEC-ERR-001 class, stream) for streams the model refuses."""
    rng = random.Random(SEED + 4)
    good, _, _ = coded_case(rng, 32, 32, C420, 1)
    segs, scan = segments(good)
    sof = next(s for s in segs if s[1] == 0xC0)
    sos = next(s for s in segs if s[1] == 0xDA)
    dc = js.AC_VALS.index
    out = []
    # 1: a marker the boundary does not admit; a non-FF where a marker belongs
    out.append(("progressive-sof", 1, good.replace(b"\xFF\xC0", b"\xFF\xC2", 1)))
    out.append(("no-marker", 1, b"\xFF\xD8" + segs[0] + b"\x00" + b"".join(segs[1:]) + scan))
    # 2: segment lengths that disagree with their content
    out.append(("dri-length", 2, _replace_seg(good, 0xDD, b"\xFF\xDD\x00\x05\x00\x01\x00")))
    out.append(("sof-length", 2, _replace_seg(good, 0xC0, sof[:2] + b"\x00\x12" + sof[4:] + b"\x00")))
    # 3: frame headers outside the boundary
    out.append(("precision-12", 3, _replace_seg(good, 0xC0, sof[:4] + b"\x0C" + sof[5:])))
    out.append(("sampling-3x1", 3, _replace_seg(good, 0xC0, sof[:11] + b"\x31" + sof[12:])))
    out.append(("width-0", 3, _replace_seg(good, 0xC0, sof[:7] + b"\x00\x00" + sof[9:])))
    # 4: tables outside the boundary
    out.append(("dqt-16bit", 4, b"\xFF\xD8" + _seg(0xDB, b"\x10" + bytes(128)) + good[2:]))
    out.append(("dht-class-2", 4, b"\xFF\xD8" + _seg(0xC4, b"\x20" + bytes([1] + [0] * 15) + b"\x00")
                + good[2:]))
    out.append(("dc-13-symbols", 4, b"\xFF\xD8" + good[2:good.index(b"\xFF\xDA")]
                + _seg(0xC4, b"\x00" + bytes([0, 0, 0, 13] + [0] * 12) + bytes(range(13)))
                + good[good.index(b"\xFF\xDA"):]))
    out.append(("over-full-code", 4, b"\xFF\xD8" + _seg(0xC4, b"\x00" + bytes([3] + [0] * 15)
                                                       + b"\x00\x01\x02") + good[2:]))
    # 5: scan headers outside the boundary
    out.append(("scan-component", 5, _replace_seg(good, 0xDA, sos[:5] + b"\x09" + sos[6:])))
    out.append(("scan-table-undefined", 5, _replace_seg(good, 0xDA, sos[:6] + b"\x11" + sos[7:])))
    out.append(("spectral", 5, _replace_seg(good, 0xDA, sos[:-3] + b"\x01\x3F\x00")))
    # 6: no Huffman code matches: sixteen ones
    out.append(("no-code", 6, _scan_bits(8, 8, [(0xFFFF, 16)])))
    # 7: a run past the last coefficient: DC 0, three ZRLs, then (15, 1)
    out.append(("run-past-63", 7, _scan_bits(8, 8, [(0, 4)] + [(dc(0xF0), 8)] * 3
                                              + [(dc(0xF1), 8), (1, 1)])))
    # 8: a coefficient one past DEC-RANGE-001
    a = [[0] * 8 for _ in range(8)]
    b = [[0] * 8 for _ in range(8)]
    a[0][0], b[0][0] = 1024, 2048
    out.append(("range", 8, js.build(16, 8, GREY, [[[a]], [[b]]], {0: [1] * 64})))
    # 9: restart markers out of sequence; EOI before the last MCU
    i = good.index(b"\xFF\xD1")
    out.append(("rst-sequence", 9, good[:i] + b"\xFF\xD2" + good[i + 2:]))
    out.append(("early-eoi", 9, good[:good.index(b"\xFF\xD1")] + b"\xFF\xD9"))
    return out


def truncated_stream() -> bytes:
    rng = random.Random(SEED + 5)
    good, _, _ = coded_case(rng, 16, 16, C420, 0)
    return good[:len(good) * 2 // 3]
