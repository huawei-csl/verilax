"""The deblocking unit `dbf` (ARCH-DBF-001, ARCH-DBF-002), in Spire HDL.

It takes ctx's tokens for it (`t_*`: BLK, each 4x4 block's vector, store,
TotalCoeff > 0 and intra, for the macroblock and for the bottom row above and
the right column to the left; then MB, the macroblock's place, qP and its
neighbours', and the slice's filter fields; ctx.py has the layouts) and
recon's rows (`r_*`: a row of four samples a beat, placed by its block and
row, 96 a macroblock), filters the macroblock's edges (DEC-DBF-001) and
writes the picture to its store (ARCH-FS-001) on its own write port (`w_*`,
one 64-bit word a request, held until taken) as each sample becomes final:

    the macroblock     in flip-flops, 16 x 16 luma and 8 x 8 of each chroma
                       component; the macroblock to its left kept whole in
                       the same layout until its rows are written
    above              the macroblock above's luma rows 12..15 and chroma rows
                       6..7, read from lb_dbf (ARCH-MEM-002) when the macroblock
                       is in
    the edges          each a pass over its 16 (8) lines, one line a cycle:
                       the array rotates by a row (vertical edges) or a column
                       (horizontal edges) a cycle, the line at its head going
                       through the edge filter and into its tail, so the filter
                       reads and writes fixed places and a pass leaves the
                       array as it found it; the left macroblock's last four
                       (two) columns rotate with edge 0's rows, above's rows
                       with edge 0's columns
    the filters        one h264_dbfl for a luma line, two h264_dbfc for a Cb
                       and a Cr line at once; bS for each line from the BLK
                       tokens (DEC-BS-001); alpha, beta and tC0's row
                       (DEC-DBT-001) in a cycle before each edge
    the writes         above's rows 13..15 and chroma row 7, then the left
                       macroblock's rows 0..12 and chroma rows 0..6 (all of
                       them in the frame's last row) and its rows 12..15 and
                       chroma rows 6..7 into lb_dbf (but in the last row);
                       the macroblock becomes the left one, and at the end of
                       a row it is written at once, as a left one is

`store` is the picture's store, an input held by dpb, read with each MB
token. `done` pulses in the cycle the memory takes the picture's last write.
`restart` (a refusal anywhere) drops the macroblock it holds and the one to
the left; a write offered and not yet taken stays on the port, unchanged,
until it is.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux
from spire.primitives.primitive_ram import RamPrimitive

from ctx import O_MB
from spire_hier import block
from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

ALPHA, BETA, TC0 = ndf.deblocking()
QPC = ndf.qpc()
_POS = ndf.block_positions()
LUMA4 = [(x // 4, y // 4) for x, y in _POS["luma"]]          # luma4x4BlkIdx -> 4x4 units
AT = {xy: k for k, xy in enumerate(LUMA4)}
CHROMA4 = [(x // 4, y // 4) for x, y in _POS["chroma"]]      # chroma4x4BlkIdx -> 4x4 units

LOAD, RD, RDW, TH, FILT, OA, OLB, OL, COPY = range(9)
NAMES = "LOAD RD RDW TH FILT OA OLB OL COPY".split()

LB_WIDTH = 768                                   # luma rows 12..15, Cb and Cr rows 6..7
LB_DEPTH = 128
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


def _absd(a, b):
    """|a - b| of two 8-bit samples."""
    return mux(a > b, (a - b)[0:8], (b - a)[0:8])


def _clip1(v, w):
    """Clip1 of a w-bit two's complement value: 8 bits."""
    return mux(v[w - 1], _U(0, 8), mux(v[8:w - 1] != 0, _U(255, 8), v[0:8]))


def _clip_tc(d, tc, w):
    """min(tc, max(-tc, d)), d a w-bit two's complement value, tc unsigned
    (5 bits): w bits."""
    t = _zx(tc, w)
    nt = (_U(0, w) - t)[0:w]
    m = _U(1 << (w - 1), w)
    gt = (d ^ m) > (t ^ m)
    lt = (d ^ m) < (nt ^ m)
    return mux(gt, t, mux(lt, nt, d))


W = 12                                           # two's complement width of the filters' sums


