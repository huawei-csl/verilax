"""Builds baseline JPEG streams for the golden model's own tests.

Not an encoder of images: it takes QUANTISED COEFFICIENTS and writes the stream
that codes exactly them, so a test knows every coefficient the decoder must
recover and needs no forward DCT. The Huffman tables are flat on purpose — every
DC symbol 4 bits, every AC symbol 8 — which is a legal canonical code and keeps
this file free of any table copied from the standard or from another codec.

Shares nothing with jpegdec_model.py, the zig-zag order included.
"""

from __future__ import annotations

DC_BITS = [0, 0, 0, 12] + [0] * 12
DC_VALS = list(range(12))
AC_VALS = [0x00, 0xF0] + [(r << 4) | s for r in range(16) for s in range(1, 11)]
AC_BITS = [0] * 7 + [len(AC_VALS)] + [0] * 8

# Zig-zag written out as a walk, independently of the model's construction.
ZZ = []
_v = _u = 0
for _ in range(64):
    ZZ.append((_v, _u))
    if (_v + _u) % 2 == 0:
        if _u == 7:
            _v += 1
        elif _v == 0:
            _u += 1
        else:
            _v, _u = _v - 1, _u + 1
    else:
        if _v == 7:
            _u += 1
        elif _u == 0:
            _v += 1
        else:
            _v, _u = _v + 1, _u - 1


def _seg(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body


class _Out:
    def __init__(self):
        self.buf, self.acc, self.n = bytearray(), 0, 0

    def put(self, value: int, nbits: int):
        for i in range(nbits - 1, -1, -1):
            self.acc = (self.acc << 1) | ((value >> i) & 1)
            self.n += 1
            if self.n == 8:
                self.buf.append(self.acc)
                if self.acc == 0xFF:
                    self.buf.append(0x00)
                self.acc, self.n = 0, 0

    def flush(self):
        while self.n:
            self.put(1, 1)


def _cat(v: int) -> tuple[int, int]:
    s = abs(v).bit_length()
    return s, (v if v >= 0 else v + (1 << s) - 1)


def build(width, height, comps, blocks, qtables, restart=0) -> bytes:
    """comps: [(ident, h, v, tq)]; blocks: per MCU, per component, per block
    (raster within the MCU), an 8x8 list f[v][u] of quantised coefficients;
    qtables: {tq: 64 values in zig-zag order}."""
    out = bytearray(b"\xFF\xD8")
    out += _seg(0xE0, b"test\x00")
    for tq, q in sorted(qtables.items()):
        out += _seg(0xDB, bytes([tq]) + bytes(q))
    sof = bytes([8]) + height.to_bytes(2, "big") + width.to_bytes(2, "big") + bytes([len(comps)])
    for ident, h, v, tq in comps:
        sof += bytes([ident, (h << 4) | v, tq])
    out += _seg(0xC0, sof)
    out += _seg(0xC4, bytes([0x00]) + bytes(DC_BITS) + bytes(DC_VALS))
    out += _seg(0xC4, bytes([0x10]) + bytes(AC_BITS) + bytes(AC_VALS))
    if restart:
        out += _seg(0xDD, restart.to_bytes(2, "big"))
    sos = bytes([len(comps)])
    for ident, *_ in comps:
        sos += bytes([ident, 0x00])
    out += _seg(0xDA, sos + bytes([0, 63, 0]))

    bits, pred, rst = _Out(), [0] * len(comps), 0
    for m, mcu in enumerate(blocks):
        if restart and m and m % restart == 0:
            bits.flush()
            out += bits.buf + bytes([0xFF, 0xD0 + (rst & 7)])
            bits, pred, rst = _Out(), [0] * len(comps), rst + 1
        for ci, cblocks in enumerate(mcu):
            for f in cblocks:
                s, v = _cat(f[0][0] - pred[ci])
                pred[ci] = f[0][0]
                bits.put(DC_VALS.index(s), 4)
                bits.put(v, s)
                run = 0
                last = max((k for k in range(1, 64) if f[ZZ[k][0]][ZZ[k][1]]), default=0)
                for k in range(1, last + 1):
                    c = f[ZZ[k][0]][ZZ[k][1]]
                    if c == 0:
                        run += 1
                        continue
                    while run > 15:
                        bits.put(AC_VALS.index(0xF0), 8)
                        run -= 16
                    s, v = _cat(c)
                    bits.put(AC_VALS.index((run << 4) | s), 8)
                    bits.put(v, s)
                    run = 0
                if last < 63:
                    bits.put(AC_VALS.index(0x00), 8)
    bits.flush()
    return bytes(out + bits.buf + b"\xFF\xD9")
