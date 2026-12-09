"""An exact binary32 fused multiply-add, the reference of VER-ARITH-001.

The rational a*b+c is rounded once, with IEEE 754-2019 flags (tininess after
rounding) and the RISC-V NaN rules; Python fractions only, no host float. The
unit differs from it in one documented class (ndf/20-behavior/flags.md,
FLAG-UF-001); the test, not this file, knows that."""

from __future__ import annotations

from fractions import Fraction

QNAN = 0x7FC00000
EMIN, P, BIAS = -126, 24, 127
MAXF = (2 - Fraction(1, 2 ** 23)) * Fraction(2) ** 127
RNE, RTZ, RDN, RUP, RMM, ROD = range(6)
FMADD, FNMSUB, ADD, MUL = range(4)
NV, DZ, OF, UF, NX = 16, 8, 4, 2, 1


def decode(x: int, boxed: int = 1):
    s, e, m = x >> 31, (x >> 23) & 0xFF, x & 0x7FFFFF
    if not boxed:
        return ("nan", False, s)
    if e == 0xFF:
        return ("nan", not (m >> 22), s) if m else ("inf", s)
    v = Fraction(m, 2 ** 23) * Fraction(2) ** (EMIN) if e == 0 else \
        Fraction(m + 2 ** 23, 2 ** 23) * Fraction(2) ** (e - BIAS)
    return ("zero", s) if v == 0 else ("fin", s, v)


def encode(s: int, v: Fraction) -> int:
    """v is a representable magnitude (or 0)."""
    if v == 0:
        return s << 31
    if v < Fraction(2) ** EMIN:
        return (s << 31) | int(v / Fraction(2) ** (EMIN - 23))
    e = v.numerator.bit_length() - v.denominator.bit_length()
    if Fraction(2) ** e > v:
        e -= 1
    m = v / Fraction(2) ** (e - 23)
    assert m.denominator == 1 and 2 ** 23 <= m < 2 ** 24
    return (s << 31) | ((e + BIAS) << 23) | (int(m) - 2 ** 23)


def ilog2(v: Fraction) -> int:
    e = v.numerator.bit_length() - v.denominator.bit_length()
    while Fraction(2) ** e > v:
        e -= 1
    while Fraction(2) ** (e + 1) <= v:
        e += 1
    return e


def round_mag(s: int, v: Fraction, rnd: int, quantum: Fraction) -> tuple[Fraction, bool]:
    q = v / quantum
    n, r = divmod(q.numerator, q.denominator)
    rem = Fraction(r, q.denominator)
    inexact = rem != 0
    up = False
    if inexact:
        if rnd == RNE:
            up = rem > Fraction(1, 2) or (rem == Fraction(1, 2) and n & 1)
        elif rnd == RMM:
            up = rem >= Fraction(1, 2)
        elif rnd == RDN:
            up = bool(s)
        elif rnd == RUP:
            up = not s
        elif rnd == ROD:
            up = not (n & 1)
    return (n + up) * quantum, inexact


def round32(s: int, v: Fraction, rnd: int) -> tuple[int, int]:
    """Round magnitude v > 0 with sign s; return (bits, flags)."""
    e = ilog2(v)
    # Unbounded exponent at full precision: decides overflow and tininess.
    wide, _ = round_mag(s, v, rnd, Fraction(2) ** (e - (P - 1)))
    quantum = Fraction(2) ** (max(e, EMIN) - (P - 1))
    val, inexact = round_mag(s, v, rnd, quantum)
    flags = NX if inexact else 0
    if wide > MAXF:
        to_inf = rnd in (RNE, RMM) or (rnd == RDN and s) or (rnd == RUP and not s)
        bits = (s << 31) | (0x7F800000 if to_inf else 0x7F7FFFFF)
        return bits, OF | NX
    if wide < Fraction(2) ** EMIN and inexact:
        flags |= UF
    return encode(s, val), flags


def fma32(a: int, b: int, c: int, rnd: int, op: int, op_mod: int, boxed: int = 7) -> tuple[int, int]:
    """(result, flags) of the operation the unit's (op, op_mod) selects."""
    sa, sc = 0, op_mod
    da, db, dc = decode(a, boxed & 1), decode(b, (boxed >> 1) & 1), decode(c, (boxed >> 2) & 1)
    if op == FNMSUB:
        sa = 1
    elif op == ADD:
        da = ("fin", 0, Fraction(1))
    elif op == MUL:
        dc, sc = ("zero", 0 if rnd == RDN else 1), 0
    elif op != FMADD:
        raise ValueError(op)

    def neg(d, flip):
        if not flip or d[0] == "nan":
            return d
        return (d[0], d[1] ^ 1, *d[2:])

    da, dc = neg(da, sa), neg(dc, sc)
    kinds = (da[0], db[0], dc[0])
    if (da[0] == "inf" and db[0] == "zero") or (da[0] == "zero" and db[0] == "inf"):
        return QNAN, NV
    if "nan" in kinds:
        return QNAN, NV if any(d[0] == "nan" and d[1] for d in (da, db, dc)) else 0
    ps = da[1] ^ db[1]
    if "inf" in kinds:
        if "inf" in (da[0], db[0]):
            if dc[0] == "inf" and dc[1] != ps:
                return QNAN, NV
            return (ps << 31) | 0x7F800000, 0
        return (dc[1] << 31) | 0x7F800000, 0
    pv = 0 if "zero" in (da[0], db[0]) else da[2] * db[2]
    cv = 0 if dc[0] == "zero" else dc[2]
    exact = (-pv if ps else pv) + (-cv if dc[1] else cv)
    if exact == 0:
        if pv == 0 and cv == 0 and ps == dc[1]:
            return ps << 31, 0
        return (1 << 31 if rnd == RDN else 0), 0
    return round32(1 if exact < 0 else 0, abs(exact), rnd)
