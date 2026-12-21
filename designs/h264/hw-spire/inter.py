"""The inter-prediction unit `inter` (ARCH-INTER-001), in Spire HDL.

It takes h264_ctx's PART tokens, one per partition or sub-partition of a P or
P_Skip macroblock in decoding order (ctx.py):

    PART  a x | y << 2 | (w - 1) << 4 | (h - 1) << 6, in 4x4 blocks,
            | mbx << 8 | mby << 15, the macroblock's column and row
          b mvx (14) | mvy (12) << 14 | store (3) << 26

with the frame's size (`h_sps`'s wm1 and hm1, held by h264_sh for the slice the
token belongs to, read with each token). For every such macroblock it sends
`recon` 96 beats, a row of four predicted samples each (DEC-MC-001), in the
order intra's beats name them: the 16 luma 4x4 blocks by luma4x4BlkIdx, then
Cb's and Cr's 4 by chroma4x4BlkIdx, four rows each.

How (ARCH-INTER-001). Each 4x4 luma block keeps its own vector, so the unit
predicts block by block whatever the partition: 32 jobs a macroblock, the 16
luma blocks and then the 16 chroma 2x2 pieces they cover (Cb and Cr together:
their samples are interleaved in the frame store, ARCH-FS-001). A job reads
the reference window it needs, one 64-bit word a request on the memory port
(`m_*`; `q_*` the responses, in order, no ready):

    luma     9 x 9 samples from (X - 2, Y - 2); only rows Y .. Y + 3 when the
             vertical fraction is 0, only columns X .. X + 3 when the
             horizontal one is
    chroma   3 x 3 Cb and Cr samples from (X, Y); 2 rows or columns when the
             fraction is 0

each row one word, or two when the clipped columns straddle a word boundary;
the row and column positions are clipped to the frame (DEC-MC-001), so a
window that hangs over an edge reads the edge sample again. Two windows of
flip-flops: a job's reads are issued only into a free one, so every response
has its place, and the next job's reads go out while the job before waits for
its responses or for its rows to be taken. A luma job's four rows go out one a
cycle through `h264_qpel` (the six-tap filter and the averages of the table);
a chroma job is one cycle through two `h264_epel`, its 2x2 Cb into a 4x4
buffer that goes out when its block is complete and its 2x2 Cr into a 4x4x4
buffer that goes out after the last Cb block.

A restart (a refusal anywhere) drops the macroblock it holds; reads already
taken are counted and their responses discarded, and a request offered but not
yet taken is kept on the port, unchanged, until it is.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux

from pipe import Skid, pipe
from ps import SPS_WORD, field, width
from spire_hier import block
from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

LUMA4 = [(x // 4, y // 4) for x, y in ndf.block_positions()["luma"]]   # luma4x4BlkIdx -> 4x4 units

I_IDLE, I_RUN, I_LAST = range(3)                 # the issue side
FREE, FILL, FULL = range(3)                      # a window
C_JOB, C_CB, C_CR = range(3)                     # the side that sends
CHROMA_BASE = 0x220000 >> 3                      # ARCH-FS-001's chroma, in words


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


def _clip1(v, w):
    """Clip1 of a w-bit two's complement value: 8 bits."""
    return mux(v[w - 1], _U(0, 8), mux(v[8:w - 1] != 0, _U(255, 8), v[0:8]))


def _clamp(v, hi, w, wh=11):
    """min(hi, max(0, v)) for v a w-bit two's complement value and hi a wh-bit
    unsigned one: wh bits."""
    return mux(v[w - 1], _U(0, wh), mux(v > _zx(hi, w), hi, v[0:wh]))


def tap_sum(v, w):
    """a - 5b + 20c + 20d - 5e + f of six w-bit two's complement values."""
    a, b, c, d, e, f = v
    s1 = (a + f)[0:w]
    s5 = (b + e)[0:w]
    s20 = (c + d)[0:w]
    t = (s1 - ((s5 << 2)[0:w] + s5)[0:w])[0:w]
    return (t + ((s20 << 4)[0:w] + (s20 << 2)[0:w])[0:w])[0:w]


