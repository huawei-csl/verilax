"""The front end, ARCH-FE-001, in Spire HDL: bytes in, one dequantised coefficient at a time out.

The same front end as `hw/frontend.py`, state for state; that file's docstring
says what each part is and why. It parses the marker segments of DEC-SCOPE-001
one byte per cycle, stores the tables they carry, decodes the entropy-coded
data one bit per cycle (DEC-HUFF-001, DEC-COEF-001), predicts DC (DEC-DC-001),
dequantises one coefficient per cycle with one multiplier (`Dequant`, a module
of its own) and checks it against DEC-RANGE-001, and writes it at its zig-zag
position into the transform's coefficient buffer (ARCH-TOP-001). It refuses,
by DEC-ERR-001, every stream the golden model refuses, and then looks for the
next SOI.

How Spire spells it, against `hw/`:

* **The tables are Spire memories** (`MemoryPrimitive`): `qtab` 256 x 8,
  `hend` 64 x 17, `hoff` 64 x 9, `hval` 348 x 8, one write port and one
  asynchronous read port each, out of the reset (ARCH-RESET-001: written
  before read). `hw/`'s `ac.table`s are flip-flops in its Verilog; these are
  Verilog memories, which `synth` and ORFS's synthesis map to flip-flops,
  since the flow binds no memory macro for this design (D-0010).
* **The Rule is `if_`/`elif_` on the state.** pyCircuit's Rule reads a value
  assigned earlier in the same Rule; a Spire source reads every register's
  present value. `hw/` already compares against snapshots taken at the top of
  its Rule wherever it also advances a register (`c`, `blk_pending`), and no
  other read follows a write of the same register in one cycle, so the two
  agree. The Rule's locals (`fail`, `code`, the table write strobes) are wires
  with a default, assigned in the branches as in `hw/`.
* The registered outputs are cleared at the top of the step (`cw_en <<= 0`
  ...) and set in the branches: a later assignment wins, as in the Rule.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import elif_, else_, if_
from spire.expr import Register, Wire, mux
from spire.primitives.primitive_memory import MemoryPrimitive

from common import add, b1, cat_hi, k, mul, pick, shl, shr, sub, sx, zx
from spire_hier import block

# ── the states (hw/frontend.py) ────────────────────────────────────────────
S_SEEK = 0          # discard bytes up to FF D8 (DEC-ERR-001)
S_MARK = 1          # FF expected
S_MCODE = 2         # a marker code, or a fill FF
S_LEN1 = 3          # the segment length, high byte
S_LEN2 = 4          # low byte; dispatch on the marker
S_SKIP = 5          # APPn, COM: skipped without effect (DEC-SCOPE-001)
S_DQT_HDR = 6       # Pq, Tq
S_DQT_VAL = 7       # 64 table entries
S_DHT_HDR = 8       # Tc, Th
S_DHT_CNT = 9       # L1 .. L16
S_DHT_SYM = 10      # the symbols
S_SOF = 11          # the frame header
S_DRI = 12          # the restart interval
S_SOS = 13          # the scan header
S_BLK = 14          # start a block
S_HUFF = 15         # one bit of a Huffman code per cycle
S_SYM = 16          # the decoded symbol
S_RECV = 17         # one bit of a coefficient's value per cycle
S_DEQ = 18          # dequantise and write the coefficient
S_BEND = 19         # a block is complete; the next block, component or MCU
S_SEEKM = 20        # after an interval: RSTm or EOI expected
S_EOI = 21          # EOI seen: wait for the transform to empty

# ── the classes of refusal, DEC-ERR-001 (informative) ─────────────────────
E_MARKER = 1
E_LENGTH = 2
E_FRAME = 3
E_TABLE = 4
E_SCAN = 5
E_HUFF = 6
E_SYMBOL = 7
E_RANGE = 8
E_INTERVAL = 9

# ARCH-FE-001's stores and DEC-HUFF-001's bounds (hw/frontend.py).
QTAB_DEPTH = 256
HTAB_DEPTH = 64
CODE_END_BITS = 17
CODE_OFF_BITS = 9
SYMBOL_STORE = 348          # DC0 at 0..11, DC1 at 12..23, AC0 at 24..185, AC1 at 186..347
DC_SYMBOLS_MAX = 12
AC_SYMBOLS_MAX = 162
COEF_NEG = 2048             # DEC-RANGE-001: -2048 <= f <= 2047
COEF_MAX = 2047


# ── pure helpers (hw/frontend.py's) ───────────────────────────────────────

def set3(v, i, x):
    """A three-bit set with bit i replaced by x (bit 2 for i >= 2)."""
    return mux(i == 0, cat_hi(v[1:3], x),
               mux(i == 1, cat_hi(v[2:3], x, v[0:1]), cat_hi(x, v[0:2])))


def flag4(i):
    """The one-bit set {i}."""
    return shl(k(1, 4), i, 4, "flag4")


def sym_base(t):
    """Where table t's symbols start in hval (ARCH-FE-001)."""
    return pick(t, [k(0, 9), k(12, 9), k(24, 9), k(186, 9)])


