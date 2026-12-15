"""The intra-prediction unit `intra` (ARCH-INTRA-001), in Spire HDL.

It takes h264_ctx's MODE tokens: one per Intra_4x4 block with its mode
(`a` = luma4x4BlkIdx) and, for every macroblock, one with `a` = 16 that says
what the macroblock is (MBINFO below). For each macroblock it sends `recon`
one beat per row of four samples, 96 a macroblock, each with the prediction
of that row (DEC-I4-001, DEC-I16-001, DEC-ICH-001), and takes back in the same
cycle the row `recon` made of it (`w_s`), which later rows predict from.

    MBINFO  a 16
            b address (13) | column (7) << 13 | kind (3) << 20
              | Intra_16x16 mode (2) << 23 | intra_chroma_pred_mode (2) << 25
              | A << 27 | B << 28 | C << 29 | D << 30
            kind: 0 Intra_4x4, 1 Intra_16x16, 2 I_PCM, 3 P, 4 P_Skip; A..D set when
            the samples of the macroblock to the left, above, above right and
            above left are available to intra prediction (DEC-IAVAIL-001)

The beats, `o_blk` and `o_row` naming the row: the 16 luma blocks by
luma4x4BlkIdx (0..15), then Cb's and Cr's by chroma4x4BlkIdx (16..19, 20..23),
four rows each, for every kind but I_PCM; an I_PCM macroblock's in the order
its samples are read, a row of 16 (or 8) as four (or two) beats. `o_inter`
says the prediction is inter's (P, P_Skip: `o_pred` is 0), `o_res` that a row
of resid's comes with the beat (every kind but P_Skip; for I_PCM the samples
themselves, with a prediction of 0).

What it keeps (ARCH-MEM-002, ARCH-INTRA-001):

- `lb_intra`, 128 x 256 bits, one single-port synchronous memory: per
  macroblock column the bottom row of the macroblock last reconstructed in it,
  16 luma, 8 Cb, 8 Cr samples. Column x is read when macroblock x starts (its
  above), then column x + 1 (above right, four luma samples kept); column x is
  written when it ends. The corner (above left) is the old entry of column x - 1,
  kept from the macroblock before.
- the left macroblock's right column, 16 + 8 + 8 samples;
- while a macroblock is predicted: its luma's latest bottom row and right
  column of 4x4 blocks (`top_w`, `left_w`), the bottom-right sample of each of
  its first nine 4x4 blocks (the corners of later ones), and its chroma's
  bottom row and right column.

A restart (a refusal anywhere) drops the macroblock it holds.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux
from spire.primitives.primitive_ram import RamPrimitive

from spire_hier import block
from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

IDLE, LDA, LDB, LDC, SETUP, RUN, WR = range(7)
NAMES = "IDLE LDA LDB LDC SETUP RUN WR".split()

K_I4, K_I16, K_PCM, K_P, K_SKIP = range(5)
KINDS = "I4 I16 PCM P SKIP".split()

LUMA = ndf.block_positions()["luma"]                  # luma4x4BlkIdx -> (x, y) in samples
LUMA4 = [(x // 4, y // 4) for x, y in LUMA]           # ... in 4x4 blocks
AT = {xy: k for k, xy in enumerate(LUMA4)}
CHROMA4 = [(x // 4, y // 4) for x, y in ndf.block_positions()["chroma"]]
NO_RIGHT = (3, 7, 11, 13, 15)                         # DEC-IAVAIL-001: never above right

LB_WIDTH, LB_DEPTH = 256, 128


def pcm_order() -> list[tuple[int, int]]:
    """(block, row) of each of an I_PCM macroblock's 96 beats, in the order its
    samples are read: a luma row of 16 as four beats, then Cb's and Cr's rows
    of 8 as two."""
    out = []
    for y in range(16):
        for j in range(4):
            out.append((AT[(j, y // 4)], y % 4))
    for p in range(2):
        for y in range(8):
            for j in range(2):
                out.append((16 + 4 * p + CHROMA4.index((j, y // 4)), y % 4))
    return out


PCM = pcm_order()


# ------------------------------------------------------------------ Intra_4x4's table

# The 13 samples around a 4x4 block in one line, z[0..12]:
#   p[-1, 3], p[-1, 2], p[-1, 1], p[-1, 0], p[-1, -1], p[0, -1] .. p[7, -1]
# so p[x, -1] is z[5 + x] and p[-1, y] is z[3 - y]. Every sample of every mode of
# DEC-I4-001 but DC is one of: z[k]; F2[k] = (z[k] + z[k+1] + 1) >> 1;
# F3[k] = (z[k-1] + 2 z[k] + z[k+1] + 2) >> 2, with F3[0] = (3 z[0] + z[1] + 2) >> 2
# and F3[12] = (z[11] + 3 z[12] + 2) >> 2.

def i4_term(mode: int, x: int, y: int):
    """('E' | 'F2' | 'F3', k) or ('DC',) for sample (x, y) of `mode`, DEC-I4-001."""
    T = lambda i: 5 + i                               # p[i, -1]
    L = lambda j: 3 - j                               # p[-1, j]
    if mode == 0:
        return ("E", T(x))
    if mode == 1:
        return ("E", L(y))
    if mode == 2:
        return ("DC",)
    if mode == 3:
        return ("F3", 12) if x == 3 and y == 3 else ("F3", T(x + y + 1))
    if mode == 4:
        if x > y:
            return ("F3", T(x - y - 1))
        if x < y:
            return ("F3", L(y - x - 1))
        return ("F3", 4)
    if mode == 5:
        z = 2 * x - y
        if z >= 0 and z % 2 == 0:
            return ("F2", T(x - (y >> 1) - 1))
        if z > 0:
            return ("F3", T(x - (y >> 1) - 1))
        if z == -1:
            return ("F3", 4)
        return ("F3", L(y - 2))
    if mode == 6:
        z = 2 * y - x
        if z >= 0 and z % 2 == 0:
            return ("F2", L(y - (x >> 1)))
        if z > 0:
            return ("F3", L(y - (x >> 1) - 1))
        if z == -1:
            return ("F3", 4)
        return ("F3", T(x - 2))
    if mode == 7:
        if y % 2 == 0:
            return ("F2", T(x + (y >> 1)))
        return ("F3", T(x + (y >> 1) + 1))
    z = x + 2 * y
    if z < 5 and z % 2 == 0:
        return ("F2", L(y + (x >> 1) + 1))
    if z < 5:
        return ("F3", L(y + (x >> 1) + 1))
    if z == 5:
        return ("F3", 0)
    return ("E", L(3))


def i4_eval(mode: int, z: list[int], dc: int) -> list[list[int]]:
    """The table above evaluated in Python: the 4x4 prediction from z (a check
    against the golden model's own _i4_pred, intra_sim.py)."""
    f2 = [(z[k] + z[k + 1] + 1) >> 1 for k in range(12)]
    f3 = ([(3 * z[0] + z[1] + 2) >> 2] + [(z[k - 1] + 2 * z[k] + z[k + 1] + 2) >> 2 for k in range(1, 12)]
          + [(z[11] + 3 * z[12] + 2) >> 2])
    out = []
    for y in range(4):
        row = []
        for x in range(4):
            t = i4_term(mode, x, y)
            row.append(dc if t[0] == "DC" else {"E": z, "F2": f2, "F3": f3}[t[0]][t[1]])
        out.append(row)
    return out


# ------------------------------------------------------------------ helpers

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


def mulc(v, k: int, w: int):
    """v x k mod 2^w, v a w-bit two's complement value, k a small constant."""
    if k < 0:
        return (_U(0, w) - mulc(v, -k, w))[0:w]
    out = _U(0, w)
    for b in range(k.bit_length()):
        if k >> b & 1:
            out = (out + (v << b)[0:w])[0:w]
    return out


def _sum(xs, w):
    out = _U(0, w)
    for x in xs:
        out = (out + _zx(x, w))[0:w]
    return out


def _clip1(v, w):
    """Clip1 of a w-bit two's complement value: 8 bits."""
    neg = v[w - 1]
    big = v[8:w - 1] != 0
    return mux(neg, _U(0, 8), mux(big, _U(255, 8), v[0:8]))


# ------------------------------------------------------------------ the 4x4 predictor

class I4Pred(Component):
    """DEC-I4-001's row `row` of a block in `mode`, from the 13 samples z
    (z[0..12], 8 bits each, the layout above) and whether the samples above and
    to the left are available (for DC)."""

    def __init__(self):
        self.io = IORecord(
            z=Input(UInt(13 * 8)), mode=Input(UInt(4)), row=Input(UInt(2)),
            has_t=Input(Bool()), has_l=Input(Bool()),
            pred=Output(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        z = [io.z[8 * k:8 * k + 8] for k in range(13)]
        f2 = [((_zx(z[k], 9) + _zx(z[k + 1], 9) + 1)[0:9])[1:9] for k in range(12)]

        def f3(a, b, c):
            return ((_zx(a, 10) + (_zx(b, 10) << 1)[0:10] + _zx(c, 10) + 2)[0:10])[2:10]

        f3s = [f3(z[0], z[0], z[1])] + [f3(z[k - 1], z[k], z[k + 1]) for k in range(1, 12)] \
            + [f3(z[11], z[12], z[12])]
        st = _sum(z[5:9], 11)
        sl = _sum(z[0:4], 11)
        dc = mux(io.has_t & io.has_l, ((st + sl + 4)[0:11])[3:11],
                 mux(io.has_l, ((sl + 2)[0:11])[2:10],
                     mux(io.has_t, ((st + 2)[0:11])[2:10], _U(128, 8))))
        src = {"E": z, "F2": f2, "F3": f3s}
        idx = cat(io.row, io.mode)                    # row | mode << 2
        samples = []
        for x in range(4):
            items = [_U(0, 8)] * 64
            for mode in range(9):
                for y in range(4):
                    t = i4_term(mode, x, y)
                    items[mode << 2 | y] = dc if t[0] == "DC" else src[t[0]][t[1]]
            samples.append(pick(idx, items[:36], 8))
        io.pred <<= cat(*samples)


# ------------------------------------------------------------------ the plane setup

class Plane(Component):
    """The constants of a plane prediction (DEC-I16-001, DEC-ICH-001): a, b and
    c from the samples above (t, 16 of them; chroma's 8 in the first) and to the
    left (l), and the corner (q). For chroma (`chroma`) the sums run over 4
    and the weight is 34, for luma over 8 and 5. Also Intra_16x16's DC from
    whether above and left are available."""

    def __init__(self):
        self.io = IORecord(
            t=Input(UInt(128)), l=Input(UInt(128)), q=Input(UInt(8)), chroma=Input(Bool()),
            has_t=Input(Bool()), has_l=Input(Bool()),
            a=Output(UInt(14)), b=Output(UInt(12)), c=Output(UInt(12)), dc=Output(UInt(8)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        W = 20
        t = [io.t[8 * i:8 * i + 8] for i in range(16)]
        l_ = [io.l[8 * i:8 * i + 8] for i in range(16)]

        def side(s, n):
            """sum over i < n of (i + 1)(s[n + i] - s[n - 2 - i]), s[-1] the corner."""
            at = lambda i: io.q if i == -1 else s[i]
            out = _U(0, W)
            for i in range(n):
                d = (_zx(at(n + i), W) - _zx(at(n - 2 - i), W))[0:W]
                out = (out + mulc(d, i + 1, W))[0:W]
            return out

        def param(s):
            hl, hc = side(s, 8), side(s, 4)
            vl = (mulc(hl, 5, W) + 32)[0:W]
            vc = (mulc(hc, 34, W) + 32)[0:W]
            v = mux(io.chroma, vc, vl)
            return v[6:18]                            # >> 6, 12 bits two's complement

        io.b <<= param(t)
        io.c <<= param(l_)
        last_t = mux(io.chroma, t[7], t[15])
        last_l = mux(io.chroma, l_[7], l_[15])
        io.a <<= ((_zx(last_t, 14) + _zx(last_l, 14))[0:14] << 4)[0:14]
        st, sl = _sum(t, 13), _sum(l_, 13)
        io.dc <<= mux(io.has_t & io.has_l, ((st + sl + 16)[0:13])[5:13],
                      mux(io.has_l, ((sl + 8)[0:13])[4:12],
                          mux(io.has_t, ((st + 8)[0:13])[4:12], _U(128, 8))))


# ------------------------------------------------------------------ the unit

class Intra(Component):
    def __init__(self):
        self.io = IORecord(
            t_valid=Input(Bool()), t_ready=Output(Bool()), t_a=Input(UInt(5)), t_b=Input(UInt(32)),
            restart=Input(Bool()),
            o_valid=Output(Bool()), o_ready=Input(Bool()), o_a=Output(UInt(13)),
            o_blk=Output(UInt(5)), o_row=Output(UInt(2)), o_pred=Output(UInt(32)),
            o_inter=Output(Bool()), o_res=Output(Bool()),
            w_s=Input(UInt(32)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        S8 = lambda name: R(8, name)
        state = R(3, "intra_state")
        a = R(13, "intra_addr")
        mbx = R(7, "intra_mbx")
        kind = R(3, "intra_kind")
        m16 = R(2, "intra_i16_mode")
        mc = R(2, "intra_chroma_mode")
        av = R(4, "intra_avail")                      # A, B, C, D
        mode = [R(4, f"intra_mode{k}") for k in range(16)]
        n = R(7, "intra_beat")                        # 0..95
        above = R(LB_WIDTH, "intra_above")            # luma 0..15, Cb 16..23, Cr 24..31 (samples)
        left = R(LB_WIDTH, "intra_left")              # the left macroblock's right column, the same
        corner = R(24, "intra_corner")                # luma, Cb, Cr
        ar = R(32, "intra_above_right")               # luma 0..3 of the macroblock above right
        top_w = [S8(f"intra_top{i}") for i in range(16)]
        left_w = [S8(f"intra_lw{i}") for i in range(16)]
        ltmp = [S8(f"intra_ltmp{i}") for i in range(3)]
        crn = [S8(f"intra_crn{i}") for i in range(9)]  # bottom-right of 4x4 block (bx, by), bx, by < 3
        cbot = [S8(f"intra_cbot{i}") for i in range(16)]    # Cb 0..7, Cr 8..15
        crt = [S8(f"intra_cright{i}") for i in range(16)]
        pa = R(14, "intra_plane_a")
        pb = R(12, "intra_plane_b")
        pc = R(12, "intra_plane_c")
        dc16 = R(8, "intra_dc16")

        at = {s: state == s for s in range(7)}
        avA, avB, avC, avD = av[0], av[1], av[2], av[3]
        smp = lambda word, i: word[8 * i:8 * i + 8]
        is_k = {k: kind == k for k in range(5)}
        i4, i16, pcm = is_k[K_I4], is_k[K_I16], is_k[K_PCM]
        inter = is_k[K_P] | is_k[K_SKIP]

        # ----------------------------------------------------------- the beat
        nb = n[2:7]
        blk = mux(pcm, pick(n, [_U(b, 5) for b, _ in PCM], 5), nb)
        row = mux(pcm, pick(n, [_U(r, 2) for _, r in PCM], 2), n[0:2])
        luma = blk < 16
        bx = pick(blk[0:4], [_U(x, 2) for x, _ in LUMA4], 2)
        by = pick(blk[0:4], [_U(y, 2) for _, y in LUMA4], 2)
        cblk = (blk - 16)[0:3]
        cpl = cblk[2]                                 # 0 Cb, 1 Cr
        ci = cblk[0:2]
        cx = pick(ci, [_U(x, 1) for x, _ in CHROMA4], 1)
        cy = pick(ci, [_U(y, 1) for _, y in CHROMA4], 1)

        # ------------------------------------------------------- Intra_4x4's samples
        has_t = (by != 0) | avB
        has_l = (bx != 0) | avA
        tr_inside = pick(blk[0:4], [_B(int(k not in NO_RIGHT)) for k in range(16)], 1)
        tr_avail = tr_inside & mux(by != 0, _B(1), mux(bx == 3, avC, avB))
        topw4 = [pick(bx, [top_w[4 * c + i] for c in range(4)], 8) for i in range(4)]
        tr_in = [pick(bx, [top_w[4 * c + 4 + i] if c < 3 else _U(0, 8) for c in range(4)], 8)
                 for i in range(4)]
        tr_raw = [mux((by == 0) & (bx == 3), smp(ar, i), tr_in[i]) for i in range(4)]
        tr = [mux(tr_avail, tr_raw[i], topw4[3]) for i in range(4)]
        lw4 = [pick(by, [left_w[4 * r + j] for r in range(4)], 8) for j in range(4)]
        # corner of block (bx, by): inside the macroblock, the bottom-right of (bx-1, by-1)
        q_items = []
        for yy in range(4):
            for xx in range(4):
                if xx > 0 and yy > 0:
                    q_items.append(crn[3 * (yy - 1) + (xx - 1)])
                elif xx == 0 and yy > 0:
                    q_items.append(smp(left, 4 * yy - 1))
                elif yy == 0 and xx > 0:
                    q_items.append(smp(above, 4 * xx - 1))
                else:
                    q_items.append(corner[0:8])
        q = pick(cat(bx, by), q_items, 8)              # index bx | by << 2
        z = [lw4[3], lw4[2], lw4[1], lw4[0], q] + topw4 + tr
        i4p = block(I4Pred, "h264_i4pred")
        i4p.io.z <<= cat(*z)
        i4p.io.mode <<= pick(blk[0:4], mode, 4)
        i4p.io.row <<= row
        i4p.io.has_t <<= has_t
        i4p.io.has_l <<= has_l
        pred_i4 = i4p.io.pred

        # ------------------------------------------------- Intra_16x16 and chroma
        above_c = [[smp(above, 16 + 8 * p + i) for i in range(8)] for p in range(2)]
        left_c = [[smp(left, 16 + 8 * p + i) for i in range(8)] for p in range(2)]
        pl = block(Plane, "h264_iplane")
        # at SETUP: luma when the beat is the first, else the chroma plane it starts
        pl_chroma = n != 0
        pl_p = n[4]                                   # 64: Cb, 80: Cr
        pl.io.t <<= mux(pl_chroma, mux(pl_p, cat(*above_c[1], _U(0, 64)), cat(*above_c[0], _U(0, 64))),
                        above[0:128])
        pl.io.l <<= mux(pl_chroma, mux(pl_p, cat(*left_c[1], _U(0, 64)), cat(*left_c[0], _U(0, 64))),
                        left[0:128])
        pl.io.q <<= mux(pl_chroma, mux(pl_p, corner[16:24], corner[8:16]), corner[0:8])
        pl.io.chroma <<= pl_chroma
        pl.io.has_t <<= avB
        pl.io.has_l <<= avA

        # the plane prediction of the beat's row: Clip1((a + b X + c Y + 16) >> 5)
        W = 18
        bs, cs = _sx(pb, 12, W), _sx(pc, 12, W)
        xi = mux(luma, _zx(bx, 2), (_zx(cx, 2) + 1)[0:2])
        yi = mux(luma, cat(row, by), (cat(row, _zx(cy, 2)) + 4)[0:4])
        base = (_zx(pa, W) + 16)[0:W]
        base = (base + pick(xi, [mulc(bs, k, W) for k in (-7, -3, 1, 5)], W))[0:W]
        base = (base + pick(yi, [mulc(cs, k - 7, W) for k in range(16)], W))[0:W]
        plane = [_clip1(((base + mulc(bs, x, W))[0:W])[5:W], W - 5) for x in range(4)]

        cmode = mc
        vert_l = [pick(bx, [smp(above, 4 * c + x) for c in range(4)], 8) for x in range(4)]
        hor_l = pick(cat(row, by), [smp(left, j) for j in range(16)], 8)
        ab_c = [mux(cpl, above_c[1][x], above_c[0][x]) for x in range(8)]
        lf_c = [mux(cpl, left_c[1][x], left_c[0][x]) for x in range(8)]
        vert_c = [pick(cx, [ab_c[4 * c + x] for c in range(2)], 8) for x in range(4)]
        hor_c = pick(cat(row, cy), lf_c, 8)
        st_c = pick(cx, [_sum(ab_c[4 * c:4 * c + 4], 11) for c in range(2)], 11)
        sl_c = pick(cy, [_sum(lf_c[4 * c:4 * c + 4], 11) for c in range(2)], 11)
        both = ((st_c + sl_c + 4)[0:11])[3:11]
        only_t = ((st_c + 2)[0:11])[2:10]
        only_l = ((sl_c + 2)[0:11])[2:10]
        diag = cx == cy                               # (0, 0) and (4, 4)
        dc_c = mux(diag, mux(avB & avA, both, mux(avA, only_l, mux(avB, only_t, _U(128, 8)))),
                   mux(cx == 1, mux(avB, only_t, mux(avA, only_l, _U(128, 8))),
                       mux(avA, only_l, mux(avB, only_t, _U(128, 8)))))

        def row_of(v):
            return cat(v, v, v, v)

        pred_16 = pick(m16, [cat(*vert_l), row_of(hor_l), row_of(dc16), cat(*plane)], 32)
        pred_ch = pick(cmode, [row_of(dc_c), row_of(hor_c), cat(*vert_c), cat(*plane)], 32)
        pred = mux(luma, mux(i4, pred_i4, mux(i16, pred_16, _U(0, 32))),
                   mux(i4 | i16, pred_ch, _U(0, 32)))

        io.o_valid <<= at[RUN]
        io.o_a <<= a
        io.o_blk <<= blk
        io.o_row <<= row
        io.o_pred <<= pred
        io.o_inter <<= inter
        io.o_res <<= ~is_k[K_SKIP]
        go = at[RUN] & io.o_ready
        s = [io.w_s[8 * x:8 * x + 8] for x in range(4)]

        # ---------------------------------------------------------- lb_intra
        mem = RamPrimitive(UInt(LB_WIDTH), depth=LB_DEPTH, num_read_ports=1, num_write_ports=1,
                           registered_read=True, name="lb_intra")
        nxt_col = (_zx(mbx, 8) + 1)[0:7]
        mem.io.r0_addr <<= mux(at[LDA], mbx, nxt_col)
        mem.io.r0_en <<= at[LDA] | at[LDB]
        mem.io.w0_addr <<= mbx
        mem.io.w0_data <<= cat(*top_w, *cbot)
        mem.io.w0_en <<= at[WR]
        dout = mem.io.r0_data

        # ------------------------------------------------------------- the updates
        io.t_ready <<= at[IDLE]
        take = io.t_valid & at[IDLE]
        tb = io.t_b
        with if_(take):
            for k in range(16):
                with if_(io.t_a == k):
                    mode[k] <<= tb[0:4]
            with if_(io.t_a == 16):
                a <<= tb[0:13]
                mbx <<= tb[13:20]
                kind <<= tb[20:23]
                m16 <<= tb[23:25]
                mc <<= tb[25:27]
                av <<= tb[27:31]
                state <<= _U(LDA, 3)
        with if_(at[LDA]):
            # the corner: column x - 1's entry before x - 1 overwrote it, the
            # macroblock before's above
            corner <<= cat(smp(above, 15), smp(above, 23), smp(above, 31))
            state <<= _U(LDB, 3)
        with if_(at[LDB]):
            above <<= dout
            state <<= _U(LDC, 3)
        with if_(at[LDC]):
            ar <<= dout[0:32]
            for i in range(16):
                top_w[i] <<= smp(above, i)
                left_w[i] <<= smp(left, i)
            n <<= _U(0, 7)
            state <<= _U(SETUP, 3)
        with if_(at[SETUP]):
            pa <<= pl.io.a
            pb <<= pl.io.b
            pc <<= pl.io.c
            with if_(n == 0):
                dc16 <<= pl.io.dc
            state <<= _U(RUN, 3)
        with if_(go):
            n1 = (n + 1)[0:7]
            n <<= n1
            with if_((n1 == 64) | (n1 == 80)):
                state <<= _U(SETUP, 3)
            with if_(n1 == 96):
                state <<= _U(WR, 3)
            # what later rows read of this one
            with if_(luma):
                with if_(row == 3):
                    for c in range(4):
                        with if_(bx == c):
                            for i in range(4):
                                top_w[4 * c + i] <<= s[i]
                    for k in range(9):
                        with if_((bx == k % 3) & (by == k // 3)):
                            crn[k] <<= s[3]
                with if_(i4):
                    # Intra_4x4: the block's right column goes in when its last row does,
                    # so its own rows predict from the column to its left
                    for j in range(3):
                        with if_(row == j):
                            ltmp[j] <<= s[3]
                    with if_(row == 3):
                        for r in range(4):
                            with if_(by == r):
                                for j in range(3):
                                    left_w[4 * r + j] <<= ltmp[j]
                                left_w[4 * r + 3] <<= s[3]
                with if_(~i4):
                    for j in range(16):
                        with if_(cat(row, by) == j):
                            left_w[j] <<= s[3]
            with if_(~luma):
                for p in range(2):
                    with if_(cpl == p):
                        with if_(cx == 1):
                            for j in range(8):
                                with if_(cat(row, cy) == j):
                                    crt[8 * p + j] <<= s[3]
                        with if_((cy == 1) & (row == 3)):
                            for c in range(2):
                                with if_(cx == c):
                                    for i in range(4):
                                        cbot[8 * p + 4 * c + i] <<= s[i]
        with if_(at[WR]):
            left <<= cat(*left_w, *crt)
            state <<= _U(IDLE, 3)
        with if_(io.restart):
            state <<= _U(IDLE, 3)
