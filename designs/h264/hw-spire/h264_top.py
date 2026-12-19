"""The decoder `H264Top` (ARCH-TOP-002, ARCH-TOP-003), in Spire HDL.

Its ports are IO-SIG-002's. Every unit of ARCH-TOP-002 is a module of its own
(spire_hier): `h264_parse` (the front, the parameter sets, the slice header,
the slice data), `h264_tee`, `h264_ctx`, `h264_resid`, `h264_intra`,
`h264_inter`, `h264_recon`, `h264_dbf`, `h264_dpb` and `h264_mem`. What is
here is wiring and the few gates ARCH-TOP-003 names:

- h264_sd's tokens to ctx and resid through the tee; ctx's out by kind, MODE
  to intra, PART to inter, BLK and MB to dbf;
- dpb's `go` to parse (a slice's data waits for it), `pic_end` when ctx takes
  the slice-end token that closes the picture, RefPicList0 to ctx, the
  picture's store to dbf and dbf's `done` back;
- a refusal: parse's, ctx's or dpb's on `err_*`; parse told of ctx's and
  dpb's, ctx and dpb of each other's and parse's; the units after ctx (and
  ctx) drop what they hold only when dpb drops the picture being decoded,
  since a refusal between pictures leaves the one before to finish.

`err_valid` and `err_code` leave through a register, a cycle after the
refusal (IO-ERR-001 sets no latency): combinational, the path from
h264_sd's state to the port was the layout's worst at every clock tried.
The units are told of each other's refusals in the cycle it happens.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, Register, mux

from ctx import O_BLK, O_MB, O_MODE, O_PART, Ctx
from dbf import Dbf
from dpb import Dpb
from inter import Inter
from intra import Intra
from mem import Mem
from parse import Parse
from recon import Recon
from resid import Resid
from sd import T_SEND
from spire_hier import block
from tee import Tee

_U = lambda v, w: Const(v, UInt(w))


class H264Top(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            mem_req_valid=Output(Bool()), mem_req_ready=Input(Bool()), mem_req_we=Output(Bool()),
            mem_req_addr=Output(UInt(22)), mem_req_wdata=Output(UInt(64)), mem_req_wmask=Output(UInt(8)),
            mem_rsp_valid=Input(Bool()), mem_rsp_data=Input(UInt(64)),
            pic_valid=Output(Bool()), pic_ready=Input(Bool()), pic_store=Output(UInt(3)),
            pic_width=Output(UInt(8)), pic_height=Output(UInt(7)),
            pic_crop_left=Output(UInt(11)), pic_crop_right=Output(UInt(11)),
            pic_crop_top=Output(UInt(11)), pic_crop_bottom=Output(UInt(11)),
            pic_poc=Output(UInt(32)), pic_idr=Output(Bool()),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        pa = block(Parse, "h264_parse")
        tee = block(Tee, "h264_tee")
        cx = block(Ctx, "h264_ctx")
        rs = block(Resid, "h264_resid")
        ip = block(Intra, "h264_intra")
        it = block(Inter, "h264_inter")
        rc = block(Recon, "h264_recon")
        db = block(Dbf, "h264_dbf")
        dp = block(Dpb, "h264_dpb")
        me = block(Mem, "h264_mem")

        def wire(dst, src, names, rename=lambda n: n):
            for n in names:
                port = getattr(dst.io, n)
                port <<= getattr(src.io, rename(n))

        # ------------------------------------------------ bytes in, parse
        pa.io.in_valid <<= io.in_valid
        pa.io.in_data <<= io.in_data
        pa.io.in_last <<= io.in_last
        io.in_ready <<= pa.io.in_ready
        pa.io.sps_rd <<= _U(0, 5)
        pa.io.pps_rd <<= _U(0, 8)

        # ------------------------------------------------ parse's tokens to ctx and resid
        tee.io.i_valid <<= pa.io.t_valid
        tee.io.i_kind <<= pa.io.t_kind
        tee.io.i_a <<= pa.io.t_a
        tee.io.i_b <<= pa.io.t_b
        pa.io.t_ready <<= tee.io.i_ready
        cx.io.t_valid <<= tee.io.a_valid
        cx.io.t_kind <<= tee.io.a_kind
        cx.io.t_a <<= tee.io.a_a
        cx.io.t_b <<= tee.io.a_b
        tee.io.a_ready <<= cx.io.t_ready
        rs.io.t_valid <<= tee.io.b_valid
        rs.io.t_kind <<= tee.io.b_kind
        rs.io.t_a <<= tee.io.b_a
        rs.io.t_b <<= tee.io.b_b
        tee.io.b_ready <<= rs.io.t_ready

        # nC asked of ctx; the slice's fields
        cx.io.nc_req <<= pa.io.nc_req
        cx.io.nc_blk <<= pa.io.nc_blk
        pa.io.nc_valid <<= cx.io.nc_valid
        pa.io.nc <<= cx.io.nc
        wire(cx, pa, ("h_p", "h_qp", "h_sps", "h_pps", "h_dbf", "h_aoff", "h_boff"))
        wire(rs, pa, ("h_p", "h_pps"))
        it.io.h_sps <<= pa.io.h_sps

        # ------------------------------------------------ ctx's out by kind
        kind = cx.io.o_kind
        ip.io.t_valid <<= cx.io.o_valid & (kind == O_MODE)
        ip.io.t_a <<= cx.io.o_a[0:5]
        ip.io.t_b <<= cx.io.o_b
        it.io.t_valid <<= cx.io.o_valid & (kind == O_PART)
        it.io.t_a <<= cx.io.o_a
        it.io.t_b <<= cx.io.o_b[0:29]
        db.io.t_valid <<= cx.io.o_valid & ((kind == O_BLK) | (kind == O_MB))
        db.io.t_kind <<= kind
        db.io.t_a <<= cx.io.o_a
        db.io.t_b <<= cx.io.o_b
        cx.io.o_ready <<= mux(kind == O_MODE, ip.io.t_ready,
                              mux(kind == O_PART, it.io.t_ready, db.io.t_ready))

        # ------------------------------------------------ recon: intra's beats, resid's rows, inter's
        rc.io.i_valid <<= ip.io.o_valid
        ip.io.o_ready <<= rc.io.i_ready
        rc.io.i_a <<= ip.io.o_a
        rc.io.i_blk <<= ip.io.o_blk
        rc.io.i_row <<= ip.io.o_row
        rc.io.i_pred <<= ip.io.o_pred
        rc.io.i_inter <<= ip.io.o_inter
        rc.io.i_res <<= ip.io.o_res
        rc.io.r_valid <<= rs.io.r_valid
        rs.io.r_ready <<= rc.io.r_ready
        rc.io.r_s <<= rs.io.r_s
        rc.io.p_valid <<= it.io.o_valid
        it.io.o_ready <<= rc.io.p_ready
        rc.io.p_s <<= it.io.o_s
        ip.io.w_s <<= rc.io.w_s
        db.io.r_valid <<= rc.io.d_valid
        rc.io.d_ready <<= db.io.r_ready
        db.io.r_blk <<= rc.io.d_blk
        db.io.r_row <<= rc.io.d_row
        db.io.r_s <<= rc.io.d_s

        # ------------------------------------------------ dpb
        wire(dp, pa, ("hdr_valid", "h_p", "h_idr", "h_ref", "h_fn", "h_lsb", "h_dbot", "h_nref", "h_mark",
                      "h_ltrf", "h_sps", "op_valid", "op_mmco", "op_code", "op_a", "op_b"))
        pa.io.op_ready <<= dp.io.op_ready
        pa.io.go <<= dp.io.go
        cx.io.rpl <<= dp.io.rpl
        dp.io.pic_end <<= (cx.io.t_valid & cx.io.t_ready & (cx.io.t_kind == T_SEND) & cx.io.t_b[0])
        db.io.store <<= dp.io.store
        dp.io.done <<= db.io.done
        dp.io.pic_ready <<= io.pic_ready
        for n in ("pic_valid", "pic_store", "pic_width", "pic_height", "pic_crop_left", "pic_crop_right",
                  "pic_crop_top", "pic_crop_bottom", "pic_poc", "pic_idr"):
            port = getattr(io, n)
            port <<= getattr(dp.io, n)

        # ------------------------------------------------ the memory port
        me.io.r_valid <<= it.io.m_valid
        it.io.m_ready <<= me.io.r_ready
        me.io.r_addr <<= it.io.m_addr
        it.io.q_valid <<= me.io.q_valid
        it.io.q_data <<= me.io.q_data
        me.io.w_valid <<= db.io.w_valid
        db.io.w_ready <<= me.io.w_ready
        me.io.w_addr <<= db.io.w_addr
        me.io.w_data <<= db.io.w_data
        for n in ("mem_req_valid", "mem_req_we", "mem_req_addr", "mem_req_wdata", "mem_req_wmask"):
            port = getattr(io, n)
            port <<= getattr(me.io, n)
        me.io.mem_req_ready <<= io.mem_req_ready
        me.io.mem_rsp_valid <<= io.mem_rsp_valid
        me.io.mem_rsp_data <<= io.mem_rsp_data

        # ------------------------------------------------ refusals
        pa.io.restart <<= cx.io.err_valid | dp.io.err_valid
        dp.io.restart <<= pa.io.err_valid | cx.io.err_valid
        drop = dp.io.drop
        cx.io.restart <<= drop | pa.io.err_valid | dp.io.err_valid | cx.io.err_valid
        for u in (rs, ip, it, db):
            u.io.restart <<= drop
        err_valid = Register(Bool(), init=0, name="top_err_valid")
        err_code = Register(UInt(4), init=0, name="top_err_code")
        err_valid <<= pa.io.err_valid | cx.io.err_valid | dp.io.err_valid
        err_code <<= mux(dp.io.err_valid, dp.io.err_code,
                         mux(cx.io.err_valid, cx.io.err_code, pa.io.err_code))
        io.err_valid <<= err_valid
        io.err_code <<= err_code
