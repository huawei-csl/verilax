"""The `parse` unit (ARCH-TOP-002, ARCH-PARSE-001, ARCH-PS-002, ARCH-SH-001, ARCH-SD-001).

Bytes in (IO-IN-001). The front (NAL stage and bit reader), parse's one
Exp-Golomb decoder on the window, the parameter-set sequencer, the
slice-header sequencer and the slice-data sequencer with its block reader,
each a module of its own (spire_hier). The parameter-set memories' read ports
are outputs, the slice-header sequencer's while it reads a header; so are its
header fields and its token stream of list modifications and marking
operations, the slice-data sequencer's token stream of what each macroblock
holds, its nC requests, the picture in progress and every refusal. `restart`
is a refusal made elsewhere (DEC-ERR-002). The stream's end (`in_last`) is
`h264_eos`'s: class 9 when it comes inside a picture, and slices discarded up
to the next IDR picture's either way. `go` is dpb's: a slice's data is
read only once it is high with `hdr_valid`, and the slice's unit is kept
meanwhile (D-0014); a bench with no dpb holds it high.

`Parse(slice_data=False)` is the unit as it stood before the slice-data
sequencer, for sh_sim.py: a slice is dropped once its header is read, and the
picture in progress (`pic_*`) is an input.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, mux

from codes import ExpGolomb
from eos import Eos
from front import Front
from pipe import pipe
from ps import PPS_WORD, SPS_WORD, ParamSets, width
from sd import T_SEND, SliceData
from sh import SliceHeader
from spire_hier import block


class Parse(Component):
    def __init__(self, slice_data: bool = True):
        self.slice_data = slice_data
        pic = (dict(pic_open=Output(Bool()), pic_done=Output(UInt(13)), pic_idr=Output(Bool()),
                    nc_req=Output(Bool()), nc_blk=Output(UInt(5)), nc_valid=Input(Bool()), nc=Input(UInt(5)),
                    t_valid=Output(Bool()), t_ready=Input(Bool()), t_kind=Output(UInt(4)),
                    t_a=Output(UInt(14)), t_b=Output(UInt(17)), go=Input(Bool()))
               if slice_data else
               dict(pic_open=Input(Bool()), pic_done=Input(UInt(13)), pic_idr=Input(Bool())))
        self.io = IORecord(**pic,
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            sps_rd=Input(UInt(5)), sps_word=Output(UInt(width(SPS_WORD))), sps_usable=Output(Bool()),
            pps_rd=Input(UInt(8)), pps_word=Output(UInt(width(PPS_WORD))), pps_usable=Output(Bool()),
            busy=Output(Bool()), restart=Input(Bool()),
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
        eo = block(Eos, "h264_eos")
        eo.io.eos <<= fr.io.eos
        fr.io.eos_ack <<= eo.io.ack
        eo.io.discarding <<= sh.io.discarding
        sh.io.eos <<= eo.io.discard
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
        if self.slice_data:
            sd = block(SliceData, "h264_sd")
            for k in ("unit", "win", "avail", "ended", "left", "aligned"):
                port = getattr(sd.io, k)
                port <<= getattr(fr.io, k)
            sd.io.ue_value <<= eg.io.value
            sd.io.ue_length <<= eg.io.length
            sd.io.ue_too_long <<= eg.io.too_long
            # dpb's go: the slice's data is read only once dpb has taken its header (D-0014)
            sd.io.hdr_valid <<= sh.io.hdr_valid & io.go
            for k in ("h_first_mb", "h_p", "h_idr", "h_nref", "h_qp", "h_sps"):
                port = getattr(sd.io, k)
                port <<= getattr(sh.io, k)
            sd.io.restart <<= io.restart | sh.io.err_valid | eo.io.err_valid
            sh.io.restart <<= io.restart | sd.io.err_valid | eo.io.err_valid
            eo.io.pic_open <<= sd.io.pic_open
            for k in ("pic_open", "pic_done", "pic_idr"):
                port = getattr(sh.io, k)
                port <<= getattr(sd.io, k)
                port = getattr(io, k)
                port <<= getattr(sd.io, k)
            sd.io.nc <<= io.nc
            io.nc_blk <<= sd.io.nc_blk
            # h264_sd's tokens leave through a register (ARCH-PARSE-001, D-0019), but
            # the slice-end token passes on its own, once the register is empty: a
            # slice is not done until all of its tokens are taken, so the register
            # only ever holds tokens of the slice h264_sd is reading, and a refusal
            # (parse's own, or one it is told of) empties it
            flush = io.restart | sh.io.err_valid | sd.io.err_valid | eo.io.err_valid
            p_ready, p_valid, (p_kind, p_a, p_b) = pipe(
                "parse_tok", sd.io.t_valid & ~sd.io.send, [sd.io.t_kind, sd.io.t_a, sd.io.t_b],
                [4, 14, 17], io.t_ready, flush)
            sd.io.t_ready <<= mux(sd.io.send, ~p_valid & io.t_ready, p_ready)
            io.t_valid <<= p_valid | sd.io.send
            io.t_kind <<= mux(p_valid, p_kind, Const(T_SEND, UInt(4)))
            io.t_a <<= mux(p_valid, p_a, sd.io.send_a)
            io.t_b <<= mux(p_valid, p_b, sd.io.send_b)
            # the stream's end waits until no token is in flight here: h264_sd holds no
            # unit and the register is empty (h264_sd's own t_valid is a read's outcome)
            eo.io.t_valid <<= p_valid | sd.io.mine
            # ctx answers nC from the tokens it has taken: the question goes out only
            # once none is waiting here (a block's TotalCoeff is what the next nC reads)
            io.nc_req <<= sd.io.nc_req & ~p_valid
            sd.io.nc_valid <<= io.nc_valid & ~p_valid
            fr.io.take <<= ps.io.take | sh.io.take | sd.io.take
            fr.io.n <<= mux(sd.io.mine, sd.io.n, mux(sh.io.mine, sh.io.n, ps.io.n))
            # a slice whose header is read stays while dpb decides (hdr_valid without go);
            # told of a refusal meanwhile — dpb's own at that header (class 7, or 6 in
            # its list), or ctx's in the picture it belongs to — it is dropped, as
            # h264_sd drops a unit it holds (ARCH-SD-001): h264_sd sees no hdr_valid
            # without go, so it cannot
            held = io.restart & fr.io.unit & sh.io.hdr_valid & ~sd.io.mine
            fr.io.drop <<= (ps.io.drop | sh.io.drop | sd.io.drop | held
                            | (fr.io.unit & ~ps.io.mine & ~sh.io.mine & ~sd.io.mine & ~sh.io.hdr_valid))
            io.err_valid <<= sh.io.err_valid | sd.io.err_valid | eo.io.err_valid
            io.err_code <<= mux(sd.io.err_valid, sd.io.err_code,
                                mux(sh.io.err_valid, sh.io.err_code, eo.io.err_code))
        else:
            for name in ("pic_open", "pic_done", "pic_idr"):
                port = getattr(sh.io, name)
                port <<= getattr(io, name)
            sh.io.restart <<= io.restart | eo.io.err_valid
            # with no slice data read here, the picture's state is the bench's: the
            # stream's end only sets discarding (its class 9 is held by the top)
            eo.io.t_valid <<= Const(0, Bool())
            eo.io.pic_open <<= Const(0, Bool())
            fr.io.take <<= ps.io.take | sh.io.take
            fr.io.n <<= mux(sh.io.mine, sh.io.n, ps.io.n)
            fr.io.drop <<= ps.io.drop | sh.io.drop | (fr.io.unit & ~ps.io.mine & ~sh.io.mine)
            io.err_valid <<= sh.io.err_valid | eo.io.err_valid
            io.err_code <<= mux(sh.io.err_valid, sh.io.err_code, eo.io.err_code)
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
        sh.io.op_ready <<= io.op_ready
        for name in ("op_valid", "op_mmco", "op_code", "op_a", "op_b",
                     "hdr_valid", "h_first_mb", "h_p", "h_idr", "h_ref", "h_fn", "h_lsb", "h_dbot",
                     "h_nref", "h_mark", "h_ltrf", "h_qp", "h_dbf", "h_aoff", "h_boff", "h_pps", "h_sps",
                     "discarding", "active", "active_id"):
            port = getattr(io, name)
            port <<= getattr(sh.io, name)
