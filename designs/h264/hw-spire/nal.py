"""The NAL unit stage, ARCH-NAL-001, in Spire HDL.

Bytes in (IO-IN-001); out, one token per cycle at most, the bytes of each NAL
unit of type 1 to 5, 7 or 8 with its emulation-prevention bytes removed — the
header byte first, flagged `first`, and the unit's last byte flagged `last`.
A token is (data, first, last), held until `out_ready` takes it.

How the last byte is found without looking past the start code that follows
the unit (DEF-NAL-001: the last byte is never 00): the stage holds back the
last non-zero byte (`held`) and the zeros after it (`zc`, at most two inside a
unit, since a unit holds no 00 00 00). A further data byte releases them —
held first, then the zeros — and becomes the new held byte; a start code, a
third zero or `in_last` ends the unit, and the held byte goes out as `last`.
A release emits up to three tokens for one byte, so `in_ready` is low while a
release drains (`ez`, `e_v`, `fin`); it depends only on this state.

The stream's end (IO-IN-001): once a byte with `in_last` is taken, `in_ready`
stays low until `eos_ack`; `eos` is high from when the last token has left
until then, so the parser can close the stream before the next one begins.

Every register clears at reset: the stage then searches for a start code
(ARCH-RESET-001).
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import elif_, else_, if_
from spire.expr import Const, Register, mux

SYNC, BODY, DROP = 0, 1, 2          # searching; inside a passed unit; inside a dropped one


def _reg(typ, name, init=0):
    return Register(typ, init=init, name=name)


class NalStage(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()),
            in_data=Input(UInt(8)), in_last=Input(Bool()),
            out_valid=Output(Bool()), out_ready=Input(Bool()),
            out_data=Output(UInt(8)), out_first=Output(Bool()), out_last=Output(Bool()),
            eos=Output(Bool()), eos_ack=Input(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        b8 = UInt(8)
        mode = _reg(UInt(2), "mode")
        zc = _reg(UInt(2), "zc")              # zeros: pending in BODY, seen in SYNC/DROP
        hdr = _reg(Bool(), "hdr")             # the next byte of BODY is the header
        hv = _reg(Bool(), "hv")               # a held byte
        h = _reg(b8, "held")
        hh = _reg(Bool(), "held_hdr")         # the held byte is the header
        e_v = _reg(Bool(), "e_v")             # the emission slot: one byte to send first
        e = _reg(b8, "e")
        e_first = _reg(Bool(), "e_first")
        e_last = _reg(Bool(), "e_last")
        ez = _reg(UInt(2), "ez")              # then this many zero bytes
        fin = _reg(Bool(), "fin")             # then the held byte, as last, and SYNC
        ov = _reg(Bool(), "ov")
        od = _reg(b8, "od")
        ofirst = _reg(Bool(), "ofirst")
        olast = _reg(Bool(), "olast")
        eos = _reg(Bool(), "stream_end")             # in_last taken: no byte until the end is acknowledged

        busy = e_v | (ez != 0) | fin
        io.in_ready <<= ~busy & ~eos
        io.eos <<= eos & ~busy & ~ov
        io.out_valid <<= ov
        io.out_data <<= od
        io.out_first <<= ofirst
        io.out_last <<= olast

        # ---- the output register, fed from the emission queue
        room = ~ov | io.out_ready
        with if_(io.out_ready & ov):
            ov <<= Const(0, Bool())
        with if_(room):
            with if_(e_v):
                ov <<= Const(1, Bool())
                od <<= e
                ofirst <<= e_first
                olast <<= e_last
                e_v <<= Const(0, Bool())
            with elif_(ez != 0):
                ov <<= Const(1, Bool())
                od <<= Const(0, b8)
                ofirst <<= Const(0, Bool())
                olast <<= Const(0, Bool())
                ez <<= ez - 1
            with elif_(fin):
                # the unit ended with a data byte under in_last: it is the last
                ov <<= Const(1, Bool())
                od <<= h
                ofirst <<= hh
                olast <<= Const(1, Bool())
                fin <<= Const(0, Bool())
                hv <<= Const(0, Bool())

        # ---- an accepted byte
        b = io.in_data
        take = io.in_valid & ~busy & ~eos
        with if_(take & io.in_last):
            eos <<= Const(1, Bool())
        with if_(io.eos_ack):
            eos <<= Const(0, Bool())
        is0 = b == 0
        start = (b == 1) & (zc == 2)            # 00 00 01, the zeros already counted
        typ = b[0:5]
        passed = ~b[7] & (((typ >= 1) & (typ <= 5)) | (typ == 7) | (typ == 8))
        zc_up = mux(zc == 3, zc, zc + 1)

        with if_(take):
            with if_(mode != BODY):
                # SYNC or DROP: count zeros up to a start code
                with if_(io.in_last):
                    mode <<= Const(SYNC, UInt(2))
                    zc <<= Const(0, UInt(2))
                with elif_(is0):
                    zc <<= zc_up
                with elif_((b == 1) & (zc >= 2)):
                    mode <<= Const(BODY, UInt(2))
                    hdr <<= Const(1, Bool())
                    zc <<= Const(0, UInt(2))
                with else_():
                    zc <<= Const(0, UInt(2))
            with elif_(hdr):
                # the header byte: decides whether the unit passes
                hdr <<= Const(0, Bool())
                with if_(passed):
                    with if_(io.in_last):
                        e_v <<= Const(1, Bool())
                        e <<= b
                        e_first <<= Const(1, Bool())
                        e_last <<= Const(1, Bool())
                        mode <<= Const(SYNC, UInt(2))
                    with else_():
                        hv <<= Const(1, Bool())
                        h <<= b
                        hh <<= Const(1, Bool())
                        zc <<= Const(0, UInt(2))
                with else_():
                    mode <<= mux(io.in_last, Const(SYNC, UInt(2)), Const(DROP, UInt(2)))
                    zc <<= mux(is0 & ~io.in_last, Const(1, UInt(2)), Const(0, UInt(2)))
            with elif_((is0 & (zc == 2)) | start | (is0 & io.in_last)):
                # the unit ends: a third zero, a start code, or the stream's end on a zero
                with if_(hv):
                    e_v <<= Const(1, Bool())
                    e <<= h
                    e_first <<= hh
                    e_last <<= Const(1, Bool())
                hv <<= Const(0, Bool())
                with if_(io.in_last):
                    mode <<= Const(SYNC, UInt(2))
                    zc <<= Const(0, UInt(2))
                with elif_(start):
                    hdr <<= Const(1, Bool())
                    zc <<= Const(0, UInt(2))
                with else_():
                    mode <<= Const(SYNC, UInt(2))
                    zc <<= Const(3, UInt(2))
            with elif_(is0):
                zc <<= zc + 1                    # a pending zero, at most two
            with elif_((b == 3) & (zc == 2)):
                # emulation prevention: the zeros are data, the 03 is dropped
                with if_(hv):
                    e_v <<= Const(1, Bool())
                    e <<= h
                    e_first <<= hh
                    e_last <<= Const(0, Bool())
                hv <<= Const(0, Bool())
                ez <<= Const(2, UInt(2))
                zc <<= Const(0, UInt(2))
                with if_(io.in_last):
                    mode <<= Const(SYNC, UInt(2))
            with else_():
                # a data byte: release the held byte and the zeros, hold this one
                with if_(hv):
                    e_v <<= Const(1, Bool())
                    e <<= h
                    e_first <<= hh
                    e_last <<= Const(0, Bool())
                ez <<= zc
                zc <<= Const(0, UInt(2))
                hv <<= Const(1, Bool())
                h <<= b
                hh <<= Const(0, Bool())
                with if_(io.in_last):
                    fin <<= Const(1, Bool())
                    mode <<= Const(SYNC, UInt(2))
