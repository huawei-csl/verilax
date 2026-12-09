"""The front end — ARCH-FE-001: bytes in, one dequantised coefficient at a time out.

It parses the marker segments of DEC-SCOPE-001 one byte per cycle, stores the
tables they carry, decodes the entropy-coded data one bit per cycle
(DEC-HUFF-001, DEC-COEF-001), predicts DC (DEC-DC-001), dequantises one
coefficient per cycle with one multiplier and checks it against DEC-RANGE-001,
and writes it at its zig-zag position into the transform's coefficient buffer
(ARCH-TOP-001). It refuses, by DEC-ERR-001, every stream the golden model
refuses, and then looks for the next SOI.

The tables, in flip-flops (D-0010):

    qtab   4 x 64 bytes, index {Tq, zig-zag position}
    hend   per table t = 2 Tc + Th and length l: the end of the code range of
           length l, 17 bits, index {t, l - 1}
    hoff   per table and length: the offset from a code to its symbol, mod 512
    hval   the symbols: DC0 at 0..11, DC1 at 12..23, AC0 at 24..185, AC1 at
           186..347 (D-0008: a table larger than its alphabet is refused)

A Huffman code is decoded as ARCH-FE-001 states: one bit per cycle, `code`
grows by that bit, and the first length at which `code < end[t][l]` is the
code's length; its symbol is `hval[(code + off[t][l]) mod 512]`.

The registered outputs to the transform (`cw_*`, `blk_*`, `abort`) and the
status pulses are written one cycle after the decision that makes them, so no
path crosses into the transform from the byte input. A coefficient is written
only while the transform's buffer is free; otherwise the front end waits.

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test,
from `designs/jpegdec/ndf/` alone. Committed source, not a build artifact:
nothing in the flow regenerates this file; `designs/jpegdec/build/` is where
generated files go, and `scripts/flow.sh --design jpegdec impl-gate` is the
stage that re-measures it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

# ── the states ─────────────────────────────────────────────────────────────
# Header states consume one byte in every cycle (0 .. 13, and SEEKM); the
# entropy states consume a bit, or a byte when no bit is left.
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


@ac.struct
class FeOut:
    """The front end's outputs: to the byte port, to the transform, and status."""

    in_ready: ac.u1         # IO-IN-001
    cw_en: ac.u1            # a coefficient write, ARCH-TOP-001
    cw_k: ac.u6
    cw_val: ac.bits[12]
    blk_done: ac.u1         # a block is complete, with its tags
    blk_comp: ac.u2
    blk_x: ac.u16
    blk_y: ac.u16
    blk_pw: ac.u16
    blk_ph: ac.u16
    abort: ac.u1            # a refusal: the transform drops what it holds
    done: ac.u1             # IO-STAT-001: frame_done
    error: ac.u1            # DEC-ERR-001: frame_error
    error_code: ac.u4
    width: ac.u16           # IO-STAT-001: the frame outputs
    height: ac.u16
    ncomp: ac.u2
    h0: ac.u2
    v0: ac.u2


# ── pure helpers ──────────────────────────────────────────────────────────

def w16(x: ac.u8) -> ac.u16:
    """A byte as a 16-bit number."""
    r: ac.u16 = x
    return r


def w17(x: ac.u16) -> ac.bits[17]:
    """A 16-bit number as a 17-bit one."""
    r: ac.bits[17] = x
    return r


def bit3(v: ac.u3, i: ac.u2) -> ac.u1:
    """Bit i of a three-bit set, one bit per component."""
    r: ac.u1 = v[0:1]
    if i == 1:
        r = v[1:2]
    elif i == 2:
        r = v[2:3]
    return r


def bit4(v: ac.u4, i: ac.u2) -> ac.u1:
    """Bit i of a four-bit set, one bit per table."""
    r: ac.u1 = v[0:1]
    if i == 1:
        r = v[1:2]
    elif i == 2:
        r = v[2:3]
    elif i == 3:
        r = v[3:4]
    return r


def set3(v: ac.u3, i: ac.u2, x: ac.u1) -> ac.u3:
    """A three-bit set with bit i replaced by x."""
    r: ac.u3 = v
    if i == 0:
        r = ac.concat(v[1:3], x)
    elif i == 1:
        r = ac.concat(v[2:3], x, v[0:1])
    else:
        r = ac.concat(x, v[0:2])
    return r


