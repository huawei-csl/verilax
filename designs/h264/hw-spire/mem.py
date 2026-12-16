"""The memory unit `mem` (ARCH-PORT-001, D-0015), in Spire HDL.

It puts `inter`'s reads (`r_*`, ARCH-INTER-001's `m_*`) and `dbf`'s writes
(`w_*`) on the one memory port of IO-MEM-001 (`mem_*`), and every response on
to `inter` (`q_*`). Both sources hold an offered request unchanged until it is
taken; `mem` holds its choice: a request it put on the port that was not taken
stays there (`own`, `held_w`), and when both offer with none waiting, the one
not taken last (`last_w`) goes. No register lies between a source and the
port, so a request costs no cycle here.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, mux

_U = lambda v, w: Const(v, UInt(w))
_B = lambda v: Const(v, Bool())


class Mem(Component):
    def __init__(self):
        self.io = IORecord(
            r_valid=Input(Bool()), r_ready=Output(Bool()), r_addr=Input(UInt(22)),
            q_valid=Output(Bool()), q_data=Output(UInt(64)),
            w_valid=Input(Bool()), w_ready=Output(Bool()), w_addr=Input(UInt(22)),
            w_data=Input(UInt(64)),
            mem_req_valid=Output(Bool()), mem_req_ready=Input(Bool()), mem_req_we=Output(Bool()),
            mem_req_addr=Output(UInt(22)), mem_req_wdata=Output(UInt(64)),
            mem_req_wmask=Output(UInt(8)),
            mem_rsp_valid=Input(Bool()), mem_rsp_data=Input(UInt(64)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        own = Register(Bool(), init=0, name="mem_own")          # a request on the port, not yet taken
        held_w = Register(Bool(), init=0, name="mem_held_w")    # ... and it is dbf's
        last_w = Register(Bool(), init=0, name="mem_last_w")    # the last request taken was dbf's

        # with none waiting: dbf's if only it offers, or both do and inter's went last
        pick_w = io.w_valid & (~io.r_valid | ~last_w)
        sel_w = mux(own, held_w, pick_w)
        valid = mux(sel_w, io.w_valid, io.r_valid)

        io.mem_req_valid <<= valid
        io.mem_req_we <<= sel_w
        io.mem_req_addr <<= mux(sel_w, io.w_addr, io.r_addr)
        io.mem_req_wdata <<= mux(sel_w, io.w_data, _U(0, 64))
        io.mem_req_wmask <<= mux(sel_w, _U(0xFF, 8), _U(0, 8))
        io.r_ready <<= ~sel_w & io.mem_req_ready
        io.w_ready <<= sel_w & io.mem_req_ready
        io.q_valid <<= io.mem_rsp_valid
        io.q_data <<= io.mem_rsp_data

        with if_(valid & ~io.mem_req_ready):
            own <<= _B(1)
            held_w <<= sel_w
        with if_(valid & io.mem_req_ready):
            own <<= _B(0)
            last_w <<= sel_w
