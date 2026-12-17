"""The transform, ARCH-XF-001, in Spire HDL: one block's coefficients in, rows of samples out.

The same transform as `hw/transform.py`, part for part; that file's docstring
says what each part is and why:

    coefficient buffer   64 x 12 bits in zig-zag order and a 64-bit written
                         mask; an unwritten position reads as zero, and the
                         mask is cleared when pass 1 has read the block
    pass unit            DEC-IDCT-001's one-dimensional pass on eight values in
                         two pipeline stages, modulo 2^33 (`PassFirst`,
                         `PassSecond`, a module each, one instance each)
    pass 1               column u = 0..7 per cycle -> the 17-bit g[0..7][u],
                         shifted into the eight rows of the transposition array
    pass 2               row y = 0..7 per cycle out of row 0 of the array,
                         which then shifts up; clamped samples to the output
    output register      one row and its tags, IO-OUT-001

How Spire spells it, against `hw/`:

* **The coefficient buffer is 64 registers**, not a Spire memory: pass 1 reads
  eight of its entries in every cycle, each through its mask bit, so it is no
  memory with one read port. Each entry is a `Register(..., reset=False)`
  written when `cw_k` names it (ARCH-RESET-001: read only through the mask,
  which is reset), as `hw/`'s `ac.table` is flip-flops written by index.
* **DEC-ZZ-001's column selection is a table here**: `ZZ_COLUMNS` lists, for
  each row of the block, the zig-zag positions of its eight columns, and the
  loop builds the eight selections `hw/` writes out position by position.
* The pass unit's arithmetic is `common.py`'s: every sum, difference and
  product modulo 2^33 (ARCH-XF-001, D-0011), as in `hw/`.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import elif_, if_
from spire.expr import Register, mux

from common import add, cat_hi, k, mul, pick, shl, sub, sx, zx
from spire_hier import block

# DEC-IDCT-001's twelve multipliers, round(c x 2^13) (hw/transform.py).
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

PASS_BITS = 33              # the pass unit's arithmetic, modulo 2^33
COEF_BITS = 12              # a coefficient, two's complement
G_BITS = 17                 # pass 1's output, g = o >> 11
PASS1_SHIFT = 11
PASS2_SHIFT = 18
P_BITS = PASS_BITS - PASS2_SHIFT

STAGE1 = ("e0", "e1", "m", "m6", "m2", "z1p", "z2p", "z3p", "z4p", "z5p", "p1", "p3", "p5", "p7")

# DEC-ZZ-001: F[v][u] is the coefficient at zig-zag position ZZ[v][u].
ZZ_COLUMNS = (
    (0, 1, 5, 6, 14, 15, 27, 28),
    (2, 4, 7, 13, 16, 26, 29, 42),
    (3, 8, 12, 17, 25, 30, 41, 43),
    (9, 11, 18, 24, 31, 40, 44, 53),
    (10, 19, 23, 32, 39, 45, 52, 54),
    (20, 22, 33, 38, 46, 51, 55, 60),
    (21, 34, 37, 47, 50, 56, 59, 61),
    (35, 36, 48, 49, 57, 58, 62, 63),
)

N = PASS_BITS


class PassFirst(Component):
    """The pass unit's first stage: the input sums and the twelve constant products.
    DEC-IDCT-001's shift is s = 11 in pass 1 and 18 in pass 2; 2^(s-1) is added
    here, once, into e0 and e1. No state."""

    def __init__(self):
        self.io = IORecord(
            **{f"d{i}": Input(UInt(N)) for i in range(8)},
            pass2=Input(Bool()),
            **{n: Output(UInt(N)) for n in STAGE1},
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        d = [getattr(io, f"d{i}") for i in range(8)]
        half = mux(io.pass2, k(1 << (PASS2_SHIFT - 1), N), k(1 << (PASS1_SHIFT - 1), N))

        def a(x, y):
            return add(x, y, N)

        def times(x, c):
            return mul(x, k(c, N), N)

        io.e0 <<= a(cat_hi(a(d[0], d[4])[0:N - 13], k(0, 13)), half)
        io.e1 <<= a(cat_hi(sub(d[0], d[4], N)[0:N - 13], k(0, 13)), half)
        io.m <<= times(a(d[2], d[6]), K_0_541196100)
        io.m6 <<= times(d[6], K_1_847759065)
        io.m2 <<= times(d[2], K_0_765366865)
        io.z1p <<= times(a(d[7], d[1]), K_0_899976223)
        io.z2p <<= times(a(d[5], d[3]), K_2_562915447)
        io.z3p <<= times(a(d[7], d[3]), K_1_961570560)
        io.z4p <<= times(a(d[5], d[1]), K_0_390180644)
        io.z5p <<= times(a(a(d[7], d[3]), a(d[5], d[1])), K_1_175875602)
        io.p1 <<= times(d[1], K_1_501321110)
        io.p3 <<= times(d[3], K_3_072711026)
        io.p5 <<= times(d[5], K_2_053119869)
        io.p7 <<= times(d[7], K_0_298631336)


class PassSecond(Component):
    """The pass unit's second stage: the even and odd parts combined, rounding
    included. No state."""

    def __init__(self):
        self.io = IORecord(
            **{n: Input(UInt(N)) for n in STAGE1},
            **{f"o{i}": Output(UInt(N)) for i in range(8)},
        )
        self.elaborate()

    def elaborate(self):
        s = self.io

        def a(x, y):
            return add(x, y, N)

        def m(x, y):
            return sub(x, y, N)

        e2 = m(s.m, s.m6)
        e3 = a(s.m, s.m2)
        a0 = a(s.e0, e3)
        a3 = m(s.e0, e3)
        a1 = a(s.e1, e2)
        a2 = m(s.e1, e2)
        z3 = m(s.z5p, s.z3p)
        z4 = m(s.z5p, s.z4p)
        b0 = m(a(s.p7, z3), s.z1p)
        b1 = m(a(s.p5, z4), s.z2p)
        b2 = m(a(s.p3, z3), s.z2p)
        b3 = m(a(s.p1, z4), s.z1p)
        s.o0 <<= a(a0, b3)
        s.o1 <<= a(a1, b2)
        s.o2 <<= a(a2, b1)
        s.o3 <<= a(a3, b0)
        s.o4 <<= m(a3, b0)
        s.o5 <<= m(a2, b1)
        s.o6 <<= m(a1, b2)
        s.o7 <<= m(a0, b3)


def sample(o):
    """Pass 2's output to a sample: p = o >> 18, then min(255, max(0, p + 128)).
    p fits 15 signed bits (ARCH-XF-001), so p + 128 does too, and its bit 14 is
    its sign."""
    q = add(o[PASS2_SHIFT:N], k(128, P_BITS), P_BITS)
    return mux(q[14:15], k(0, 8), mux(q[8:14] != 0, k(255, 8), q[0:8]))


def row_mask(x, pw):
    """IO-OUT-001: bit i set when x + i < the plane's width, for x < width."""
    rem = sub(pw, x, 16)
    low = sub(shl(k(1, 8), rem[0:3], 8, "row_bit"), k(1, 8), 8)
    return mux(rem < 8, low, k(255, 8))


