"""The transform — ARCH-XF-001: one block's coefficients in, rows of samples out.

    coefficient buffer   64 x 12 bits in zig-zag order and a 64-bit written
                         mask; an unwritten position reads as zero, and the
                         mask is cleared when pass 1 has read the block
    pass unit            DEC-IDCT-001's one-dimensional pass on eight values in
                         two pipeline stages, modulo 2^33 (below)
    pass 1               column u = 0..7 per cycle -> the 17-bit g[0..7][u],
                         shifted into the eight rows of the transposition array
    pass 2               row y = 0..7 per cycle out of row 0 of the array,
                         which then shifts up; clamped samples to the output
    output register      one row and its tags, IO-OUT-001

The front end writes coefficients (`cw_*`) only while `coef_free` is high and
says a block is complete with `blk_done` and the block's tags (ARCH-TOP-001).
Pass 1 starts once the block is complete and pass 2 of the block before has
issued its last row; the buffer is free again from the cycle after pass 1 reads
its eighth column, so the front end decodes the next block while pass 2 runs.
`abort` (a refusal, DEC-ERR-001) empties everything that is in flight.

One block with no output stall: a start cycle, eight issues of pass 1, each
column landing in the array one cycle after its issue, then eight issues of
pass 2, each row in the output register one cycle after its issue.

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test,
from `designs/jpegdec/ndf/` alone. Committed source, not a build artifact:
nothing in the flow regenerates this file; `designs/jpegdec/build/` is where
generated files go, and `scripts/flow.sh --design jpegdec impl-gate` is the
stage that re-measures it. The column selection is DEC-ZZ-001's order written
out, since capture runs no Python.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac


# ── the pass unit, DEC-IDCT-001 ───────────────────────────────────────────
#
# No state: `stage1` is the first pipeline stage (the input sums and the twelve
# constant products), `stage2` the second (their combination), each wrapped in a
# module of its own (`PassFirst`, `PassSecond`), and `Transform` below holds the
# register between them. One instance of each serves both passes; only the
# inputs and the rounding constant differ.
#
#     even part    m  = (d2 + d6) x 4433     e2 = m - d6 x 15137    e3 = m + d2 x 6270
#                  e0 = (d0 + d4) x 8192 + 2^(s-1)    e1 = (d0 - d4) x 8192 + 2^(s-1)
#                  a0 = e0 + e3   a1 = e1 + e2   a2 = e1 - e2   a3 = e0 - e3
#     odd part     z5 = (d7 + d3 + d5 + d1) x 9633
#                  z1 = -(d7 + d1) x 7373              z2 = -(d5 + d3) x 20995
#                  z3 = z5 - (d7 + d3) x 16069         z4 = z5 - (d5 + d1) x 3196
#                  b0 = d7 x 2446 + z1 + z3            b1 = d5 x 16819 + z2 + z4
#                  b2 = d3 x 25172 + z2 + z3           b3 = d1 x 12299 + z1 + z4
#     out          a0+b3, a1+b2, a2+b1, a3+b0, a3-b0, a2-b1, a1-b2, a0-b3
#
# The rounding constant 2^(s-1) of DEC-IDCT-001 is added once, into e0 and e1:
# every output holds exactly one of them. All arithmetic is modulo 2^33, which is
# exact (ARCH-XF-001, D-0011): with every coefficient in -2048..2047
# (DEC-RANGE-001) no output exceeds 28 signed bits before pass 1's shift, nor 33
# before pass 2's, so the wrapped intermediates cancel and the kept bits are the
# true ones. Signed values are two's complement in `bits[33]`; a negative constant
# is a subtraction.

# DEC-IDCT-001's twelve multipliers, round(c x 2^13).
K_0_298631336 = 2446
K_0_390180644 = 3196
K_0_541196100 = 4433
K_0_765366865 = 6270
K_0_899976223 = 7373
K_1_175875602 = 9633
K_1_501321110 = 12299
K_1_847759065 = 15137
K_1_961570560 = 16069
K_2_053119869 = 16819
K_2_562915447 = 20995
K_3_072711026 = 25172


@ac.struct
class PassIn:
    """Eight inputs of one pass, two's complement in 33 bits."""

    d0: ac.bits[33]
    d1: ac.bits[33]
    d2: ac.bits[33]
    d3: ac.bits[33]
    d4: ac.bits[33]
    d5: ac.bits[33]
    d6: ac.bits[33]
    d7: ac.bits[33]