class Tap(Component):
    """The six-tap filter of DEC-MC-001 on w-bit two's complement values, a module
    of its own (D-0018): mapped, a filter's adders are one carry-save tree that lec
    proves in under a minute alone, and that no engine decides inside h264_qpel's
    33 of them."""

    def __init__(self, w: int):
        self.w = w
        self.io = IORecord(**{n: Input(UInt(w)) for n in "abcdef"}, y=Output(UInt(w)))
        self.elaborate()

    def elaborate(self):
        io = self.io
        io.y <<= tap_sum([io.a, io.b, io.c, io.d, io.e, io.f], self.w)


def tap(v, w):
    """tap_sum(v, w) through an instance of h264_tap<w>."""
    t = block(lambda: Tap(w), f"h264_tap{w}", key=("Tap", w))
    t.io.a <<= v[0]
    t.io.b <<= v[1]
    t.io.c <<= v[2]
    t.io.d <<= v[3]
    t.io.e <<= v[4]
    t.io.f <<= v[5]
    return t.io.y


def avg(u, v):
    return ((_zx(u, 9) + _zx(v, 9) + 1)[0:9])[1:9]


# ------------------------------------------------------------------ luma: a row of four

def qpel_term(fx: int, fy: int) -> tuple:
    """DEC-MC-001's table: the sample at (fx, fy) as one term or the average of
    two; each term R, Bh, Bv or J with its offset (i, j)."""
    R0, R10, R01 = ("R", 0, 0), ("R", 1, 0), ("R", 0, 1)
    Bh0, Bh1 = ("Bh", 0, 0), ("Bh", 0, 1)
    Bv0, Bv1 = ("Bv", 0, 0), ("Bv", 1, 0)
    J = ("J", 0, 0)
    return {
        (0, 0): (R0,), (0, 1): (R0, Bv0), (0, 2): (Bv0,), (0, 3): (Bv0, R01),
        (1, 0): (R0, Bh0), (1, 1): (Bh0, Bv0), (1, 2): (Bv0, J), (1, 3): (Bv0, Bh1),
        (2, 0): (Bh0,), (2, 1): (Bh0, J), (2, 2): (J,), (2, 3): (J, Bh1),
        (3, 0): (Bh0, R10), (3, 1): (Bh0, Bv1), (3, 2): (J, Bv1), (3, 3): (Bv1, Bh1),
    }[(fx, fy)]


