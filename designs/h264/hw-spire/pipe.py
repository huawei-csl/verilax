"""Register stages on a valid / ready stream, inline in the module that owns the
stream (ARCH-TIME-001, D-0019), in Spire HDL.

`skid` is a two-entry skid buffer: downstream sees `valid` and the fields from
a register, and upstream's ready is a register too, so neither direction's
logic reaches through it. A beat offered while the output register is taken or
empty goes straight into it; one offered while it is held goes into the skid
register behind it, and upstream is told to wait until that one has moved on.
Nothing is lost, reordered or repeated, and a stream that is ready every cycle
moves a beat a cycle. `flush` empties both registers in the cycle it is high,
and takes nothing offered in that cycle.

`pipe` is a one-entry stage: downstream sees the beat from a register, and
upstream's ready is `~full | out_ready`, so the ready direction still passes
through it. It is for a stream whose ready is cheap and whose forward logic is
not.
"""

from __future__ import annotations

from spire import Bool, UInt
from spire.control_structures import elif_, if_
from spire.expr import Const, Register, cat, mux

_B = lambda v: Const(v, Bool())


def _pack(fields):
    return cat(*fields) if len(fields) > 1 else fields[0]


def _unpack(word, widths):
    # cat puts its first argument in the least significant bits
    out, lo = [], 0
    for w in widths:
        out.append(word[lo:lo + w])
        lo += w
    return out


class Skid:
    """A two-entry skid buffer whose upstream ready exists before its input does,
    for a stage that feeds it: `Skid(name, widths)`, then `.connect(...)`."""

    def __init__(self, name, widths):
        width = sum(widths)
        self.widths = widths
        self.v0 = Register(Bool(), init=0, name=f"{name}_v0")
        self.d0 = Register(UInt(width), init=0, name=f"{name}_d0")
        self.v1 = Register(Bool(), init=0, name=f"{name}_v1")
        self.d1 = Register(UInt(width), init=0, name=f"{name}_d1")
        self.in_ready = ~self.v1

    def connect(self, valid, fields, ready, flush):
        """(out_valid, out_fields)."""
        v0, d0, v1, d1 = self.v0, self.d0, self.v1, self.d1
        data = _pack(fields)
        take = valid & self.in_ready
        free = ~v0 | ready                 # the output register is empty or leaves now
        with if_(flush):
            v0 <<= _B(0)
            v1 <<= _B(0)
        with elif_(free):
            v0 <<= v1 | take
            d0 <<= mux(v1, d1, data)
            v1 <<= _B(0)
        with elif_(take):
            v1 <<= _B(1)
            d1 <<= data
        return v0, _unpack(d0, self.widths)


def skid(name, valid, fields, widths, ready, flush):
    """(in_ready, out_valid, out_fields) of a two-entry skid buffer."""
    sk = Skid(name, widths)
    out_valid, out_fields = sk.connect(valid, fields, ready, flush)
    return sk.in_ready, out_valid, out_fields


def pipe(name, valid, fields, widths, ready, flush):
    """(in_ready, out_valid, out_fields) of a one-entry stage."""
    width = sum(widths)
    v = Register(Bool(), init=0, name=f"{name}_v")
    d = Register(UInt(width), init=0, name=f"{name}_d")
    in_ready = ~v | ready
    with if_(flush):
        v <<= _B(0)
    with elif_(in_ready):
        v <<= valid
        with if_(valid):
            d <<= _pack(fields)
    return in_ready, v, _unpack(d, widths)