@ac.struct
class Stage1:
    """The pipeline register between the two stages: fourteen 33-bit values."""

    e0: ac.bits[33]
    e1: ac.bits[33]
    m: ac.bits[33]
    m6: ac.bits[33]
    m2: ac.bits[33]
    z1p: ac.bits[33]
    z2p: ac.bits[33]
    z3p: ac.bits[33]
    z4p: ac.bits[33]
    z5p: ac.bits[33]
    p1: ac.bits[33]
    p3: ac.bits[33]
    p5: ac.bits[33]
    p7: ac.bits[33]


@ac.struct
class PassOut:
    """Eight outputs of one pass, before the rounding shift."""

    o0: ac.bits[33]
    o1: ac.bits[33]
    o2: ac.bits[33]
    o3: ac.bits[33]
    o4: ac.bits[33]
    o5: ac.bits[33]
    o6: ac.bits[33]
    o7: ac.bits[33]


def sext12(x: ac.bits[12]) -> ac.bits[33]:
    """A 12-bit two's-complement value, extended to 33 bits."""
    w: ac.bits[33] = x
    r: ac.bits[33] = (w ^ 2048) - 2048
    return r


def sext17(x: ac.bits[17]) -> ac.bits[33]:
    """A 17-bit two's-complement value, extended to 33 bits."""
    w: ac.bits[33] = x
    r: ac.bits[33] = (w ^ 65536) - 65536
    return r


def stage1(d: PassIn, pass2: ac.u1) -> Stage1:
    """The first stage: input sums and the constant products. DEC-IDCT-001's
    shift is s = 11 in pass 1 and 18 in pass 2; 2^(s-1) is added here, once."""
    half: ac.bits[33] = 1024
    if pass2:
        half = 131072
    t = Stage1()
    t.e0 = ((d.d0 + d.d4) << 13) + half
    t.e1 = ((d.d0 - d.d4) << 13) + half
    t.m = (d.d2 + d.d6) * K_0_541196100
    t.m6 = d.d6 * K_1_847759065
    t.m2 = d.d2 * K_0_765366865
    t.z1p = (d.d7 + d.d1) * K_0_899976223
    t.z2p = (d.d5 + d.d3) * K_2_562915447
    t.z3p = (d.d7 + d.d3) * K_1_961570560
    t.z4p = (d.d5 + d.d1) * K_0_390180644
    t.z5p = ((d.d7 + d.d3) + (d.d5 + d.d1)) * K_1_175875602
    t.p1 = d.d1 * K_1_501321110
    t.p3 = d.d3 * K_3_072711026
    t.p5 = d.d5 * K_2_053119869
    t.p7 = d.d7 * K_0_298631336
    return t


def stage2(s: Stage1) -> PassOut:
    """The second stage: the even and odd parts combined, rounding included."""
    e2 = s.m - s.m6
    e3 = s.m + s.m2
    a0 = s.e0 + e3
    a3 = s.e0 - e3
    a1 = s.e1 + e2
    a2 = s.e1 - e2
    z3 = s.z5p - s.z3p
    z4 = s.z5p - s.z4p
    b0 = (s.p7 + z3) - s.z1p
    b1 = (s.p5 + z4) - s.z2p
    b2 = (s.p3 + z3) - s.z2p
    b3 = (s.p1 + z4) - s.z1p
    r = PassOut()
    r.o0 = a0 + b3
    r.o1 = a1 + b2
    r.o2 = a2 + b1
    r.o3 = a3 + b0
    r.o4 = a3 - b0
    r.o5 = a2 - b1
    r.o6 = a1 - b2
    r.o7 = a0 - b3
    return r


def pick33(sel: ac.u1, a: ac.bits[33], b: ac.bits[33]) -> ac.bits[33]:
    """a when sel, else b."""
    r: ac.bits[33] = b
    if sel:
        r = a
    return r


@ac.module
def PassFirst(d: PassIn, pass2: ac.u1) -> Stage1:
    """The pass unit's first stage as a module of its own: pure arithmetic, so
    `lec` proves it by itself, apart from the transform's control."""
    return stage1(d, pass2)


@ac.module
def PassSecond(s: Stage1) -> PassOut:
    """The pass unit's second stage, likewise."""
    return stage2(s)


def sample(o: ac.bits[33]) -> ac.u8:
    """Pass 2's output to a sample: p = o >> 18, then min(255, max(0, p + 128)).

    p fits 15 signed bits (ARCH-XF-001), so p + 128 does too, and its bit 14
    is its sign."""
    p: ac.bits[15] = o[18:33]
    q: ac.bits[15] = p + 128
    r: ac.u8 = q[0:8]
    if q[14:15]:
        r = 0
    elif q[8:14] != 0:
        r = 255
    return r