class Qpel(Component):
    """One row of four luma predictions (DEC-MC-001) from six rows of nine
    reference samples: w holds rows j = 0..5, columns c = 0..8 (sample (c, j)
    in bits 8(9j + c) ..), which are R(c - 2, j - 2) of the row's first sample;
    fx and fy the vector's fractions."""

    def __init__(self):
        self.io = IORecord(
            w=Input(UInt(6 * 9 * 8)), fx=Input(UInt(2)), fy=Input(UInt(2)),
            pred=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        s = [[io.w[8 * (9 * j + c):8 * (9 * j + c) + 8] for c in range(9)] for j in range(6)]
        W1, W2 = 16, 21
        # b1 of each row j at each of the four columns, 16-bit two's complement
        b1 = [[tap([_zx(s[j][x + t], W1) for t in range(6)], W1) for x in range(4)] for j in range(6)]
        # Bv at columns 0..4 (the fifth for fx = 3)
        hv = [tap([_zx(s[j][x + 2], W1) for j in range(6)], W1) for x in range(5)]
        rnd5 = lambda v: _clip1(((v + 16)[0:W1])[5:W1], W1 - 5)
        idx = cat(io.fx, io.fy)                       # fx | fy << 2
        out = []
        for x in range(4):
            val = {
                ("R", 0, 0): s[2][x + 2], ("R", 1, 0): s[2][x + 3], ("R", 0, 1): s[3][x + 2],
                ("Bh", 0, 0): rnd5(b1[2][x]), ("Bh", 0, 1): rnd5(b1[3][x]),
                ("Bv", 0, 0): rnd5(hv[x]), ("Bv", 1, 0): rnd5(hv[x + 1]),
                ("J", 0, 0): _clip1(((tap([_sx(b1[j][x], W1, W2) for j in range(6)], W2) + 512)[0:W2])[10:W2],
                                    W2 - 10),
            }
            items = []
            for k in range(16):
                t = qpel_term(k & 3, k >> 2)
                items.append(val[t[0]] if len(t) == 1 else avg(val[t[0]], val[t[1]]))
            out.append(pick(idx, items, 8))
        io.pred <<= cat(*out)


# ------------------------------------------------------------------ chroma: a 2x2 piece

def _mul3(v, f, w):
    """v x f mod 2^w, v a w-bit two's complement value, f a 3-bit unsigned one."""
    out = _U(0, w)
    for b in range(3):
        out = (out + mux(f[b], (v << b)[0:w], _U(0, w)))[0:w]
    return out


class Epel(Component):
    """A 2x2 piece of one chroma component (DEC-MC-001) from its 3 x 3
    reference samples (sample (i, j) in bits 8(3j + i) ..) and the vector's
    eighth-sample fractions: the four samples (0, 0), (1, 0), (0, 1), (1, 1)."""

    def __init__(self):
        self.io = IORecord(
            w=Input(UInt(72)), fx=Input(UInt(3)), fy=Input(UInt(3)),
            pred=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        W = 17
        s = [[_zx(io.w[8 * (3 * j + i):8 * (3 * j + i) + 8], W) for i in range(3)] for j in range(3)]
        # horizontal: (8 - fx) A + fx B = 8A + fx (B - A); vertical the same in fy
        h = [[((s[j][i] << 3)[0:W] + _mul3((s[j][i + 1] - s[j][i])[0:W], io.fx, W))[0:W]
              for i in range(2)] for j in range(3)]
        out = []
        for j in range(2):
            for i in range(2):
                v = ((h[j][i] << 3)[0:W] + _mul3((h[j + 1][i] - h[j][i])[0:W], io.fy, W))[0:W]
                out.append(((v + 32)[0:W])[6:14])
        io.pred <<= cat(*out)


# ------------------------------------------------------------------ the unit

class Inter(Component):
    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_a=Input(UInt(22)), t_b=Input(UInt(29)),
            h_sps=Input(UInt(width(SPS_WORD))), restart=Input(Bool()),
            m_valid=Output(Bool()), m_ready=Input(Bool()), m_addr=Output(UInt(22)),
            q_valid=Input(Bool()), q_data=Input(UInt(64)),
            o_valid=Output(Bool()), o_ready=Input(Bool()), o_s=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        F = lambda name: Register(Bool(), init=0, name=name)

        # ------------------------------------------------ the macroblock's vectors
        cov = [F(f"inter_cov{k}") for k in range(16)]
        tmx = [R(14, f"inter_mvx{k}") for k in range(16)]
        tmy = [R(12, f"inter_mvy{k}") for k in range(16)]
        tst = [R(3, f"inter_st{k}") for k in range(16)]
        tbx, tby = R(7, "inter_mbx"), R(7, "inter_mby")
        twm, thm = R(7, "inter_wm1"), R(7, "inter_hm1")

        # ---------------------------------------------------------- the issue side
        ist = R(2, "inter_issue")
        nj = R(5, "inter_job")                        # the next job to start: 0..15 luma, 16..31 chroma
        islot = F("inter_islot")
        irow = R(4, "inter_irow")
        iw = F("inter_iword")
        i_st = R(3, "inter_istore")
        i_ch = F("inter_ichroma")
        i_y = R(14, "inter_iy")                       # the first row read, before clipping
        i_ymax = R(11, "inter_iymax")
        i_w0 = R(8, "inter_iw0")
        i_n2 = F("inter_in2")
        i_r = R(4, "inter_irows")

        # ------------------------------------------------------------- the windows
        sst = [R(2, f"inter_win{s}") for s in range(2)]
        s_ch = [F(f"inter_win{s}_chroma") for s in range(2)]
        s_k = [R(4, f"inter_win{s}_blk") for s in range(2)]
        s_fx = [R(3, f"inter_win{s}_fx") for s in range(2)]
        s_fy = [R(3, f"inter_win{s}_fy") for s in range(2)]
        s_n2 = [F(f"inter_win{s}_n2") for s in range(2)]
        s_r = [R(4, f"inter_win{s}_rows") for s in range(2)]
        s_ro = [R(2, f"inter_win{s}_row0") for s in range(2)]
        s_off = [[R(4, f"inter_win{s}_off{c}") for c in range(9)] for s in range(2)]
        win = [[[R(8, f"inter_w{s}_{j}_{c}") for c in range(9)] for j in range(9)] for s in range(2)]

        # ---------------------------------------------------------- the responses
        rs = F("inter_rslot")
        rrow = R(4, "inter_rrow")
        rw = F("inter_rword")
        hold = R(64, "inter_hold")
        out_n = R(6, "inter_outstanding")
        disc = R(6, "inter_discard")

        # ------------------------------------------------------------ the sending
        cst = R(2, "inter_send")
        cs = F("inter_cslot")
        crow = R(2, "inter_crow")
        ccnt = R(4, "inter_ccnt")
        cblk = R(2, "inter_cblk")
        cb = [R(8, f"inter_cb{i}") for i in range(16)]          # row r, column c at 4r + c
        cr = [R(8, f"inter_cr{i}") for i in range(64)]          # block b at 16b + 4r + c

        # ================================================ the tokens: a partition
        ta, tb = io.t_a, io.t_b
        all_cov = cov[0]
        for k in range(1, 16):
            all_cov = all_cov & cov[k]
        io.t_ready <<= ~all_cov
        take = io.t_valid & ~all_cov
        px, py = _zx(ta[0:2], 3), _zx(ta[2:4], 3)
        px1 = (px + _zx(ta[4:6], 3))[0:3]
        py1 = (py + _zx(ta[6:8], 3))[0:3]
        with if_(take):
            tbx <<= ta[8:15]
            tby <<= ta[15:22]
            twm <<= field(io.h_sps, SPS_WORD, "wm1")
            thm <<= field(io.h_sps, SPS_WORD, "hm1")
            for k, (bx, by) in enumerate(LUMA4):
                covers = (px <= bx) & (_U(bx, 3) <= px1) & (py <= by) & (_U(by, 3) <= py1)
                with if_(covers):          # not `inside`: a SystemVerilog keyword
                    cov[k] <<= _B(1)
                    tmx[k] <<= tb[0:14]
                    tmy[k] <<= tb[14:26]
                    tst[k] <<= tb[26:29]

        # ================================================ a job's window, at its start
        k = nj[0:4]
        ch = nj[4]
        mx = pick(k, tmx, 14)
        my = pick(k, tmy, 12)
        bx = pick(k, [_U(x, 2) for x, _ in LUMA4], 2)
        by = pick(k, [_U(y, 2) for _, y in LUMA4], 2)
        W = 14
        # luma: X = 16 mbx + 4 bx + (mvx >> 2); chroma: 8 mbx + 2 bx + (mvx >> 3)
        xl = (_zx(cat(_U(0, 2), bx, tbx), W) + _sx(mx[2:14], 12, W))[0:W]
        yl = (_zx(cat(_U(0, 2), by, tby), W) + _sx(my[2:12], 10, W))[0:W]
        xc = (_zx(cat(_U(0, 1), bx, tbx), W) + _sx(mx[3:14], 11, W))[0:W]
        yc = (_zx(cat(_U(0, 1), by, tby), W) + _sx(my[3:12], 9, W))[0:W]
        fx = mux(ch, mx[0:3], _zx(mx[0:2], 3))
        fy = mux(ch, my[0:3], _zx(my[0:2], 3))
        fxn, fyn = fx != 0, fy != 0
        # the window's origin: column c, row j of it are X0 + c, Y0 + j
        x0 = mux(ch, xc, (xl - 2)[0:W])
        y0 = mux(ch, yc, (yl - 2)[0:W])
        xmax = mux(ch, cat(_U(7, 3), twm, _U(0, 1)), cat(_U(15, 4), twm))      # 8W - 1, 16W - 1
        ymax = mux(ch, cat(_U(7, 3), thm, _U(0, 1)), cat(_U(15, 4), thm))
        cfirst = mux(ch, _U(0, 4), mux(fxn, _U(0, 4), _U(2, 4)))
        clast = mux(ch, mux(fxn, _U(2, 4), _U(1, 4)), mux(fxn, _U(8, 4), _U(5, 4)))
        rfirst = mux(ch, _U(0, 2), mux(fyn, _U(0, 2), _U(2, 2)))
        nrows = mux(ch, mux(fyn, _U(3, 4), _U(2, 4)), mux(fyn, _U(9, 4), _U(4, 4)))
        colx = [_clamp((x0 + c)[0:W], xmax, W) for c in range(9)]               # clipped, 11 bits
        # the byte of column c in a row of the store: luma x, Cb 2x, Cr 2x + 1
        pos = lambda c: mux(ch, (colx[c] << 1)[0:12], _zx(colx[c], 12))
        first = (pick(cfirst, [pos(c) for c in range(9)], 12))[3:12]
        last = (pick(clast, [pos(c) for c in range(9)], 12) + mux(ch, _U(1, 12), _U(0, 12)))[0:12][3:12]
        w0 = first[0:8]
        n2 = last != first
        base = cat(_U(0, 3), first)                   # 8 w0, the row's first byte read
        offs = []
        for c in range(9):
            if c < 3:
                lum = colx[c]
                byte = mux(ch, (colx[c] << 1)[0:12], _zx(lum, 12))
            elif c < 6:
                byte = mux(ch, ((colx[c - 3] << 1)[0:12] + 1)[0:12], _zx(colx[c], 12))
            else:
                byte = _zx(colx[c], 12)
            offs.append((byte - base)[0:4])

        start = (ist == I_IDLE) & (pick(islot, sst, 2) == FREE) & pick(k, cov, 1) & ~io.restart
        with if_(start):
            i_st <<= pick(k, tst, 3)
            i_ch <<= ch
            i_y <<= (y0 + _zx(rfirst, W))[0:W]
            i_ymax <<= ymax
            i_w0 <<= w0
            i_n2 <<= n2
            i_r <<= nrows
            irow <<= _U(0, 4)
            iw <<= _B(0)
            ist <<= _U(I_RUN, 2)
            islot <<= ~islot
            nj <<= (nj + 1)[0:5]
            for s in range(2):
                with if_(islot == s):
                    sst[s] <<= _U(FILL, 2)
                    s_ch[s] <<= ch
                    s_k[s] <<= k
                    s_fx[s] <<= fx
                    s_fy[s] <<= fy
                    s_n2[s] <<= n2
                    s_r[s] <<= nrows
                    s_ro[s] <<= rfirst
                    for c in range(9):
                        s_off[s][c] <<= offs[c]
            with if_(nj == 31):
                for kk in range(16):                  # the vectors are all in the windows' jobs now
                    cov[kk] <<= _B(0)

        # ================================================ the requests
        yrow = _clamp((i_y + _zx(irow, W))[0:W], i_ymax, W)
        word = (i_w0 + _zx(iw, 8))[0:8]
        lo = (mux(i_ch, _U(CHROMA_BASE, 19), _U(0, 19)) + _zx(cat(word, yrow), 19))[0:19]
        io.m_addr <<= cat(lo, i_st)
        offering = (ist == I_RUN) | (ist == I_LAST)
        io.m_valid <<= offering
        req = offering & io.m_ready
        with if_(req & (ist == I_RUN)):
            with if_(i_n2 & ~iw):
                iw <<= _B(1)
            with if_(~(i_n2 & ~iw)):
                iw <<= _B(0)
                irow <<= (irow + 1)[0:4]
                with if_(irow == (i_r - 1)[0:4]):
                    ist <<= _U(I_IDLE, 2)
        with if_(req & (ist == I_LAST)):
            ist <<= _U(I_IDLE, 2)

        # ================================================ the responses
        rsp = io.q_valid
        keep = rsp & (disc == 0)
        drop = rsp & (disc != 0)
        rn2 = pick(rs, s_n2, 1)
        first_half = keep & rn2 & ~rw
        row_in = keep & ~(rn2 & ~rw)
        bytes16 = mux(rn2, cat(hold, io.q_data), cat(io.q_data, io.q_data))
        bs = [bytes16[8 * i:8 * i + 8] for i in range(16)]
        with if_(first_half):
            hold <<= io.q_data
            rw <<= _B(1)
        with if_(row_in):
            rw <<= _B(0)
            rrow <<= (rrow + 1)[0:4]
            for s in range(2):
                with if_(rs == s):
                    wrow = (rrow + _zx(s_ro[s], 4))[0:4]
                    smp = [pick(s_off[s][c], bs, 8) for c in range(9)]
                    for j in range(9):
                        with if_(wrow == j):
                            for c in range(9):
                                win[s][j][c] <<= smp[c]
                    with if_(rrow == (s_r[s] - 1)[0:4]):
                        sst[s] <<= _U(FULL, 2)
            with if_(rrow == (pick(rs, s_r, 4) - 1)[0:4]):
                rrow <<= _U(0, 4)
                rs <<= ~rs
        out_next = (out_n + _zx(req, 6) - _zx(rsp, 6))[0:6]
        out_n <<= out_next
        with if_(drop & ~(req & (ist == I_LAST))):
            disc <<= (disc - 1)[0:6]
        with if_(~drop & req & (ist == I_LAST)):
            disc <<= (disc + 1)[0:6]

        # ================================================ what goes out
        full = pick(cs, sst, 2) == FULL
        cch = pick(cs, s_ch, 1)
        ck = pick(cs, s_k, 4)
        # luma: rows crow .. crow + 5 of the window
        rows6 = []
        for j in range(6):
            per_slot = [pick(crow, [cat(*win[s][r + j]) for r in range(4)], 72) for s in range(2)]
            rows6.append(mux(cs, per_slot[1], per_slot[0]))
        qp = block(Qpel, "h264_qpel")
        # chroma: rows 0..2 of the window, Cb in columns 0..2, Cr in 3..5
        ew = [mux(cs, cat(*win[1][j]), cat(*win[0][j])) for j in range(3)]
        e_cb = block(Epel, "h264_epel")
        e_cr = block(Epel, "h264_epel")
        for e, c0 in ((e_cb, 0), (e_cr, 3)):
            e.io.w <<= cat(*[ew[j][8 * (c0 + i):8 * (c0 + i) + 8] for j in range(3) for i in range(3)])
            e.io.fx <<= pick(cs, s_fx, 3)
            e.io.fy <<= pick(cs, s_fy, 3)

        at_job, at_cb, at_cr = cst == C_JOB, cst == C_CB, cst == C_CR
        luma_out = at_job & full & ~cch
        chroma_in = at_job & full & cch
        cb_row = pick(ccnt[0:2], [cat(*cb[4 * r:4 * r + 4]) for r in range(4)], 32)
        cr_row = pick(ccnt, [cat(*cr[4 * i:4 * i + 4]) for i in range(16)], 32)
        # a row goes out through two registers (ARCH-INTER-001, D-0019): what
        # h264_qpel filters is held in one, and its result in a skid buffer behind
        # it, so the filter starts and ends at a register and recon's ready comes
        # back from one
        row_valid = luma_out | at_cb | at_cr
        out = Skid("inter_out", [32])
        q_ready, q_valid, (q_w, q_fx, q_fy, q_cb, q_cr, q_cbrow, q_crrow) = pipe(
            "inter_qin", row_valid,
            [cat(*rows6), pick(cs, s_fx, 3)[0:2], pick(cs, s_fy, 3)[0:2], at_cb, at_cr, cb_row, cr_row],
            [432, 2, 2, 1, 1, 32, 32], out.in_ready, io.restart)
        qp.io.w <<= q_w
        qp.io.fx <<= q_fx
        qp.io.fy <<= q_fy
        row = mux(q_cb, q_cbrow, mux(q_cr, q_crrow, qp.io.pred))
        o_valid, (o_s,) = out.connect(q_valid, [row], io.o_ready, io.restart)
        io.o_valid <<= o_valid
        io.o_s <<= o_s
        go = q_ready & row_valid

        def free_slot():
            nonlocal cs
            for s in range(2):
                with if_(cs == s):
                    sst[s] <<= _U(FREE, 2)
            cs <<= ~cs

        with if_(go & luma_out):
            crow <<= (crow + 1)[0:2]
            with if_(crow == 3):
                free_slot()
        with if_(chroma_in):
            p = ck[0:2]
            b = ck[2:4]
            pc, pr = e_cb.io.pred, e_cr.io.pred
            for q in range(4):
                for jj in range(2):
                    for ii in range(2):
                        r, c = 2 * (q >> 1) + jj, 2 * (q & 1) + ii
                        n = 2 * jj + ii
                        with if_(p == q):
                            cb[4 * r + c] <<= pc[8 * n:8 * n + 8]
                            for bb in range(4):
                                with if_(b == bb):
                                    cr[16 * bb + 4 * r + c] <<= pr[8 * n:8 * n + 8]
            free_slot()
            with if_(p == 3):
                cblk <<= b
                ccnt <<= _U(0, 4)
                cst <<= _U(C_CB, 2)
        with if_(go & at_cb):
            ccnt <<= (ccnt + 1)[0:4]
            with if_(ccnt == 3):
                ccnt <<= _U(0, 4)
                with if_(cblk == 3):
                    cst <<= _U(C_CR, 2)
                with if_(cblk != 3):
                    cst <<= _U(C_JOB, 2)
        with if_(go & at_cr):
            ccnt <<= (ccnt + 1)[0:4]
            with if_(ccnt == 15):
                cst <<= _U(C_JOB, 2)

        # ================================================ a restart drops the macroblock
        with if_(io.restart):
            for kk in range(16):
                cov[kk] <<= _B(0)
            nj <<= _U(0, 5)
            islot <<= _B(0)
            # a request offered and not taken stays on the port until it is
            ist <<= mux(offering & ~io.m_ready, _U(I_LAST, 2), _U(I_IDLE, 2))
            for s in range(2):
                sst[s] <<= _U(FREE, 2)
            rs <<= _B(0)
            rrow <<= _U(0, 4)
            rw <<= _B(0)
            # every read outstanding after this cycle is discarded when it returns
            disc <<= out_next
            cst <<= _U(C_JOB, 2)
            cs <<= _B(0)
            crow <<= _U(0, 2)
            ccnt <<= _U(0, 4)
