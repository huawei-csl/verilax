"""The token fork `h264_tee` (ARCH-TOP-003), in Spire HDL.

h264_sd's one token stream (`i_*`) goes to two consumers, `ctx` (`a_*`) and
`resid` (`b_*`), each taking it at its own pace: a token is offered to each
until that one has taken it, and leaves the source once both have. A bit per
consumer says it has taken the token offered now; both clear when the token
goes or the source withdraws it (a refusal). No token is held here, so a
consumer sees it in the cycle it is offered.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register

_B = lambda v: Const(v, Bool())


class Tee(Component):
    def __init__(self):
        self.io = IORecord(
            i_valid=Input(Bool()), i_ready=Output(Bool()), i_kind=Input(UInt(4)),
            i_a=Input(UInt(14)), i_b=Input(UInt(17)),
            a_valid=Output(Bool()), a_ready=Input(Bool()), a_kind=Output(UInt(4)),
            a_a=Output(UInt(14)), a_b=Output(UInt(17)),
            b_valid=Output(Bool()), b_ready=Input(Bool()), b_kind=Output(UInt(4)),
            b_a=Output(UInt(14)), b_b=Output(UInt(17)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        got_a = Register(Bool(), init=0, name="tee_got_a")     # ctx has taken the token offered now
        got_b = Register(Bool(), init=0, name="tee_got_b")     # resid has
        io.a_valid <<= io.i_valid & ~got_a
        io.b_valid <<= io.i_valid & ~got_b
        for o in ("a", "b"):
            for f in ("kind", "a", "b"):
                port = getattr(io, f"{o}_{f}")
                port <<= getattr(io, f"i_{f}")
        done_a = got_a | io.a_ready
        done_b = got_b | io.b_ready
        go = io.i_valid & done_a & done_b
        io.i_ready <<= done_a & done_b
        with if_(io.i_valid & ~go):
            got_a <<= done_a
            got_b <<= done_b
        with if_(go | ~io.i_valid):
            got_a <<= _B(0)
            got_b <<= _B(0)