@ac.struct
class XfOut:
    """What the transform shows the front end, and the decoder's row ports."""

    coef_free: ac.u1        # ARCH-TOP-001: the front end may write a coefficient
    idle: ac.u1             # nothing held: no block, no pass, no row
    out_valid: ac.u1        # IO-OUT-001
    out_data: ac.bits[64]
    out_comp: ac.u2
    out_x: ac.u16
    out_y: ac.u16
    out_mask: ac.u8


def sel8(u: ac.u3, x0: ac.bits[12], x1: ac.bits[12], x2: ac.bits[12], x3: ac.bits[12],
         x4: ac.bits[12], x5: ac.bits[12], x6: ac.bits[12], x7: ac.bits[12]) -> ac.bits[12]:
    """One of eight values, by the column index."""
    r: ac.bits[12] = x0
    match u:
        case 1:
            r = x1
        case 2:
            r = x2
        case 3:
            r = x3
        case 4:
            r = x4
        case 5:
            r = x5
        case 6:
            r = x6
        case 7:
            r = x7
        case _:
            r = x0
    return r


def widen16(x: ac.u3) -> ac.u16:
    """A row index as a 16-bit coordinate offset."""
    r: ac.u16 = x
    return r


def row_mask(x: ac.u16, pw: ac.u16) -> ac.u8:
    """IO-OUT-001: bit i set when x + i < the plane's width, for x < width."""
    rem = pw - x
    m: ac.u8 = 255
    if rem < 8:
        one: ac.u8 = 1
        r3: ac.u3 = rem[0:3]
        m = (one << r3) - 1
    return m


