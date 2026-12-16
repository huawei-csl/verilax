"""A line buffer of ARCH-MEM-002 on the technology's memory macros, in Spire HDL.

`lb_intra`, `lb_dbf` and `lb_info` are each one entry per macroblock column,
read or written once a cycle. A unit sees the port pair it always saw — a read
(`r0_addr`, `r0_en`, the word in `r0_data` the cycle after) and a write
(`w0_addr`, `w0_data`, `w0_en`) — and this puts them on single-port FakeRAM
macros (`hdl/scripts/spire_fakeram.py`, D-0017): one address, the write's when
`w0_en`, else the read's; the word split into macros at most `slice_width` bits
wide, side by side (lb_dbf's 768 bits on three `fakeram7_128x256`).

A unit MUST NOT read and write in one cycle (ARCH-MEM-002: one read or one
write a cycle); here the write would win and the read return the word written
over. And `r0_data` is the macro's own output: valid in the cycle after the
read only, a poison word in simulation otherwise (spire_fakeram.py), so a unit
that kept a read word past that cycle would fail its bench.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, cat, mux

from spire_fakeram import fakeram


class LineBuffer(Component):
    def __init__(self, depth: int, width: int, slice_width: int = 256):
        if width % slice_width and width > slice_width:
            raise ValueError(f"lbuf: {width} bits do not split into {slice_width}-bit macros")
        self.depth, self.width = depth, width
        self.slice = min(width, slice_width)
        aw = max(1, (depth - 1).bit_length())
        self.io = IORecord(
            r0_addr=Input(UInt(aw)), r0_en=Input(Bool()), r0_data=Output(UInt(width)),
            w0_addr=Input(UInt(aw)), w0_data=Input(UInt(width)), w0_en=Input(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io, sw = self.io, self.slice
        addr = mux(io.w0_en, io.w0_addr, io.r0_addr)
        ce = io.r0_en | io.w0_en
        words = []
        for k in range(self.width // sw):
            m = fakeram(self.depth, sw)
            m.io.ce_in <<= ce
            m.io.we_in <<= io.w0_en
            m.io.addr_in <<= addr
            m.io.wd_in <<= io.w0_data[k * sw:(k + 1) * sw]
            m.io.w_mask_in <<= Const((1 << (sw // 8)) - 1, UInt(sw // 8))
            words.append(m.io.rd_out)
        io.r0_data <<= cat(*words) if len(words) > 1 else words[0]