def mcu_last(size, two):
    """The index of the last MCU along one axis: ceil(size / (8 x factor)) - 1."""
    s = zx(size, 17)
    n = mux(two, zx(add(s, k(15, 17), 17)[4:17], 17), zx(add(s, k(7, 17), 17)[3:17], 17))
    return sub(n, k(1, 17), 17)[0:13]


def plane_size(size, half):
    """DEC-OUT-001: ceil(size x 1 / 2) for a subsampled axis, else size."""
    s = zx(size, 17)
    return mux(half, zx(add(s, k(1, 17), 17)[1:17], 17), s)[0:16]


def origin(m, two, i):
    """A block's first sample along one axis: 8 (m x factor + i)."""
    w = zx(m, 17)
    w = mux(two, add(cat_hi(w[0:16], k(0, 1)), zx(i, 17), 17), w)
    return cat_hi(w[0:13], k(0, 3))


def extend(v, s, name):
    """DEC-COEF-001: s bits v as a signed value, v - 2^s + 1 when below 2^(s-1)."""
    w = zx(v, 12)
    s1 = sub(s, k(1, 4), 4)
    top = shr(v, s1, 11, f"{name}_top")[0:1]
    low = add(sub(w, shl(k(1, 12), s, 12, f"{name}_bit"), 12), k(1, 12), 12)
    return mux(s == 0, k(0, 12), mux(top, w, low))


def in_range(f):
    """DEC-RANGE-001: -2048 <= f <= 2047, that is f + 2048 below 4096."""
    return add(f, k(COEF_NEG, 21), 21) < COEF_NEG + COEF_MAX + 1


class Dequant(Component):
    """ARCH-FE-001's one multiplier: a 13-bit signed value times an 8-bit entry,
    exact in 21 bits, two's complement. A module of its own, as in hw/, so `lec`
    proves the arithmetic apart from the front end's control."""

    def __init__(self):
        self.io = IORecord(
            q=Input(UInt(13)),
            e=Input(UInt(8)),
            f=Output(UInt(21)),
        )
        self.elaborate()

    def elaborate(self):
        self.io.f <<= mul(sx(self.io.q, 21), zx(self.io.e, 21), 21)


