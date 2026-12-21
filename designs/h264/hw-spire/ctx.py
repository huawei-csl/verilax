"""The neighbour-context unit `ctx` (ARCH-CTX-001), in Spire HDL.

It takes h264_sd's token stream (sd.py names the kinds) and keeps, for the
macroblock in progress, the one to its left, the one above, above right and
above left, what later macroblocks read of them: nN (DEC-NC-001), the
Intra_4x4 modes (DEC-I4MODE-001), each 4x4 block's motion vector, reference
index and reference store (DEC-PART-001, DEC-MVP-001, DEC-SKIP-001), whether a
macroblock is intra, Intra_4x4 or I_PCM, and its QPY. From them it

- answers h264_sd's nC requests (`nc_req`, `nc_blk` -> `nc_valid`, `nc`), in
  the cycle asked once the macroblock's neighbours are in;
- derives each Intra_4x4 block's mode, each partition's motion vector and
  P_Skip's, and sends them out (below);
- tells intra what each macroblock is and which neighbours' samples it may
  read (MBINFO below);
- refuses a vector out of DEC-SCOPE-002's range (class 8) or a reference index
  naming no picture (class 6), the first of a macroblock's partitions to break
  either, and an intra macroblock whose Intra_4x4, Intra_16x16 or chroma mode
  reads a sample not available (DEC-IAVAIL-001, class 5), as the golden model
  does: after the macroblock's residual is read, in
  the cycle it takes MBEND (a P_Skip's in the cycle it takes SKIP), so that a
  refusal of parse's own in that residual comes first.

The row above is `lb_info` (ARCH-MEM-002): one entry per macroblock column, the
bottom row of the macroblock last decoded in it, one single-port synchronous
memory, written once per macroblock and read once (twice at the start of a row
or a slice). The entry of column x + 1 is read when macroblock x starts and
kept for x + 1 as its above; the one of x is kept for x + 1 as its above left
before x overwrites it. The left macroblock's right column is flip-flops, in
the same layout (LB_WORD) with "column" read as "row".

RefPicList0 is an input (`rpl`), held by dpb for the slice: entry i in bits
4i .. 4i + 3, bit 3 set when the index names a picture, bits 0..2 its store
(ARCH-FS-001). The slice's header fields (`h_p`, `h_qp`, `h_dbf`, `h_aoff`,
`h_boff`, `h_sps`, `h_pps`)
are taken with the SLICE token; h264_sh holds them until the slice's data has
been read.

What goes out, on one valid / ready stream (`o_kind`, `o_a`, `o_b`):

    MODE  a luma4x4BlkIdx   b the block's Intra_4x4 mode           (to intra)
    MODE  a 16              b MBINFO (intra.py): address, column, kind,
                              Intra_16x16 and chroma modes, A..D available
                                                                   (to intra)
    PART  a x | y << 2 | (w - 1) << 4 | (h - 1) << 6, in 4x4 blocks,
            | mbx << 8 | mby << 15, the macroblock's column and row
          b mvx (14) | mvy (12) << 14 | store << 26                (to inter)
          one per partition or sub-partition in decoding order, one for P_Skip
    BLK   a 0..15 the macroblock's 4x4 blocks by luma4x4BlkIdx; 16..19 the
            bottom row of the one above, by column (when there is a row above);
            20..23 the right column of the one to the left, by row (when there
            is a column to the left)
          b mvx | mvy << 14 | store << 26 | (TotalCoeff > 0) << 29 | intra << 30
                                                                   (to dbf)
    MB    a mbx | mby << 7 | (mbx = W - 1) << 14 | (mby = H - 1) << 15
            | left edge filtered << 16 | top edge filtered << 17
            | the macroblock filtered (disable_deblocking_filter_idc != 1) << 18
          b qP | above's qP << 6 | left's qP << 12 | slice_alpha_c0_offset_div2 << 18
            | slice_beta_offset_div2 << 22 (4-bit two's complement each)
            | chroma_qp_index_offset << 26 (5-bit)                 (to dbf)
          qP being QPY, 0 for I_PCM (DEC-DBT-001); an edge 0 filtered when the
          neighbour is in the picture and, for disable_deblocking_filter_idc 2,
          in the slice (DEC-DBF-001)

A token that sends one is taken in the cycle its output is; MODE goes out with
the I4 token, MBINFO with the CHROMA token of an intra macroblock and the MB
token of a P or I_PCM one (P_Skip's first after the SKIP token), PART with the token that completes a partition (MVD of its
vertical component, or SKIP); BLK and MB after the macroblock's end, while no
token is taken. `restart` (a refusal anywhere, its own included through parse)
makes the unit drop the macroblock it holds; the next slice it reads opens a
picture.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux
from lbuf import LineBuffer
from spire_hier import block

from ps import PPS_WORD, SPS_WORD, field, width
from sd import T_CBP, T_CHROMA, T_COEF, T_I4, T_MB, T_MBEND, T_MVD, T_PCM, T_QP, T_REF, T_SEND, \
    T_SKIP, T_SLICE, T_SUB, T_TC

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

E_INTRA, E_REF, E_MV = 5, 6, 8
K_I4, K_I16, K_PCM, K_P, K_SKIP = range(5)      # MBINFO's kinds (intra.py)
O_MODE, O_PART, O_BLK, O_MB = range(4)
OKINDS = "MODE PART BLK MB".split()

RUN, LDA, LDR, LDW, END = range(5)
NAMES = "RUN LDA LDR LDW END".split()

# luma4x4BlkIdx -> its (x, y) in 4x4 blocks, and back
LUMA = [(0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (3, 0), (2, 1), (3, 1),
        (0, 2), (1, 2), (0, 3), (1, 3), (2, 2), (3, 2), (2, 3), (3, 3)]
AT = {xy: k for k, xy in enumerate(LUMA)}
BOTTOM = [AT[(c, 3)] for c in range(4)]          # the bottom row, by column
RIGHT = [AT[(3, r)] for r in range(4)]           # the right column, by row

# one lb_info entry (and the left macroblock's right column), lowest field first
LB_WORD = ([("intra", 1), ("i4", 1), ("pcm", 1), ("qp", 6)]
           + [(f"mode{i}", 4) for i in range(4)] + [(f"nn{i}", 5) for i in range(4)]
           + [(f"mvx{i}", 14) for i in range(4)] + [(f"mvy{i}", 12) for i in range(4)]
           + [(f"ref{i}", 5) for i in range(2)] + [(f"st{i}", 3) for i in range(2)]
           + [(f"cnn{i}", 5) for i in range(4)])
LB_BITS = sum(w for _, w in LB_WORD)             # 185
LB_WIDTH = 192
LB_DEPTH = 128
_OFF = {}
_o = 0
for _n, _w in LB_WORD:
    _OFF[_n] = (_o, _w)
    _o += _w

INTRA_REF = 16                                   # refIdx -1 of an intra neighbour
NONE_REF = 31                                    # a neighbour that is not available


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _sx(x, wi, wo):
    """x, a wi-bit two's complement value, sign-extended to wo bits."""
    return mux(x[wi - 1], _U((1 << wo) - (1 << wi), wo) | x, _zx(x, wo))


