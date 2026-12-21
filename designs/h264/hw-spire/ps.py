"""The parameter-set sequencer of `parse` (ARCH-PS-002), in Spire HDL.

While the bit reader's current unit is an SPS (type 7) or a PPS (type 8), this
reads its syntax (DEC-SPS-001, DEC-PPS-001) one read a cycle on the window and
on the ue(v) that parse's one `h264_expg` decodes from it, and stores the
entry under its id with a usable bit (ARCH-PS-001). It drops the unit as the
entry is written, or as soon as the entry is known unusable, or — before the
id is known — when the unit is to be skipped.

Each entry is one memory word; `SPS_WORD` and `PPS_WORD` give its fields, the
first the most significant. The values are the syntax elements as read (the
`_minus` forms), except `poc2`, which is pic_order_cnt_type == 2 (it is 0 or 2
in a usable SPS), and the signed PPS fields, in two's complement:

    SPS  mfn  log2_max_frame_num_minus4          poc2  pic_order_cnt_type == 2
         mpl  log2_max_pic_order_cnt_lsb_minus4 (0 when poc2)
         refs max_num_ref_frames                 gaps  gaps_in_frame_num_..._flag
         wm1, hm1  the frame's size in macroblocks, minus 1
         cl, cr, ct, cb  the frame cropping offsets (0 when absent)
    PPS  sid, bfpo, nrl0 (num_ref_idx_l0_default_active_minus1),
         qp (pic_init_qp_minus26), cqo (chroma_qp_index_offset),
         dfc (deblocking_filter_control_present_flag), cip (constrained_intra_pred_flag)

The read ports answer in the same cycle: `sps_rd` -> `sps_word`, `sps_usable`;
`pps_rd` -> `pps_word`, `pps_usable`.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, cat, mux
from spire.primitives.primitive_memory import MemoryPrimitive

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

SPS_WORD = (("mfn", 4), ("poc2", 1), ("mpl", 4), ("refs", 3), ("gaps", 1), ("wm1", 7), ("hm1", 7),
            ("cl", 10), ("cr", 10), ("ct", 10), ("cb", 10))
PPS_WORD = (("sid", 5), ("bfpo", 1), ("nrl0", 4), ("qp", 6), ("cqo", 5), ("dfc", 1), ("cip", 1))


def width(word) -> int:
    return sum(w for _, w in word)


def field(word_sig, word, name):
    """The field `name` of a word signal laid out as `word`."""
    hi = width(word)
    for n, w in word:
        if n == name:
            return word_sig[hi - w:hi]
        hi -= w
    raise KeyError(name)


def unpack(value: int, word) -> dict:
    """The fields of a word's integer value (the simulation's side)."""
    out, hi = {}, width(word)
    for n, w in word:
        hi -= w
        out[n] = (value >> hi) & ((1 << w) - 1)
    return out


# the states; START dispatches on the unit's type to HDR or PID
(START, HDR, ID, MFN, POC, MPL, REFS, GAPS, W, H, FL, CL, CR, CT, CB, FIN,
 PID, PSID, PF2, NSG, NRL0, NRL1, WP, QP, QS, CQO, TAIL) = range(27)
UE = (ID, MFN, POC, MPL, REFS, W, H, CL, CR, CT, CB, PID, PSID, NSG, NRL0, NRL1, QP, QS, CQO)
U_BITS = {HDR: 24, GAPS: 1, FL: 3, PF2: 2, WP: 3, TAIL: 3, FIN: 0}
NEXT = {HDR: ID, ID: MFN, MFN: POC, MPL: REFS, REFS: GAPS, GAPS: W, W: H, H: FL,
        CL: CR, CR: CT, CT: CB, CB: FIN,
        PID: PSID, PSID: PF2, PF2: NSG, NSG: NRL0, NRL0: NRL1, NRL1: WP, WP: QP, QP: QS, QS: CQO,
        CQO: TAIL}


def _se(v, lo, hi, w):
    """se(v) of the ue(v) value `v` (DEF-DESC-001): (in lo..hi, the value in w-bit two's
    complement). k odd is +(k+1)/2, k even -(k/2)."""
    mag = ((Const(0, UInt(33)) | v) + v[0])[1:33]          # (k + (k & 1)) >> 1
    ok = mux(v[0], mag <= hi, mag <= -lo)
    return ok, mux(v[0], mag[0:w], (_U(0, 32) - mag)[0:w])


class ParamSets(Component):
    def __init__(self):
        self.io = IORecord(
            unit=Input(Bool()), hdr=Input(UInt(8)), win=Input(UInt(64)), avail=Input(UInt(7)),
            ended=Input(Bool()), left=Input(UInt(16)),
            ue_value=Input(UInt(32)), ue_length=Input(UInt(7)), ue_too_long=Input(Bool()),
            mine=Output(Bool()), take=Output(Bool()), n=Output(UInt(7)), drop=Output(Bool()),
            sps_rd=Input(UInt(5)), sps_word=Output(UInt(width(SPS_WORD))), sps_usable=Output(Bool()),
            pps_rd=Input(UInt(8)), pps_word=Output(UInt(width(PPS_WORD))), pps_usable=Output(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        state = Register(UInt(5), init=START, name="ps_state")
        sps_ok = Register(UInt(32), init=0, name="sps_ok")
        pps_ok = Register(UInt(256), init=0, name="pps_ok")
        f = {n: Register(UInt(w), init=0, name=f"sps_{n}") for n, w in SPS_WORD}
        g = {n: Register(UInt(w), init=0, name=f"pps_{n}") for n, w in PPS_WORD if n not in ("dfc", "cip")}
        prof_ok = Register(Bool(), init=0, name="sps_profile_ok")
        sid = Register(UInt(5), init=0, name="sps_id")
        pid = Register(UInt(8), init=0, name="pps_id")
        sps_mem = MemoryPrimitive(UInt(width(SPS_WORD)), depth=32, name="sps_mem")
        pps_mem = MemoryPrimitive(UInt(width(PPS_WORD)), depth=256, name="pps_mem")

        typ = io.hdr[0:5]
        is7, is8 = typ == 7, typ == 8
        io.mine <<= io.unit & (is7 | is8)
        st = mux(state == START, mux(is7, _U(HDR, 5), _U(PID, 5)), state)
        at = {s: st == s for s in range(1, 27)}

        def any_of(states):
            acc = _B(0)
            for s in states:
                acc = acc | at[s]
            return acc

        is_ue = any_of(UE)
        ubits = _U(0, 7)
        for s, k in U_BITS.items():
            ubits = mux(at[s], _U(k, 7), ubits)
        need = mux(is_ue, mux(io.ue_too_long, _U(32, 7), io.ue_length), ubits)
        past_end = io.ended & ((Const(0, UInt(16)) | need) > io.left)
        fire = io.unit & (is7 | is8) & (past_end | (need <= io.avail))
        bad_read = past_end | (is_ue & io.ue_too_long)

        v, w63, w62, w61 = io.ue_value, io.win[63], io.win[62], io.win[61]
        qp_ok, qp_v = _se(v, -26, 25, 6)
        qs_ok, _ = _se(v, -26, 25, 6)
        cqo_ok, cqo_v = _se(v, -12, 12, 5)
        mbw = (Const(0, UInt(11)) | f["wm1"]) + 1
        mbh = (Const(0, UInt(11)) | f["hm1"]) + 1
        fin_bad = (((Const(0, UInt(11)) | f["cl"]) + f["cr"] >= mbw << 3)
                   | ((Const(0, UInt(11)) | f["ct"]) + f["cb"] >= mbh << 3)
                   | (mbw * mbh > 8192))
        oor = ((at[MFN] & (v > 12)) | (at[POC] & (v != 0) & (v != 2)) | (at[MPL] & (v > 12))
               | (at[REFS] & (v > 4)) | (at[W] & (v > 127)) | (at[H] & (v > 67)) | (at[FL] & ~w63)
               | (any_of((CL, CR, CT, CB)) & (v > 1023)) | (at[ID] & ~prof_ok) | (at[FIN] & fin_bad)
               | (at[PSID] & (v > 31)) | (at[PF2] & w63) | (at[NSG] & (v != 0)) | (at[NRL0] & (v > 15))
               | (at[NRL1] & (v > 31)) | (at[WP] & w63) | (at[QP] & ~qp_ok) | (at[QS] & ~qs_ok)
               | (at[CQO] & ~cqo_ok) | (at[TAIL] & w61))
        skip = fire & ((at[HDR] & bad_read) | (at[ID] & (bad_read | (v > 31)))
                       | (at[PID] & (bad_read | (v > 255))))
        fail = fire & ~skip & (bad_read | oor)
        sps_done = fire & ~skip & ~fail & at[FIN]
        pps_done = fire & ~skip & ~fail & at[TAIL]
        drop = skip | fail | sps_done | pps_done
        io.drop <<= drop
        # bits are taken whatever the read's outcome: a dropped unit is dropped
        # before the bit reader takes (D-0019)
        io.take <<= fire
        io.n <<= need

        # where this unit's entry goes: the id being read, or the one read already
        sid_now = mux(at[ID], v[0:5], sid)
        pid_now = pid
        sps_fail = fail & any_of(range(ID, FIN + 1))
        pps_fail = fail & any_of(range(PSID, TAIL + 1))
        one32 = _U(1, 32) << sid_now
        sps_ok <<= mux(sps_fail, sps_ok & ~one32, mux(sps_done, sps_ok | (_U(1, 32) << sid), sps_ok))[0:32]
        one256 = _U(1, 256) << pid_now
        pps_ok <<= mux(pps_fail, pps_ok & ~one256, mux(pps_done, pps_ok | one256, pps_ok))[0:256]

        sps_mem.io.write_addr <<= sid
        sps_mem.io.write_data <<= cat(*(f[n] for n, _ in reversed(SPS_WORD)))   # cat: first part lowest
        sps_mem.io.write_enable <<= sps_done
        sps_mem.io.read_addr <<= io.sps_rd
        io.sps_word <<= sps_mem.io.read_data
        io.sps_usable <<= (sps_ok >> io.sps_rd)[0]
        pps_mem.io.write_addr <<= pid
        pps_mem.io.write_data <<= cat(w62, w63, g["cqo"], g["qp"], g["nrl0"], g["bfpo"], g["sid"])
        pps_mem.io.write_enable <<= pps_done
        pps_mem.io.read_addr <<= io.pps_rd
        io.pps_word <<= pps_mem.io.read_data
        io.pps_usable <<= (pps_ok >> io.pps_rd)[0]

        with if_(~io.unit | drop):
            state <<= _U(START, 5)
        with if_(io.unit & fire & ~drop):
            nxt = _U(0, 5)
            for s, t in NEXT.items():
                nxt = mux(at[s], _U(t, 5), nxt)
            nxt = mux(at[POC], mux(v == 0, _U(MPL, 5), _U(REFS, 5)), nxt)
            nxt = mux(at[FL], mux(w61, _U(CL, 5), _U(FIN, 5)), nxt)
            state <<= nxt
            with if_(at[HDR]):
                prof_ok <<= (io.win[56:64] == 66) | (io.win[56:64] == 77) | (io.win[56:64] == 88)
                for n, w in SPS_WORD:
                    f[n] <<= _U(0, w)
            with if_(at[ID]):
                sid <<= v[0:5]
            with if_(at[MFN]):
                f["mfn"] <<= v[0:4]
            with if_(at[POC]):
                f["poc2"] <<= v == 2
            with if_(at[MPL]):
                f["mpl"] <<= v[0:4]
            with if_(at[REFS]):
                f["refs"] <<= v[0:3]
            with if_(at[GAPS]):
                f["gaps"] <<= w63
            with if_(at[W]):
                f["wm1"] <<= v[0:7]
            with if_(at[H]):
                f["hm1"] <<= v[0:7]
            for s, n in ((CL, "cl"), (CR, "cr"), (CT, "ct"), (CB, "cb")):
                with if_(at[s]):
                    f[n] <<= v[0:10]
            with if_(at[PID]):
                pid <<= v[0:8]
            with if_(at[PSID]):
                g["sid"] <<= v[0:5]
            with if_(at[PF2]):
                g["bfpo"] <<= w62
            with if_(at[NRL0]):
                g["nrl0"] <<= v[0:4]
            with if_(at[QP]):
                g["qp"] <<= qp_v
            with if_(at[CQO]):
                g["cqo"] <<= cqo_v
