"""The golden model of designs/jpegdec: a baseline JPEG decoder in integers.

A transcription of designs/jpegdec/ndf/20-behavior/decoding.md, one function
per clause. It is the oracle VER-MODEL-001 names: it imports no implementation
and no image library, and every sample it returns is exact integer arithmetic,
so two runs and two machines agree to the bit.

What makes that possible is DEC-IDCT-001. ITU-T T.81 defines the inverse DCT
over the reals and accepts any decoder within a tolerance; this tree fixes one
integer transform, and this file is that transform and nothing cleverer. The
transform is the one the Independent JPEG Group's software calls "islow", so a
decoder built on that software is an independent check of every sample
(VER-XDEC-001) — a check on this file, which imports none of it.

Stdlib only.
"""

from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------- DEC-IDCT-001

CONST_BITS = 13         # the scale of the twelve constants
PASS1_BITS = 2          # extra precision kept between the two passes

# round(c * 2^13) for the twelve irrational constants of the factorisation.
# test_jpegdec_model.py pins them to the values the clause states.
K_0_298631336 = 2446
K_0_390180644 = 3196
K_0_541196100 = 4433
K_0_765366865 = 6270
K_0_899976223 = 7373
K_1_175875602 = 9633
K_1_501321110 = 12299
K_1_847759065 = 15137
K_1_961570560 = 16069
K_2_053119869 = 16819
K_2_562915447 = 20995
K_3_072711026 = 25172


def _idct_1d(d: list[int], shift: int) -> list[int]:
    """DEC-IDCT-001's one-dimensional pass: eight values in, eight out."""
    # even part: d0, d2, d4, d6
    z1 = (d[2] + d[6]) * K_0_541196100
    e2 = z1 - d[6] * K_1_847759065
    e3 = z1 + d[2] * K_0_765366865
    e0 = (d[0] + d[4]) << CONST_BITS
    e1 = (d[0] - d[4]) << CONST_BITS
    a0, a3 = e0 + e3, e0 - e3
    a1, a2 = e1 + e2, e1 - e2
    # odd part: d1, d3, d5, d7
    z1 = d[7] + d[1]
    z2 = d[5] + d[3]
    z3 = d[7] + d[3]
    z4 = d[5] + d[1]
    z5 = (z3 + z4) * K_1_175875602
    z1 = -z1 * K_0_899976223
    z2 = -z2 * K_2_562915447
    z3 = z5 - z3 * K_1_961570560
    z4 = z5 - z4 * K_0_390180644
    b0 = d[7] * K_0_298631336 + z1 + z3
    b1 = d[5] * K_2_053119869 + z2 + z4
    b2 = d[3] * K_3_072711026 + z2 + z3
    b3 = d[1] * K_1_501321110 + z1 + z4
    half = 1 << (shift - 1)
    return [(v + half) >> shift for v in
            (a0 + b3, a1 + b2, a2 + b1, a3 + b0, a3 - b0, a2 - b1, a1 - b2, a0 - b3)]


def idct_block(f: list[list[int]]) -> list[list[int]]:
    """DEC-IDCT-001: 8x8 dequantised coefficients f[v][u] -> 8x8 samples [y][x]."""
    g = [[0] * 8 for _ in range(8)]
    for u in range(8):                      # pass 1: vertical, one column at a time
        col = _idct_1d([f[v][u] for v in range(8)], CONST_BITS - PASS1_BITS)
        for y in range(8):
            g[y][u] = col[y]
    out = []
    for y in range(8):                      # pass 2: horizontal, one row at a time
        row = _idct_1d(g[y], CONST_BITS + PASS1_BITS + 3)
        out.append([min(255, max(0, p + 128)) for p in row])   # level shift, then clamp
    return out


# ------------------------------------------------------------------ DEC-ZZ-001

def zigzag() -> list[tuple[int, int]]:
    """DEC-ZZ-001: position k of the zig-zag sequence -> (v, u)."""
    order = []
    for s in range(15):                     # anti-diagonals u + v = s
        diag = [(v, s - v) for v in range(8) if 0 <= s - v < 8]
        order += diag if s % 2 else diag[::-1]
    return order


ZIGZAG = zigzag()


# ---------------------------------------------------------------- the stream

class StreamError(ValueError):
    """The stream is malformed, or outside DEC-SCOPE-001's boundary."""


@dataclass
class Plane:
    ident: int                 # the component identifier of the frame header
    h: int                     # horizontal sampling factor
    v: int                     # vertical sampling factor
    width: int
    height: int
    rows: list[list[int]]      # height rows of width samples, 0..255


@dataclass
class Frame:
    width: int
    height: int
    planes: list[Plane]


def huffman_table(bits: list[int], vals: list[int]) -> dict[tuple[int, int], int]:
    """DEC-HUFF-001: (length, code) -> symbol, codes assigned canonically."""
    table, code, i = {}, 0, 0
    for length in range(1, 17):
        for _ in range(bits[length - 1]):
            table[(length, code)] = vals[i]
            code += 1
            i += 1
        if code > (1 << length):
            raise StreamError("Huffman table assigns more codes than a length holds")
        code <<= 1
    return table


