"""The `parse` unit as far as it is written (ARCH-TOP-002, ARCH-PARSE-001, ARCH-PS-002,
ARCH-SH-001).

Bytes in (IO-IN-001). The front (NAL stage and bit reader), parse's one
Exp-Golomb decoder on the window, the parameter-set sequencer and the
slice-header sequencer, each a module of its own (spire_hier). A slice is
dropped once its header is read: the slice-data sequencer is not written yet,
so the picture in progress (`pic_*`) and `restart` are inputs. The
parameter-set memories' read ports are outputs, the slice-header sequencer's
while it reads a header; so are its header fields, its token stream and its
refusals.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import mux

from codes import ExpGolomb
from front import Front
from ps import PPS_WORD, SPS_WORD, ParamSets, width
from sh import SliceHeader
from spire_hier import block


class Parse(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            sps_rd=Input(UInt(5)), sps_word=Output(UInt(width(SPS_WORD))), sps_usable=Output(Bool()),
            pps_rd=Input(UInt(8)), pps_word=Output(UInt(width(PPS_WORD))), pps_usable=Output(Bool()),
            busy=Output(Bool()),
            pic_open=Input(Bool()), pic_done=Input(UInt(13)), pic_idr=Input(Bool()), restart=Input(Bool()),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
            op_valid=Output(Bool()), op_ready=Input(Bool()), op_mmco=Output(Bool()),
            op_code=Output(UInt(3)), op_a=Output(UInt(32)), op_b=Output(UInt(32)),
            hdr_valid=Output(Bool()), h_first_mb=Output(UInt(13)), h_p=Output(Bool()),
            h_idr=Output(Bool()), h_ref=Output(UInt(2)), h_fn=Output(UInt(16)), h_lsb=Output(UInt(16)),
            h_dbot=Output(UInt(32)), h_nref=Output(UInt(4)), h_mark=Output(UInt(2)), h_ltrf=Output(Bool()),
            h_qp=Output(UInt(6)), h_dbf=Output(UInt(2)), h_aoff=Output(UInt(4)), h_boff=Output(UInt(4)),
            h_pps=Output(UInt(width(PPS_WORD))), h_sps=Output(UInt(width(SPS_WORD))),
            discarding=Output(Bool()), active=Output(Bool()), active_id=Output(UInt(5)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        fr = block(Front, "h264_front")
        eg = block(ExpGolomb, "h264_expg")
        ps = block(ParamSets, "h264_ps")
        fr.io.in_valid <<= io.in_valid
        fr.io.in_data <<= io.in_data
        fr.io.in_last <<= io.in_last
        io.in_ready <<= fr.io.in_ready
        eg.io.win <<= fr.io.win
        sh = block(SliceHeader, "h264_sh")
        for q in (ps, sh):
            q.io.unit <<= fr.io.unit
            q.io.hdr <<= fr.io.hdr
            q.io.win <<= fr.io.win
            q.io.avail <<= fr.io.avail
            q.io.ended <<= fr.io.ended
            q.io.left <<= fr.io.left
            q.io.ue_value <<= eg.io.value
            q.io.ue_length <<= eg.io.length
            q.io.ue_too_long <<= eg.io.too_long
        fr.io.take <<= ps.io.take | sh.io.take
        fr.io.n <<= mux(sh.io.mine, sh.io.n, ps.io.n)
        fr.io.drop <<= ps.io.drop | sh.io.drop | (fr.io.unit & ~ps.io.mine & ~sh.io.mine)
        ps.io.sps_rd <<= mux(sh.io.mine, sh.io.sps_rd, io.sps_rd)
        ps.io.pps_rd <<= mux(sh.io.mine, sh.io.pps_rd, io.pps_rd)
        sh.io.sps_word <<= ps.io.sps_word
        sh.io.sps_usable <<= ps.io.sps_usable
        sh.io.pps_word <<= ps.io.pps_word
        sh.io.pps_usable <<= ps.io.pps_usable
        io.sps_word <<= ps.io.sps_word
        io.sps_usable <<= ps.io.sps_usable
        io.pps_word <<= ps.io.pps_word
        io.pps_usable <<= ps.io.pps_usable
        io.busy <<= fr.io.unit
        for name in ("pic_open", "pic_done", "pic_idr", "restart", "op_ready"):
            port = getattr(sh.io, name)
            port <<= getattr(io, name)
        for name in ("err_valid", "err_code", "op_valid", "op_mmco", "op_code", "op_a", "op_b",
                     "hdr_valid", "h_first_mb", "h_p", "h_idr", "h_ref", "h_fn", "h_lsb", "h_dbot",
                     "h_nref", "h_mark", "h_ltrf", "h_qp", "h_dbf", "h_aoff", "h_boff", "h_pps", "h_sps",
                     "discarding", "active", "active_id"):
            port = getattr(io, name)
            port <<= getattr(sh.io, name)