def flag4(i: ac.u2) -> ac.u4:
    """The one-bit set {i}."""
    one: ac.u4 = 1
    return one << i


def pick3(i: ac.u2, x0: ac.u8, x1: ac.u8, x2: ac.u8) -> ac.u8:
    """One of three bytes, by component."""
    r: ac.u8 = x0
    if i == 1:
        r = x1
    elif i == 2:
        r = x2
    return r


def pick3w(i: ac.u2, x0: ac.bits[13], x1: ac.bits[13], x2: ac.bits[13]) -> ac.bits[13]:
    """One of three DC predictions, by component."""
    r: ac.bits[13] = x0
    if i == 1:
        r = x1
    elif i == 2:
        r = x2
    return r


def pick3q(i: ac.u2, x0: ac.u2, x1: ac.u2, x2: ac.u2) -> ac.u2:
    """One of three quantisation-table selectors, by component."""
    r: ac.u2 = x0
    if i == 1:
        r = x1
    elif i == 2:
        r = x2
    return r


def sym_base(t: ac.u2) -> ac.bits[9]:
    """Where table t's symbols start in hval (ARCH-FE-001)."""
    r: ac.bits[9] = 0
    if t == 1:
        r = 12
    elif t == 2:
        r = 24
    elif t == 3:
        r = 186
    return r


def mcu_last(size: ac.u16, two: ac.u1) -> ac.bits[13]:
    """The index of the last MCU along one axis: ceil(size / (8 x factor)) - 1."""
    s: ac.bits[17] = size
    n: ac.bits[17] = (s + 7) >> 3
    if two:
        n = (s + 15) >> 4
    m = n - 1
    r: ac.bits[13] = m[0:13]
    return r


def plane_size(size: ac.u16, half: ac.u1) -> ac.u16:
    """DEC-OUT-001: ceil(size x 1 / 2) for a subsampled axis, else size."""
    s: ac.bits[17] = size
    if half:
        s = (s + 1) >> 1
    r: ac.u16 = s[0:16]
    return r


def origin(m: ac.bits[13], two: ac.u1, i: ac.u1) -> ac.u16:
    """A block's first sample along one axis: 8 (m x factor + i)."""
    w: ac.bits[17] = m
    j: ac.bits[17] = i
    if two:
        w = (w << 1) + j
    p = w << 3
    r: ac.u16 = p[0:16]
    return r


def extend(v: ac.bits[11], s: ac.u4) -> ac.bits[12]:
    """DEC-COEF-001: s bits v as a signed value, v - 2^s + 1 when below 2^(s-1)."""
    w: ac.bits[12] = v
    r: ac.bits[12] = 0
    if s != 0:
        s1 = s - 1
        top = (v >> s1)[0:1]
        one: ac.bits[12] = 1
        r = w
        if not top:
            r = w - (one << s) + 1
    return r


def sext13(x: ac.bits[12]) -> ac.bits[13]:
    """A 12-bit two's-complement value in 13 bits."""
    w: ac.bits[13] = x
    r: ac.bits[13] = (w ^ 2048) - 2048
    return r


def dequant(q: ac.bits[13], e: ac.u8) -> ac.bits[21]:
    """ARCH-FE-001's one multiplier: a 13-bit signed value times an 8-bit entry,
    exact in 21 bits, two's complement."""
    w: ac.bits[21] = q
    s: ac.bits[21] = (w ^ 4096) - 4096
    u: ac.bits[21] = e
    r: ac.bits[21] = s * u
    return r


@ac.module
def Dequant(q: ac.bits[13], e: ac.u8) -> ac.bits[21]:
    """The multiplier as a module of its own: pure arithmetic, so `lec`
    proves it by itself, apart from the front end's control."""
    return dequant(q, e)


def in_range(f: ac.bits[21]) -> ac.u1:
    """DEC-RANGE-001: -2048 <= f <= 2047, that is f + 2048 below 4096."""
    g = f + 2048
    r: ac.u1 = 0
    if g < 4096:
        r = 1
    return r