def _lt(a, b, w):
    """a < b for w-bit two's complement values."""
    m = _U(1 << (w - 1), w)
    return (a ^ m) < (b ^ m)


def _min(a, b, w):
    return mux(_lt(a, b, w), a, b)


def _max(a, b, w):
    return mux(_lt(a, b, w), b, a)


def pick(idx, items, w):
    """items[idx]; 0 past the end."""
    out = _U(0, w)
    for k in range(len(items) - 1, -1, -1):
        out = mux(idx == k, items[k], out)
    return out


def lb(word, name):
    lo, w = _OFF[name]
    return word[lo:lo + w]


def unpack(value: int) -> dict:
    """The fields of an entry's integer value (the simulation's side)."""
    return {n: (value >> lo) & ((1 << w) - 1) for n, (lo, w) in _OFF.items()}


class Ctx(Component):
    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_kind=Input(UInt(4)),
            t_a=Input(UInt(14)), t_b=Input(UInt(17)),
            nc_req=Input(Bool()), nc_blk=Input(UInt(5)), nc_valid=Output(Bool()), nc=Output(UInt(5)),
            h_p=Input(Bool()), h_qp=Input(UInt(6)), h_sps=Input(UInt(width(SPS_WORD))),
            h_pps=Input(UInt(width(PPS_WORD))), rpl=Input(UInt(64)),
            h_dbf=Input(UInt(2)), h_aoff=Input(UInt(4)), h_boff=Input(UInt(4)),
            restart=Input(Bool()),
            o_valid=Output(Bool()), o_ready=Input(Bool()), o_kind=Output(UInt(2)),
            o_a=Output(UInt(22)), o_b=Output(UInt(32)),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        state = R(3, "ctx_state")
        loaded = Register(Bool(), init=0, name="ctx_loaded")
        fresh = Register(Bool(), init=1, name="ctx_fresh")
        a = R(13, "ctx_addr")
        mbx = R(7, "ctx_mbx")
        mby = R(7, "ctx_mby")
        first = R(13, "ctx_first")
        wmb = R(8, "ctx_w", 1)
        hm1 = R(7, "ctx_hm1")
        idc = R(2, "ctx_dbf_idc")
        aoff = R(4, "ctx_aoff")
        boff = R(4, "ctx_boff")
        cqo = R(5, "ctx_cqo")
        cip = Register(Bool(), init=0, name="ctx_cip")
        p = Register(Bool(), init=0, name="ctx_p")
        qp = R(6, "ctx_qp")
        # the macroblock in progress
        intra = Register(Bool(), init=0, name="ctx_intra")
        i4 = Register(Bool(), init=0, name="ctx_i4")
        pcm = Register(Bool(), init=0, name="ctx_pcm")
        mbt = R(5, "ctx_mb_type")
        tc = [R(5, f"ctx_tc{k}") for k in range(16)]
        tcc = [R(5, f"ctx_tcc{k}") for k in range(8)]          # Cb 0..3, Cr 0..3 by chroma4x4BlkIdx
        mode = [R(4, f"ctx_mode{k}", 2) for k in range(16)]
        mvx = [R(14, f"ctx_mvx{k}") for k in range(16)]
        mvy = [R(12, f"ctx_mvy{k}") for k in range(16)]
        ref = [R(4, f"ctx_ref{k}") for k in range(16)]
        st = [R(3, f"ctx_st{k}") for k in range(16)]
        dec = [Register(Bool(), init=0, name=f"ctx_dec{k}") for k in range(16)]
        pr = [R(4, f"ctx_pref{k}") for k in range(4)]           # ref_idx_l0 by mbPartIdx
        subs = [R(2, f"ctx_sub{k}") for k in range(4)]
        mvdx = R(17, "ctx_mvdx")
        epend = Register(Bool(), init=0, name="ctx_err_pending")
        # a partition's predicted vector and reference entry, held a cycle before its
        # vector is taken (D-0019): P_Skip's and each mvd_l0 y's
        vh = Register(Bool(), init=0, name="ctx_mvp_held")
        hpx = R(14, "ctx_mvp_x")
        hpy = R(12, "ctx_mvp_y")
        hent = R(4, "ctx_mvp_ref")
        hzero = Register(Bool(), init=0, name="ctx_mvp_skip_zero")
        hsbad = Register(Bool(), init=0, name="ctx_skip_bad")    # a P_Skip's verdict, held too
        ecode = R(4, "ctx_err_code")
        e = R(5, "ctx_out")                                     # END: the token going out
        # the neighbours: above left, above, above right, left
        abl = R(LB_WIDTH, "ctx_above_left")
        abv = R(LB_WIDTH, "ctx_above")
        abr = R(LB_WIDTH, "ctx_above_right")
        lft = R(LB_WIDTH, "ctx_left")

        at = {s: state == s for s in range(5)}
        tk = {k: io.t_kind == k for k in range(15)}
        ta, tb = io.t_a, io.t_b

        avail_a = (mbx != 0) & (a > first)
        above_first = (_zx(first, 14) + _zx(wmb, 14))[0:14]   # the first address whose B is in the slice
        has_right = (_zx(mbx, 8) + 1)[0:8] < wmb
        avail_b = (mby != 0) & (_zx(a, 14) >= above_first)
        avail_c = (mby != 0) & has_right & ((_zx(a, 14) + 1)[0:14] >= above_first)
        avail_d = (mby != 0) & (mbx != 0) & (_zx(a, 14) >= (above_first + 1)[0:14])

        # ------------------------------------------------------------ nC (DEC-NC-001)
        def luma_nn(cx, cy):
            """(available, nN) of the luma 4x4 at block (cx, cy), cx or cy -1 outside."""
            if cx >= 0 and cy >= 0:
                return _B(1), tc[AT[(cx, cy)]]
            if cx < 0:
                return avail_a, lb(lft, f"nn{cy}")
            return avail_b, lb(abv, f"nn{cx}")

        def chroma_nn(c, cx, cy):
            if cx >= 0 and cy >= 0:
                return _B(1), tcc[4 * c + 2 * cy + cx]
            if cx < 0:
                return avail_a, lb(lft, f"cnn{2 * c + cy}")
            return avail_b, lb(abv, f"cnn{2 * c + cx}")

        def nc_of(na, nb):
            (va, xa), (vb, xb) = na, nb
            both = ((_zx(xa, 6) + _zx(xb, 6) + 1)[0:6] >> 1)[0:5]
            return mux(va & vb, both, mux(va, xa, mux(vb, xb, _U(0, 5))))

        ncs = [_U(0, 5)] * 28
        for k, (cx, cy) in enumerate(LUMA):
            ncs[k] = nc_of(luma_nn(cx - 1, cy), luma_nn(cx, cy - 1))
        ncs[16] = ncs[0]
        for c in range(2):
            for j in range(4):
                cx, cy = j % 2, j // 2
                ncs[20 + 4 * c + j] = nc_of(chroma_nn(c, cx - 1, cy), chroma_nn(c, cx, cy - 1))
        io.nc_valid <<= io.nc_req & at[RUN] & loaded
        io.nc <<= pick(io.nc_blk, ncs, 5)

        # ------------------------------------------------- Intra_4x4 modes (DEC-I4MODE-001)
        def i4_src(cx, cy):
            """(dcOnly, modeN) of the block at (cx, cy)."""
            if cx >= 0 and cy >= 0:
                return _B(0), mode[AT[(cx, cy)]]
            word, av, i = (lft, avail_a, cy) if cx < 0 else (abv, avail_b, cx)
            n_intra, n_i4 = lb(word, "intra")[0], lb(word, "i4")[0]
            dc = ~av | (~n_intra & cip)
            return dc, mux(dc | ~n_i4, _U(2, 4), lb(word, f"mode{i}"))

        preds = []
        for k, (cx, cy) in enumerate(LUMA):
            (da, ma), (db, mb_) = i4_src(cx - 1, cy), i4_src(cx, cy - 1)
            preds.append(mux(da | db, _U(2, 4), mux(ma < mb_, ma, mb_)))
        pred = pick(ta[0:4], preds, 4)
        rem = tb[0:3]
        i4_mode = mux(tb[3], pred, mux(_zx(rem, 4) < pred, _zx(rem, 4), (_zx(rem, 4) + 1)[0:4]))

        # ------------------------------------- samples for intra (DEC-IAVAIL-001), class 5
        ok_for_intra = lambda av, word: av & (~cip | lb(word, "intra")[0])
        ia, ib = ok_for_intra(avail_a, lft), ok_for_intra(avail_b, abv)
        ic, id_ = ok_for_intra(avail_c, abr), ok_for_intra(avail_d, abl)
        bad_i4 = _B(0)
        for k, (cx, cy) in enumerate(LUMA):
            ht = _B(1) if cy > 0 else ib
            hl = _B(1) if cx > 0 else ia
            hq = _B(1) if cx > 0 and cy > 0 else ia if cx == 0 and cy > 0 else ib if cy == 0 and cx > 0 else id_
            mk = mode[k]
            need_t = (mk == 0) | (mk == 3) | (mk == 7)
            need_l = (mk == 1) | (mk == 8)
            need_all = (mk == 4) | (mk == 5) | (mk == 6)
            bad_i4 = bad_i4 | (need_t & ~ht) | (need_l & ~hl) | (need_all & ~(ht & hl & hq))
        itype_r = mux(p, (mbt - 5)[0:5], mbt)
        m16 = (itype_r - 1)[0:2]
        cmode = tb[0:2]
        all3 = ia & ib & id_
        bad_16 = ((m16 == 0) & ~ib) | ((m16 == 1) & ~ia) | ((m16 == 3) & ~all3)
        bad_ch = ((cmode == 1) & ~ia) | ((cmode == 2) & ~ib) | ((cmode == 3) & ~all3)
        intra_bad = mux(i4, bad_i4, bad_16) | bad_ch

        # MBINFO, intra's token for each macroblock
        inter_now = p & (tb[0:5] < 5)
        itype_now = mux(p, (tb[0:5] - 5)[0:5], tb[0:5])
        pcm_now = ~inter_now & (itype_now == 25)

        def mbinfo(kind, mc):
            return cat(a, mbx, kind, m16, mc, ia, ib, ic, id_, _U(0, 1))

        info_chroma = mbinfo(mux(i4, _U(K_I4, 3), _U(K_I16, 3)), cmode)
        info_mb = mbinfo(mux(inter_now, _U(K_P, 3), _U(K_PCM, 3)), _U(0, 2))
        info_skip = mbinfo(_U(K_SKIP, 3), _U(0, 2))

        # --------------------------------------------- motion vectors (DEC-PART-001, MVP, SKIP)
        def nb_word(cx, cy):
            """The partition neighbour covering 4x4 block (cx, cy) as
            avail | ref (5) << 1 | mvx (14) << 6 | mvy (12) << 20."""
            def word(av, r, x, y):
                return cat(av, r, x, y)
            zero = (_U(0, 14), _U(0, 12))
            if 0 <= cx <= 3 and 0 <= cy <= 3:
                k = AT[(cx, cy)]
                return word(dec[k], mux(dec[k], _zx(ref[k], 5), _U(NONE_REF, 5)),
                            mux(dec[k], mvx[k], zero[0]), mux(dec[k], mvy[k], zero[1]))
            if cx == 4 and cy >= 0:
                return word(_B(0), _U(NONE_REF, 5), *zero)
            if cx < 0 and cy >= 0:
                src, av, i, j = lft, avail_a, cy, cy // 2
            elif cy < 0 and 0 <= cx <= 3:
                src, av, i, j = abv, avail_b, cx, cx // 2
            elif cx == 4:
                src, av, i, j = abr, avail_c, 0, 0
            else:
                src, av, i, j = abl, avail_d, 3, 1
            return word(av, mux(av, lb(src, f"ref{j}"), _U(NONE_REF, 5)),
                        mux(av, lb(src, f"mvx{i}"), zero[0]), mux(av, lb(src, f"mvy{i}"), zero[1]))

        table = [_U(NONE_REF << 1, 32)] * 64                    # index (cy + 1) << 3 | (cx + 1)
        for cy in range(-1, 4):
            for cx in range(-1, 5):
                table[(cy + 1) << 3 | (cx + 1)] = nb_word(cx, cy)

        is_skip = tk[T_SKIP]
        part = ta[3:5]
        sub = ta[1:3]
        subt = pick(part, subs, 2)
        ox = _zx(part[0], 3) << 1
        oy = _zx(part[1], 3) << 1
        s3 = _zx(sub, 3)
        s0, s1 = _zx(sub[0], 3), _zx(sub[1], 3)
        big = mbt >= 3
        g8 = [(ox, oy, _U(2, 3), _U(2, 3)), ((ox), (oy + s3)[0:3], _U(2, 3), _U(1, 3)),
              ((ox + s3)[0:3], oy, _U(1, 3), _U(2, 3)), ((ox + s0)[0:3], (oy + s1)[0:3], _U(1, 3), _U(1, 3))]
        geo = [(_U(0, 3), _U(0, 3), _U(4, 3), _U(4, 3)),
               (_U(0, 3), (_zx(part[0], 3) << 1)[0:3], _U(4, 3), _U(2, 3)),
               ((_zx(part[0], 3) << 1)[0:3], _U(0, 3), _U(2, 3), _U(4, 3))]

        def sel(i):
            v8 = pick(subt, [g[i] for g in g8], 3)
            v = mux(big, v8, pick(mbt, [g[i] for g in geo], 3))
            return mux(is_skip, geo[0][i], v)

        bx, by, bw, bh = (sel(i)[0:3] for i in range(4))
        shape = mux(is_skip, _U(0, 5), mbt)
        r = mux(is_skip, _U(0, 4), pick(part, pr, 4))
        r5 = _zx(r, 5)

        def nb(cx1, cy1):
            idx = ((_zx(cy1, 6) << 3) | _zx(cx1, 6))[0:6]
            w = pick(idx, table, 32)
            return w[0], w[1:6], w[6:20], w[20:32]

        A = nb(bx, (by + 1)[0:3])
        B = nb((bx + 1)[0:3], by)
        Cn = nb((bx + bw + 1)[0:3], by)
        D = nb(bx, by)
        C = tuple(mux(Cn[0], x, y) for x, y in zip(Cn, D))

        def mvp_of(A, B, C):
            p0 = part == 0
            d1 = (shape == 1) & p0 & (B[1] == r5)
            d2 = (shape == 1) & ~p0 & (A[1] == r5)
            d3 = (shape == 2) & p0 & (A[1] == r5)
            d4 = (shape == 2) & ~p0 & (C[1] == r5)
            copy = ~B[0] & ~C[0] & A[0]
            B2 = tuple(mux(copy, x, y) for x, y in zip(A, B))
            C2 = tuple(mux(copy, x, y) for x, y in zip(A, C))
            ea, eb, ec = A[1] == r5, B2[1] == r5, C2[1] == r5
            one_a, one_b, one_c = ea & ~eb & ~ec, ~ea & eb & ~ec, ~ea & ~eb & ec
            out = []
            for i, w in ((2, 14), (3, 12)):
                x, y, z = A[i], B2[i], C2[i]
                med = _max(_min(x, y, w), _min(_max(x, y, w), z, w), w)
                v = mux(one_a, x, mux(one_b, y, mux(one_c, z, med)))
                v = mux(d1, B[i], mux(d2 | d3, A[i], mux(d4, C[i], v)))
                out.append(v)
            return out

        px, py = mvp_of(A, B, C)
        skip_zero = (~avail_a | ~avail_b | ((A[1] == 0) & (A[2] == 0) & (A[3] == 0))
                     | ((B[1] == 0) & (B[2] == 0) & (B[3] == 0)))
        ent_now = pick(r, [io.rpl[4 * i:4 * i + 4] for i in range(16)], 4)
        # the vector itself, from the prediction held the cycle before
        sx = (_sx(hpx, 14, 18) + mux(is_skip, _U(0, 18), _sx(mvdx, 17, 18)))[0:18]
        sy = (_sx(hpy, 12, 18) + mux(is_skip, _U(0, 18), _sx(tb, 17, 18)))[0:18]
        sx = mux(is_skip & hzero, _U(0, 18), sx)
        sy = mux(is_skip & hzero, _U(0, 18), sy)
        top_x, top_y = sx[13:18], sy[11:18]
        mv_bad = ~((top_x == 0) | (top_x == 31)) | ~((top_y == 0) | (top_y == 127))
        ent = hent
        ref_bad = ~ent[3]
        # a P_Skip's vector is its prediction (or zero), which is always in range:
        # its one refusal is its reference, known before the token is taken
        nx, ny, nst = sx[0:14], sy[0:12], ent[0:3]
        bad = mv_bad | ref_bad
        bad_code = mux(mv_bad, _U(E_MV, 4), _U(E_REF, 4))
        covers = []
        for k, (kx, ky) in enumerate(LUMA):
            covers.append((bx <= kx) & (_zx(kx, 4) < _zx(bx, 4) + _zx(bw, 4))
                          & (by <= ky) & (_zx(ky, 4) < _zx(by, 4) + _zx(bh, 4)))
        part_a = cat(bx[0:2], by[0:2], (bw - 1)[0:2], (bh - 1)[0:2], mbx, mby)
        part_b = cat(nx, ny, nst)

        # ------------------------------------------------------------- the stream in
        mvd_y = tk[T_MVD] & ta[0]
        mb_info = tk[T_MB] & (inter_now | pcm_now)
        emits = tk[T_I4] | mvd_y | is_skip | tk[T_CHROMA] | mb_info
        needs_nb = tk[T_MB] | is_skip
        vec = mvd_y | is_skip
        held = ~vec | vh                                        # a vector waits a cycle
        run_ok = at[RUN] & io.t_valid & (~needs_nb | loaded) & (~emits | io.o_ready) & held
        take = run_ok
        io.t_ready <<= at[RUN] & (~needs_nb | loaded) & (~emits | io.o_ready) & held
        start_load = at[RUN] & io.t_valid & needs_nb & ~loaded
        hold_vec = at[RUN] & io.t_valid & vec & (~needs_nb | loaded) & ~vh

        # this macroblock's refusal, if any, in the cycle it ends
        skip_fail = take & is_skip & hsbad
        end_fail = take & tk[T_MBEND] & epend
        fail = skip_fail | end_fail
        io.err_valid <<= fail
        io.err_code <<= mux(skip_fail, _U(E_REF, 4), ecode)

        # -------------------------------------------------------------- lb_info
        # one read or one write a cycle, the read's word out of the memory's own
        # register the cycle after (a single-port synchronous memory, ARCH-MEM-002)
        mem = block(lambda: LineBuffer(LB_DEPTH, LB_WIDTH), "h264_lb_info",
                    key=("lbuf", LB_DEPTH, LB_WIDTH))     # single-port macros (lbuf.py)

        def edge_word(blocks, chroma):
            """This macroblock's bottom row (or right column) in LB_WORD's layout."""
            f = {"intra": intra, "i4": i4, "pcm": pcm, "qp": qp}
            for i, k in enumerate(blocks):
                f[f"mode{i}"] = mux(i4, mode[k], _U(2, 4))
                f[f"nn{i}"] = tc[k]
                f[f"mvx{i}"] = mvx[k]
                f[f"mvy{i}"] = mvy[k]
            for i in range(2):
                k = blocks[2 * i]
                f[f"ref{i}"] = mux(intra, _U(INTRA_REF, 5), _zx(ref[k], 5))
                f[f"st{i}"] = st[k]
            for i, j in enumerate(chroma):
                f[f"cnn{i}"] = tcc[j]
            return cat(*(f[n] for n, _ in LB_WORD), _U(0, LB_WIDTH - LB_BITS))

        bottom = edge_word(BOTTOM, [2, 3, 6, 7])
        right = edge_word(RIGHT, [1, 3, 5, 7])
        nxt_col = (_zx(mbx, 8) + 1)[0:8]
        rd_addr = mux(at[LDA], mbx, nxt_col[0:7])
        mem.io.r0_addr <<= rd_addr
        mem.io.r0_en <<= at[LDA] | at[LDR]
        mem.io.w0_addr <<= mbx
        mem.io.w0_data <<= bottom
        mem.io.w0_en <<= at[END] & (e == 0)
        dout = mem.io.r0_data

        # --------------------------------------------------------------- the stream out
        def blk_b(x, y, s, nz, it):
            return cat(x, y, s, nz, it, _U(0, 1))

        blk_bs = []
        for k in range(16):
            blk_bs.append(blk_b(mvx[k], mvy[k], st[k], tc[k] != 0, intra))
        for src, idxs in ((abv, range(4)), (lft, range(4))):
            for i in idxs:
                blk_bs.append(blk_b(lb(src, f"mvx{i}"), lb(src, f"mvy{i}"), lb(src, f"st{i // 2}"),
                                    lb(src, f"nn{i}") != 0, lb(src, "intra")[0]))
        qp_eff = lambda q, is_pcm: mux(is_pcm, _U(0, 6), q)          # qP of DEC-DBT-001
        on = idc != 1
        f_left = (mbx != 0) & on & ((idc != 2) | avail_a)
        f_top = (mby != 0) & on & ((idc != 2) | avail_b)
        mb_a = _zx(cat(mbx, mby, ~has_right, mby == hm1, f_left, f_top, on), 22)
        mb_b = _zx(cat(qp_eff(qp, pcm), qp_eff(lb(abv, "qp"), lb(abv, "pcm")[0]),
                       qp_eff(lb(lft, "qp"), lb(lft, "pcm")[0]), aoff, boff, cqo), 32)
        end_blk = e < 24
        end_info = e == 25                                      # P_Skip's MBINFO, first
        to_intra = tk[T_I4] | tk[T_CHROMA] | mb_info
        okind = mux(to_intra, _U(O_MODE, 2), _U(O_PART, 2))
        okind = mux(at[END], mux(end_info, _U(O_MODE, 2), mux(end_blk, _U(O_BLK, 2), _U(O_MB, 2))), okind)
        io.o_kind <<= okind
        oa = mux(tk[T_I4], _zx(ta[0:4], 22), mux(to_intra, _U(16, 22), part_a))
        oa = mux(at[END], mux(end_info, _U(16, 22), mux(end_blk, _zx(e, 22), mb_a)), oa)
        io.o_a <<= oa
        ob = mux(tk[T_I4], _zx(i4_mode, 32),
                 mux(tk[T_CHROMA], info_chroma, mux(mb_info, info_mb, _zx(part_b, 32))))
        ob = mux(at[END], mux(end_info, info_skip, mux(end_blk, pick(e, blk_bs, 32), mb_b)), ob)
        io.o_b <<= ob
        io.o_valid <<= (at[RUN] & io.t_valid & emits & (~needs_nb | loaded) & held) | at[END]
        out_go = at[END] & io.o_ready
        # the next token out after e: above's row only below the first row, left's column
        # only right of the first column
        e1 = (e + 1)[0:5]
        e_next = mux((e1 == 16) & (mby == 0), _U(20, 5), e1)
        e_next = mux((e_next == 20) & (mbx == 0), _U(24, 5), e_next)
        e_next = mux(end_info, _U(0, 5), e_next)

        # --------------------------------------------------------------- the updates
        with if_(start_load):
            state <<= mux(fresh, _U(LDA, 3), _U(LDR, 3))
        with if_(at[LDA]):
            state <<= _U(LDR, 3)
        with if_(at[LDR]):
            with if_(fresh):
                abv <<= dout
            state <<= _U(LDW, 3)
        with if_(at[LDW]):
            with if_(has_right):
                abr <<= dout
            state <<= _U(RUN, 3)
            loaded <<= _B(1)
            fresh <<= _B(0)

        def mb_begin(is_intra, is_i4, is_pcm):
            nonlocal intra, i4, pcm, epend
            intra <<= is_intra
            i4 <<= is_i4
            pcm <<= is_pcm
            epend <<= _B(0)
            for k in range(16):
                tc[k] <<= mux(is_pcm, _U(16, 5), _U(0, 5))
                mode[k] <<= _U(2, 4)
                mvx[k] <<= _U(0, 14)
                mvy[k] <<= _U(0, 12)
                ref[k] <<= _U(0, 4)
                st[k] <<= _U(0, 3)
                dec[k] <<= _B(0)
            for k in range(8):
                tcc[k] <<= mux(is_pcm, _U(16, 5), _U(0, 5))
            for k in range(4):
                pr[k] <<= _U(0, 4)

        with if_(hold_vec):
            vh <<= _B(1)
            hpx <<= px
            hpy <<= py
            hent <<= ent_now
            hzero <<= skip_zero
            hsbad <<= ~ent_now[3]
        with if_(take):
            vh <<= _B(0)
            with if_(tk[T_SLICE]):
                first <<= ta[0:13]
                fresh <<= _B(1)
                loaded <<= _B(0)
                wmb <<= (_zx(field(io.h_sps, SPS_WORD, "wm1"), 8) + 1)[0:8]
                hm1 <<= field(io.h_sps, SPS_WORD, "hm1")
                idc <<= io.h_dbf
                aoff <<= io.h_aoff
                boff <<= io.h_boff
                cqo <<= field(io.h_pps, PPS_WORD, "cqo")
                cip <<= field(io.h_pps, PPS_WORD, "cip")[0]
                p <<= io.h_p
                qp <<= io.h_qp
                with if_(tb[0]):
                    a <<= _U(0, 13)
                    mbx <<= _U(0, 7)
                    mby <<= _U(0, 7)
            with if_(tk[T_MB]):
                inter = p & (tb[0:5] < 5)
                itype = mux(p, (tb[0:5] - 5)[0:5], tb[0:5])
                mb_begin(~inter, ~inter & (itype == 0), ~inter & (itype == 25))
                mbt <<= tb[0:5]
            with if_(tk[T_I4]):
                for k in range(16):
                    with if_(ta[0:4] == k):
                        mode[k] <<= i4_mode
            with if_(tk[T_SUB]):
                for k in range(4):
                    with if_(ta[0:2] == k):
                        subs[k] <<= tb[0:2]
            with if_(tk[T_REF]):
                for k in range(4):
                    with if_(ta[0:2] == k):
                        pr[k] <<= tb[0:4]
            with if_(tk[T_MVD] & ~ta[0]):
                mvdx <<= tb
            with if_(mvd_y | is_skip):
                for k in range(16):
                    with if_(covers[k] | is_skip):
                        mvx[k] <<= nx
                        mvy[k] <<= ny
                        ref[k] <<= r
                        st[k] <<= nst
                        dec[k] <<= _B(1)
            with if_(mvd_y & bad & ~epend):
                epend <<= _B(1)
                ecode <<= bad_code
            with if_(is_skip):
                mb_begin(_B(0), _B(0), _B(0))
                for k in range(16):
                    mvx[k] <<= nx
                    mvy[k] <<= ny
                    st[k] <<= nst
                    dec[k] <<= _B(1)
                state <<= _U(END, 3)
                e <<= _U(25, 5)
            with if_(tk[T_CHROMA] & intra_bad & ~epend):
                epend <<= _B(1)
                ecode <<= _U(E_INTRA, 4)
            with if_(tk[T_QP]):
                qp <<= tb[0:6]
            with if_(tk[T_TC]):
                for k in range(16):
                    with if_(ta[0:5] == k):
                        tc[k] <<= tb[0:5]
                for k in range(8):
                    with if_(ta[0:5] == 20 + k):
                        tcc[k] <<= tb[0:5]
            with if_(tk[T_MBEND] & ~epend):
                state <<= _U(END, 3)
                e <<= _U(0, 5)
        with if_(out_go):
            e <<= e_next
            with if_(e == 24):
                state <<= _U(RUN, 3)
                loaded <<= _B(0)
                lft <<= right
                abl <<= abv
                abv <<= abr
                a <<= (a + 1)[0:13]
                with if_(nxt_col == wmb):
                    mbx <<= _U(0, 7)
                    mby <<= (mby + 1)[0:7]
                    fresh <<= _B(1)
                with if_(nxt_col != wmb):
                    mbx <<= nxt_col[0:7]
        with if_(fail | io.restart):
            vh <<= _B(0)
            state <<= _U(RUN, 3)
            loaded <<= _B(0)
            epend <<= _B(0)
            fresh <<= _B(1)