class _Bits:
    """One entropy-coded segment, byte stuffing already removed."""

    def __init__(self, data: bytes):
        self.data, self.pos, self.acc, self.n = data, 0, 0, 0

    def bit(self) -> int:
        if self.n == 0:
            if self.pos >= len(self.data):
                raise StreamError("entropy-coded segment ends inside a block")
            self.acc, self.n = self.data[self.pos], 8
            self.pos += 1
        self.n -= 1
        return (self.acc >> self.n) & 1

    def receive(self, s: int) -> int:
        v = 0
        for _ in range(s):
            v = (v << 1) | self.bit()
        return v

    def symbol(self, table) -> int:
        code = 0
        for length in range(1, 17):
            code = (code << 1) | self.bit()
            if (length, code) in table:
                return table[(length, code)]
        raise StreamError("no Huffman code matches the next 16 bits")


# DEC-SCOPE-001: the largest Huffman tables, the two alphabets of the baseline
# process — DC categories 0..11, and 160 run/size pairs, EOB and ZRL.
DC_SYMBOLS_MAX = 12
AC_SYMBOLS_MAX = 162

# DEC-RANGE-001: the range of a dequantised coefficient.
COEF_MIN, COEF_MAX = -2048, 2047


def in_range(f: int) -> int:
    """DEC-RANGE-001: a dequantised coefficient, or the stream is refused."""
    if not COEF_MIN <= f <= COEF_MAX:
        raise StreamError("a dequantised coefficient outside DEC-RANGE-001")
    return f


def extend(v: int, s: int) -> int:
    """DEC-COEF-001: the s-bit magnitude field v as a signed value."""
    return v if s == 0 or v >= (1 << (s - 1)) else v - (1 << s) + 1


def _segments(data: bytes, pos: int) -> tuple[list[bytes], int]:
    """Split scan data at RSTn; returns the unstuffed segments and the position
    of the marker that ended the scan."""
    segs, cur = [], bytearray()
    while True:
        if pos >= len(data):
            raise StreamError("stream ends inside the scan")
        b = data[pos]
        if b != 0xFF:
            cur.append(b)
            pos += 1
            continue
        if pos + 1 >= len(data):
            raise StreamError("stream ends inside a marker")
        m = data[pos + 1]
        if m == 0x00:                       # a stuffed FF
            cur.append(0xFF)
            pos += 2
        elif 0xD0 <= m <= 0xD7:             # RSTn
            if m != 0xD0 + (len(segs) & 7):
                raise StreamError("restart markers out of sequence")
            segs.append(bytes(cur))
            cur = bytearray()
            pos += 2
        elif m == 0xFF:                     # fill byte before a marker
            pos += 1
        else:
            segs.append(bytes(cur))
            return segs, pos


def decode(data: bytes) -> Frame:
    """DEC-PROC-001: golden(stream) -> frame."""
    if data[:2] != b"\xFF\xD8":
        raise StreamError("no SOI")
    pos = 2
    qt: dict[int, list[int]] = {}
    ht: dict[tuple[int, int], dict] = {}
    frame = None
    restart = 0
    while True:
        if pos + 4 > len(data) or data[pos] != 0xFF:
            raise StreamError("marker expected")
        marker = data[pos + 1]
        if marker == 0xFF:                  # fill byte
            pos += 1
            continue
        length = (data[pos + 2] << 8) | data[pos + 3]
        seg = data[pos + 4:pos + 2 + length]
        if len(seg) != length - 2:
            raise StreamError("marker segment runs past the end of the stream")
        pos += 2 + length
        if marker == 0xDB:                                  # DQT
            i = 0
            while i < len(seg):
                pq, tq = seg[i] >> 4, seg[i] & 15
                if pq != 0 or tq > 3 or i + 65 > len(seg):
                    raise StreamError("quantisation table is not 8-bit, or is short")
                qt[tq] = list(seg[i + 1:i + 65])
                i += 65
        elif marker == 0xC4:                                # DHT
            i = 0
            while i < len(seg):
                tc, th = seg[i] >> 4, seg[i] & 15
                bits = list(seg[i + 1:i + 17])
                n = sum(bits)
                if tc > 1 or th > 1 or len(bits) != 16 or i + 17 + n > len(seg):
                    raise StreamError("Huffman table outside the baseline process")
                if n > (DC_SYMBOLS_MAX if tc == 0 else AC_SYMBOLS_MAX):
                    raise StreamError("Huffman table larger than its alphabet")   # DEC-SCOPE-001
                ht[(tc, th)] = huffman_table(bits, list(seg[i + 17:i + 17 + n]))
                i += 17 + n
        elif marker == 0xC0:                                # SOF0
            if frame is not None:
                raise StreamError("second frame header")
            if len(seg) < 6 or seg[0] != 8:
                raise StreamError("sample precision is not 8 bits")
            height, width, nf = (seg[1] << 8) | seg[2], (seg[3] << 8) | seg[4], seg[5]
            if width == 0 or height == 0 or nf not in (1, 3) or len(seg) != 6 + 3 * nf:
                raise StreamError("frame header outside DEC-SCOPE-001")
            comps = [(seg[6 + 3 * i], seg[7 + 3 * i] >> 4, seg[7 + 3 * i] & 15, seg[8 + 3 * i])
                     for i in range(nf)]
            if nf == 1:
                comps = [(comps[0][0], 1, 1, comps[0][3])]
            elif not (comps[0][1] in (1, 2) and comps[0][2] in (1, 2)
                      and all(c[1] == 1 and c[2] == 1 for c in comps[1:])):
                raise StreamError("sampling factors outside DEC-SCOPE-001")
            frame = (width, height, comps)
        elif marker == 0xDD:                                # DRI
            if len(seg) != 2:
                raise StreamError("bad DRI")
            restart = (seg[0] << 8) | seg[1]
        elif marker == 0xDA:                                # SOS
            if frame is None:
                raise StreamError("scan before frame header")
            return _scan(data, pos, seg, frame, qt, ht, restart)
        elif 0xE0 <= marker <= 0xEF or marker == 0xFE:      # APPn, COM: skipped
            pass
        else:
            raise StreamError(f"marker FF{marker:02X} is outside DEC-SCOPE-001")


