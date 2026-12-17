"""Spelling shared by the Spire source: constants, widths, and pyCircuit's arithmetic.

pyCircuit's `ac.bits[W]` arithmetic keeps the width of its widest operand and
wraps; Spire's `+` and `-` grow by a bit and `*` to the sum of the widths. So
every sum, difference and product here goes through `add`, `sub` or `mul`,
which compute at the width pyCircuit's source declares and keep that many
bits. A shift by a variable amount is a wire of its own (`shl`, `shr`): the
emitted Verilog then shifts at the declared width, whatever expression it is
read in.

Spire's `cat` takes its parts LOW first and pyCircuit's `ac.concat` high
first; `cat_hi` takes them high first, so every concatenation reads as `hw/`'s.
`x[a:b]` is bits a..b-1 in both.
"""

from __future__ import annotations

from spire import Bool, UInt
from spire.expr import Const, Wire, cat, mux


def k(value, width):
    """A constant of `width` bits."""
    return Const(value, UInt(width))


def b1(value):
    return Const(1 if value else 0, Bool())


def cat_hi(*parts):
    """Concatenation, most significant part first (pyCircuit's `ac.concat`)."""
    return cat(*reversed(parts))


def zx(e, width):
    """`e` at `width` bits: zero-extended, or its low bits kept (an `ac.bits[W]` assignment)."""
    n = e.typ.width
    if n == width:
        return e
    if n > width:
        return e[0:width]
    return cat(e, k(0, width - n))


def sx(e, width):
    """`e` sign-extended to `width` bits: two's complement, as `(x ^ 2^(n-1)) - 2^(n-1)` in hw/."""
    n = e.typ.width
    return cat(e, mux(e[n - 1], k((1 << (width - n)) - 1, width - n), k(0, width - n)))


def add(a, b, width):
    return zx(zx(a, width) + zx(b, width), width)


def sub(a, b, width):
    return zx(zx(a, width) - zx(b, width), width)


def mul(a, b, width):
    """The low `width` bits of a product: exact modulo 2^width, so signed operands
    in two's complement multiply correctly when both are extended to `width`."""
    return zx(zx(a, width) * zx(b, width), width)


def _wire(e, width, name):
    w = Wire(UInt(width), name=name)
    w <<= zx(e, width)
    return w


def shl(a, s, width, name):
    """`a << s` at `width` bits, `s` a signal."""
    return _wire(zx(a, width) << s, width, name)


def shr(a, s, width, name):
    """`a >> s` at `width` bits, `s` a signal."""
    return _wire(zx(a, width) >> s, width, name)


def pick(i, values):
    """values[i] for i = 1 .. n-1, values[0] otherwise (hw/'s `pick3`, `bit3`, `sel8`)."""
    r = values[0]
    for j in range(1, len(values)):
        r = mux(i == j, values[j], r)
    return r
