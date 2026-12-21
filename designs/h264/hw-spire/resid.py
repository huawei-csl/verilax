"""The residual unit `resid` (ARCH-RESID-001), in Spire HDL.

It takes h264_sd's token stream (sd.py names the kinds) and turns each
macroblock's coefficients into its residual samples: dequantisation
(DEC-QP-001, DEC-DQ-001), the luma and chroma DC transforms, and the 4x4
inverse transform (DEC-IT-001).

For every macroblock but P_Skip and I_PCM, once its QP token is in, the unit
walks the residual's blocks in DEC-CAVLC-001's order (sd.py's SEQ: the luma DC,
the 16 luma blocks, the two chroma DC blocks, the 8 chroma AC blocks) and
knows from mb_type and the coded_block_pattern which of them are coded:

- a coded block's COEF tokens are taken one a cycle, each level dequantised as
  it comes in and put at its place in the block (`buf`, 16 x 16 bits; a DC
  block's levels go in as read); its TC token ends it;
- the luma DC block (Intra_16x16) is transformed in two cycles, a column and a
  row pass of the Hadamard H, into `dcs` (16 x 16 bits, f of DEC-DQ-001); each
  chroma DC block is transformed in the cycle of its TC into `dcs` 0..3 (Cb)
  or 4..7 (Cr). The DC values are scaled when their 4x4 block is transformed;
- each 4x4 block, coded or not, takes one cycle for the row pass (in place,
  its position (0, 0) replaced by its DC where it has one) and then goes out a
  row a cycle, the column pass computed on the way out.

What goes out, on one valid / ready stream: for each such macroblock 24
blocks of 4 x 4 samples, a row a beat (`r_a` the macroblock's address, `r_blk`
0..15 the luma blocks by luma4x4BlkIdx, 16..19 Cb and 20..23 Cr by
chroma4x4BlkIdx, `r_row` 0..3, `r_s` the row's four samples, sample x in bits
11x .. 11x + 10, each an 11-bit two's complement value). A block that is all
zero goes out all zero. An I_PCM macroblock's samples go out on the same
stream in the order they are read, four a beat, each beat in the cycle its
last sample's PCM token is taken, with its block and row (intra.py's PCM).

Every value is held in 16 bits, the range DEC-IT-001 and the standard bound
inside the boundary (the levels, the dequantised values, the DC transforms'
f, both passes' results); the column pass is 18 bits wide and its rounding
(h + 32) >> 6 does not wrap. Taken while the unit is not walking, any token
is accepted at once; while it walks, only the current coded block's COEF and
TC tokens are, the rest waiting until the walk ends. `restart` drops the
macroblock it holds.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux

from ps import PPS_WORD, field
from intra import PCM
from sd import T_CBP, T_COEF, T_MB, T_PCM, T_QP, T_SLICE, T_TC
from pipe import skid
from spire_hier import block
from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

IDLE, COL, DC1, DC2, XR, OUT = range(6)
NAMES = "IDLE COL DC1 DC2 XR OUT".split()

ZIGZAG = ndf.zigzag()                                 # DEF-MB-001: 4r + c of position k
LUMA = ndf.block_positions()["luma"]                  # luma4x4BlkIdx -> (x, y) in samples
QPC = ndf.qpc()                                       # DEC-QP-001
V = ndf.dequant_v()                                   # DEC-DQ-001: by m, (even, odd, other)

# the walk: DEC-CAVLC-001's blocks in order, as sd.py numbers them
SEQ = [16] + list(range(16)) + [17, 18] + list(range(20, 28))
NPOS = len(SEQ)                                       # 27; the walk's end


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _sx(x, wi, wo):
    """x, a wi-bit two's complement value, sign-extended to wo bits."""
    return mux(x[wi - 1], _U((1 << wo) - (1 << wi), wo) | x, _zx(x, wo))


def pick(idx, items, w):
    """items[idx]; 0 past the end."""
    out = _U(0, w)
    for k in range(len(items) - 1, -1, -1):
        out = mux(idx == k, items[k], out)
    return out


def _const_pick(idx, values, w):
    return pick(idx, [_U(v, w) for v in values], w)