@ac.module
def Frontend(in_valid: ac.u1, in_data: ac.u8, coef_free: ac.u1, xf_idle: ac.u1) -> FeOut:
    # ── control ──────────────────────────────────────────────────────────
    st: ac.u5 = S_SEEK
    ff: ac.u1 = 0                   # S_SEEK: the last byte was FF
    marker: ac.u8 = 0
    sl: ac.u16 = 0                  # bytes left in the segment
    cnt: ac.u8 = 0                  # position inside a segment's structure
    tsel: ac.u2 = 0                 # the table a DQT or DHT is writing

    # ── a DHT being read: DEC-HUFF-001's construction ────────────────────
    hcode: ac.bits[17] = 0          # the first code of the next length
    hk: ac.bits[12] = 0             # symbols so far in this table
    nsym: ac.u8 = 0

    # ── the frame and scan headers ───────────────────────────────────────
    sof_seen: ac.u1 = 0
    width: ac.u16 = 0
    height: ac.u16 = 0
    ncomp3: ac.u1 = 0               # three components, else one
    h0: ac.u2 = 0                   # the first component's factors as decoded
    v0: ac.u2 = 0
    cid0: ac.u8 = 0
    cid1: ac.u8 = 0
    cid2: ac.u8 = 0
    tq0: ac.u8 = 0                  # Tq as the frame header gives it
    tq1: ac.u8 = 0
    tq2: ac.u8 = 0
    restart: ac.u16 = 0
    fr_ncomp: ac.u2 = 0             # IO-STAT-001's frame outputs, from the end of
    fr_h0: ac.u2 = 0                # the frame header to the next SOI
    fr_v0: ac.u2 = 0
    qdef: ac.u4 = 0                 # tables defined in this stream
    hdef: ac.u4 = 0
    tdv: ac.u3 = 0                  # per component: its DC table, its AC table
    tav: ac.u3 = 0
    tqs0: ac.u2 = 0                 # per component: its quantisation table
    tqs1: ac.u2 = 0
    tqs2: ac.u2 = 0

    # ── the scan ─────────────────────────────────────────────────────────
    mx: ac.bits[13] = 0
    my: ac.bits[13] = 0
    ci: ac.u2 = 0
    bxi: ac.u1 = 0
    byi: ac.u1 = 0
    rcnt: ac.u16 = 0                # MCUs left in this restart interval
    ridx: ac.u3 = 0                 # the next RSTm
    eoi_next: ac.u1 = 0             # S_SEEKM expects EOI, else RSTm
    pred0: ac.bits[13] = 0          # DEC-DC-001, per component
    pred1: ac.bits[13] = 0
    pred2: ac.bits[13] = 0

    # ── the entropy-coded bits ───────────────────────────────────────────
    cbyte: ac.u8 = 0                # the current byte, next bit at the top
    nbits: ac.u4 = 0                # bits left in it
    ffp: ac.u1 = 0                  # an FF read, its next byte pending

    # ── a block being decoded ────────────────────────────────────────────
    is_ac: ac.u1 = 0
    k: ac.u7 = 0                    # the zig-zag position of the next coefficient
    hc: ac.u16 = 0                  # the code so far
    hl: ac.u5 = 0                   # its length
    hidx: ac.bits[9] = 0            # the symbol's place in hval
    ssz: ac.u4 = 0                  # the coefficient's size (category)
    rv: ac.bits[11] = 0             # its bits so far
    rn: ac.u4 = 0                   # bits still to read

    # ── the tables, ARCH-FE-001: written before read, so no reset ───────
    qtab: ac.table[256, ac.u8]
    hend: ac.table[64, ac.bits[17]]
    hoff: ac.table[64, ac.bits[9]]
    hval: ac.table[348, ac.u8]

    # ── registered outputs ───────────────────────────────────────────────
    cw_en: ac.u1 = 0
    cw_k: ac.u6 = 0
    cw_val: ac.bits[12] = 0
    blk_done: ac.u1 = 0
    blk_comp: ac.u2 = 0
    blk_x: ac.u16 = 0
    blk_y: ac.u16 = 0
    blk_pw: ac.u16 = 0
    blk_ph: ac.u16 = 0
    abort: ac.u1 = 0
    done: ac.u1 = 0
    err: ac.u1 = 0
    ecode: ac.u4 = 0

    # ── this cycle ───────────────────────────────────────────────────────
    entropy = st == S_HUFF or st == S_RECV
    ready = st < S_BLK or st == S_SEEKM or (entropy and nbits == 0)
    take = in_valid and ready
    b = in_data
    bit = cbyte[7:8]

    # The block in hand: its component's factors, tables and place.
    luma = ci == 0
    h2 = h0 == 2
    v2 = v0 == 2
    tsel_h = ac.concat(is_ac, bit3(tav, ci) if is_ac else bit3(tdv, ci))
    tq_ci = pick3q(ci, tqs0, tqs1, tqs2)
    pred_ci = pick3w(ci, pred0, pred1, pred2)
    blk_x0 = origin(mx, h2 and luma, bxi)
    blk_y0 = origin(my, v2 and luma, byi)
    pw = plane_size(width, h2 and not luma)
    ph = plane_size(height, v2 and not luma)
    mxl = mcu_last(width, h2)
    myl = mcu_last(height, v2)
    comp_last = ci == 2 or not ncomp3
    hsym = hval[hidx if hidx < 348 else 0]
    # S_DEQ's operands, DEC-DC-001 and DEC-COEF-001: the decoded value, plus the
    # prediction for a DC coefficient; times its table entry (ARCH-FE-001).
    dq_val = sext13(extend(rv, ssz))
    dq_q = pred_ci + dq_val if not is_ac else dq_val
    dq_f = Dequant(dq_q, qtab[ac.concat(tq_ci, k[0:6])])

    @ac.rule
    def step() -> None:
        fail: ac.u1 = 0
        code: ac.u4 = 0
        q_we: ac.u1 = 0
        q_idx: ac.u8 = 0
        h_we: ac.u1 = 0
        h_idx: ac.u6 = 0
        h_end: ac.bits[17] = 0
        h_off: ac.bits[9] = 0
        v_we: ac.u1 = 0
        v_idx: ac.bits[9] = 0
        b16: ac.u16 = b
        rid8: ac.u8 = ridx
        sl1 = sl - 1
        c = cnt
        blk_pending = blk_done
        cw_en = 0
        blk_done = 0
        abort = 0
        done = 0
        err = 0

        if st == S_SEEK:
            # DEC-ERR-001: bytes up to FF D8 are discarded; D8 starts a stream
            # with no table and no frame header.
            if take:
                if ff and b == 0xD8:
                    st = S_MARK
                    sof_seen = 0
                    qdef = 0
                    hdef = 0
                    restart = 0
                    width = 0
                    height = 0
                    ncomp3 = 0
                    fr_ncomp = 0
                    fr_h0 = 0
                    fr_v0 = 0
                ff = 1 if b == 0xFF else 0
        elif st == S_MARK:
            if take:
                if b == 0xFF:
                    st = S_MCODE
                else:
                    fail = 1
                    code = E_MARKER
        elif st == S_MCODE:
            # DEC-SCOPE-001's markers; an FF here is a fill byte.
            if take and b != 0xFF:
                marker = b
                if (b == 0xDB or b == 0xC4 or b == 0xC0 or b == 0xDD or b == 0xDA
                        or b == 0xFE or (b >= 0xE0 and b <= 0xEF)):
                    st = S_LEN1
                else:
                    fail = 1
                    code = E_MARKER
        elif st == S_LEN1:
            if take:
                sl = b16 << 8
                st = S_LEN2
        elif st == S_LEN2:
            if take:
                length = sl | b16
                rest = length - 2
                sl = rest
                cnt = 0
                if length < 2:
                    fail = 1
                    code = E_LENGTH
                elif marker == 0xDB:
                    st = S_MARK if rest == 0 else S_DQT_HDR
                elif marker == 0xC4:
                    st = S_MARK if rest == 0 else S_DHT_HDR
                elif marker == 0xC0:
                    if sof_seen:
                        fail = 1
                        code = E_FRAME
                    elif rest < 6:
                        fail = 1
                        code = E_LENGTH
                    else:
                        st = S_SOF
                elif marker == 0xDD:
                    if rest != 2:
                        fail = 1
                        code = E_LENGTH
                    else:
                        st = S_DRI
                elif marker == 0xDA:
                    if not sof_seen:
                        fail = 1
                        code = E_SCAN
                    elif rest == 0:
                        fail = 1
                        code = E_LENGTH
                    else:
                        st = S_SOS
                else:
                    st = S_MARK if rest == 0 else S_SKIP
        elif st == S_SKIP:
            if take:
                sl = sl1
                if sl1 == 0:
                    st = S_MARK
        elif st == S_DQT_HDR:
            if take:
                sl = sl1
                if b[4:8] != 0 or b[0:4] > 3 or sl1 < 64:
                    fail = 1
                    code = E_TABLE
                else:
                    tsel = b[0:2]
                    cnt = 0
                    st = S_DQT_VAL
        elif st == S_DQT_VAL:
            if take:
                sl = sl1
                q_we = 1
                q_idx = ac.concat(tsel, c[0:6])
                cnt = c + 1
                if c == 63:
                    qdef = qdef | flag4(tsel)
                    st = S_MARK if sl1 == 0 else S_DQT_HDR
        elif st == S_DHT_HDR:
            if take:
                sl = sl1
                if b[4:8] > 1 or b[0:4] > 1 or sl1 == 0:
                    fail = 1
                    code = E_TABLE
                else:
                    tsel = ac.concat(b[4:5], b[0:1])
                    hcode = 0
                    hk = 0
                    cnt = 0
                    st = S_DHT_CNT
        elif st == S_DHT_CNT:
            # DEC-HUFF-001, one length per byte: the codes of length l are
            # [hcode, hcode + L[l]), and no more than 2^l of them may exist.
            if take:
                sl = sl1
                l8: ac.bits[17] = b
                end = hcode + l8
                l5: ac.bits[5] = c[0:5]
                one17: ac.bits[17] = 1
                lim = one17 << (l5 + 1)
                hk12: ac.bits[12] = b
                total = hk + hk12
                h_we = 1
                h_idx = ac.concat(tsel, c[0:4])
                h_end = end
                h_off = (sym_base(tsel) + hk[0:9]) - hcode[0:9]
                hk = total
                hcode = end << 1
                cnt = c + 1
                tot16: ac.u16 = total
                limit: ac.bits[12] = 12
                if tsel[1:2]:
                    limit = 162
                if end > lim:
                    fail = 1
                    code = E_TABLE
                elif c == 15:
                    # D-0008: a table no larger than its alphabet.
                    if total > limit or tot16 > sl1:
                        fail = 1
                        code = E_TABLE
                    elif total == 0:
                        hdef = hdef | flag4(tsel)
                        st = S_MARK if sl1 == 0 else S_DHT_HDR
                    else:
                        nsym = total[0:8]
                        cnt = 0
                        st = S_DHT_SYM
                elif sl1 == 0:
                    fail = 1
                    code = E_TABLE
        elif st == S_DHT_SYM:
            if take:
                sl = sl1
                c9: ac.bits[9] = c
                v_we = 1
                v_idx = sym_base(tsel) + c9
                cnt = c + 1
                if c + 1 == nsym:
                    hdef = hdef | flag4(tsel)
                    st = S_MARK if sl1 == 0 else S_DHT_HDR
        elif st == S_SOF:
            if take:
                sl = sl1
                cnt = c + 1
                if c == 0:
                    if b != 8:
                        fail = 1
                        code = E_FRAME
                elif c == 1:
                    height = ac.concat(b, height[0:8])
                elif c == 2:
                    height = ac.concat(height[8:16], b)
                elif c == 3:
                    width = ac.concat(b, width[0:8])
                elif c == 4:
                    width = ac.concat(width[8:16], b)
                elif c == 5:
                    ncomp3 = 1 if b == 3 else 0
                    if (b != 1 and b != 3) or width == 0 or height == 0:
                        fail = 1
                        code = E_FRAME
                    elif sl1 != b16 * 3:
                        fail = 1
                        code = E_LENGTH
                elif c == 6:
                    cid0 = b
                elif c == 7:
                    # DEC-SCOPE-001: one component is taken as 1 x 1.
                    h0 = 1
                    v0 = 1
                    if ncomp3:
                        h0 = b[4:6]
                        v0 = b[0:2]
                        if not (b[4:8] == 1 or b[4:8] == 2) or not (b[0:4] == 1 or b[0:4] == 2):
                            fail = 1
                            code = E_FRAME
                elif c == 8:
                    tq0 = b
                elif c == 9:
                    cid1 = b
                elif c == 10:
                    if b != 0x11:
                        fail = 1
                        code = E_FRAME
                elif c == 11:
                    tq1 = b
                elif c == 12:
                    cid2 = b
                elif c == 13:
                    if b != 0x11:
                        fail = 1
                        code = E_FRAME
                else:
                    tq2 = b
                if sl1 == 0 and not fail:
                    sof_seen = 1
                    fr_ncomp = 3 if ncomp3 else 1
                    fr_h0 = h0
                    fr_v0 = v0
                    st = S_MARK
        elif st == S_DRI:
            if take:
                sl = sl1
                cnt = c + 1
                if c == 0:
                    restart = ac.concat(b, restart[0:8])
                else:
                    restart = ac.concat(restart[8:16], b)
                    st = S_MARK
        elif st == S_SOS:
            if take:
                sl = sl1
                cnt = c + 1
                comps2: ac.u8 = 6 if ncomp3 else 2
                nfb: ac.u8 = 3 if ncomp3 else 1
                sosrest: ac.u16 = 9 if ncomp3 else 5
                j: ac.u2 = ((c - 1) >> 1)[0:2]
                if c == 0:
                    if b != nfb:
                        fail = 1
                        code = E_SCAN
                    elif sl1 != sosrest:
                        fail = 1
                        code = E_LENGTH
                elif c <= comps2:
                    if c[0:1]:
                        if b != pick3(j, cid0, cid1, cid2):
                            fail = 1
                            code = E_SCAN
                    else:
                        tq = pick3(j, tq0, tq1, tq2)
                        td = b[4:8]
                        ta = b[0:4]
                        if (tq > 3 or not bit4(qdef, tq[0:2]) or td > 1
                                or not bit4(hdef, td[0:2])
                                or ta > 1 or not bit4(hdef, ta[0:2] | 2)):
                            fail = 1
                            code = E_SCAN
                        tdv = set3(tdv, j, td[0:1])
                        tav = set3(tav, j, ta[0:1])
                        if j == 0:
                            tqs0 = tq[0:2]
                        elif j == 1:
                            tqs1 = tq[0:2]
                        else:
                            tqs2 = tq[0:2]
                elif c == comps2 + 1:
                    if b != 0:
                        fail = 1
                        code = E_SCAN
                elif c == comps2 + 2:
                    if b != 63:
                        fail = 1
                        code = E_SCAN
                else:
                    if b != 0:
                        fail = 1
                        code = E_SCAN
                    # The scan starts: DEC-PROC-001's first MCU.
                    mx = 0
                    my = 0
                    ci = 0
                    bxi = 0
                    byi = 0
                    pred0 = 0
                    pred1 = 0
                    pred2 = 0
                    rcnt = restart
                    ridx = 0
                    nbits = 0
                    ffp = 0
                    st = S_BLK
        elif st == S_BLK:
            is_ac = 0
            k = 0
            hc = 0
            hl = 0
            st = S_HUFF
        elif st == S_HUFF or st == S_RECV:
            if nbits == 0:
                # A byte of entropy-coded data: FF 00 is a data FF, FF FF a
                # fill byte, FF and anything else a marker inside an interval.
                if take:
                    if ffp:
                        if b == 0:
                            cbyte = 0xFF
                            nbits = 8
                            ffp = 0
                        elif b != 0xFF:
                            fail = 1
                            code = E_INTERVAL
                    elif b == 0xFF:
                        ffp = 1
                    else:
                        cbyte = b
                        nbits = 8
            else:
                cbyte = cbyte << 1
                nbits = nbits - 1
                if st == S_HUFF:
                    # ARCH-FE-001: one length per cycle against one stored end.
                    c2 = ac.concat(hc[0:15], bit)
                    tidx = ac.concat(tsel_h, hl[0:4])
                    lim_end = hend[tidx]
                    if w17(c2) < lim_end:
                        hidx = c2[0:9] + hoff[tidx]
                        st = S_SYM
                    elif hl == 15:
                        fail = 1
                        code = E_HUFF
                    else:
                        hc = c2
                        hl = hl + 1
                else:
                    rv = ac.concat(rv[0:10], bit)
                    if rn == 1:
                        st = S_DEQ
                    rn = rn - 1
        elif st == S_SYM:
            sym = hsym
            r4 = sym[4:8]
            s4 = sym[0:4]
            rv = 0
            if not is_ac:
                # DEC-COEF-001: a DC symbol is a category 0..11.
                ssz = s4
                rn = s4
                if sym > 11:
                    fail = 1
                    code = E_SYMBOL
                elif s4 == 0:
                    st = S_DEQ
                else:
                    st = S_RECV
            elif s4 == 0:
                k16 = k + 16
                if r4 == 15:
                    # ZRL: sixteen zeros. Reaching 64 exactly ends the block.
                    if k16 > 64:
                        fail = 1
                        code = E_SYMBOL
                    elif k16 == 64:
                        st = S_BEND
                    else:
                        k = k16
                        hc = 0
                        hl = 0
                        st = S_HUFF
                elif r4 == 0:
                    st = S_BEND            # EOB
                else:
                    fail = 1
                    code = E_SYMBOL
            else:
                r7: ac.u7 = r4
                kr = k + r7
                if kr > 63 or s4 > 10:
                    fail = 1
                    code = E_SYMBOL
                else:
                    k = kr
                    ssz = s4
                    rn = s4
                    st = S_RECV
        elif st == S_DEQ:
            # DEC-DC-001, DEC-COEF-001, DEC-RANGE-001; ARCH-FE-001's multiplier.
            q = dq_q
            f = dq_f
            if not in_range(f):
                fail = 1
                code = E_RANGE
            elif coef_free:
                cw_en = 1
                cw_k = k[0:6]
                cw_val = f[0:12]
                hc = 0
                hl = 0
                if not is_ac:
                    if ci == 0:
                        pred0 = q
                    elif ci == 1:
                        pred1 = q
                    else:
                        pred2 = q
                    is_ac = 1
                    k = 1
                    st = S_HUFF
                elif k == 63:
                    st = S_BEND
                else:
                    k = k + 1
                    st = S_HUFF
        elif st == S_BEND:
            # The block goes to the transform; DEC-PROC-001's next block.
            blk_done = 1
            blk_comp = ci
            blk_x = blk_x0
            blk_y = blk_y0
            blk_pw = pw
            blk_ph = ph
            st = S_BLK
            if luma and h2 and bxi == 0:
                bxi = 1
            elif luma and v2 and byi == 0:
                bxi = 0
                byi = 1
            elif not comp_last:
                ci = ci + 1
                bxi = 0
                byi = 0
            else:
                ci = 0
                bxi = 0
                byi = 0
                if mx == mxl and my == myl:
                    eoi_next = 1
                    nbits = 0
                    st = S_SEEKM
                else:
                    if mx == mxl:
                        mx = 0
                        my = my + 1
                    else:
                        mx = mx + 1
                    if restart != 0 and rcnt == 1:
                        eoi_next = 0
                        nbits = 0
                        st = S_SEEKM
                    else:
                        rcnt = rcnt - 1
        elif st == S_SEEKM:
            # The interval is complete: what is left of its data is discarded
            # up to the marker, which must be the next RSTm, or EOI after the
            # last MCU (DEC-PROC-001, DEC-ERR-001).
            if take:
                if ffp:
                    if b == 0:
                        ffp = 0
                    elif b == 0xD9 and eoi_next:
                        ffp = 0
                        st = S_EOI
                    elif (not eoi_next) and b == (rid8 | 0xD0):
                        ffp = 0
                        ridx = ridx + 1
                        rcnt = restart
                        pred0 = 0
                        pred1 = 0
                        pred2 = 0
                        st = S_BLK
                    elif b != 0xFF:
                        fail = 1
                        code = E_INTERVAL
                elif b == 0xFF:
                    ffp = 1
        else:
            # S_EOI: IO-STAT-001, after the last row has been taken.
            if xf_idle and not blk_pending:
                done = 1
                ff = 0
                st = S_SEEK

        if fail:
            st = S_SEEK
            err = 1
            ecode = code
            abort = 1
            ff = 1 if (take and b == 0xFF) else 0

        if q_we:
            qtab[q_idx] = b
        if h_we:
            hend[h_idx] = h_end
            hoff[h_idx] = h_off
        if v_we:
            hval[v_idx if v_idx < 348 else 0] = b

    return FeOut(
        in_ready=1 if ready else 0,
        cw_en=cw_en,
        cw_k=cw_k,
        cw_val=cw_val,
        blk_done=blk_done,
        blk_comp=blk_comp,
        blk_x=blk_x,
        blk_y=blk_y,
        blk_pw=blk_pw,
        blk_ph=blk_ph,
        abort=abort,
        done=done,
        error=err,
        error_code=ecode,
        width=width,
        height=height,
        ncomp=fr_ncomp,
        h0=fr_h0,
        v0=fr_v0,
    )
