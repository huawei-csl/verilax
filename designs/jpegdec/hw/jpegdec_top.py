"""Baseline JPEG decoder — top level, ARCH-TOP-001.

Two parts and nothing else (D-0010):

    Frontend    frontend.py    bytes in; marker segments, tables, entropy
                               decoding, DC prediction, dequantisation
    Transform   transform.py   one block's coefficients; the inverse DCT;
                               rows of samples out

connected only as ARCH-TOP-001 lists: the front end writes coefficients and
says when a block is complete or a stream refused; the transform says when
its buffer is free and when it holds nothing. No line store, no frame store.

The ports are IO-SIG-001's. pyCircuit 6 owns the clock and reset and names
them `pyc_clk`/`pyc_rst`, and emits the `JpegdecPorts` Struct as one packed
port; `hdl/scripts/gen-rtl.sh` wraps the design in a `jpegdec_top` that calls
them `clk`/`rst` and gives each Struct field its own port — wiring, no logic.

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test,
from `designs/jpegdec/ndf/` alone. Committed source, not a build artifact:
nothing in the flow regenerates this file; `designs/jpegdec/build/` is where
generated files go, and `scripts/flow.sh --design jpegdec impl-gate` is the
stage that re-measures it.
"""

import pycircuit as ac

from frontend import Frontend
from transform import Transform


@ac.struct
class JpegdecPorts:
    """IO-SIG-001's outputs, in its order."""

    in_ready: ac.u1
    out_valid: ac.u1
    out_data: ac.bits[64]
    out_comp: ac.u2
    out_x: ac.u16
    out_y: ac.u16
    out_mask: ac.u8
    frame_done: ac.u1
    frame_error: ac.u1
    error_code: ac.u4
    frame_width: ac.u16
    frame_height: ac.u16
    frame_ncomp: ac.u2
    frame_h0: ac.u2
    frame_v0: ac.u2


@ac.module
def JpegdecTop(in_valid: ac.u1, in_data: ac.u8, out_ready: ac.u1) -> JpegdecPorts:
    # The front end reads the transform's two status outputs, which come from
    # its state alone; the transform reads the front end's registered outputs.
    fe = Frontend(in_valid, in_data, xf.coef_free, xf.idle)
    xf = Transform(fe.cw_en, fe.cw_k, fe.cw_val, fe.blk_done, fe.blk_comp, fe.blk_x,
                   fe.blk_y, fe.blk_pw, fe.blk_ph, fe.abort, out_ready)

    return JpegdecPorts(
        in_ready=fe.in_ready,
        out_valid=xf.out_valid,
        out_data=xf.out_data,
        out_comp=xf.out_comp,
        out_x=xf.out_x,
        out_y=xf.out_y,
        out_mask=xf.out_mask,
        frame_done=fe.done,
        frame_error=fe.error,
        error_code=fe.error_code,
        frame_width=fe.width,
        frame_height=fe.height,
        frame_ncomp=fe.ncomp,
        frame_h0=fe.h0,
        frame_v0=fe.v0,
    )