def _scan(data, pos, seg, frame, qt, ht, restart) -> Frame:
    width, height, comps = frame
    ns = seg[0]
    if ns != len(comps) or len(seg) != 4 + 2 * ns:
        raise StreamError("the scan does not hold every component of the frame")
    sel = []
    for i, (cid, h, v, tq) in enumerate(comps):
        if seg[1 + 2 * i] != cid:
            raise StreamError("scan components are not in frame order")
        td, ta = seg[2 + 2 * i] >> 4, seg[2 + 2 * i] & 15
        if tq not in qt or (0, td) not in ht or (1, ta) not in ht:
            raise StreamError("a component names a table the stream has not defined")
        sel.append((ht[(0, td)], ht[(1, ta)], qt[tq]))
    if tuple(seg[1 + 2 * ns:]) != (0, 63, 0):
        raise StreamError("spectral selection is not the baseline's")

    hmax, vmax = max(c[1] for c in comps), max(c[2] for c in comps)
    mcux = -(-width // (8 * hmax))
    mcuy = -(-height // (8 * vmax))
    bufs = [[[0] * (mcux * h * 8) for _ in range(mcuy * v * 8)] for _, h, v, _ in comps]

    segs, end = _segments(data, pos)
    if data[end:end + 2] != b"\xFF\xD9":
        raise StreamError("the scan is not followed by EOI")
    total = mcux * mcuy
    expect = 1 if restart == 0 else -(-total // restart)
    if len(segs) != expect:
        raise StreamError("restart intervals do not match the MCU count")

    mcu = 0
    for s in segs:
        bits = _Bits(s)
        pred = [0] * len(comps)                     # DEC-DC-001: reset per interval
        for _ in range(total - mcu if restart == 0 else min(restart, total - mcu)):
            my, mx = divmod(mcu, mcux)
            for ci, (_, h, v, _) in enumerate(comps):
                dc, ac, q = sel[ci]
                for by in range(v):
                    for bx in range(h):
                        f = [[0] * 8 for _ in range(8)]
                        t = bits.symbol(dc)
                        if t > 11:
                            raise StreamError("DC category above 11")
                        pred[ci] += extend(bits.receive(t), t)
                        f[0][0] = in_range(pred[ci] * q[0])
                        k = 1
                        while k < 64:
                            rs = bits.symbol(ac)
                            r, sz = rs >> 4, rs & 15
                            if sz == 0:
                                if r == 15:
                                    k += 16
                                    continue
                                if r != 0:
                                    raise StreamError("AC symbol outside the baseline process")
                                break
                            k += r
                            if k > 63 or sz > 10:
                                raise StreamError("AC run or category out of range")
                            vv, uu = ZIGZAG[k]
                            f[vv][uu] = in_range(extend(bits.receive(sz), sz) * q[k])
                            k += 1
                        if k > 64:
                            raise StreamError("zero run passes the end of the block")
                        px = idct_block(f)
                        y0, x0 = (my * v + by) * 8, (mx * h + bx) * 8
                        for yy in range(8):
                            bufs[ci][y0 + yy][x0:x0 + 8] = px[yy]
            mcu += 1

    planes = []
    for (cid, h, v, _), buf in zip(comps, bufs):
        pw, ph = -(-width * h // hmax), -(-height * v // vmax)
        planes.append(Plane(cid, h, v, pw, ph, [row[:pw] for row in buf[:ph]]))
    return Frame(width, height, planes)