@ac.module
def Transform(cw_en: ac.u1, cw_k: ac.u6, cw_val: ac.bits[12],
              blk_done: ac.u1, blk_comp: ac.u2, blk_x: ac.u16, blk_y: ac.u16,
              blk_pw: ac.u16, blk_ph: ac.u16,
              abort: ac.u1, out_ready: ac.u1) -> XfOut:
    # ── the coefficient buffer ───────────────────────────────────────────
    # A value is read only through its mask bit, and the mask is reset, so the
    # values need no reset (ARCH-RESET-001).
    coef: ac.table[64, ac.bits[12]]
    mask: ac.bits[64] = 0
    full: ac.u1 = 0                 # a complete block waits for pass 1
    # The tags of the block in the buffer, and of the block in pass 2.
    t1_comp: ac.u2 = 0
    t1_x: ac.u16 = 0
    t1_y: ac.u16 = 0
    t1_pw: ac.u16 = 0
    t1_ph: ac.u16 = 0
    t2_comp: ac.u2 = 0
    t2_x: ac.u16 = 0
    t2_y: ac.u16 = 0
    t2_pw: ac.u16 = 0
    t2_ph: ac.u16 = 0

    # ── the two passes ───────────────────────────────────────────────────
    p1_on: ac.u1 = 0
    p1_cnt: ac.u3 = 0               # the next column of pass 1
    p2_on: ac.u1 = 0
    p2_cnt: ac.u3 = 0               # the next row of pass 2

    # ── the transposition array: eight rows of eight 17-bit values ──────
    # Value x of a row is bits 17x .. 17x+16. Written before read: no reset.
    arr0: ac.bits[136]
    arr1: ac.bits[136]
    arr2: ac.bits[136]
    arr3: ac.bits[136]
    arr4: ac.bits[136]
    arr5: ac.bits[136]
    arr6: ac.bits[136]
    arr7: ac.bits[136]

    # ── the register between the pass unit's stages, and its tags ───────
    s1_valid: ac.u1 = 0
    s1_pass2: ac.u1 = 0             # 0: a column of pass 1, 1: a row of pass 2
    s1: Stage1 = Stage1()
    s1_emit: ac.u1 = 0              # a pass-2 row that lies inside its plane
    s1_comp: ac.u2 = 0
    s1_x: ac.u16 = 0
    s1_y: ac.u16 = 0
    s1_mask: ac.u8 = 0

    # ── the output register, IO-OUT-001 ─────────────────────────────────
    o_valid: ac.u1 = 0
    o_data: ac.bits[64] = 0
    o_comp: ac.u2 = 0
    o_x: ac.u16 = 0
    o_y: ac.u16 = 0
    o_mask: ac.u8 = 0

    # ── this cycle's decisions ───────────────────────────────────────────
    # A pass-1 column always lands in the array. A pass-2 row moves to the
    # output register when that is free, or is dropped when it lies outside
    # its plane (IO-OUT-001: such a row is not sent); otherwise it waits, and
    # so does the next issue.
    o_free = (not o_valid) or out_ready
    s1_to_out = s1_valid and s1_pass2 and s1_emit and o_free
    s1_drain = s1_valid and ((not s1_pass2) or (not s1_emit) or o_free)
    s1_free = (not s1_valid) or s1_drain
    col_landing = s1_valid and not s1_pass2
    issue1 = p1_on and s1_free
    issue2 = p2_on and s1_free and not col_landing
    last1 = issue1 and p1_cnt == 7
    last2 = issue2 and p2_cnt == 7
    start1 = full and not p1_on and not p2_on

    # ── pass 1's inputs: column u = p1_cnt, F[v][u] at its zig-zag position ─
    f0 = sel8(
        p1_cnt,
        coef[0] if mask[0:1] else 0,
        coef[1] if mask[1:2] else 0,
        coef[5] if mask[5:6] else 0,
        coef[6] if mask[6:7] else 0,
        coef[14] if mask[14:15] else 0,
        coef[15] if mask[15:16] else 0,
        coef[27] if mask[27:28] else 0,
        coef[28] if mask[28:29] else 0)
    f1 = sel8(
        p1_cnt,
        coef[2] if mask[2:3] else 0,
        coef[4] if mask[4:5] else 0,
        coef[7] if mask[7:8] else 0,
        coef[13] if mask[13:14] else 0,
        coef[16] if mask[16:17] else 0,
        coef[26] if mask[26:27] else 0,
        coef[29] if mask[29:30] else 0,
        coef[42] if mask[42:43] else 0)
    f2 = sel8(
        p1_cnt,
        coef[3] if mask[3:4] else 0,
        coef[8] if mask[8:9] else 0,
        coef[12] if mask[12:13] else 0,
        coef[17] if mask[17:18] else 0,
        coef[25] if mask[25:26] else 0,
        coef[30] if mask[30:31] else 0,
        coef[41] if mask[41:42] else 0,
        coef[43] if mask[43:44] else 0)
    f3 = sel8(
        p1_cnt,
        coef[9] if mask[9:10] else 0,
        coef[11] if mask[11:12] else 0,
        coef[18] if mask[18:19] else 0,
        coef[24] if mask[24:25] else 0,
        coef[31] if mask[31:32] else 0,
        coef[40] if mask[40:41] else 0,
        coef[44] if mask[44:45] else 0,
        coef[53] if mask[53:54] else 0)
    f4 = sel8(
        p1_cnt,
        coef[10] if mask[10:11] else 0,
        coef[19] if mask[19:20] else 0,
        coef[23] if mask[23:24] else 0,
        coef[32] if mask[32:33] else 0,
        coef[39] if mask[39:40] else 0,
        coef[45] if mask[45:46] else 0,
        coef[52] if mask[52:53] else 0,
        coef[54] if mask[54:55] else 0)
    f5 = sel8(
        p1_cnt,
        coef[20] if mask[20:21] else 0,
        coef[22] if mask[22:23] else 0,
        coef[33] if mask[33:34] else 0,
        coef[38] if mask[38:39] else 0,
        coef[46] if mask[46:47] else 0,
        coef[51] if mask[51:52] else 0,
        coef[55] if mask[55:56] else 0,
        coef[60] if mask[60:61] else 0)
    f6 = sel8(
        p1_cnt,
        coef[21] if mask[21:22] else 0,
        coef[34] if mask[34:35] else 0,
        coef[37] if mask[37:38] else 0,
        coef[47] if mask[47:48] else 0,
        coef[50] if mask[50:51] else 0,
        coef[56] if mask[56:57] else 0,
        coef[59] if mask[59:60] else 0,
        coef[61] if mask[61:62] else 0)
    f7 = sel8(
        p1_cnt,
        coef[35] if mask[35:36] else 0,
        coef[36] if mask[36:37] else 0,
        coef[48] if mask[48:49] else 0,
        coef[49] if mask[49:50] else 0,
        coef[57] if mask[57:58] else 0,
        coef[58] if mask[58:59] else 0,
        coef[62] if mask[62:63] else 0,
        coef[63] if mask[63:64] else 0)

    # ── pass 2's inputs: row 0 of the array ─────────────────────────────
    g0 = arr0[0:17]
    g1 = arr0[17:34]
    g2 = arr0[34:51]
    g3 = arr0[51:68]
    g4 = arr0[68:85]
    g5 = arr0[85:102]
    g6 = arr0[102:119]
    g7 = arr0[119:136]

    # One pass unit for both passes (ARCH-XF-001): its inputs are pass 2's
    # while pass 2 runs and pass 1's otherwise; the two never run together.
    pin = PassIn(d0=pick33(p2_on, sext17(g0), sext12(f0)),
                 d1=pick33(p2_on, sext17(g1), sext12(f1)),
                 d2=pick33(p2_on, sext17(g2), sext12(f2)),
                 d3=pick33(p2_on, sext17(g3), sext12(f3)),
                 d4=pick33(p2_on, sext17(g4), sext12(f4)),
                 d5=pick33(p2_on, sext17(g5), sext12(f5)),
                 d6=pick33(p2_on, sext17(g6), sext12(f6)),
                 d7=pick33(p2_on, sext17(g7), sext12(f7)))
    first = PassFirst(pin, p2_on)
    res = PassSecond(s1)

    # ── pass 2's tags for the row it issues, IO-OUT-001 ─────────────────
    row_y = t2_y + widen16(p2_cnt)
    row_emit = t2_x < t2_pw and row_y < t2_ph
    row_bits = row_mask(t2_x, t2_pw)

    # ── the row of samples leaving the pass unit ────────────────────────
    samples = ac.concat(sample(res.o7), sample(res.o6), sample(res.o5), sample(res.o4),
                        sample(res.o3), sample(res.o2), sample(res.o1), sample(res.o0))

    @ac.rule
    def buffer() -> None:
        # ARCH-XF-001: one write per cycle from the front end; the mask records
        # it, and is cleared when pass 1 reads the eighth column.
        if cw_en:
            coef[cw_k] = cw_val
        one: ac.bits[64] = 1
        if abort or last1:
            mask = 0
            full = 0
        elif cw_en:
            mask = mask | (one << cw_k)
        if blk_done and not abort:
            full = 1
            t1_comp = blk_comp
            t1_x = blk_x
            t1_y = blk_y
            t1_pw = blk_pw
            t1_ph = blk_ph

    @ac.rule
    def passes() -> None:
        if abort:
            p1_on = 0
            p2_on = 0
        elif start1:
            p1_on = 1
            p1_cnt = 0
        elif issue1:
            p1_cnt = p1_cnt + 1
            if last1:
                p1_on = 0
                p2_on = 1
                p2_cnt = 0
                t2_comp = t1_comp
                t2_x = t1_x
                t2_y = t1_y
                t2_pw = t1_pw
                t2_ph = t1_ph
        elif issue2:
            p2_cnt = p2_cnt + 1
            if last2:
                p2_on = 0

    @ac.rule
    def pipeline() -> None:
        if abort:
            s1_valid = 0
        elif issue1:
            s1_valid = 1
            s1_pass2 = 0
            s1 = first
        elif issue2:
            s1_valid = 1
            s1_pass2 = 1
            s1 = first
            s1_emit = 1 if row_emit else 0
            s1_comp = t2_comp
            s1_x = t2_x
            s1_y = row_y
            s1_mask = row_bits
        elif s1_drain:
            s1_valid = 0

    @ac.rule
    def transpose() -> None:
        # Pass 1: g[y][u] enters row y at its top, so after eight columns
        # value u of row y sits at bits 17u .. 17u+16. Pass 2: rows move up.
        if col_landing:
            arr0 = ac.concat(res.o0[11:28], arr0[17:136])
            arr1 = ac.concat(res.o1[11:28], arr1[17:136])
            arr2 = ac.concat(res.o2[11:28], arr2[17:136])
            arr3 = ac.concat(res.o3[11:28], arr3[17:136])
            arr4 = ac.concat(res.o4[11:28], arr4[17:136])
            arr5 = ac.concat(res.o5[11:28], arr5[17:136])
            arr6 = ac.concat(res.o6[11:28], arr6[17:136])
            arr7 = ac.concat(res.o7[11:28], arr7[17:136])
        elif issue2:
            arr0 = arr1
            arr1 = arr2
            arr2 = arr3
            arr3 = arr4
            arr4 = arr5
            arr5 = arr6
            arr6 = arr7

    @ac.rule
    def output() -> None:
        if abort:
            o_valid = 0
        elif s1_to_out:
            o_valid = 1
            o_data = samples
            o_comp = s1_comp
            o_x = s1_x
            o_y = s1_y
            o_mask = s1_mask
        elif out_ready:
            o_valid = 0

    return XfOut(
        coef_free=0 if full else 1,
        idle=0 if (full or p1_on or p2_on or s1_valid or o_valid) else 1,
        out_valid=o_valid,
        out_data=o_data,
        out_comp=o_comp,
        out_x=o_x,
        out_y=o_y,
        out_mask=o_mask,
    )
