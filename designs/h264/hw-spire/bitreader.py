"""The bit reader of `parse` (ARCH-PARSE-001), in Spire HDL.

NAL tokens in (ARCH-NAL-001); out, the current unit's header and a 64-bit
window on its RBSP, bit 63 the next bit. The parser consumes `n` bits
(1..64) in any cycle `n <= avail`; the window then moves on by `n` and is
refilled by a byte a cycle from the tokens.

    buf   96 bits, the unconsumed bits MSB first; cnt of them are valid
    left  once the unit's last byte is in (`ended`): the bits before the stop
          bit, so more_rbsp_data() = left > 0, and an element of length L
          reads past the RBSP when L > left (DEC-ERR-002, class 10)

One unit is current at a time. Its header token starts it (`unit` high,
`hdr` its byte); `drop` ends it, and the tokens it still has are discarded
up to its last one. A header token of a new unit while the current one has
not seen its last ends the current one where it stands (only a CABAC unit,
ending in 00 00 03, can do that: ARCH-NAL-001).
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import elif_, else_, if_
from spire.expr import Const, Register, mux

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))


def _zx(x, w):
    """`x` zero-extended to `w` bits."""
    return Const(0, UInt(w)) | x


class BitReader(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)),
            in_first=Input(Bool()), in_last=Input(Bool()),
            idle=Output(Bool()), unit=Output(Bool()), hdr=Output(UInt(8)), win=Output(UInt(64)), avail=Output(UInt(7)),
            ended=Output(Bool()), left=Output(UInt(16)), aligned=Output(Bool()),
            take=Input(Bool()), n=Input(UInt(7)), drop=Input(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        unit = Register(Bool(), init=0, name="unit")
        hdr = Register(UInt(8), init=0, name="hdr")
        buf = Register(UInt(96), init=0, name="pending")
        cnt = Register(UInt(7), init=0, name="cnt")
        ended = Register(Bool(), init=0, name="ended")    # the unit's last byte is in
        left = Register(UInt(16), init=0, name="left")
        pos = Register(UInt(3), init=0, name="pos")      # bits consumed, mod 8
        skip = Register(Bool(), init=0, name="skip")     # discarding a dropped unit's tokens

        io.unit <<= unit
        io.idle <<= ~unit & ~skip
        io.hdr <<= hdr
        io.win <<= buf[32:96]
        io.avail <<= mux(cnt > 64, _U(64, 7), cnt)
        io.ended <<= ended
        io.left <<= left
        io.aligned <<= pos == 0

        n = mux(io.take, io.n, _U(0, 7))
        # a token is taken: by a unit that has room, by the discarding of a dropped
        # one, or — its header — when no unit is current
        room = unit & ~ended & (cnt <= 88)
        hdr_ok = ~unit & io.in_first
        io.in_ready <<= skip | hdr_ok | (room & ~io.in_first)
        tok = io.in_valid & (skip | hdr_ok | (room & ~io.in_first))

        shifted = (buf << n)[0:96]
        kept = (cnt - n)[0:7]
        # the new byte goes just below the kept bits: at 88 - kept
        placed = ((_zx(io.in_data, 96) << 88) >> kept)[0:96]

        # the stop bit's distance from the end of the last byte: its trailing zeros + 1
        tz1 = _U(8, 4)
        for k in range(7, -1, -1):
            tz1 = mux(io.in_data[k], _U(k + 1, 4), tz1)

        with if_(io.drop & unit):
            unit <<= _B(0)
            cnt <<= _U(0, 7)
            buf <<= _U(0, 96)
            # discard the rest of the unit up to its last token — unless that token is
            # the one taken in this very cycle
            skip <<= ~ended & ~(tok & io.in_last)
            ended <<= _B(0)
            left <<= _U(0, 16)
        with elif_(io.in_valid & unit & io.in_first & ~ended):
            # a new unit's header while this one lacks its last byte: this one ends here
            ended <<= _B(1)
            left <<= _zx(cnt, 16)
        with else_():
            with if_(tok & skip):
                with if_(io.in_last):
                    skip <<= _B(0)
            with elif_(tok & hdr_ok):
                unit <<= _B(1)
                hdr <<= io.in_data
                pos <<= _U(0, 3)
                cnt <<= _U(0, 7)
                buf <<= _U(0, 96)
                ended <<= io.in_last
                left <<= _U(0, 16)
            with elif_(unit):
                load = tok
                buf <<= mux(load, shifted | placed, shifted)
                cnt <<= mux(load, kept + 8, kept)
                pos <<= (pos + n)[0:3]
                with if_(load & io.in_last):
                    ended <<= _B(1)
                    left <<= (_zx(kept, 16) + 8 - tz1)[0:16]
                with elif_(ended):
                    left <<= (left - n)[0:16]