class ItPass(Component):
    """One pass of DEC-IT-001 over four values: 16-bit two's complement in, the
    four sums out exact, 18 bits wide."""

    def __init__(self):
        self.io = IORecord(
            x0=Input(UInt(16)), x1=Input(UInt(16)), x2=Input(UInt(16)), x3=Input(UInt(16)),
            y0=Output(UInt(18)), y1=Output(UInt(18)), y2=Output(UInt(18)), y3=Output(UInt(18)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        x0, x1, x2, x3 = (_sx(x, 16, 18) for x in (io.x0, io.x1, io.x2, io.x3))
        h1 = _sx(io.x1[1:16], 15, 18)                 # x1 >> 1
        h3 = _sx(io.x3[1:16], 15, 18)                 # x3 >> 1
        e0 = (x0 + x2)[0:18]
        e1 = (x0 - x2)[0:18]
        e2 = (h1 - x3)[0:18]
        e3 = (x1 + h3)[0:18]
        io.y0 <<= (e0 + e3)[0:18]
        io.y1 <<= (e1 + e2)[0:18]
        io.y2 <<= (e1 - e2)[0:18]
        io.y3 <<= (e0 - e3)[0:18]


def _had(x0, x1, x2, x3):
    """The rows of H applied to four values, mod 2^16."""
    s = lambda e: e[0:16]
    a, b = s(x0 + x1), s(x0 - x1)
    c, d = s(x2 + x3), s(x2 - x3)
    return s(a + c), s(a - c), s(b - d), s(b + d)


class Resid(Component):
    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_kind=Input(UInt(4)),
            t_a=Input(UInt(14)), t_b=Input(UInt(17)),
            h_p=Input(Bool()), h_pps=Input(UInt(sum(w for _, w in PPS_WORD))),
            restart=Input(Bool()),
            r_valid=Output(Bool()), r_ready=Input(Bool()), r_a=Output(UInt(13)),
            r_blk=Output(UInt(5)), r_row=Output(UInt(2)), r_s=Output(UInt(44)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        state = R(3, "resid_state")
        p = Register(Bool(), init=0, name="resid_p")
        cqo = R(5, "resid_cqo")
        a = R(13, "resid_addr")
        i16 = Register(Bool(), init=0, name="resid_i16")
        pcm = Register(Bool(), init=0, name="resid_pcm")
        cbpl = R(4, "resid_cbp_luma")
        cbpc = R(2, "resid_cbp_chroma")
        cdc = Register(Bool(), init=0, name="resid_chroma_dc")
        qm, qk = R(3, "resid_qp_m"), R(4, "resid_qp_k")          # QPY mod 6, QPY / 6
        cm, ck = R(3, "resid_qpc_m"), R(4, "resid_qpc_k")        # the same of QPC
        pos = R(5, "resid_pos")                                  # the walk's place in SEQ
        row = R(2, "resid_row")
        buf = [R(16, f"resid_buf{k}") for k in range(16)]        # 4r + c
        dcs = [R(16, f"resid_dc{k}") for k in range(16)]
        held = [R(8, f"resid_pcm_held{k}") for k in range(3)]     # I_PCM's samples before a row's last

        at = {s: state == s for s in range(6)}
        tk = {k: io.t_kind == k for k in (T_SLICE, T_MB, T_CBP, T_QP, T_COEF, T_TC, T_PCM)}
        ta, tb = io.t_a, io.t_b

        # ------------------------------------------------------------- the walk
        luma_dc = pos == 0
        luma = (pos >= 1) & (pos <= 16)
        chroma_dc = (pos == 17) | (pos == 18)
        chroma = pos >= 19

        def coded(q):
            """Whether walk position q (a signal) is a coded block of this macroblock."""
            lbit = pick(((q - 1)[0:5] >> 2)[0:2], [cbpl[k] for k in range(4)], 1)
            return mux(q == 0, i16,
                       mux(q <= 16, lbit,
                           mux(q <= 18, cbpc != 0, cbpc == 2)))

        def enter(q):
            """The state that walk position q starts in."""
            return mux(q == NPOS, _U(IDLE, 3), mux(coded(q), _U(COL, 3), _U(XR, 3)))

        nxt = (pos + 1)[0:5]
        nxt = mux((nxt == 17) & (cbpc == 0), _U(19, 5), nxt)

        # ----------------------------------------------------- the levels coming in
        p_list = ta[0:4]
        ac_list = (i16 & luma) | chroma                          # 15 levels from position 1
        zz = pick(mux(ac_list, (_zx(p_list, 5) + 1)[0:5], _zx(p_list, 5)),
                  [_U(v, 4) for v in ZIGZAG], 4)
        slot = mux(chroma_dc, p_list, zz)
        m_now = mux(chroma, cm, qm)
        k_now = mux(chroma, ck, qk)
        r_odd, c_odd = slot[2], slot[0]
        v_now = pick(m_now, [mux(~r_odd & ~c_odd, _U(e, 5), mux(r_odd & c_odd, _U(o, 5), _U(x, 5)))
                             for e, o, x in V], 5)
        level = tb[0:16]
        dq = ((level * _zx(v_now, 16))[0:16] << k_now)[0:16]
        value = mux(luma_dc | chroma_dc, level, dq)

        # ------------------------------------------------------- the DC transforms
        cols = [_had(buf[c], buf[4 + c], buf[8 + c], buf[12 + c]) for c in range(4)]
        rows = [_had(*buf[4 * r:4 * r + 4]) for r in range(4)]
        c0, c1, c2, c3 = buf[0:4]
        s16 = lambda e: e[0:16]
        f2 = (s16(s16(c0 + c1) + s16(c2 + c3)), s16(s16(c0 - c1) + s16(c2 - c3)),
              s16(s16(c0 + c1) - s16(c2 + c3)), s16(s16(c0 - c1) - s16(c2 - c3)))

        # the DC of the 4x4 block at the walk's place, scaled (DEC-DQ-001)
        lidx = (pos - 1)[0:4]
        draster = pick(lidx, [_U(4 * (y // 4) + x // 4, 4) for x, y in LUMA], 4)
        cidx = (pos - 19)[0:3]
        f_luma = pick(draster, dcs, 16)
        f_chroma = pick(cidx, dcs[0:8], 16)
        v0_l = _const_pick(qm, [v[0] for v in V], 5)
        v0_c = _const_pick(cm, [v[0] for v in V], 5)
        pl = (_sx(f_luma, 16, 22) * _zx(v0_l, 22))[0:22]
        dc_l = ((((pl << (_zx(qk, 5) + 4)[0:5])[0:22]) + 32)[0:22])[6:22]
        pc = (_sx(f_chroma, 16, 17) * _zx(v0_c, 17))[0:17]
        dc_c = ((pc << ck)[0:17])[1:17]
        has_dc = (luma & i16) | (chroma & cdc)
        x00 = mux(has_dc, mux(luma, dc_l, dc_c), buf[0])

        # ---------------------------------------------------- the inverse transform
        its = [block(ItPass, "h264_it4") for _ in range(4)]
        for j, it in enumerate(its):
            # XR: row j (its (0, 0) the DC); OUT: column j
            src_r = [x00 if (j == 0 and c == 0) else buf[4 * j + c] for c in range(4)]
            src_c = [buf[4 * r + j] for r in range(4)]
            for c, port in enumerate((it.io.x0, it.io.x1, it.io.x2, it.io.x3)):
                port <<= mux(at[XR], src_r[c], src_c[c])
        ys = [[it.io.y0, it.io.y1, it.io.y2, it.io.y3] for it in its]
        # OUT: h[r][c] is column c's output r; the sample is (h + 32) >> 6
        samples = []
        for c in range(4):
            h = pick(row, ys[c], 18)
            samples.append(((h + 32)[0:18])[6:17])
        # I_PCM: a row of four samples out with the token of its last, its block and
        # row by the order the samples are read (intra.py's PCM)
        pcm_last = at[IDLE] & io.t_valid & tk[T_PCM] & (ta[0:2] == 3)
        beat = ta[2:9]
        pcm_s = cat(*(_zx(h, 11) for h in held), _zx(tb[0:8], 11))
        # the rows leave through a skid buffer (ARCH-RESID-001, D-0019): neither the
        # column pass nor an I_PCM token reaches recon in the cycle it is made
        r_blk = mux(pcm_last, pick(beat, [_U(b, 5) for b, _ in PCM], 5),
                    mux(luma, (pos - 1)[0:5], (pos - 3)[0:5]))
        r_row = mux(pcm_last, pick(beat, [_U(r, 2) for _, r in PCM], 2), row)
        r_s = mux(pcm_last, pcm_s, cat(*samples))
        r_ready, o_valid, (o_a, o_blk, o_row, o_s) = skid(
            "resid_out", at[OUT] | pcm_last, [a, r_blk, r_row, r_s], [13, 5, 2, 44],
            io.r_ready, io.restart)
        io.r_valid <<= o_valid
        io.r_a <<= o_a
        io.r_blk <<= o_blk
        io.r_row <<= o_row
        io.r_s <<= o_s

        # ------------------------------------------------------------- the stream in
        in_blk = tk[T_COEF] | tk[T_TC]
        idle_ok = ~(tk[T_PCM] & (ta[0:2] == 3)) | r_ready
        io.t_ready <<= (at[IDLE] & idle_ok) | (at[COL] & in_blk)
        take = io.t_valid & ((at[IDLE] & idle_ok) | (at[COL] & in_blk))

        # QP: QPY, QPC and their m, k (DEC-QP-001)
        qpy = tb[0:6]
        qpi = (_sx(_zx(qpy, 7), 7, 8) + _sx(cqo, 5, 8))[0:8]          # QPY + offset, 8-bit signed
        qpi = mux(qpi[7], _U(0, 8), mux(qpi > 51, _U(51, 8), qpi))
        qpc = pick(qpi, [_U(v, 6) for v in QPC], 6)
        with if_(take & at[IDLE]):
            with if_(tk[T_SLICE]):
                p <<= io.h_p
                cqo <<= field(io.h_pps, PPS_WORD, "cqo")
            with if_(tk[T_MB]):
                mbt = tb[0:5]
                inter = p & (mbt < 5)
                itype = mux(p, (mbt - 5)[0:5], mbt)
                is16 = ~inter & (itype != 0) & (itype < 25)
                a <<= ta[0:13]
                i16 <<= is16
                pcm <<= ~inter & (itype == 25)
                with if_(is16):
                    cbpl <<= mux(itype >= 13, _U(15, 4), _U(0, 4))
                    cbpc <<= _const_pick((itype - 1)[0:5], [((t // 4) % 3) for t in range(24)], 2)
            with if_(tk[T_PCM]):
                for k in range(3):
                    with if_(ta[0:2] == k):
                        held[k] <<= tb[0:8]
            with if_(tk[T_CBP]):
                cbpl <<= tb[0:4]
                cbpc <<= tb[4:6]
            with if_(tk[T_QP]):
                qm <<= _const_pick(qpy, [q % 6 for q in range(52)], 3)
                qk <<= _const_pick(qpy, [q // 6 for q in range(52)], 4)
                cm <<= _const_pick(qpc, [q % 6 for q in range(52)], 3)
                ck <<= _const_pick(qpc, [q // 6 for q in range(52)], 4)
                cdc <<= _B(0)
                with if_(~pcm):
                    start = mux(i16, _U(0, 5), _U(1, 5))
                    pos <<= start
                    state <<= enter(start)

        def clear():
            for k in range(16):
                buf[k] <<= _U(0, 16)

        def advance():
            nonlocal pos, state
            pos <<= nxt
            state <<= enter(nxt)

        with if_(take & at[COL]):
            with if_(tk[T_COEF]):
                for k in range(16):
                    with if_(slot == k):
                        buf[k] <<= value
            with if_(tk[T_TC]):
                with if_(luma_dc):
                    state <<= _U(DC1, 3)
                with if_(chroma_dc):
                    for j in range(4):
                        with if_(pos == 17):
                            dcs[j] <<= f2[j]
                        with if_(pos == 18):
                            dcs[4 + j] <<= f2[j]
                    cdc <<= _B(1)
                    clear()
                    advance()
                with if_(luma | chroma):
                    state <<= _U(XR, 3)
        with if_(at[DC1]):
            for c in range(4):
                for r in range(4):
                    buf[4 * r + c] <<= cols[c][r]
            state <<= _U(DC2, 3)
        with if_(at[DC2]):
            for r in range(4):
                for c in range(4):
                    dcs[4 * r + c] <<= rows[r][c]
            clear()
            advance()
        with if_(at[XR]):
            for r in range(4):
                for c in range(4):
                    buf[4 * r + c] <<= ys[r][c][0:16]
            row <<= _U(0, 2)
            state <<= _U(OUT, 3)
        with if_(at[OUT] & r_ready):
            row <<= (row + 1)[0:2]
            with if_(row == 3):
                clear()
                advance()
        with if_(io.restart):
            state <<= _U(IDLE, 3)
            clear()