class Frontend(Component):
    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()),
            in_data=Input(UInt(8)),
            coef_free=Input(Bool()),
            xf_idle=Input(Bool()),
            in_ready=Output(Bool()),        # IO-IN-001
            cw_en=Output(Bool()),           # a coefficient write, ARCH-TOP-001
            cw_k=Output(UInt(6)),
            cw_val=Output(UInt(12)),
            blk_done=Output(Bool()),        # a block is complete, with its tags
            blk_comp=Output(UInt(2)),
            blk_x=Output(UInt(16)),
            blk_y=Output(UInt(16)),
            blk_pw=Output(UInt(16)),
            blk_ph=Output(UInt(16)),
            abort=Output(Bool()),           # a refusal: the transform drops what it holds
            done=Output(Bool()),            # IO-STAT-001: frame_done
            error=Output(Bool()),           # DEC-ERR-001: frame_error
            error_code=Output(UInt(4)),
            frame_width=Output(UInt(16)),   # IO-STAT-001: the frame outputs
            frame_height=Output(UInt(16)),
            frame_ncomp=Output(UInt(2)),
            frame_h0=Output(UInt(2)),
            frame_v0=Output(UInt(2)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name: Register(UInt(w), init=0, name=name)   # noqa: E731

        # ── control ──────────────────────────────────────────────────────
        st = R(5, "st")
        ff = R(1, "ff")                     # S_SEEK: the last byte was FF
        marker = R(8, "marker")
        sl = R(16, "sl")                    # bytes left in the segment
        cnt = R(8, "cnt")                   # position inside a segment's structure
        tsel = R(2, "tsel")                 # the table a DQT or DHT is writing

        # ── a DHT being read: DEC-HUFF-001's construction ────────────────
        hcode = R(17, "hcode")              # the first code of the next length
        hk = R(12, "hk")                    # symbols so far in this table
        nsym = R(8, "nsym")

        # ── the frame and scan headers ───────────────────────────────────
        sof_seen = R(1, "sof_seen")
        width = R(16, "width")
        height = R(16, "height")
        ncomp3 = R(1, "ncomp3")             # three components, else one
        h0 = R(2, "h0")                     # the first component's factors as decoded
        v0 = R(2, "v0")
        cid0, cid1, cid2 = R(8, "cid0"), R(8, "cid1"), R(8, "cid2")
        tq0, tq1, tq2 = R(8, "tq0"), R(8, "tq1"), R(8, "tq2")   # Tq as the frame header gives it
        restart = R(16, "restart")
        fr_ncomp = R(2, "fr_ncomp")         # IO-STAT-001's frame outputs, from the end of
        fr_h0 = R(2, "fr_h0")               # the frame header to the next SOI
        fr_v0 = R(2, "fr_v0")
        qdef = R(4, "qdef")                 # tables defined in this stream
        hdef = R(4, "hdef")
        tdv = R(3, "tdv")                   # per component: its DC table, its AC table
        tav = R(3, "tav")
        tqs0, tqs1, tqs2 = R(2, "tqs0"), R(2, "tqs1"), R(2, "tqs2")

        # ── the scan ─────────────────────────────────────────────────────
        mx = R(13, "mx")
        my = R(13, "my")
        ci = R(2, "ci")
        bxi = R(1, "bxi")
        byi = R(1, "byi")
        rcnt = R(16, "rcnt")                # MCUs left in this restart interval
        ridx = R(3, "ridx")                 # the next RSTm
        eoi_next = R(1, "eoi_next")         # S_SEEKM expects EOI, else RSTm
        pred0, pred1, pred2 = R(13, "pred0"), R(13, "pred1"), R(13, "pred2")   # DEC-DC-001

        # ── the entropy-coded bits ───────────────────────────────────────
        cbyte = R(8, "cbyte")               # the current byte, next bit at the top
        nbits = R(4, "nbits")               # bits left in it
        ffp = R(1, "ffp")                   # an FF read, its next byte pending

        # ── a block being decoded ────────────────────────────────────────
        is_ac = R(1, "is_ac")
        kz = R(7, "k")                      # the zig-zag position of the next coefficient
        hc = R(16, "hc")                    # the code so far
        hl = R(5, "hl")                     # its length
        hidx = R(9, "hidx")                 # the symbol's place in hval
        ssz = R(4, "ssz")                   # the coefficient's size (category)
        rv = R(11, "rv")                    # its bits so far
        rn = R(4, "rn")                     # bits still to read

        # ── the tables, ARCH-FE-001: written before read, so no reset ───
        qtab = MemoryPrimitive(UInt(8), QTAB_DEPTH, name="qtab")
        hend = MemoryPrimitive(UInt(CODE_END_BITS), HTAB_DEPTH, name="hend")
        hoff = MemoryPrimitive(UInt(CODE_OFF_BITS), HTAB_DEPTH, name="hoff")
        hval = MemoryPrimitive(UInt(8), SYMBOL_STORE, name="hval")

        # ── registered outputs ───────────────────────────────────────────
        cw_en = R(1, "cw_en")
        cw_k = R(6, "cw_k")
        cw_val = R(12, "cw_val")
        blk_done = R(1, "blk_done")
        blk_comp = R(2, "blk_comp")
        blk_x, blk_y = R(16, "blk_x"), R(16, "blk_y")
        blk_pw, blk_ph = R(16, "blk_pw"), R(16, "blk_ph")
        abort = R(1, "abort")
        done = R(1, "done")
        err = R(1, "err")
        ecode = R(4, "ecode")

        # ── this cycle ───────────────────────────────────────────────────
        entropy = (st == S_HUFF) | (st == S_RECV)
        ready = (st < S_BLK) | (st == S_SEEKM) | (entropy & (nbits == 0))
        take = io.in_valid & ready
        b = io.in_data
        bit = cbyte[7:8]

        # The block in hand: its component's factors, tables and place.
        luma = ci == 0
        h2 = h0 == 2
        v2 = v0 == 2
        tsel_h = cat_hi(is_ac, mux(is_ac, pick(ci, [tav[0:1], tav[1:2], tav[2:3]]),
                                   pick(ci, [tdv[0:1], tdv[1:2], tdv[2:3]])))
        tq_ci = pick(ci, [tqs0, tqs1, tqs2])
        pred_ci = pick(ci, [pred0, pred1, pred2])
        blk_x0 = origin(mx, h2 & luma, bxi)
        blk_y0 = origin(my, v2 & luma, byi)
        pw = plane_size(width, h2 & ~luma)
        ph = plane_size(height, v2 & ~luma)
        mxl = mcu_last(width, h2)
        myl = mcu_last(height, v2)
        comp_last = (ci == 2) | ~ncomp3
        hval.io.read_addr <<= mux(hidx < SYMBOL_STORE, hidx, k(0, 9))
        hsym = hval.io.read_data
        # S_DEQ's operands, DEC-DC-001 and DEC-COEF-001: the decoded value, plus the
        # prediction for a DC coefficient; times its table entry (ARCH-FE-001).
        dq_val = sx(extend(rv, ssz, "ext"), 13)
        dq_q = mux(is_ac, dq_val, add(pred_ci, dq_val, 13))
        qtab.io.read_addr <<= cat_hi(tq_ci, kz[0:6])
        dq = block(Dequant, "jpegdec_dequant")
        dq.io.q <<= dq_q
        dq.io.e <<= qtab.io.read_data
        dq_f = dq.io.f
        # S_HUFF's look-up: one length per cycle against one stored end.
        c2 = cat_hi(hc[0:15], bit)
        tidx = cat_hi(tsel_h, hl[0:4])
        hend.io.read_addr <<= tidx
        hoff.io.read_addr <<= tidx
        # Wires built here, outside every branch: a wire's assignment inside an
        # `if_` would take the branch's condition.
        tsel_flag = flag4(tsel)
        lim = shl(k(1, 17), add(cnt[0:5], k(1, 5), 5), 17, "lim")

        # The step's locals: the refusal, and the table writes.
        fail = Wire(Bool(), name="fail")
        code = Wire(UInt(4), name="code")
        q_we = Wire(Bool(), name="q_we")
        q_idx = Wire(UInt(8), name="q_idx")
        h_we = Wire(Bool(), name="h_we")
        h_idx = Wire(UInt(6), name="h_idx")
        h_end = Wire(UInt(CODE_END_BITS), name="h_end")
        h_off = Wire(UInt(CODE_OFF_BITS), name="h_off")
        v_we = Wire(Bool(), name="v_we")
        v_idx = Wire(UInt(9), name="v_idx")
        for w in (fail, code, q_we, q_idx, h_we, h_idx, h_end, h_off, v_we, v_idx):
            w <<= 0

        b16 = zx(b, 16)
        rid8 = zx(ridx, 8)
        sl1 = sub(sl, k(1, 16), 16)
        c = cnt
        c1 = add(c, k(1, 8), 8)
        blk_pending = blk_done

        def refuse(cls):
            nonlocal fail, code
            fail <<= 1
            code <<= cls

        def next_segment():
            """S_MARK when the segment is used up, else the next table's header."""
            return sl1 == 0

        cw_en <<= 0
        blk_done <<= 0
        abort <<= 0
        done <<= 0
        err <<= 0

        with if_(st == S_SEEK):
            # DEC-ERR-001: bytes up to FF D8 are discarded; D8 starts a stream
            # with no table and no frame header.
            with if_(take):
                with if_((ff == 1) & (b == 0xD8)):
                    st <<= S_MARK
                    for r in (sof_seen, qdef, hdef, restart, width, height, ncomp3,
                              fr_ncomp, fr_h0, fr_v0):
                        r <<= 0
                ff <<= b == 0xFF
        with elif_(st == S_MARK):
            with if_(take):
                with if_(b == 0xFF):
                    st <<= S_MCODE
                with else_():
                    refuse(E_MARKER)
        with elif_(st == S_MCODE):
            # DEC-SCOPE-001's markers; an FF here is a fill byte.
            with if_(take & (b != 0xFF)):
                marker <<= b
                with if_((b == 0xDB) | (b == 0xC4) | (b == 0xC0) | (b == 0xDD) | (b == 0xDA)
                         | (b == 0xFE) | ((b >= 0xE0) & (b <= 0xEF))):
                    st <<= S_LEN1
                with else_():
                    refuse(E_MARKER)
        with elif_(st == S_LEN1):
            with if_(take):
                sl <<= cat_hi(b, k(0, 8))
                st <<= S_LEN2
        with elif_(st == S_LEN2):
            with if_(take):
                length = sl | b16
                rest = sub(length, k(2, 16), 16)
                sl <<= rest
                cnt <<= 0
                to_mark = rest == 0
                with if_(length < 2):
                    refuse(E_LENGTH)
                with elif_(marker == 0xDB):
                    st <<= mux(to_mark, k(S_MARK, 5), k(S_DQT_HDR, 5))
                with elif_(marker == 0xC4):
                    st <<= mux(to_mark, k(S_MARK, 5), k(S_DHT_HDR, 5))
                with elif_(marker == 0xC0):
                    with if_(sof_seen == 1):
                        refuse(E_FRAME)
                    with elif_(rest < 6):
                        refuse(E_LENGTH)
                    with else_():
                        st <<= S_SOF
                with elif_(marker == 0xDD):
                    with if_(rest != 2):
                        refuse(E_LENGTH)
                    with else_():
                        st <<= S_DRI
                with elif_(marker == 0xDA):
                    with if_(sof_seen == 0):
                        refuse(E_SCAN)
                    with elif_(to_mark):
                        refuse(E_LENGTH)
                    with else_():
                        st <<= S_SOS
                with else_():
                    st <<= mux(to_mark, k(S_MARK, 5), k(S_SKIP, 5))
        with elif_(st == S_SKIP):
            with if_(take):
                sl <<= sl1
                with if_(sl1 == 0):
                    st <<= S_MARK
        with elif_(st == S_DQT_HDR):
            with if_(take):
                sl <<= sl1
                with if_((b[4:8] != 0) | (b[0:4] > 3) | (sl1 < 64)):
                    refuse(E_TABLE)
                with else_():
                    tsel <<= b[0:2]
                    cnt <<= 0
                    st <<= S_DQT_VAL
        with elif_(st == S_DQT_VAL):
            with if_(take):
                sl <<= sl1
                q_we <<= 1
                q_idx <<= cat_hi(tsel, c[0:6])
                cnt <<= c1
                with if_(c == 63):
                    qdef <<= qdef | tsel_flag
                    st <<= mux(next_segment(), k(S_MARK, 5), k(S_DQT_HDR, 5))
        with elif_(st == S_DHT_HDR):
            with if_(take):
                sl <<= sl1
                with if_((b[4:8] > 1) | (b[0:4] > 1) | (sl1 == 0)):
                    refuse(E_TABLE)
                with else_():
                    tsel <<= cat_hi(b[4:5], b[0:1])
                    hcode <<= 0
                    hk <<= 0
                    cnt <<= 0
                    st <<= S_DHT_CNT
        with elif_(st == S_DHT_CNT):
            # DEC-HUFF-001, one length per byte: the codes of length l are
            # [hcode, hcode + L[l]), and no more than 2^l of them may exist.
            with if_(take):
                sl <<= sl1
                end = add(hcode, b, 17)
                total = add(hk, b, 12)
                h_we <<= 1
                h_idx <<= cat_hi(tsel, c[0:4])
                h_end <<= end
                h_off <<= sub(add(sym_base(tsel), hk[0:9], 9), hcode[0:9], 9)
                hk <<= total
                hcode <<= cat_hi(end[0:16], k(0, 1))
                cnt <<= c1
                tot16 = zx(total, 16)
                limit = mux(tsel[1:2], k(AC_SYMBOLS_MAX, 12), k(DC_SYMBOLS_MAX, 12))
                with if_(end > lim):
                    refuse(E_TABLE)
                with elif_(c == 15):
                    # D-0008: a table no larger than its alphabet.
                    with if_((total > limit) | (tot16 > sl1)):
                        refuse(E_TABLE)
                    with elif_(total == 0):
                        hdef <<= hdef | tsel_flag
                        st <<= mux(next_segment(), k(S_MARK, 5), k(S_DHT_HDR, 5))
                    with else_():
                        nsym <<= total[0:8]
                        cnt <<= 0
                        st <<= S_DHT_SYM
                with elif_(sl1 == 0):
                    refuse(E_TABLE)
        with elif_(st == S_DHT_SYM):
            with if_(take):
                sl <<= sl1
                v_we <<= 1
                v_idx <<= add(sym_base(tsel), c, 9)
                cnt <<= c1
                with if_(c1 == nsym):
                    hdef <<= hdef | tsel_flag
                    st <<= mux(next_segment(), k(S_MARK, 5), k(S_DHT_HDR, 5))
        with elif_(st == S_SOF):
            with if_(take):
                sl <<= sl1
                cnt <<= c1
                with if_(c == 0):
                    with if_(b != 8):
                        refuse(E_FRAME)
                with elif_(c == 1):
                    height <<= cat_hi(b, height[0:8])
                with elif_(c == 2):
                    height <<= cat_hi(height[8:16], b)
                with elif_(c == 3):
                    width <<= cat_hi(b, width[0:8])
                with elif_(c == 4):
                    width <<= cat_hi(width[8:16], b)
                with elif_(c == 5):
                    ncomp3 <<= b == 3
                    with if_(((b != 1) & (b != 3)) | (width == 0) | (height == 0)):
                        refuse(E_FRAME)
                    with elif_(sl1 != mul(b16, k(3, 16), 16)):
                        refuse(E_LENGTH)
                with elif_(c == 6):
                    cid0 <<= b
                with elif_(c == 7):
                    # DEC-SCOPE-001: one component is taken as 1 x 1.
                    h0 <<= 1
                    v0 <<= 1
                    with if_(ncomp3 == 1):
                        h0 <<= b[4:6]
                        v0 <<= b[0:2]
                        with if_(~((b[4:8] == 1) | (b[4:8] == 2)) | ~((b[0:4] == 1) | (b[0:4] == 2))):
                            refuse(E_FRAME)
                with elif_(c == 8):
                    tq0 <<= b
                with elif_(c == 9):
                    cid1 <<= b
                with elif_(c == 10):
                    with if_(b != 0x11):
                        refuse(E_FRAME)
                with elif_(c == 11):
                    tq1 <<= b
                with elif_(c == 12):
                    cid2 <<= b
                with elif_(c == 13):
                    with if_(b != 0x11):
                        refuse(E_FRAME)
                with else_():
                    tq2 <<= b
                with if_((sl1 == 0) & ~fail):
                    sof_seen <<= 1
                    fr_ncomp <<= mux(ncomp3, k(3, 2), k(1, 2))
                    fr_h0 <<= h0
                    fr_v0 <<= v0
                    st <<= S_MARK
        with elif_(st == S_DRI):
            with if_(take):
                sl <<= sl1
                cnt <<= c1
                with if_(c == 0):
                    restart <<= cat_hi(b, restart[0:8])
                with else_():
                    restart <<= cat_hi(restart[8:16], b)
                    st <<= S_MARK
        with elif_(st == S_SOS):
            with if_(take):
                sl <<= sl1
                cnt <<= c1
                comps2 = mux(ncomp3, k(6, 8), k(2, 8))
                nfb = mux(ncomp3, k(3, 8), k(1, 8))
                sosrest = mux(ncomp3, k(9, 16), k(5, 16))
                j = sub(c, k(1, 8), 8)[1:3]
                with if_(c == 0):
                    with if_(b != nfb):
                        refuse(E_SCAN)
                    with elif_(sl1 != sosrest):
                        refuse(E_LENGTH)
                with elif_(c <= comps2):
                    with if_(c[0:1] == 1):
                        with if_(b != pick(j, [cid0, cid1, cid2])):
                            refuse(E_SCAN)
                    with else_():
                        tq = pick(j, [tq0, tq1, tq2])
                        td = b[4:8]
                        ta = b[0:4]
                        tbit = lambda v, i: pick(i, [v[0:1], v[1:2], v[2:3], v[3:4]])  # noqa: E731
                        with if_((tq > 3) | (tbit(qdef, tq[0:2]) == 0) | (td > 1)
                                 | (tbit(hdef, td[0:2]) == 0)
                                 | (ta > 1) | (tbit(hdef, ta[0:2] | 2) == 0)):
                            refuse(E_SCAN)
                        tdv <<= set3(tdv, j, td[0:1])
                        tav <<= set3(tav, j, ta[0:1])
                        with if_(j == 0):
                            tqs0 <<= tq[0:2]
                        with elif_(j == 1):
                            tqs1 <<= tq[0:2]
                        with else_():
                            tqs2 <<= tq[0:2]
                with elif_(c == add(comps2, k(1, 8), 8)):
                    with if_(b != 0):
                        refuse(E_SCAN)
                with elif_(c == add(comps2, k(2, 8), 8)):
                    with if_(b != 63):
                        refuse(E_SCAN)
                with else_():
                    with if_(b != 0):
                        refuse(E_SCAN)
                    # The scan starts: DEC-PROC-001's first MCU.
                    for r in (mx, my, ci, bxi, byi, pred0, pred1, pred2, ridx, nbits, ffp):
                        r <<= 0
                    rcnt <<= restart
                    st <<= S_BLK
        with elif_(st == S_BLK):
            is_ac <<= 0
            kz <<= 0
            hc <<= 0
            hl <<= 0
            st <<= S_HUFF
        with elif_(entropy):
            with if_(nbits == 0):
                # A byte of entropy-coded data: FF 00 is a data FF, FF FF a
                # fill byte, FF and anything else a marker inside an interval.
                with if_(take):
                    with if_(ffp == 1):
                        with if_(b == 0):
                            cbyte <<= 0xFF
                            nbits <<= 8
                            ffp <<= 0
                        with elif_(b != 0xFF):
                            refuse(E_INTERVAL)
                    with elif_(b == 0xFF):
                        ffp <<= 1
                    with else_():
                        cbyte <<= b
                        nbits <<= 8
            with else_():
                cbyte <<= cat_hi(cbyte[0:7], k(0, 1))
                nbits <<= sub(nbits, k(1, 4), 4)
                with if_(st == S_HUFF):
                    # ARCH-FE-001: one length per cycle against one stored end.
                    with if_(zx(c2, 17) < hend.io.read_data):
                        hidx <<= add(c2[0:9], hoff.io.read_data, 9)
                        st <<= S_SYM
                    with elif_(hl == 15):
                        refuse(E_HUFF)
                    with else_():
                        hc <<= c2
                        hl <<= add(hl, k(1, 5), 5)
                with else_():
                    rv <<= cat_hi(rv[0:10], bit)
                    with if_(rn == 1):
                        st <<= S_DEQ
                    rn <<= sub(rn, k(1, 4), 4)
        with elif_(st == S_SYM):
            sym = hsym
            r4 = sym[4:8]
            s4 = sym[0:4]
            rv <<= 0
            with if_(is_ac == 0):
                # DEC-COEF-001: a DC symbol is a category 0..11.
                ssz <<= s4
                rn <<= s4
                with if_(sym > 11):
                    refuse(E_SYMBOL)
                with elif_(s4 == 0):
                    st <<= S_DEQ
                with else_():
                    st <<= S_RECV
            with elif_(s4 == 0):
                k16 = add(kz, k(16, 7), 7)
                with if_(r4 == 15):
                    # ZRL: sixteen zeros. Reaching 64 exactly ends the block.
                    with if_(k16 > 64):
                        refuse(E_SYMBOL)
                    with elif_(k16 == 64):
                        st <<= S_BEND
                    with else_():
                        kz <<= k16
                        hc <<= 0
                        hl <<= 0
                        st <<= S_HUFF
                with elif_(r4 == 0):
                    st <<= S_BEND            # EOB
                with else_():
                    refuse(E_SYMBOL)
            with else_():
                kr = add(kz, r4, 7)
                with if_((kr > 63) | (s4 > 10)):
                    refuse(E_SYMBOL)
                with else_():
                    kz <<= kr
                    ssz <<= s4
                    rn <<= s4
                    st <<= S_RECV
        with elif_(st == S_DEQ):
            # DEC-DC-001, DEC-COEF-001, DEC-RANGE-001; ARCH-FE-001's multiplier.
            with if_(~in_range(dq_f)):
                refuse(E_RANGE)
            with elif_(io.coef_free):
                cw_en <<= 1
                cw_k <<= kz[0:6]
                cw_val <<= dq_f[0:12]
                hc <<= 0
                hl <<= 0
                with if_(is_ac == 0):
                    with if_(ci == 0):
                        pred0 <<= dq_q
                    with elif_(ci == 1):
                        pred1 <<= dq_q
                    with else_():
                        pred2 <<= dq_q
                    is_ac <<= 1
                    kz <<= 1
                    st <<= S_HUFF
                with elif_(kz == 63):
                    st <<= S_BEND
                with else_():
                    kz <<= add(kz, k(1, 7), 7)
                    st <<= S_HUFF
        with elif_(st == S_BEND):
            # The block goes to the transform; DEC-PROC-001's next block.
            blk_done <<= 1
            blk_comp <<= ci
            blk_x <<= blk_x0
            blk_y <<= blk_y0
            blk_pw <<= pw
            blk_ph <<= ph
            st <<= S_BLK
            with if_(luma & h2 & (bxi == 0)):
                bxi <<= 1
            with elif_(luma & v2 & (byi == 0)):
                bxi <<= 0
                byi <<= 1
            with elif_(~comp_last):
                ci <<= add(ci, k(1, 2), 2)
                bxi <<= 0
                byi <<= 0
            with else_():
                ci <<= 0
                bxi <<= 0
                byi <<= 0
                with if_((mx == mxl) & (my == myl)):
                    eoi_next <<= 1
                    nbits <<= 0
                    st <<= S_SEEKM
                with else_():
                    with if_(mx == mxl):
                        mx <<= 0
                        my <<= add(my, k(1, 13), 13)
                    with else_():
                        mx <<= add(mx, k(1, 13), 13)
                    with if_((restart != 0) & (rcnt == 1)):
                        eoi_next <<= 0
                        nbits <<= 0
                        st <<= S_SEEKM
                    with else_():
                        rcnt <<= sub(rcnt, k(1, 16), 16)
        with elif_(st == S_SEEKM):
            # The interval is complete: what is left of its data is discarded
            # up to the marker, which must be the next RSTm, or EOI after the
            # last MCU (DEC-PROC-001, DEC-ERR-001).
            with if_(take):
                with if_(ffp == 1):
                    with if_(b == 0):
                        ffp <<= 0
                    with elif_((b == 0xD9) & (eoi_next == 1)):
                        ffp <<= 0
                        st <<= S_EOI
                    with elif_((eoi_next == 0) & (b == (rid8 | 0xD0))):
                        ffp <<= 0
                        ridx <<= add(ridx, k(1, 3), 3)
                        rcnt <<= restart
                        pred0 <<= 0
                        pred1 <<= 0
                        pred2 <<= 0
                        st <<= S_BLK
                    with elif_(b != 0xFF):
                        refuse(E_INTERVAL)
                with elif_(b == 0xFF):
                    ffp <<= 1
        with else_():
            # S_EOI: IO-STAT-001, after the last row has been taken.
            with if_(io.xf_idle & ~blk_pending):
                done <<= 1
                ff <<= 0
                st <<= S_SEEK

        with if_(fail):
            st <<= S_SEEK
            err <<= 1
            ecode <<= code
            abort <<= 1
            ff <<= take & (b == 0xFF)

        qtab.io.write_enable <<= q_we
        qtab.io.write_addr <<= q_idx
        qtab.io.write_data <<= b
        for m in (hend, hoff):
            m.io.write_enable <<= h_we
            m.io.write_addr <<= h_idx
        hend.io.write_data <<= h_end
        hoff.io.write_data <<= h_off
        hval.io.write_enable <<= v_we
        hval.io.write_addr <<= mux(v_idx < SYMBOL_STORE, v_idx, k(0, 9))
        hval.io.write_data <<= b

        io.in_ready <<= ready
        io.cw_en <<= cw_en
        io.cw_k <<= cw_k
        io.cw_val <<= cw_val
        io.blk_done <<= blk_done
        io.blk_comp <<= blk_comp
        io.blk_x <<= blk_x
        io.blk_y <<= blk_y
        io.blk_pw <<= blk_pw
        io.blk_ph <<= blk_ph
        io.abort <<= abort
        io.done <<= done
        io.error <<= err
        io.error_code <<= ecode
        io.frame_width <<= width
        io.frame_height <<= height
        io.frame_ncomp <<= fr_ncomp
        io.frame_h0 <<= fr_h0
        io.frame_v0 <<= fr_v0