class Transform(Component):
    def __init__(self):
        self.io = IORecord(
            cw_en=Input(Bool()),
            cw_k=Input(UInt(6)),
            cw_val=Input(UInt(COEF_BITS)),
            blk_done=Input(Bool()),
            blk_comp=Input(UInt(2)),
            blk_x=Input(UInt(16)),
            blk_y=Input(UInt(16)),
            blk_pw=Input(UInt(16)),
            blk_ph=Input(UInt(16)),
            abort=Input(Bool()),
            out_ready=Input(Bool()),
            coef_free=Output(Bool()),       # ARCH-TOP-001: the front end may write a coefficient
            idle=Output(Bool()),            # nothing held: no block, no pass, no row
            out_valid=Output(Bool()),       # IO-OUT-001
            out_data=Output(UInt(64)),
            out_comp=Output(UInt(2)),
            out_x=Output(UInt(16)),
            out_y=Output(UInt(16)),
            out_mask=Output(UInt(8)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name: Register(UInt(w), init=0, name=name)   # noqa: E731

        # ── the coefficient buffer ───────────────────────────────────────
        # A value is read only through its mask bit, and the mask is reset, so the
        # values need no reset (ARCH-RESET-001).
        coef = [Register(UInt(COEF_BITS), name=f"coef{i}", reset=False) for i in range(64)]
        mask = R(64, "mask")
        full = R(1, "full")                 # a complete block waits for pass 1
        # The tags of the block in the buffer, and of the block in pass 2.
        t1 = {n: R(w, f"t1_{n}") for n, w in (("comp", 2), ("x", 16), ("y", 16), ("pw", 16), ("ph", 16))}
        t2 = {n: R(w, f"t2_{n}") for n, w in (("comp", 2), ("x", 16), ("y", 16), ("pw", 16), ("ph", 16))}

        # ── the two passes ───────────────────────────────────────────────
        p1_on = R(1, "p1_on")
        p1_cnt = R(3, "p1_cnt")             # the next column of pass 1
        p2_on = R(1, "p2_on")
        p2_cnt = R(3, "p2_cnt")             # the next row of pass 2

        # ── the transposition array: eight rows of eight 17-bit values ──
        # Value x of a row is bits 17x .. 17x+16. Written before read: no reset.
        arr = [Register(UInt(8 * G_BITS), name=f"arr{i}", reset=False) for i in range(8)]

        # ── the register between the pass unit's stages, and its tags ───
        s1_valid = R(1, "s1_valid")
        s1_pass2 = R(1, "s1_pass2")         # 0: a column of pass 1, 1: a row of pass 2
        s1 = {n: R(N, f"s1_{n}") for n in STAGE1}
        s1_emit = R(1, "s1_emit")           # a pass-2 row that lies inside its plane
        s1_comp = R(2, "s1_comp")
        s1_x = R(16, "s1_x")
        s1_y = R(16, "s1_y")
        s1_mask = R(8, "s1_mask")

        # ── the output register, IO-OUT-001 ─────────────────────────────
        o_valid = R(1, "o_valid")
        o_data = R(64, "o_data")
        o_comp = R(2, "o_comp")
        o_x = R(16, "o_x")
        o_y = R(16, "o_y")
        o_mask = R(8, "o_mask")

        # ── this cycle's decisions ───────────────────────────────────────
        # A pass-1 column always lands in the array. A pass-2 row moves to the
        # output register when that is free, or is dropped when it lies outside
        # its plane (IO-OUT-001: such a row is not sent); otherwise it waits, and
        # so does the next issue.
        o_free = ~o_valid | io.out_ready
        s1_to_out = s1_valid & s1_pass2 & s1_emit & o_free
        s1_drain = s1_valid & (~s1_pass2 | ~s1_emit | o_free)
        s1_free = ~s1_valid | s1_drain
        col_landing = s1_valid & ~s1_pass2
        issue1 = p1_on & s1_free
        issue2 = p2_on & s1_free & ~col_landing
        last1 = issue1 & (p1_cnt == 7)
        last2 = issue2 & (p2_cnt == 7)
        start1 = full & ~p1_on & ~p2_on

        # ── pass 1's inputs: column u = p1_cnt, F[v][u] at its zig-zag position ─
        def coef_at(i):
            return mux(mask[i], coef[i], k(0, COEF_BITS))

        f = [pick(p1_cnt, [coef_at(i) for i in row]) for row in ZZ_COLUMNS]

        # ── pass 2's inputs: row 0 of the array ─────────────────────────
        g = [arr[0][G_BITS * x:G_BITS * (x + 1)] for x in range(8)]

        # One pass unit for both passes (ARCH-XF-001): its inputs are pass 2's
        # while pass 2 runs and pass 1's otherwise; the two never run together.
        first = block(PassFirst, "jpegdec_pass_first")
        for i in range(8):
            port = getattr(first.io, f"d{i}")
            port <<= mux(p2_on, sx(g[i], N), sx(f[i], N))
        first.io.pass2 <<= p2_on
        second = block(PassSecond, "jpegdec_pass_second")
        for n in STAGE1:
            port = getattr(second.io, n)
            port <<= s1[n]
        res = [getattr(second.io, f"o{i}") for i in range(8)]

        # ── pass 2's tags for the row it issues, IO-OUT-001 ─────────────────
        row_y = add(t2["y"], p2_cnt, 16)
        row_emit = (t2["x"] < t2["pw"]) & (row_y < t2["ph"])
        row_bits = row_mask(t2["x"], t2["pw"])

        # ── the row of samples leaving the pass unit ────────────────────────
        samples = cat_hi(*[sample(res[i]) for i in (7, 6, 5, 4, 3, 2, 1, 0)])
        written = shl(k(1, 64), io.cw_k, 64, "written")

        # buffer: one write per cycle from the front end; the mask records it,
        # and is cleared when pass 1 reads the eighth column.
        for i in range(64):
            with if_(io.cw_en & (io.cw_k == i)):
                coef[i] <<= io.cw_val
        with if_(io.abort | last1):
            mask <<= 0
            full <<= 0
        with elif_(io.cw_en):
            mask <<= mask | written
        with if_(io.blk_done & ~io.abort):
            full <<= 1
            for n in t1:
                t1[n] <<= getattr(io, f"blk_{n}")

        # passes
        with if_(io.abort):
            p1_on <<= 0
            p2_on <<= 0
        with elif_(start1):
            p1_on <<= 1
            p1_cnt <<= 0
        with elif_(issue1):
            p1_cnt <<= add(p1_cnt, k(1, 3), 3)
            with if_(last1):
                p1_on <<= 0
                p2_on <<= 1
                p2_cnt <<= 0
                for n in t2:
                    t2[n] <<= t1[n]
        with elif_(issue2):
            p2_cnt <<= add(p2_cnt, k(1, 3), 3)
            with if_(last2):
                p2_on <<= 0

        # pipeline
        with if_(io.abort):
            s1_valid <<= 0
        with elif_(issue1):
            s1_valid <<= 1
            s1_pass2 <<= 0
            for n in STAGE1:
                s1[n] <<= getattr(first.io, n)
        with elif_(issue2):
            s1_valid <<= 1
            s1_pass2 <<= 1
            for n in STAGE1:
                s1[n] <<= getattr(first.io, n)
            s1_emit <<= row_emit
            s1_comp <<= t2["comp"]
            s1_x <<= t2["x"]
            s1_y <<= row_y
            s1_mask <<= row_bits
        with elif_(s1_drain):
            s1_valid <<= 0

        # transpose. Pass 1: g[y][u] enters row y at its top, so after eight
        # columns value u of row y sits at bits 17u .. 17u+16. Pass 2: rows move up.
        with if_(col_landing):
            for y in range(8):
                arr[y] <<= cat_hi(res[y][PASS1_SHIFT:PASS1_SHIFT + G_BITS], arr[y][G_BITS:8 * G_BITS])
        with elif_(issue2):
            for y in range(7):
                arr[y] <<= arr[y + 1]

        # output
        with if_(io.abort):
            o_valid <<= 0
        with elif_(s1_to_out):
            o_valid <<= 1
            o_data <<= samples
            o_comp <<= s1_comp
            o_x <<= s1_x
            o_y <<= s1_y
            o_mask <<= s1_mask
        with elif_(io.out_ready):
            o_valid <<= 0

        io.coef_free <<= ~full
        io.idle <<= ~(full | p1_on | p2_on | s1_valid | o_valid)
        io.out_valid <<= o_valid
        io.out_data <<= o_data
        io.out_comp <<= o_comp
        io.out_x <<= o_x
        io.out_y <<= o_y
        io.out_mask <<= o_mask
