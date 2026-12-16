"""The picture unit `dpb` (ARCH-DPB-001), in Spire HDL.

It holds what lies between pictures: the reference frames and the store each
is in (ARCH-FS-001), MaxLongTermFrameIdx, the previous pictures' frame_num and
order counts, the picture being decoded and the one announced. From
`h264_sh`'s header fields (`hdr_valid`, `h_*`) and its token stream of list
modifications and marking operations (`op_*`) it

- checks a picture's frame_num against the previous reference picture's
  (DEC-FN-001, class 7), takes the lowest store that holds no reference frame
  and no announcement not yet taken, and computes the picture's order count
  (DEC-POC-001), at the picture's first slice;
- builds RefPicList0 of each P slice (DEC-RPL-001; `rpl`, entry i in bits
  4i .. 4i + 3, bit 3 set when the index names a frame, bits 0..2 its store),
  the initial list in a cycle and each modification in a cycle, refusing one
  that names no frame (class 6);
- lets the slice's data be read (`go`) once that is done;
- marks the reference frames by the first slice's marking fields
  (DEC-REF-001) once the picture's last macroblock is through (`pic_end`), an
  operation a cycle, refusing as the clause says (class 6);
- announces the picture (IO-PIC-001, `pic_*`) once its last write is taken
  (`done`) and the announcement before it has been taken.

The tokens are kept as they come, in two small memories: the marking
operations of a picture's first slice (16 at most) until the picture ends, the
modifications of each P slice (16 at most) until its list is built. The next
picture's first slice is not taken (no `go`) until the picture before it is
announced, so its slice data waits for `done` (D-0013, D-0014).

A refusal — its own (`err_valid`) or one it is told of (`restart`) — leaves
no reference frame, MaxLongTermFrameIdx "none" and the previous values 0
(DEC-ERR-002). It drops the picture being decoded (`drop`, for dbf), but not
one whose last macroblock is through: that one is still announced, as the
golden model announced it before the refusal. A `restart` while the picture's
marking runs takes effect when the marking ends.

    state   IDLE      waiting for a header or the picture's end
            BEGIN     a picture's first slice: frame_num, the store, POC
            LIST      the initial RefPicList0
            MOD       one modification a cycle
            GO        the slice's data may be read, until hdr_valid falls
            MARK      the marking, one operation a cycle
            MARKEND   the picture appended to the references; previous values

A header is taken once: `hdr_valid` high while `dpb_hdr_seen` is clear, which
sets it until `hdr_valid` falls, so a header refused or finished with is not
taken again, and one that rises while the marking runs is.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux
from spire.primitives.primitive_memory import MemoryPrimitive

from ps import SPS_WORD, field, width

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

E_REF, E_FRAMENUM = 6, 7

(IDLE, BEGIN, LIST, MOD, GO, MARK, MARKEND) = range(7)
NAMES = "IDLE BEGIN LIST MOD GO MARK MARKEND".split()

# phase of the picture the unit holds
NONE, OPEN, FIN = range(3)

SLOTS = 4                   # max_num_ref_frames <= 4 (DEC-SCOPE-002)
STORES = 6                  # ARCH-FS-001
MARK_W = 3 + 32 + 32        # a marking operation: op, a, b
MOD_W = 2 + 32              # a modification: modification_of_pic_nums_idc, its value


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _sx(x, wi, wo):
    """x, a wi-bit two's complement value, sign-extended to wo bits."""
    return mux(x[wi - 1], _U((1 << wo) - (1 << wi), wo) | x, _zx(x, wo))


def _lt(a, b, w):
    """a < b for w-bit two's complement values."""
    flip = _U(1 << (w - 1), w)
    return (a ^ flip) < (b ^ flip)


def _add(a, b, w):
    return (_zx(a, w) + _zx(b, w))[0:w]


def _sub(a, b, w):
    return (_zx(a, w) - _zx(b, w))[0:w]


