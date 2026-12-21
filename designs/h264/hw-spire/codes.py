"""The code decoders of `parse` (ARCH-PARSE-001): combinational, one module each.

Each looks at the bit reader's window — bit W-1 is the next bit of the RBSP,
most significant first (DEF-NAL-001) — and says which code starts there, how
long it is, and whether one does at all. None holds state; each is a leaf
module the hierarchy keeps (spire_hier), proven equal to a reference circuit
written from the clause's table (designs/h264/tests/test_codes.py).

    ExpGolomb   DEF-DESC-001's ue(v): 64-bit window -> value, length, too long
    CoeffToken  DEC-CT-001: 16-bit window and nC's column -> T1, TC, length, valid
    TotalZeros  DEC-TZ-001: 9-bit window, TotalCoeff, chroma DC -> value, length, valid
    RunBefore   DEC-RB-001: 11-bit window, zerosLeft -> value, length, valid
    Level       DEC-LVL-001: 32-bit window, suffixLength, the +2 case -> level,
                length, next suffixLength, prefix too long
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, SInt, UInt
from spire.expr import Const, cat, mux

from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))


def _match(win, width, code: str):
    """The window starts with `code`."""
    n = len(code)
    return win[width - n:width] == int(code, 2)


def _select(cases, width, default=0):
    """OR of (hit & value): the hits are exclusive (prefix-free codes)."""
    acc = _U(default, width)
    for hit, value in cases:
        acc = mux(hit, _U(value, width), acc)
    return acc[0:width]


def _any(hits):
    acc = _B(0)
    for h in hits:
        acc = acc | h
    return acc


class ExpGolomb(Component):
    """ue(v): z leading zeros, a 1, z more bits; value 2^z - 1 + those bits.
    With z the count, the z + 1 bits from the 1 on are w[63-2z .. 63-z]: they
    are value + 1."""

    def __init__(self):
        self.io = IORecord(win=Input(UInt(64)), value=Output(UInt(32)), length=Output(UInt(7)),
                           too_long=Output(Bool()))
        self.elaborate()

    def elaborate(self):
        w = self.io.win
        z = _U(32, 6)                                 # 32 = no 1 in the first 32 bits
        for k in range(31, -1, -1):                   # the first 1 from the top wins
            z = mux(w[63 - k], _U(k, 6), z)
        self.io.too_long <<= z == 32
        # the value for each count, side by side, then the one whose 1 is first
        # (D-0019: no subtraction behind the count)
        seen = Const(0, Bool())
        value = _U(0, 32)
        for k in range(32):
            first = w[63 - k] & ~seen
            seen = seen | w[63 - k]
            v_k = _U(0, 32) | (w[63 - 2 * k:64 - k] - 1)[0:k + 1] if k else _U(0, 32)
            value = value | mux(first, v_k, _U(0, 32))
        self.io.value <<= mux(seen, value, _U(0xFFFFFFFF, 32))   # no 1: as 0 - 1 was
        self.io.length <<= ((z << 1) + 1)[0:7]


class CoeffToken(Component):
    """DEC-CT-001. `col`: 0 for 0 <= nC < 2, 1: 2..3, 2: 4..7, 3: >= 8, 4: nC = -1."""

    COLS = ("0", "2", "4", "8", "-1")

    def __init__(self):
        self.io = IORecord(win=Input(UInt(16)), col=Input(UInt(3)), t1=Output(UInt(2)),
                           tc=Output(UInt(5)), length=Output(UInt(5)), valid=Output(Bool()))
        self.elaborate()

    def elaborate(self):
        table = ndf.coeff_token()
        t1s, tcs, lens, valids = [], [], [], []
        for c, name in enumerate(self.COLS):
            sel = self.io.col == c
            hits = [(_match(self.io.win, 16, code), sym, len(code)) for code, sym in table[name].items()]
            t1s += [(sel & h, s[0]) for h, s, _ in hits]
            tcs += [(sel & h, s[1]) for h, s, _ in hits]
            lens += [(sel & h, n) for h, _, n in hits]
            valids += [sel & h for h, _, _ in hits]
        self.io.t1 <<= _select(t1s, 2)
        self.io.tc <<= _select(tcs, 5)
        self.io.length <<= _select(lens, 5)
        self.io.valid <<= _any(valids)


class TotalZeros(Component):
    """DEC-TZ-001: the table TotalCoeff (1..15) selects; `dc` selects the chroma DC ones (1..3)."""

    def __init__(self):
        self.io = IORecord(win=Input(UInt(9)), tc=Input(UInt(4)), dc=Input(Bool()),
                           value=Output(UInt(4)), length=Output(UInt(4)), valid=Output(Bool()))
        self.elaborate()

    def elaborate(self):
        table = ndf.total_zeros()
        vals, lens, valids = [], [], []
        for (n, tc), codes in table.items():
            sel = (self.io.tc == tc) & (self.io.dc if n == 4 else ~self.io.dc)
            for code, v in codes.items():
                h = sel & _match(self.io.win, 9, code)
                vals.append((h, v)); lens.append((h, len(code))); valids.append(h)
        self.io.value <<= _select(vals, 4)
        self.io.length <<= _select(lens, 4)
        self.io.valid <<= _any(valids)


class RunBefore(Component):
    """DEC-RB-001: the table zerosLeft (1..14) selects; one table for every zerosLeft > 6."""

    def __init__(self):
        self.io = IORecord(win=Input(UInt(11)), zeros_left=Input(UInt(4)),
                           value=Output(UInt(4)), length=Output(UInt(4)), valid=Output(Bool()))
        self.elaborate()

    def elaborate(self):
        table = ndf.run_before()
        vals, lens, valids = [], [], []
        zl = self.io.zeros_left
        for key in list(range(1, 7)) + [7]:
            sel = (zl == key) if key <= 6 else ((zl > 6) & (zl < 15))
            for code, v in table[key].items():
                h = sel & _match(self.io.win, 11, code)
                vals.append((h, v)); lens.append((h, len(code))); valids.append(h)
        self.io.value <<= _select(vals, 4)
        self.io.length <<= _select(lens, 4)
        self.io.valid <<= _any(valids)


class Level(Component):
    """DEC-LVL-001, one level: `suffix` is suffixLength (0..6), `plus2` the first
    level after fewer than three trailing ones. `level` is two's complement."""

    def __init__(self):
        self.io = IORecord(win=Input(UInt(32)), suffix=Input(UInt(3)), plus2=Input(Bool()),
                           level=Output(UInt(17)), length=Output(UInt(6)), suffix_next=Output(UInt(3)),
                           too_long=Output(Bool()))
        self.elaborate()

    def elaborate(self):
        io = self.io
        w, sl = io.win, io.suffix
        prefix = _U(16, 5)                            # 16 = level_prefix above 15
        for k in range(15, -1, -1):
            prefix = mux(w[31 - k], _U(k, 5), prefix)
        io.too_long <<= prefix == 16
        size = mux((prefix == 14) & (sl == 0), _U(4, 4),
                   mux(prefix == 15, _U(12, 4), cat(sl, _U(0, 1))))
        # the bits after the prefix and its 1, the first at bit 31
        after = _U(0, 32)
        for k in range(16):
            after = mux(prefix == k, cat(_U(0, k + 1), w[0:31 - k]), after)
        suffix_bits = _U(0, 12)
        for n in range(1, 13):
            suffix_bits = mux(size == n, after[32 - n:32], suffix_bits)
        pmin = mux(prefix == 16, _U(15, 5), prefix)
        shifted = _U(0, 16)
        for n in range(7):
            shifted = mux(sl == n, pmin << n, shifted)
        lc = shifted + suffix_bits
        lc = mux((prefix == 15) & (sl == 0), lc + 15, lc)
        lc = mux(io.plus2, lc + 2, lc)
        lc = lc[0:16]
        even = ~lc[0]
        mag = mux(even, (lc + 2)[1:17], (lc + 1)[1:17])          # |level|
        io.level <<= mux(even, mag, (_U(0, 17) - mag)[0:17])
        io.length <<= (prefix + 1 + size)[0:6]
        s1 = mux(sl == 0, _U(1, 3), sl)
        thr = _U(0, 17)
        for n in range(1, 7):
            thr = mux(s1 == n, _U(3 << (n - 1), 17), thr)
        io.suffix_next <<= mux((mag > thr) & (s1 < 6), s1 + 1, s1)
