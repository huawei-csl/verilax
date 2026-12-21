"""The slice-header sequencer of `parse` (ARCH-SH-001), in Spire HDL.

While the bit reader's current unit is a slice (type 1 or 5) this reads its
header (DEC-SH-001) one read a cycle on the window and on the ue(v) that
parse's one `h264_expg` decodes from it, the way `h264_ps` reads a parameter
set. It looks the PPS and its SPS up on `h264_ps`'s read ports, one a cycle,
and holds the active SPS (ARCH-PS-001) and whether slices are being discarded
(DEC-ERR-002). Types 2 to 4 are dropped while discarding and refused
otherwise.

The list modifications and the marking operations go out as they are read,
one entry a token (`op_valid` / `op_ready`):

    op_mmco 0   a modification: op_code = modification_of_pic_nums_idc (0..2),
                op_a = abs_diff_pic_num_minus1 or long_term_pic_num
    op_mmco 1   a marking operation: op_code = the operation (1..6), op_a =
                difference_of_pic_nums_minus1 (1, 3), long_term_pic_num (2),
                max_long_term_frame_idx_plus1 (4) or long_term_frame_idx (6);
                op_b = long_term_frame_idx (3)

A refusal pulses `err_valid` with its class (IO-ERR-001) as the unit is
dropped, and ends discarding's opposite: slices are discarded again and no SPS
is active. `restart` does the same for a refusal elsewhere, between units.
`eos`, the stream's end, sets discarding and leaves the active SPS.
Once the header is read the state is DONE: `hdr_valid` is high, the fields
below hold until the next slice's header starts, and the unit is no longer
this module's (`mine` low), so slice data is read by whatever follows.

    h_first_mb  first_mb_in_slice       h_p, h_idr, h_ref   the slice's kind, nal_ref_idc
    h_fn        frame_num               h_lsb, h_dbot       pic_order_cnt_lsb, delta (32-bit two's c.)
    h_nref      num_ref_idx_l0_active_minus1
    h_mark      0 none (nal_ref_idc 0), 1 IDR, 2 sliding window, 3 operations;  h_ltrf
    h_qp        SliceQPY                h_dbf, h_aoff, h_boff   disable_deblocking_filter_idc,
                                                            the offsets (4-bit two's complement)
    h_pps       the PPS's word           h_sps   the active SPS's word (ps.py's layouts)
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, mux

from ps import PPS_WORD, SPS_WORD, field, width

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

E_PARAM, E_UNSUP, E_SYNTAX, E_ADDR, E_RBSP = 1, 2, 3, 9, 10

# the states; START dispatches on the unit's type
(START, FMB, STYPE, PID, PPSC, SPSC, FN, IDRID, LSB, DBOT, OVR, NRL, MODF, MODIDC, MODV,
 IDRM, ADAPT, MMOP, ARG1, ARG2, QPD, DIDC, AOFF, BOFF, DONE) = range(25)
UE = (FMB, STYPE, PID, IDRID, DBOT, NRL, MODIDC, MODV, MMOP, ARG1, ARG2, QPD, DIDC, AOFF, BOFF)
U_BITS = {OVR: 1, MODF: 1, IDRM: 2, ADAPT: 1, PPSC: 0, SPSC: 0}
NAMES = ("START FMB STYPE PID PPSC SPSC FN IDRID LSB DBOT OVR NRL MODF MODIDC MODV "
         "IDRM ADAPT MMOP ARG1 ARG2 QPD DIDC AOFF BOFF DONE").split()


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _se(v):
    """se(v) of the ue(v) value `v` (DEF-DESC-001): (positive, magnitude), the
    magnitude 32 bits. k odd is +(k+1)/2, k even -(k/2)."""
    mag = ((_zx(v, 33) + v[0])[1:33])
    return v[0], mag


class SliceHeader(Component):
    def __init__(self):
        self.io = IORecord(
            unit=Input(Bool()), hdr=Input(UInt(8)), win=Input(UInt(64)), avail=Input(UInt(7)),
            ended=Input(Bool()), left=Input(UInt(16)),
            ue_value=Input(UInt(32)), ue_length=Input(UInt(7)), ue_too_long=Input(Bool()),
            mine=Output(Bool()), take=Output(Bool()), n=Output(UInt(7)), drop=Output(Bool()),
            sps_rd=Output(UInt(5)), sps_word=Input(UInt(width(SPS_WORD))), sps_usable=Input(Bool()),
            pps_rd=Output(UInt(8)), pps_word=Input(UInt(width(PPS_WORD))), pps_usable=Input(Bool()),
            pic_open=Input(Bool()), pic_done=Input(UInt(13)), pic_idr=Input(Bool()),
            restart=Input(Bool()), eos=Input(Bool()),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
            op_valid=Output(Bool()), op_ready=Input(Bool()), op_mmco=Output(Bool()),
            op_code=Output(UInt(3)), op_a=Output(UInt(32)), op_b=Output(UInt(32)),
            hdr_valid=Output(Bool()), h_first_mb=Output(UInt(13)), h_p=Output(Bool()),
            h_idr=Output(Bool()), h_ref=Output(UInt(2)), h_fn=Output(UInt(16)), h_lsb=Output(UInt(16)),
            h_dbot=Output(UInt(32)), h_nref=Output(UInt(4)), h_mark=Output(UInt(2)), h_ltrf=Output(Bool()),
            h_qp=Output(UInt(6)), h_dbf=Output(UInt(2)), h_aoff=Output(UInt(4)), h_boff=Output(UInt(4)),
            h_pps=Output(UInt(width(PPS_WORD))), h_sps=Output(UInt(width(SPS_WORD))),
            discarding=Output(Bool()), active=Output(Bool()), active_id=Output(UInt(5)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        state = Register(UInt(5), init=START, name="sh_state")
        discard = Register(Bool(), init=1, name="sh_discard")
        act = Register(Bool(), init=0, name="sh_active")
        act_id = Register(UInt(5), init=0, name="sh_active_id")
        act_w = Register(UInt(width(SPS_WORD)), init=0, name="sh_active_sps")
        ppsw = Register(UInt(width(PPS_WORD)), init=0, name="sh_pps")
        pid = Register(UInt(8), init=0, name="sh_pid")
        fm = Register(UInt(13), init=0, name="sh_first_mb")
        fm_big = Register(Bool(), init=0, name="sh_first_mb_big")
        idr = Register(Bool(), init=0, name="sh_idr")
        ref = Register(UInt(2), init=0, name="sh_ref")
        p = Register(Bool(), init=0, name="sh_p")
        fn = Register(UInt(16), init=0, name="sh_fn")
        lsb = Register(UInt(16), init=0, name="sh_lsb")
        dbot = Register(UInt(32), init=0, name="sh_dbot")
        nref = Register(UInt(4), init=0, name="sh_nref")
        mark = Register(UInt(2), init=0, name="sh_mark")
        ltrf = Register(Bool(), init=0, name="sh_ltrf")
        cnt = Register(UInt(5), init=0, name="sh_count")
        idc = Register(UInt(3), init=0, name="sh_code")
        arg = Register(UInt(32), init=0, name="sh_arg")
        qp = Register(UInt(6), init=0, name="sh_qp")
        dbf = Register(UInt(2), init=0, name="sh_dbf")
        aoff = Register(UInt(4), init=0, name="sh_aoff")
        boff = Register(UInt(4), init=0, name="sh_boff")

        typ = io.hdr[0:5]
        is_slice = (typ == 1) | (typ == 5)
        is_part = (typ == 2) | (typ == 3) | (typ == 4)
        is_idr = typ == 5
        ours = io.unit & (is_slice | is_part)
        io.mine <<= ours & (state != DONE)
        at0 = state == START
        # at START a partition, or a non-IDR slice while discarding, is decided with no read
        early = at0 & (is_part | (discard & ~is_idr))
        st = mux(at0, _U(FMB, 5), state)
        at = {s: (st == s) & ~early for s in range(1, 25)}

        def any_of(states):
            acc = _B(0)
            for s in states:
                acc = acc | at[s]
            return acc

        mfn = field(act_w, SPS_WORD, "mfn")
        mpl = field(act_w, SPS_WORD, "mpl")
        poc2 = field(act_w, SPS_WORD, "poc2")[0]
        n_fn = (_zx(mfn, 7) + 4)[0:7]
        n_lsb = (_zx(mpl, 7) + 4)[0:7]

        is_ue = any_of(UE)
        ubits = _U(0, 7)
        for s, k in U_BITS.items():
            ubits = mux(at[s], _U(k, 7), ubits)
        ubits = mux(at[FN], n_fn, mux(at[LSB], n_lsb, ubits))
        need = mux(early, _U(0, 7), mux(is_ue, mux(io.ue_too_long, _U(32, 7), io.ue_length), ubits))
        past_end = io.ended & (_zx(need, 16) > io.left)
        can = io.mine & (past_end | (need <= io.avail))
        bad_read = past_end | (is_ue & io.ue_too_long)
        read_code = mux(past_end, _U(E_RBSP, 4), _U(E_SYNTAX, 4))

        v = io.ue_value
        w = io.win
        ufield = (w >> (_U(64, 7) - need)[0:7])[0:16]          # u(n), n = need <= 16
        pos, mag = _se(v)

        # the PPS and SPS this slice names, read on h264_ps's ports
        io.pps_rd <<= pid
        io.sps_rd <<= field(ppsw, PPS_WORD, "sid")
        sid = field(ppsw, PPS_WORD, "sid")
        nrl0 = field(ppsw, PPS_WORD, "nrl0")
        qp0 = field(ppsw, PPS_WORD, "qp")
        bfpo = field(ppsw, PPS_WORD, "bfpo")[0]
        dfc = field(ppsw, PPS_WORD, "dfc")[0]

        addr_bad = mux(io.pic_open, fm_big | (fm != io.pic_done), fm_big | (fm != 0))
        kind_bad = io.pic_open & (idr != io.pic_idr)
        new_active = ~io.pic_open & idr
        act_bad = ~new_active & (~act | (act_id != sid) | (act_w != io.sps_word))

        base = (_zx(qp0, 7) + 26)[0:6]                          # 26 + pic_init_qp_minus26
        qp_ok = mux(pos, _zx(mag, 33) <= _zx(_U(51, 6) - base, 33), _zx(mag, 33) <= _zx(base, 33))
        qp_new = mux(pos, (base + mag)[0:6], (base - mag)[0:6])
        off_ok = mag <= 6
        off_v = mux(pos, mag[0:4], (_U(0, 4) - mag[0:4])[0:4])
        too_big_diff = (v >> n_fn) != 0                         # abs_diff_pic_num_minus1 >= MaxFrameNum

        # (refuse, its class) of each read that is not a read error, first match wins
        checks = [
            (at[FMB] & is_idr & (io.hdr[5:7] == 0), E_UNSUP),
            (at[STYPE] & (v > 9), E_SYNTAX),
            (at[STYPE] & (v != 0) & (v != 2) & (v != 5) & (v != 7), E_UNSUP),
            (at[PID] & (v > 255), E_SYNTAX),
            (at[PPSC] & ~io.pps_usable, E_PARAM),
            (at[SPSC] & ~io.sps_usable, E_PARAM),
            (at[SPSC] & addr_bad, E_ADDR),
            (at[SPSC] & kind_bad, E_UNSUP),
            (at[SPSC] & act_bad, E_PARAM),
            (at[FN] & idr & (ufield != 0), E_SYNTAX),
            (at[IDRID] & (v > 65535), E_SYNTAX),
            (at[NRL] & (v > 15), E_SYNTAX),
            (at[MODIDC] & (v > 3), E_SYNTAX),
            (at[MODIDC] & (v != 3) & (cnt > _zx(nref, 5)), E_SYNTAX),
            (at[MODV] & (idc < 2) & too_big_diff, E_SYNTAX),
            (at[MMOP] & (v > 6), E_SYNTAX),
            (at[MMOP] & (v != 0) & (cnt >= 16), E_SYNTAX),
            (at[QPD] & ~qp_ok, E_SYNTAX),
            (at[DIDC] & (v > 2), E_SYNTAX),
            (any_of((AOFF, BOFF)) & ~off_ok, E_SYNTAX),
        ]
        oor = _B(0)
        oor_code = _U(0, 4)
        for cond, code in reversed(checks):
            oor = oor | cond
            oor_code = mux(cond, _U(code, 4), oor_code)

        # discarding: an IDR slice whose first_mb_in_slice is unreadable or not 0 is skipped
        skip = (early & (~is_part | discard)) | (at[FMB] & discard & (bad_read | (v != 0)))
        part_refuse = early & is_part & ~discard
        fail = can & ~skip & (part_refuse | bad_read | oor)
        code = mux(part_refuse, _U(E_UNSUP, 4), mux(bad_read, read_code, oor_code))

        # a token goes out in the cycle of the read that completes its entry
        op5 = at[MMOP] & (v == 5)
        emit = can & ~skip & ~fail & (at[MODV] | op5 | (at[ARG1] & (idc != 3)) | at[ARG2])
        io.op_valid <<= emit
        io.op_mmco <<= ~at[MODV]
        io.op_code <<= mux(at[MODV], idc, mux(op5, _U(5, 3), idc))
        io.op_a <<= mux(any_of((MODV, ARG1)), v, mux(at[ARG2], arg, _U(0, 32)))
        io.op_b <<= mux(at[ARG2], v, _U(0, 32))
        go = can & (skip | fail | ~emit | io.op_ready)

        # where each read goes next
        to_mark = mux(ref == 0, _U(QPD, 5), mux(idr, _U(IDRM, 5), _U(ADAPT, 5)))
        after_p = mux(p, _U(OVR, 5), to_mark)
        after_poc = mux(poc2, after_p, _U(LSB, 5))
        nxt = _U(0, 5)
        table = {
            FMB: _U(STYPE, 5), STYPE: _U(PID, 5), PID: _U(PPSC, 5), PPSC: _U(SPSC, 5), SPSC: _U(FN, 5),
            FN: mux(idr, _U(IDRID, 5), after_poc), IDRID: after_poc,
            LSB: mux(bfpo, _U(DBOT, 5), after_p), DBOT: after_p,
            OVR: mux(w[63], _U(NRL, 5), _U(MODF, 5)), NRL: _U(MODF, 5),
            MODF: mux(w[63], _U(MODIDC, 5), to_mark),
            MODIDC: mux(v == 3, to_mark, _U(MODV, 5)), MODV: _U(MODIDC, 5),
            IDRM: _U(QPD, 5), ADAPT: mux(w[63], _U(MMOP, 5), _U(QPD, 5)),
            MMOP: mux(v == 0, _U(QPD, 5), mux(v == 5, _U(MMOP, 5), _U(ARG1, 5))),
            ARG1: mux(idc == 3, _U(ARG2, 5), _U(MMOP, 5)), ARG2: _U(MMOP, 5),
            QPD: mux(dfc, _U(DIDC, 5), _U(DONE, 5)),
            DIDC: mux(v == 1, _U(DONE, 5), _U(AOFF, 5)), AOFF: _U(BOFF, 5), BOFF: _U(DONE, 5),
        }
        for s, t in table.items():
            nxt = mux(at[s], t, nxt)

        accept = go & ~skip & ~fail & (nxt == DONE)
        drop = go & (skip | fail)
        io.drop <<= drop
        # bits are taken whatever the read's outcome: a dropped unit is dropped
        # before the bit reader takes (D-0019)
        io.take <<= can & (~emit | io.op_ready) & (need != 0)
        io.n <<= need
        io.err_valid <<= go & fail
        io.err_code <<= code

        io.hdr_valid <<= state == DONE
        io.h_first_mb <<= fm
        io.h_p <<= p
        io.h_idr <<= idr
        io.h_ref <<= ref
        io.h_fn <<= fn
        io.h_lsb <<= lsb
        io.h_dbot <<= dbot
        io.h_nref <<= nref
        io.h_mark <<= mark
        io.h_ltrf <<= ltrf
        io.h_qp <<= qp
        io.h_dbf <<= dbf
        io.h_aoff <<= aoff
        io.h_boff <<= boff
        io.h_pps <<= ppsw
        io.h_sps <<= act_w
        io.discarding <<= discard
        io.active <<= act
        io.active_id <<= act_id

        with if_(~ours | drop | (state == DONE) & ~io.unit):
            state <<= _U(START, 5)
        with if_(go & ~drop):
            state <<= nxt
            with if_(at[FMB]):
                fm <<= v[0:13]
                fm_big <<= v > 8191
                idr <<= is_idr
                ref <<= io.hdr[5:7]
                for r, z in ((fn, 16), (lsb, 16), (dbot, 32), (aoff, 4), (boff, 4)):
                    r <<= _U(0, z)
                dbf <<= _U(0, 2)
                mark <<= _U(0, 2)
                ltrf <<= _B(0)
            with if_(at[STYPE]):
                p <<= (v == 0) | (v == 5)
            with if_(at[PID]):
                pid <<= v[0:8]
            with if_(at[PPSC]):
                ppsw <<= io.pps_word
            with if_(at[SPSC]):
                act <<= _B(1)
                act_id <<= sid
                act_w <<= io.sps_word
                nref <<= nrl0
            with if_(at[FN]):
                fn <<= ufield
            with if_(at[LSB]):
                lsb <<= ufield
            with if_(at[DBOT]):
                dbot <<= mux(pos, mag, (_U(0, 32) - mag)[0:32])
            with if_(at[NRL]):
                nref <<= v[0:4]
            with if_(at[MODF] | at[ADAPT]):
                cnt <<= _U(0, 5)
            with if_(at[MODIDC] | at[MMOP]):
                idc <<= v[0:3]
            with if_(at[MODV] | (at[MMOP] & (v == 5)) | (at[ARG1] & (idc != 3)) | at[ARG2]):
                cnt <<= (cnt + 1)[0:5]
            with if_(at[ARG1]):
                arg <<= v
            with if_(at[IDRM]):
                mark <<= _U(1, 2)
                ltrf <<= w[62]
            with if_(at[ADAPT]):
                mark <<= mux(w[63], _U(3, 2), _U(2, 2))
            with if_(at[QPD]):
                qp <<= qp_new
            with if_(at[DIDC]):
                dbf <<= v[0:2]
            with if_(at[AOFF]):
                aoff <<= off_v
            with if_(at[BOFF]):
                boff <<= off_v
        with if_(accept):
            discard <<= _B(0)
        with if_(io.eos):
            discard <<= _B(1)
        with if_((go & fail) | io.restart):
            discard <<= _B(1)
            act <<= _B(0)