def _pow2(e, lo, hi, w):
    """2^e for e in lo..hi, as a w-bit value (0 outside)."""
    out = _U(0, w)
    for k in range(lo, hi + 1):
        out = mux(e == k, _U(1 << k, w), out)
    return out


def _first(bits):
    """One-hot of the lowest set bit of a list of Bools."""
    out, seen = [], _B(0)
    for b in bits:
        out.append(b & ~seen)
        seen = seen | b
    return out, seen


def _onehot_pick(sel, items, w):
    out = _U(0, w)
    for s, v in zip(sel, items):
        out = out | mux(s, v, _U(0, w))
    return out


class Dpb(Component):
    def __init__(self):
        sw = width(SPS_WORD)
        self.io = IORecord(
            hdr_valid=Input(Bool()), h_p=Input(Bool()), h_idr=Input(Bool()), h_ref=Input(UInt(2)),
            h_fn=Input(UInt(16)), h_lsb=Input(UInt(16)), h_dbot=Input(UInt(32)), h_nref=Input(UInt(4)),
            h_mark=Input(UInt(2)), h_ltrf=Input(Bool()), h_sps=Input(UInt(sw)),
            op_valid=Input(Bool()), op_ready=Output(Bool()), op_mmco=Input(Bool()),
            op_code=Input(UInt(3)), op_a=Input(UInt(32)), op_b=Input(UInt(32)),
            go=Output(Bool()), rpl=Output(UInt(64)),
            pic_end=Input(Bool()), store=Output(UInt(3)), done=Input(Bool()),
            restart=Input(Bool()), drop=Output(Bool()),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
            pic_valid=Output(Bool()), pic_ready=Input(Bool()), pic_store=Output(UInt(3)),
            pic_width=Output(UInt(8)), pic_height=Output(UInt(7)),
            pic_crop_left=Output(UInt(11)), pic_crop_right=Output(UInt(11)),
            pic_crop_top=Output(UInt(11)), pic_crop_bottom=Output(UInt(11)),
            pic_poc=Output(UInt(32)), pic_idr=Output(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        R = lambda w, name, init=0: Register(UInt(w), init=init, name=name)
        F = lambda name: Register(Bool(), init=0, name=name)

        state = R(3, "dpb_state")
        phase = R(2, "dpb_phase")
        wdone = F("dpb_written")              # the picture's last write is taken
        defer = F("dpb_defer")                # a restart told while the marking runs
        k = R(5, "dpb_k")                     # the operation or modification in hand
        nmk, nmd = R(5, "dpb_marks"), R(5, "dpb_mods")
        # the picture
        p_store, p_idr, p_ref = R(3, "dpb_p_store"), F("dpb_p_idr"), F("dpb_p_ref")
        p_fn, p_mfn, p_lim, p_poc2 = R(16, "dpb_p_fn"), R(4, "dpb_p_mfn"), R(3, "dpb_p_limit"), F("dpb_p_poc2")
        p_kind, p_ltrf = R(2, "dpb_p_kind"), F("dpb_p_ltrf")
        p_top, p_bot, p_poc = R(32, "dpb_p_top"), R(32, "dpb_p_bottom"), R(32, "dpb_p_poc")
        p_msb, p_lsb, p_off = R(32, "dpb_p_msb"), R(16, "dpb_p_lsb"), R(32, "dpb_p_offset")
        p_wm1, p_hm1 = R(7, "dpb_p_wm1"), R(7, "dpb_p_hm1")
        p_crop = [R(10, f"dpb_p_crop{i}") for i in range(4)]
        c_long, c_lt, mmco5 = F("dpb_cur_long"), R(32, "dpb_cur_lt"), F("dpb_mmco5")
        # the announcement
        a_valid, a_store, a_idr = F("dpb_a_valid"), R(3, "dpb_a_store"), F("dpb_a_idr")
        a_wm1, a_hm1, a_poc = R(7, "dpb_a_wm1"), R(7, "dpb_a_hm1"), R(32, "dpb_a_poc")
        a_crop = [R(10, f"dpb_a_crop{i}") for i in range(4)]
        # the previous pictures (DEC-POC-001, DEC-FN-001)
        pr_fn, pr_msb, pr_lsb = R(16, "dpb_prev_ref_fn"), R(32, "dpb_prev_msb"), R(32, "dpb_prev_lsb")
        pv_fn, pv_off = R(16, "dpb_prev_fn"), R(32, "dpb_prev_offset")
        # the reference frames, in the order the model's list holds them
        n = R(3, "dpb_nrefs")
        s_st = [R(3, f"dpb_ref{i}_store") for i in range(SLOTS)]
        s_fn = [R(16, f"dpb_ref{i}_fn") for i in range(SLOTS)]
        s_lg = [F(f"dpb_ref{i}_long") for i in range(SLOTS)]
        s_lt = [R(32, f"dpb_ref{i}_lti") for i in range(SLOTS)]
        mlt_none, mlt = Register(Bool(), init=1, name="dpb_maxlt_none"), R(32, "dpb_maxlt")
        # RefPicList0
        lst = [R(4, f"dpb_rpl{i}") for i in range(16)]
        nact = R(5, "dpb_nact")
        idx, pred = R(5, "dpb_idx"), R(16, "dpb_pred")

        hseen = F("dpb_hdr_seen")            # the header hdr_valid holds is taken
        at = {s: state == s for s in range(7)}
        valid = [n > i for i in range(SLOTS)]

        # ---- the tokens, kept as they come
        mk_mem = MemoryPrimitive(UInt(MARK_W), depth=16, name="dpb_mark_mem")
        md_mem = MemoryPrimitive(UInt(MOD_W), depth=16, name="dpb_mod_mem")
        marking = at[MARK] | at[MARKEND]
        io.op_ready <<= ~marking
        take = io.op_valid & ~marking
        keep_mark = take & io.op_mmco & (phase != OPEN) & (nmk < 16)
        keep_mod = take & ~io.op_mmco & (nmd < 16)
        mk_mem.io.write_addr <<= nmk[0:4]
        mk_mem.io.write_data <<= cat(io.op_code, io.op_a, io.op_b)          # cat: first part lowest
        mk_mem.io.write_enable <<= keep_mark
        md_mem.io.write_addr <<= nmd[0:4]
        md_mem.io.write_data <<= cat(io.op_code[0:2], io.op_a)
        md_mem.io.write_enable <<= keep_mod
        mk_mem.io.read_addr <<= k[0:4]
        md_mem.io.read_addr <<= k[0:4]
        mk = mk_mem.io.read_data
        op, op_a, op_b = mk[0:3], mk[3:35], mk[35:67]
        md = md_mem.io.read_data
        md_idc, md_v = md[0:2], md[2:34]

        # ---- the active SPS's fields, as the header holds them
        hs = io.h_sps
        h_mfn = field(hs, SPS_WORD, "mfn")
        h_mpl = field(hs, SPS_WORD, "mpl")
        h_poc2 = field(hs, SPS_WORD, "poc2")[0]
        h_refs = field(hs, SPS_WORD, "refs")

        # ---- BEGIN: frame_num, the store, the order count
        maxfn_h = _pow2(_zx(h_mfn, 5) + 4, 4, 16, 17)
        fn17 = _zx(io.h_fn, 17)
        nxt_fn = _add(pr_fn, 1, 17)
        nxt_fn = mux(nxt_fn == maxfn_h, _U(0, 17), nxt_fn)
        gap = ~io.h_idr & (fn17 != _zx(pr_fn, 17)) & (fn17 != nxt_fn)

        in_refs = [_B(0)] * STORES
        for i in range(SLOTS):
            for s in range(STORES):
                in_refs[s] = in_refs[s] | (valid[i] & (s_st[i] == s))
        free = [~in_refs[s] & ~(a_valid & (a_store == s)) for s in range(STORES)]
        first_free, _ = _first(free)
        new_store = _U(0, 3)
        for s in range(STORES - 1, -1, -1):
            new_store = mux(first_free[s], _U(s, 3), new_store)

        # type 0
        pm = mux(io.h_idr, _U(0, 32), pr_msb)
        pl = mux(io.h_idr, _U(0, 32), pr_lsb)
        maxlsb = _zx(_pow2(_zx(h_mpl, 5) + 4, 4, 16, 17), 32)
        half = maxlsb >> 1
        lsb32 = _zx(io.h_lsb, 32)
        up = (lsb32 < pl) & (_sub(pl, lsb32, 32) >= half)
        down = (lsb32 > pl) & (_sub(lsb32, pl, 32) > half)
        msb = mux(up, _add(pm, maxlsb, 32), mux(down, _sub(pm, maxlsb, 32), pm))
        top0 = _add(msb, lsb32, 32)
        bot0 = _add(top0, io.h_dbot, 32)
        # type 2
        off = mux(io.h_idr, _U(0, 32),
                  _add(pv_off, mux(pv_fn > io.h_fn, _zx(maxfn_h, 32), _U(0, 32)), 32))
        t2 = _add(_add(off, io.h_fn, 32), _add(off, io.h_fn, 32), 32)
        t2 = mux(io.h_idr, _U(0, 32), mux(io.h_ref == 0, _sub(t2, 1, 32), t2))
        top = mux(h_poc2, t2, top0)
        bot = mux(h_poc2, t2, bot0)
        poc = mux(_lt(bot, top, 32), bot, top)

        # ---- the reference frames' numbers, for the picture (CurrPicNum = p_fn)
        maxfn = _pow2(_zx(p_mfn, 5) + 4, 4, 16, 17)
        pn = []                                                    # PicNum, 18-bit two's complement
        for i in range(SLOTS):
            pn.append(_sub(_zx(s_fn[i], 18), mux(s_fn[i] > p_fn, _zx(maxfn, 18), _U(0, 18)), 18))
        short = [valid[i] & ~s_lg[i] for i in range(SLOTS)]
        longf = [valid[i] & s_lg[i] for i in range(SLOTS)]

        # ---- LIST: short-term by descending PicNum, then long-term by ascending index
        rank = []
        for i in range(SLOTS):
            r = _U(0, 3)
            for j in range(SLOTS):
                if j == i:
                    continue
                tie = j < i
                ss = _lt(pn[i], pn[j], 18) | ((pn[i] == pn[j]) & _B(int(tie)))
                ll = (s_lt[j] < s_lt[i]) | ((s_lt[j] == s_lt[i]) & _B(int(tie)))
                ahead = mux(s_lg[i], ~s_lg[j] | ll, ~s_lg[j] & ss)   # not `before`: a SystemVerilog keyword
                r = (r + mux(valid[j] & ahead, _U(1, 3), _U(0, 3)))[0:3]
            rank.append(r)
        nlist = _zx(io.h_nref, 5) + 1
        init = []
        for q in range(16):
            e = _U(0, 4)
            if q < SLOTS:
                for i in range(SLOTS):
                    e = e | mux(valid[i] & (rank[i] == q), cat(s_st[i], _B(1)), _U(0, 4))
            init.append(mux(_U(q, 5) < nlist, e, _U(0, 4)))

        # ---- MOD: one modification
        v16 = md_v[0:16]
        pred18, v18 = _zx(pred, 18), (_zx(v16, 18) + 1)[0:18]
        dn = _sub(pred18, v18, 18)
        dn = mux(pred18 < v18, _add(dn, maxfn, 18), dn)
        upv = _add(pred18, v18, 18)
        upv = mux(upv >= _zx(maxfn, 18), _sub(upv, maxfn, 18), upv)
        no_wrap = mux(md_idc == 0, dn, upv)
        picnum = mux(no_wrap > _zx(p_fn, 18), _sub(no_wrap, maxfn, 18), no_wrap)
        m_hit = [mux(md_idc == 2, longf[i] & (s_lt[i] == md_v), short[i] & (pn[i] == picnum))
                 for i in range(SLOTS)]
        m_one, m_any = _first(m_hit)
        m_store = _onehot_pick(m_one, s_st, 3)
        m_ent = cat(m_store, _B(1))
        same = [(lst[q] == m_ent) & (_U(q, 5) >= idx) for q in range(16)]
        seen_dup = _B(0)
        modded = []
        for q in range(16):
            # entries before the duplicate shift down by one; from it on they stay
            if q == 0:
                shifted = lst[0]
            else:
                seen_dup = seen_dup | same[q - 1]
                shifted = mux(seen_dup, lst[q], lst[q - 1])
            e = mux(_U(q, 5) < idx, lst[q], mux(_U(q, 5) == idx, m_ent, shifted))
            modded.append(mux(_U(q, 5) < nact, e, _U(0, 4)))

        # ---- MARK: one operation, the sliding window, or an IDR picture's
        curr34 = _zx(p_fn, 34)
        pnx = _sub(_sub(curr34, _zx(op_a, 34), 34), 1, 34)
        o_hits = [short[i] & (_sx(pn[i], 18, 34) == pnx) for i in range(SLOTS)]
        o_short, o_any_s = _first(o_hits)
        l_hits = [longf[i] & (s_lt[i] == op_a) for i in range(SLOTS)]
        o_long, o_any_l = _first(l_hits)
        # the sliding window's victim: the short-term frame with the smallest PicNum, first on ties
        vic = []
        for i in range(SLOTS):
            c = short[i]
            for j in range(SLOTS):
                if j == i:
                    continue
                better = _lt(pn[j], pn[i], 18) | ((pn[j] == pn[i]) & _B(int(j < i)))
                c = c & ~(short[j] & better)
            vic.append(c)
        any_short = short[0] | short[1] | short[2] | short[3]
        lim3 = p_lim
        full = n >= lim3

        is_ops = p_kind == 3
        in_op = at[MARK] & is_ops & (k < nmk)
        o1, o2, o3, o4, o5, o6 = (in_op & (op == c) for c in range(1, 7))
        idr_m = at[MARK] & (p_kind == 1)
        win_m = at[MARK] & (p_kind == 2)
        lti_bad = lambda x: mlt_none | (x > mlt)
        mark_err = ((o1 | o3) & ~o_any_s) | (o2 & ~o_any_l) | (o3 & o_any_s & lti_bad(op_b)) \
            | (o6 & lti_bad(op_a)) | (win_m & full & ~any_short)
        new_none4 = op_a == 0
        new_mlt4 = _sub(op_a, 1, 32)
        keep = []
        for i in range(SLOTS):
            kp = valid[i]
            kp = kp & ~((o1 & o_short[i]) | (o2 & o_long[i]))
            kp = kp & ~(o3 & longf[i] & (s_lt[i] == op_b))
            kp = kp & ~(o4 & longf[i] & (new_none4 | (s_lt[i] > new_mlt4)))
            kp = kp & ~(o6 & longf[i] & (s_lt[i] == op_a))
            kp = kp & ~o5 & ~idr_m & ~(win_m & full & vic[i])
            keep.append(kp)
        lg2 = [s_lg[i] | (o3 & o_short[i]) for i in range(SLOTS)]
        lt2 = [mux(o3 & o_short[i], op_b, s_lt[i]) for i in range(SLOTS)]
        pos = []
        acc = _U(0, 3)
        for i in range(SLOTS):
            pos.append(acc)
            acc = (acc + mux(keep[i], _U(1, 3), _U(0, 3)))[0:3]
        n_kept = acc
        compact = []
        for qq in range(SLOTS):
            sel = [keep[i] & (pos[i] == qq) for i in range(SLOTS)]
            compact.append((_onehot_pick(sel, s_st, 3), _onehot_pick(sel, s_fn, 16),
                            _onehot_pick(sel, [_zx(b, 1) for b in lg2], 1)[0], _onehot_pick(sel, lt2, 32)))

        # MARKEND: the picture appended
        over = p_ref & (n >= lim3)
        mins = mux(_lt(p_bot, p_top, 32), p_bot, p_top)

        # ---- errors and restarts
        e_gap = at[BEGIN] & gap
        e_mod = at[MOD] & (k < nmd) & ~m_any
        e_mark = mark_err
        e_over = at[MARKEND] & over
        err = e_gap | e_mod | e_mark | e_over
        io.err_valid <<= err
        io.err_code <<= mux(e_gap, _U(E_FRAMENUM, 4), _U(E_REF, 4))
        ext = io.restart & ~marking
        defer_now = at[MARKEND] & (defer | io.restart) & ~err
        refuse = ext | err | defer_now               # every reference unused, previous values 0
        io.drop <<= (ext | err) & (phase == OPEN)
        io.go <<= at[GO] & io.hdr_valid
        io.store <<= p_store
        io.rpl <<= cat(*lst)

        io.pic_valid <<= a_valid
        io.pic_store <<= a_store
        io.pic_width <<= (_zx(a_wm1, 8) + 1)[0:8]
        io.pic_height <<= (_zx(a_hm1, 7) + 1)[0:7]
        for port, c in zip((io.pic_crop_left, io.pic_crop_right, io.pic_crop_top, io.pic_crop_bottom), a_crop):
            port <<= cat(_B(0), c)
        io.pic_poc <<= a_poc
        io.pic_idr <<= a_idr

        # ---- the sequence
        hdr_new = io.hdr_valid & ~hseen & at[IDLE]
        with if_(hdr_new & (phase == OPEN)):
            state <<= mux(io.h_p, _U(LIST, 3), _U(GO, 3))
        with if_(hdr_new & (phase == NONE)):
            state <<= _U(BEGIN, 3)
        with if_(at[BEGIN]):
            state <<= mux(io.h_p, _U(LIST, 3), _U(GO, 3))
            phase <<= _U(OPEN, 2)
            wdone <<= _B(0)
            p_store <<= new_store
            p_idr <<= io.h_idr
            p_ref <<= io.h_ref != 0
            p_fn <<= io.h_fn
            p_mfn <<= h_mfn
            p_lim <<= mux(h_refs == 0, _U(1, 3), h_refs)
            p_poc2 <<= h_poc2
            p_kind <<= io.h_mark
            p_ltrf <<= io.h_ltrf
            p_top <<= top
            p_bot <<= bot
            p_poc <<= poc
            p_msb <<= mux(h_poc2, _U(0, 32), msb)
            p_lsb <<= mux(h_poc2, _U(0, 16), io.h_lsb)
            p_off <<= mux(h_poc2, off, _U(0, 32))
            p_wm1 <<= field(hs, SPS_WORD, "wm1")
            p_hm1 <<= field(hs, SPS_WORD, "hm1")
            for reg, name in zip(p_crop, ("cl", "cr", "ct", "cb")):
                reg <<= field(hs, SPS_WORD, name)
            c_long <<= _B(0)
            c_lt <<= _U(0, 32)
            mmco5 <<= _B(0)
        with if_(at[LIST]):
            for q in range(16):
                lst[q] <<= init[q]
            nact <<= nlist
            idx <<= _U(0, 5)
            pred <<= p_fn
            k <<= _U(0, 5)
            state <<= _U(MOD, 3)
        with if_(at[MOD]):
            with if_(k < nmd):
                for q in range(16):
                    lst[q] <<= modded[q]
                idx <<= (idx + 1)[0:5]
                with if_(md_idc != 2):
                    pred <<= no_wrap[0:16]
                k <<= (k + 1)[0:5]
            with if_(k >= nmd):
                state <<= _U(GO, 3)
        with if_((at[MOD] & (k >= nmd)) | (at[BEGIN] & ~io.h_p)):
            nmd <<= _U(0, 5)
        with if_(hdr_new & (phase == OPEN) & ~io.h_p):
            nmd <<= _U(0, 5)
        with if_(at[GO] & ~io.hdr_valid):
            state <<= _U(IDLE, 3)
        with if_((at[GO] | at[IDLE]) & io.pic_end & (phase == OPEN)):
            state <<= _U(MARK, 3)
            k <<= _U(0, 5)
        with if_(at[MARK]):
            with if_(~is_ops | (k >= nmk)):
                state <<= _U(MARKEND, 3)
            with if_(in_op | idr_m | win_m):
                n <<= n_kept
                for i in range(SLOTS):
                    s_st[i] <<= compact[i][0]
                    s_fn[i] <<= compact[i][1]
                    s_lg[i] <<= compact[i][2]
                    s_lt[i] <<= compact[i][3]
                k <<= (k + 1)[0:5]
            with if_(o4):
                mlt_none <<= new_none4
                mlt <<= new_mlt4
            with if_(o5):
                mlt_none <<= _B(1)
                mmco5 <<= _B(1)
            with if_(o6):
                c_long <<= _B(1)
                c_lt <<= op_a
            with if_(idr_m):
                mlt_none <<= ~p_ltrf
                mlt <<= _U(0, 32)
                c_long <<= p_ltrf
                c_lt <<= _U(0, 32)
            with if_(io.restart):
                defer <<= _B(1)
        with if_(at[MARKEND]):
            state <<= _U(IDLE, 3)
            phase <<= _U(FIN, 2)
            nmk <<= _U(0, 5)
            defer <<= _B(0)
            with if_(p_ref):
                n <<= (n + 1)[0:3]
                for i in range(SLOTS):
                    with if_(n == i):
                        s_st[i] <<= p_store
                        s_fn[i] <<= mux(mmco5, _U(0, 16), p_fn)
                        s_lg[i] <<= c_long
                        s_lt[i] <<= c_lt
                pr_fn <<= mux(mmco5, _U(0, 16), p_fn)
                pr_msb <<= mux(mmco5, _U(0, 32), p_msb)
                pr_lsb <<= mux(mmco5, _sub(p_top, mins, 32), _zx(p_lsb, 32))
            pv_fn <<= mux(mmco5, _U(0, 16), p_fn)
            pv_off <<= mux(mmco5, _U(0, 32), p_off)
            with if_(mmco5):
                p_poc <<= _U(0, 32)
        with if_(keep_mark):
            nmk <<= (nmk + 1)[0:5]
        with if_(keep_mod):
            nmd <<= (nmd + 1)[0:5]

        # the last write, and the announcement
        with if_(io.done & (phase != NONE)):
            wdone <<= _B(1)
        with if_(a_valid & io.pic_ready):
            a_valid <<= _B(0)
        to_ann = (phase == FIN) & wdone & ~a_valid
        with if_(to_ann):
            a_valid <<= _B(1)
            a_store <<= p_store
            a_idr <<= p_idr
            a_wm1 <<= p_wm1
            a_hm1 <<= p_hm1
            a_poc <<= p_poc
            for reg, src in zip(a_crop, p_crop):
                reg <<= src
            phase <<= _U(NONE, 2)
            wdone <<= _B(0)

        with if_(hdr_new & ((phase != FIN))):
            hseen <<= _B(1)
        with if_(~io.hdr_valid):
            hseen <<= _B(0)

        # a refusal: no reference frame, MaxLongTermFrameIdx "none", the previous values 0
        with if_(refuse):
            n <<= _U(0, 3)
            mlt_none <<= _B(1)
            for r_, w_ in ((pr_fn, 16), (pr_msb, 32), (pr_lsb, 32), (pv_fn, 16), (pv_off, 32)):
                r_ <<= _U(0, w_)
            nmk <<= _U(0, 5)
            nmd <<= _U(0, 5)
            defer <<= _B(0)
        with if_(ext | err):
            state <<= _U(IDLE, 3)
            with if_((phase == OPEN) | at[BEGIN]):
                phase <<= _U(NONE, 2)
                wdone <<= _B(0)
