"""Baseline JPEG decoder in Spire HDL — top level, ARCH-TOP-001.

jpegdec's Spire variant: `scripts/flow.sh --design jpegdec --hdl spire` builds
it, and `hdl/scripts/gen-rtl.sh` emits it as `jpegdec_top`. The same two parts
as `hw/jpegdec_top.py`, and nothing else (D-0010):

    Frontend    frontend.py    bytes in; marker segments, tables, entropy
                               decoding, DC prediction, dequantisation
    Transform   transform.py   one block's coefficients; the inverse DCT;
                               rows of samples out

connected only as ARCH-TOP-001 lists: the front end writes coefficients and
says when a block is complete or a stream refused; the transform says when its
buffer is free and when it holds nothing. No line store, no frame store.

Each part is a module of its own when the design is emitted
(`hdl/scripts/spire_hier.py`), as each is in `hw/`, and so are the front end's
multiplier and the pass unit's two stages: `jpegdec_frontend`,
`jpegdec_dequant`, `jpegdec_transform`, `jpegdec_pass_first`,
`jpegdec_pass_second`. `lec` then proves them one by one.

The ports are IO-SIG-001's, with pyCircuit's clock and reset, like for like:
`clk`, and a synchronous active-high `rst` (`rtl-spire.reset: sync`).
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt

from frontend import Frontend
from spire_hier import block
from transform import Transform

# Wiring between the parts: front end -> transform, transform -> front end.
FE_TO_XF = ("cw_en", "cw_k", "cw_val", "blk_done", "blk_comp", "blk_x", "blk_y",
            "blk_pw", "blk_ph", "abort")
XF_TO_FE = (("coef_free", "coef_free"), ("idle", "xf_idle"))


class JpegdecTop(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()),
            in_data=Input(UInt(8)),
            out_ready=Input(Bool()),
            in_ready=Output(Bool()),
            out_valid=Output(Bool()),
            out_data=Output(UInt(64)),
            out_comp=Output(UInt(2)),
            out_x=Output(UInt(16)),
            out_y=Output(UInt(16)),
            out_mask=Output(UInt(8)),
            frame_done=Output(Bool()),
            frame_error=Output(Bool()),
            error_code=Output(UInt(4)),
            frame_width=Output(UInt(16)),
            frame_height=Output(UInt(16)),
            frame_ncomp=Output(UInt(2)),
            frame_h0=Output(UInt(2)),
            frame_v0=Output(UInt(2)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        fe = block(Frontend, "jpegdec_frontend")
        xf = block(Transform, "jpegdec_transform")
        fe.io.in_valid <<= io.in_valid
        fe.io.in_data <<= io.in_data
        for src, dst in XF_TO_FE:
            port = getattr(fe.io, dst)
            port <<= getattr(xf.io, src)
        for name in FE_TO_XF:
            port = getattr(xf.io, name)
            port <<= getattr(fe.io, name)
        xf.io.out_ready <<= io.out_ready

        io.in_ready <<= fe.io.in_ready
        io.out_valid <<= xf.io.out_valid
        io.out_data <<= xf.io.out_data
        io.out_comp <<= xf.io.out_comp
        io.out_x <<= xf.io.out_x
        io.out_y <<= xf.io.out_y
        io.out_mask <<= xf.io.out_mask
        io.frame_done <<= fe.io.done
        io.frame_error <<= fe.io.error
        io.error_code <<= fe.io.error_code
        for name in ("frame_width", "frame_height", "frame_ncomp", "frame_h0", "frame_v0"):
            port = getattr(io, name)
            port <<= getattr(fe.io, name)