def _delta(p1, p0, q0, q1, tc):
    """DEC-DBFL-001's delta for bS < 4: W bits."""
    z = lambda v: _zx(v, W)
    v = ((((z(q0) - z(p0))[0:W] << 2)[0:W] + (z(p1) - z(q1))[0:W])[0:W] + 4)[0:W]
    return _clip_tc(_sx(v[3:W], W - 3, W), tc, W)


class EdgeLuma(Component):
    """One line of a luma edge (DEC-DBFL-001): p3..q3 in `s` (sample i in bits
    8i ..), its bS, alpha, beta and the tC0 its bS reads; the line out, each
    sample its new value or its old one."""

    def __init__(self):
        self.io = IORecord(
            s=Input(UInt(64)), bs=Input(UInt(3)), alpha=Input(UInt(8)), beta=Input(UInt(5)),
            tc0=Input(UInt(5)), o=Output(UInt(64)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        p3, p2, p1, p0, q0, q1, q2, q3 = (io.s[8 * i:8 * i + 8] for i in range(8))
        beta = _zx(io.beta, 8)
        d0 = _absd(p0, q0)
        on = (io.bs != 0) & (d0 < io.alpha) & (_absd(p1, p0) < beta) & (_absd(q1, q0) < beta)
        ap = _absd(p2, p0) < beta
        aq = _absd(q2, q0) < beta
        z = lambda v: _zx(v, W)
        # bS < 4
        one = lambda b: mux(b, _U(1, 5), _U(0, 5))
        tc = (_zx(io.tc0, 5) + one(ap) + one(aq))[0:5]
        dl = _delta(p1, p0, q0, q1, tc)
        n_p0 = _clip1((z(p0) + dl)[0:W], W)
        n_q0 = _clip1((z(q0) - dl)[0:W], W)
        avg = ((z(p0) + z(q0) + 1)[0:W])[1:W]                       # (p0 + q0 + 1) >> 1
        avg = _zx(avg, W)

        def side(x2, x1):
            v = ((z(x2) + avg)[0:W] - (z(x1) << 1)[0:W])[0:W]
            v = _clip_tc(_sx(v[1:W], W - 1, W), io.tc0, W)
            return ((z(x1) + v)[0:W])[0:8]

        n_p1 = mux(ap, side(p2, p1), p1)
        n_q1 = mux(aq, side(q2, q1), q1)
        # bS = 4
        small = d0 < ((io.alpha >> 2)[0:8] + 2)[0:8]

        def strong(x3, x2, x1, x0, y0, y1):
            s0 = ((z(x2) + (z(x1) << 1)[0:W] + (z(x0) << 1)[0:W] + (z(y0) << 1)[0:W] + z(y1) + 4)[0:W])[3:11]
            s1 = ((z(x2) + z(x1) + z(x0) + z(y0) + 2)[0:W])[2:10]
            s2 = (((z(x3) << 1)[0:W] + (z(x2) << 1)[0:W] + z(x2) + z(x1) + z(x0) + z(y0) + 4)[0:W])[3:11]
            return s0, s1, s2

        def weak(x1, x0, y1):
            return (((z(x1) << 1)[0:W] + z(x0) + z(y1) + 2)[0:W])[2:10]

        sp0, sp1, sp2 = strong(p3, p2, p1, p0, q0, q1)
        sq0, sq1, sq2 = strong(q3, q2, q1, q0, p0, p1)
        st_p = ap & small
        st_q = aq & small
        f4_p0 = mux(st_p, sp0, weak(p1, p0, q1))
        f4_p1 = mux(st_p, sp1, p1)
        f4_p2 = mux(st_p, sp2, p2)
        f4_q0 = mux(st_q, sq0, weak(q1, q0, p1))
        f4_q1 = mux(st_q, sq1, q1)
        f4_q2 = mux(st_q, sq2, q2)
        four = io.bs == 4
        o_p2 = mux(on & four, f4_p2, p2)
        o_p1 = mux(on, mux(four, f4_p1, n_p1), p1)
        o_p0 = mux(on, mux(four, f4_p0, n_p0), p0)
        o_q0 = mux(on, mux(four, f4_q0, n_q0), q0)
        o_q1 = mux(on, mux(four, f4_q1, n_q1), q1)
        o_q2 = mux(on & four, f4_q2, q2)
        io.o <<= cat(p3, o_p2, o_p1, o_p0, o_q0, o_q1, o_q2, q3)


class EdgeChroma(Component):
    """One line of a chroma edge (DEC-DBFL-001): p1, p0, q0, q1 in `s`, its bS,
    alpha, beta and tC0; p0 and q0 out, new or old."""

    def __init__(self):
        self.io = IORecord(
            s=Input(UInt(32)), bs=Input(UInt(3)), alpha=Input(UInt(8)), beta=Input(UInt(5)),
            tc0=Input(UInt(5)), o=Output(UInt(16)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        p1, p0, q0, q1 = (io.s[8 * i:8 * i + 8] for i in range(4))
        beta = _zx(io.beta, 8)
        on = ((io.bs != 0) & (_absd(p0, q0) < io.alpha) & (_absd(p1, p0) < beta)
              & (_absd(q1, q0) < beta))
        z = lambda v: _zx(v, W)
        dl = _delta(p1, p0, q0, q1, (_zx(io.tc0, 5) + 1)[0:5])
        n_p0 = _clip1((z(p0) + dl)[0:W], W)
        n_q0 = _clip1((z(q0) - dl)[0:W], W)
        w_p0 = (((z(p1) << 1)[0:W] + z(p0) + z(q1) + 2)[0:W])[2:10]
        w_q0 = (((z(q1) << 1)[0:W] + z(q0) + z(p1) + 2)[0:W])[2:10]
        four = io.bs == 4
        io.o <<= cat(mux(on, mux(four, w_p0, n_p0), p0), mux(on, mux(four, w_q0, n_q0), q0))


class Dbf(Component):
    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_kind=Input(UInt(2)),
            t_a=Input(UInt(22)), t_b=Input(UInt(32)),
            r_valid=Input(Bool()), r_ready=Output(Bool()), r_blk=Input(UInt(5)),
            r_row=Input(UInt(2)), r_s=Input(UInt(32)),
            store=Input(UInt(3)), restart=Input(Bool()),
            w_valid=Output(Bool()), w_ready=Input(Bool()), w_addr=Output(UInt(22)),
            w_data=Output(UInt(64)), done=Output(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        F = lambda name: Register(Bool(), init=0, name=name)
        state = R(4, "dbf_state")
        nrows = R(7, "dbf_rows")
        got_mb = F("dbf_got_mb")
        # the macroblock's token fields
        mbx, mby = R(7, "dbf_mbx"), R(7, "dbf_mby")
        lastc, lastr = F("dbf_last_col"), F("dbf_last_row")
        fl, ft, fi = F("dbf_f_left"), F("dbf_f_top"), F("dbf_f_mb")
        qp, aqp, lqp = R(6, "dbf_qp"), R(6, "dbf_qp_above"), R(6, "dbf_qp_left")
        aoff, boff, cqo = R(4, "dbf_aoff"), R(4, "dbf_boff"), R(5, "dbf_cqo")
        st = R(3, "dbf_store")
        blk = [R(31, f"dbf_blk{k}") for k in range(24)]
        # the left macroblock's place
        lx, lst = R(7, "dbf_left_x"), R(3, "dbf_left_store")
        flush = F("dbf_flush")                     # writing the macroblock itself, at a row's end
        # the passes
        pas = R(2, "dbf_pass")                     # 0 luma V, 1 luma H, 2 chroma V, 3 chroma H
        edge = R(2, "dbf_edge")
        line = R(4, "dbf_line")
        alpha, beta = R(8, "dbf_alpha"), R(5, "dbf_beta")
        tcs = [R(5, f"dbf_tc0_{i}") for i in range(3)]
        # the writes
        j = R(6, "dbf_word")
        w_valid = F("dbf_w_valid")
        w_addr, w_data = R(22, "dbf_w_addr"), R(64, "dbf_w_data")
        w_last = F("dbf_w_last")
        # the samples
        Y = [[R(8, f"dbf_y{r}_{c}") for c in range(16)] for r in range(16)]
        LY = [[R(8, f"dbf_ly{r}_{c}") for c in range(16)] for r in range(16)]
        AY = [[R(8, f"dbf_ay{r}_{c}") for c in range(16)] for r in range(4)]
        C = [[[R(8, f"dbf_c{p}_{r}_{c}") for c in range(8)] for r in range(8)] for p in range(2)]
        LC = [[[R(8, f"dbf_lc{p}_{r}_{c}") for c in range(8)] for r in range(8)] for p in range(2)]
        AC = [[[R(8, f"dbf_ac{p}_{r}_{c}") for c in range(8)] for r in range(2)] for p in range(2)]

        at = {s: state == s for s in range(9)}

        # ------------------------------------------------------------- taking a macroblock
        io.t_ready <<= at[LOAD] & ~got_mb
        io.r_ready <<= at[LOAD] & (nrows < 96)
        t_go = io.t_valid & at[LOAD] & ~got_mb
        r_go = io.r_valid & at[LOAD] & (nrows < 96)
        is_mb = io.t_kind == O_MB
        loaded = got_mb & (nrows == 96)
        rs = [io.r_s[8 * i:8 * i + 8] for i in range(4)]

        # ------------------------------------------------------------------ lb_dbf
        mem = RamPrimitive(UInt(LB_WIDTH), depth=LB_DEPTH, num_read_ports=1, num_write_ports=1,
                           registered_read=True, name="lb_dbf")
        mem.io.r0_addr <<= mbx
        mem.io.r0_en <<= at[RD]
        dout = mem.io.r0_data
        lb_bytes = ([LY[12 + r][c] for r in range(4) for c in range(16)]
                    + [LC[p][6 + r][c] for p in range(2) for r in range(2) for c in range(8)])
        mem.io.w0_addr <<= lx
        mem.io.w0_data <<= cat(*lb_bytes)
        mem.io.w0_en <<= at[OLB] & ~lastr & (flush | (mbx != 0))
        dbyte = lambda i: dout[8 * i:8 * i + 8]

        # ------------------------------------------------------------- bS (DEC-BS-001)
        luma = ~pas[1]
        vert = ~pas[0]
        le = mux(luma, edge, (edge << 1)[0:2])     # the luma edge a chroma edge reads
        lg = mux(luma, line[2:4], line[1:3])       # the luma line's group of four
        q_items, p_items = [], []
        for v in (0, 1):                           # index vert << 4 | le << 2 | lg
            for e in range(4):
                for g in range(4):
                    if v:
                        q = AT[(e, g)]
                        p = 20 + g if e == 0 else AT[(e - 1, g)]
                    else:
                        q = AT[(g, e)]
                        p = 16 + g if e == 0 else AT[(g, e - 1)]
                    q_items.append(_U(q, 5))
                    p_items.append(_U(p, 5))
        sel = cat(lg, le, vert)
        qi = pick(sel, q_items, 5)
        pi = pick(sel, p_items, 5)
        bq = pick(qi, blk, 31)
        bp = pick(pi, blk, 31)

        def mv_far(a, b, w):
            d = (_sx(a, w, w + 1) - _sx(b, w, w + 1))[0:w + 1]
            near = (d < 4) | (d > ((1 << (w + 1)) - 4))
            return ~near

        intra_e = bq[30] | bp[30]
        nz = bq[29] | bp[29]
        other = (bq[26:29] != bp[26:29]) | mv_far(bq[0:14], bp[0:14], 14) | mv_far(bq[14:26], bp[14:26], 12)
        bs = mux(intra_e, mux(le == 0, _U(4, 3), _U(3, 3)),
                 mux(nz, _U(2, 3), mux(other, _U(1, 3), _U(0, 3))))
        tc0 = pick((bs - 1)[0:2], tcs, 5)

        # ------------------------------------------------- thresholds (DEC-DBT-001), at TH
        qpp_l = mux(edge == 0, mux(vert, lqp, aqp), qp)

        def qpc(x):
            v = (_zx(x, 7) + _sx(cqo, 5, 7))[0:7]
            v = mux(v[6], _U(0, 6), mux(v[0:6] > 51, _U(51, 6), v[0:6]))
            return pick(v, [_U(q, 6) for q in QPC], 6)

        qpp = mux(luma, qpp_l, qpc(qpp_l))
        qpq = mux(luma, qp, qpc(qp))
        qpav = ((_zx(qpp, 7) + _zx(qpq, 7) + 1)[0:7])[1:7]

        def index(off):
            v = (_zx(qpav, 8) + (_sx(off, 4, 8) << 1)[0:8])[0:8]
            return mux(v[7], _U(0, 6), mux(v[0:7] > 51, _U(51, 6), v[0:6]))

        ia, ib = index(aoff), index(boff)

        # ------------------------------------------------------------------ the filters
        el = block(EdgeLuma, "h264_dbfl")
        ec = [block(EdgeChroma, "h264_dbfc") for _ in range(2)]
        e0 = edge == 0
        # luma: the line at the head, p3 .. q3
        lv = []
        for i in range(8):
            items = [LY[0][12 + i] if i < 4 else Y[0][i - 4]] + [Y[0][4 * e - 4 + i] for e in (1, 2, 3)]
            lv.append(pick(edge, items, 8))
        lh = []
        for i in range(8):
            items = [AY[i][0] if i < 4 else Y[i - 4][0]] + [Y[4 * e - 4 + i][0] for e in (1, 2, 3)]
            lh.append(pick(edge, items, 8))
        lin = [mux(vert, lv[i], lh[i]) for i in range(8)]
        el.io.s <<= cat(*lin)
        for x in (el, *ec):
            x.io.bs <<= bs
            x.io.alpha <<= alpha
            x.io.beta <<= beta
        el.io.tc0 <<= tc0
        lo = [el.io.o[8 * i:8 * i + 8] for i in range(8)]
        cos = []
        for p in range(2):
            cv = [mux(e0, LC[p][0][6], C[p][0][2]), mux(e0, LC[p][0][7], C[p][0][3]),
                  mux(e0, C[p][0][0], C[p][0][4]), mux(e0, C[p][0][1], C[p][0][5])]
            ch = [mux(e0, AC[p][0][0], C[p][2][0]), mux(e0, AC[p][1][0], C[p][3][0]),
                  mux(e0, C[p][0][0], C[p][4][0]), mux(e0, C[p][1][0], C[p][5][0])]
            ec[p].io.s <<= cat(*(mux(vert, cv[i], ch[i]) for i in range(4)))
            ec[p].io.tc0 <<= tc0
            cos.append((ec[p].io.o[0:8], ec[p].io.o[8:16]))

        # ------------------------------------------------------------------ the passes
        n_lines = mux(luma, _U(15, 4), _U(7, 4))
        n_edges = mux(luma, _U(3, 2), _U(1, 2))
        first_edge = lambda v: mux(mux(v, fl, ft), _U(0, 2), _U(1, 2))
        op = at[FILT]
        end_line = line == n_lines
        end_edge = end_line & (edge == n_edges)
        nxt_pass = (pas + 1)[0:2]

        # ------------------------------------------------------------------ the writes
        # above: rows 13..15 and chroma row 7 of the macroblock (x, y - 1)
        def word_l(row, h):
            return cat(*row[8 * h:8 * h + 8])

        def word_c(cb, cr, h):
            return cat(*(v for i in range(4) for v in (cb[4 * h + i], cr[4 * h + i])))

        a_words = [word_l(AY[1 + (k >> 1)], k & 1) for k in range(6)]
        a_words += [word_c(AC[0][1], AC[1][1], h) for h in range(2)]
        l_words = [word_l(LY[k >> 1], k & 1) for k in range(32)]
        l_words += [word_c(LC[0][k >> 1], LC[1][k >> 1], k & 1) for k in range(16)]
        ly16 = (_zx(mby, 11) << 4)[0:11]           # 16 y
        ly8 = (_zx(mby, 11) << 3)[0:11]            # 8 y

        def addr(s, x, row, h, chroma):
            """The word of (row, half) of the macroblock in column x of store s; row
            an 11-bit two's complement offset from the macroblock's first."""
            base = mux(chroma, _U(CHROMA_BASE, 19), _U(0, 19))
            rows = (mux(chroma, ly8, ly16) + row)[0:11]
            off = ((_zx(rows, 19) << 8)[0:19] + (_zx(x, 19) << 1)[0:19] + _zx(h, 19))[0:19]
            return cat((base + off)[0:19], s)

        # above's rows sit 16 (8) rows up
        a_row = mux(j < 6, (_zx(j >> 1, 11) + 13)[0:11], _U(7, 11))
        a_addr_l = addr(st, mbx, (a_row - 16)[0:11], j[0], _B(0))
        a_addr_c = addr(st, mbx, (a_row - 8)[0:11], j[0], _B(1))
        a_addr = mux(j < 6, a_addr_l, a_addr_c)
        l_chroma = j >= 32
        l_row = mux(l_chroma, _zx((j - 32)[0:6] >> 1, 11), _zx(j >> 1, 11))
        l_addr = addr(lst, lx, l_row, j[0], l_chroma)
        free = ~w_valid | io.w_ready
        a_go = at[OA] & free & (mby != 0)
        l_go = at[OL] & free
        # the left macroblock's next word: rows past 12 (chroma 6) only in the last row
        j1 = (j + 1)[0:6]
        l_next = mux(~lastr & (j == 25), _U(32, 6), j1)
        l_end = mux(lastr, j == 47, j == 45)
        pic_end = flush & lastr & l_end

        io.w_valid <<= w_valid
        io.w_addr <<= w_addr
        io.w_data <<= w_data
        io.done <<= w_valid & io.w_ready & w_last

        # ------------------------------------------------------------------ the updates
        with if_(w_valid & io.w_ready):
            w_valid <<= _B(0)
            w_last <<= _B(0)
        with if_(a_go):
            w_valid <<= _B(1)
            w_addr <<= a_addr
            w_data <<= pick(j[0:3], a_words, 64)
            w_last <<= _B(0)
        with if_(l_go):
            w_valid <<= _B(1)
            w_addr <<= l_addr
            w_data <<= pick(j, l_words, 64)
            w_last <<= pic_end

        with if_(t_go):
            with if_(is_mb):
                got_mb <<= _B(1)
                ta, tb = io.t_a, io.t_b
                mbx <<= ta[0:7]
                mby <<= ta[7:14]
                lastc <<= ta[14]
                lastr <<= ta[15]
                fl <<= ta[16]
                ft <<= ta[17]
                fi <<= ta[18]
                qp <<= tb[0:6]
                aqp <<= tb[6:12]
                lqp <<= tb[12:18]
                aoff <<= tb[18:22]
                boff <<= tb[22:26]
                cqo <<= tb[26:31]
                st <<= io.store
            with if_(~is_mb):
                for k in range(24):
                    with if_(io.t_a[0:5] == k):
                        blk[k] <<= io.t_b[0:31]
        with if_(r_go):
            nrows <<= (nrows + 1)[0:7]
            for b in range(24):
                for row in range(4):
                    with if_((io.r_blk == b) & (io.r_row == row)):
                        if b < 16:
                            bx, by = LUMA4[b]
                            for i in range(4):
                                Y[4 * by + row][4 * bx + i] <<= rs[i]
                        else:
                            p, k = divmod(b - 16, 4)
                            bx, by = CHROMA4[k]
                            for i in range(4):
                                C[p][4 * by + row][4 * bx + i] <<= rs[i]
        with if_(at[LOAD] & loaded):
            state <<= mux(mby != 0, _U(RD, 4), mux(fi, _U(TH, 4), _U(OA, 4)))
            pas <<= _U(0, 2)
            edge <<= first_edge(_B(1))
            line <<= _U(0, 4)
            j <<= _U(0, 6)
        with if_(at[RD]):
            state <<= _U(RDW, 4)
        with if_(at[RDW]):
            for r in range(4):
                for c in range(16):
                    AY[r][c] <<= dbyte(16 * r + c)
            for p in range(2):
                for r in range(2):
                    for c in range(8):
                        AC[p][r][c] <<= dbyte(64 + 16 * p + 8 * r + c)
            state <<= mux(fi, _U(TH, 4), _U(OA, 4))
        with if_(at[TH]):
            alpha <<= pick(ia, [_U(v, 8) for v in ALPHA], 8)
            beta <<= pick(ib, [_U(v, 5) for v in BETA], 5)
            for i in range(3):
                tcs[i] <<= pick(ia, [_U(t[i], 5) for t in TC0], 5)
            state <<= _U(FILT, 4)

        # the rotations, one line a cycle
        with if_(op & luma & vert):
            for r in range(15):
                for c in range(16):
                    Y[r][c] <<= Y[r + 1][c]
            for c in range(16):
                e_q, e_p = c // 4, c // 4 + 1
                Y[15][c] <<= mux(edge == e_q, lo[c % 4 + 4], mux(edge == e_p, lo[c % 4], Y[0][c]))
            with if_(e0):
                for r in range(15):
                    for c in range(12, 16):
                        LY[r][c] <<= LY[r + 1][c]
                for i in range(4):
                    LY[15][12 + i] <<= lo[i]
        with if_(op & luma & ~vert):
            for r in range(16):
                for c in range(15):
                    Y[r][c] <<= Y[r][c + 1]
            for r in range(16):
                e_q, e_p = r // 4, r // 4 + 1
                Y[r][15] <<= mux(edge == e_q, lo[r % 4 + 4], mux(edge == e_p, lo[r % 4], Y[r][0]))
            with if_(e0):
                for r in range(4):
                    for c in range(15):
                        AY[r][c] <<= AY[r][c + 1]
                    AY[r][15] <<= lo[r]
        for p in range(2):
            n_p0, n_q0 = cos[p]
            with if_(op & ~luma & vert):
                for r in range(7):
                    for c in range(8):
                        C[p][r][c] <<= C[p][r + 1][c]
                for c in range(8):
                    v = C[p][0][c]
                    if c == 0:
                        v = mux(e0, n_q0, v)
                    elif c == 3:
                        v = mux(e0, v, n_p0)
                    elif c == 4:
                        v = mux(e0, v, n_q0)
                    C[p][7][c] <<= v
                with if_(e0):
                    for r in range(7):
                        for c in (6, 7):
                            LC[p][r][c] <<= LC[p][r + 1][c]
                    LC[p][7][6] <<= LC[p][0][6]
                    LC[p][7][7] <<= n_p0
            with if_(op & ~luma & ~vert):
                for r in range(8):
                    for c in range(7):
                        C[p][r][c] <<= C[p][r][c + 1]
                for r in range(8):
                    v = C[p][r][0]
                    if r == 0:
                        v = mux(e0, n_q0, v)
                    elif r == 3:
                        v = mux(e0, v, n_p0)
                    elif r == 4:
                        v = mux(e0, v, n_q0)
                    C[p][r][7] <<= v
                with if_(e0):
                    for r in range(2):
                        for c in range(7):
                            AC[p][r][c] <<= AC[p][r][c + 1]
                    AC[p][0][7] <<= AC[p][0][0]
                    AC[p][1][7] <<= n_p0
        with if_(op):
            line <<= (line + 1)[0:4]
            with if_(end_line):
                line <<= _U(0, 4)
                edge <<= (edge + 1)[0:2]
                state <<= _U(TH, 4)
            with if_(end_edge):
                pas <<= nxt_pass
                # the next pass starts at edge 0 if that edge is filtered
                edge <<= first_edge(~nxt_pass[0])
                with if_(pas == 3):
                    state <<= _U(OA, 4)
                    j <<= _U(0, 6)

        # the writes: above's, the left macroblock's (lb_dbf first), the copy
        with if_(at[OA] & (mby == 0)):
            state <<= _U(OLB, 4)
        with if_(a_go & (mby != 0)):
            j <<= j1
            with if_(j == 7):
                j <<= _U(0, 6)
                state <<= _U(OLB, 4)
        has_left = flush | (mbx != 0)
        with if_(at[OLB]):
            state <<= mux(has_left, _U(OL, 4), _U(COPY, 4))
            j <<= _U(0, 6)
        with if_(l_go):
            j <<= l_next
            with if_(l_end):
                state <<= mux(flush, _U(LOAD, 4), _U(COPY, 4))
                j <<= _U(0, 6)
            with if_(l_end & flush):
                flush <<= _B(0)
                nrows <<= _U(0, 7)
                got_mb <<= _B(0)
        with if_(at[COPY]):
            for r in range(16):
                for c in range(16):
                    LY[r][c] <<= Y[r][c]
            for p in range(2):
                for r in range(8):
                    for c in range(8):
                        LC[p][r][c] <<= C[p][r][c]
            lx <<= mbx
            lst <<= st
            with if_(lastc):
                flush <<= _B(1)
                state <<= _U(OLB, 4)
            with if_(~lastc):
                state <<= _U(LOAD, 4)
                nrows <<= _U(0, 7)
                got_mb <<= _B(0)

        with if_(io.restart):
            state <<= _U(LOAD, 4)
            nrows <<= _U(0, 7)
            got_mb <<= _B(0)
            flush <<= _B(0)
