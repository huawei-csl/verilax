"""The reconstruction unit `recon` (ARCH-RECON-001), in Spire HDL.

It joins three streams beat by beat: `intra`'s (`i_*`: one beat per row of
four samples, with intra's prediction, whether the prediction is inter's
instead, and whether a row of resid's comes with it), `resid`'s rows (`r_*`,
11-bit two's complement samples; an I_PCM macroblock's samples themselves) and
`inter`'s prediction rows (`p_*`). A beat goes when every stream it needs has
its row and the row out (`d_*`, to dbf) is taken; each sample is
Clip1(prediction + residual) (DEC-RECON-001). The row is also `intra`'s, in
the same cycle (`w_s`): later rows predict from it.

It holds nothing; one beat a cycle.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, cat, mux

_U = lambda v, w: Const(v, UInt(w))


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _sx(x, wi, wo):
    return mux(x[wi - 1], _U((1 << wo) - (1 << wi), wo) | x, _zx(x, wo))


class Recon(Component):
    def __init__(self):
        self.io = IORecord(
            i_valid=Input(Bool()), i_ready=Output(Bool()), i_a=Input(UInt(13)), i_blk=Input(UInt(5)),
            i_row=Input(UInt(2)), i_pred=Input(UInt(32)), i_inter=Input(Bool()), i_res=Input(Bool()),
            r_valid=Input(Bool()), r_ready=Output(Bool()), r_s=Input(UInt(44)),
            p_valid=Input(Bool()), p_ready=Output(Bool()), p_s=Input(UInt(32)),
            d_valid=Output(Bool()), d_ready=Input(Bool()), d_a=Output(UInt(13)), d_blk=Output(UInt(5)),
            d_row=Output(UInt(2)), d_s=Output(UInt(32)),
            w_s=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        res_ok = ~io.i_res | io.r_valid
        inter_ok = ~io.i_inter | io.p_valid
        io.d_valid <<= io.i_valid & res_ok & inter_ok
        io.i_ready <<= io.d_ready & res_ok & inter_ok
        io.r_ready <<= io.i_valid & io.i_res & io.d_ready & inter_ok
        io.p_ready <<= io.i_valid & io.i_inter & io.d_ready & res_ok
        pred = mux(io.i_inter, io.p_s, io.i_pred)
        out = []
        for x in range(4):
            p = _zx(pred[8 * x:8 * x + 8], 12)
            r = mux(io.i_res, _sx(io.r_s[11 * x:11 * x + 11], 11, 12), _U(0, 12))
            v = (p + r)[0:12]                                 # -1024 .. 1278, 12-bit two's complement
            out.append(mux(v[11], _U(0, 8), mux(v[8:11] != 0, _U(255, 8), v[0:8])))
        s = cat(*out)
        io.d_a <<= io.i_a
        io.d_blk <<= io.i_blk
        io.d_row <<= io.i_row
        io.d_s <<= s
        io.w_s <<= s
