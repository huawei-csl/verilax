"""The slice-data sequencer of `parse` (ARCH-SD-001), in Spire HDL.

Once `h264_sh` has read a slice's header (`hdr_valid`) the unit is this
module's: it reads the slice's data (DEC-SD-001) and each macroblock's layer
(DEC-MBL-001) one read a cycle on the bit reader's window and on parse's one
`h264_expg`, and walks the macroblock's residual (DEC-CAVLC-001) on
`h264_blk`, a module of its own (spire_hier). Every read waits while it is
longer than the window holds and the unit's last byte is not in; a
more_rbsp_data() decision waits until the window holds a bit or the last byte
is in.

What is read goes out as tokens on one valid / ready stream, in the order of
the syntax, each in the cycle of the read that completes it (`t_kind`, `t_a`,
`t_b`; a read waits for `t_ready`):

    SLICE   a first_mb_in_slice            b 1 when the slice opens a picture
    SKIP    a the address of a P_Skip macroblock (one token each, no read)
    MB      a the macroblock's address     b mb_type
    I4      a luma4x4BlkIdx                b prev_intra4x4_pred_mode_flag << 3 |
                                             rem_intra4x4_pred_mode
    CHROMA                                 b intra_chroma_pred_mode
    SUB     a mbPartIdx                    b sub_mb_type
    REF     a mbPartIdx                    b ref_idx_l0 (no token where none is read)
    MVD     a mbPartIdx << 3 | subMbPartIdx << 1 | 0 x, 1 y
                                           b mvd_l0, 17-bit two's complement,
                                             saturated at -65536 and 65535
    CBP                                    b the coded_block_pattern codeNum maps to
    QP                                     b QPY (every macroblock but P_Skip)
    COEF    a block << 4 | position        b level, 17-bit two's complement
    TC      a block                        b TotalCoeff, after the block's last COEF
    PCM     a sample index 0..383          b the sample
    MBEND   a the macroblock's address
    SEND    a macroblocks of the picture decoded so far
                                           b 1 when that is the whole picture

Where no `a` is named it is the macroblock's address; where no `b` is, 0.

Blocks are numbered: 0..15 the luma 4x4 (Intra_16x16 AC) blocks by
luma4x4BlkIdx, 16 the luma DC block, 17 and 18 the Cb and Cr DC blocks, 20..23
and 24..27 the Cb and Cr AC blocks by chroma4x4BlkIdx. Before each coded block
but a chroma DC one the block's nC is asked for (`nc_req`, `nc_blk`) and the
reader waits for `nc_valid` with `nc`: the neighbour context is not written
yet, so nC is an input.

The picture in progress is held here (`pic_open`, `pic_done`, `pic_idr`, the
inputs `h264_sh` checks the next slice against): opened by a slice when none
is, `pic_done` set as the slice ends, closed when it reaches W x H. A refusal
— its own, `h264_blk`'s, or one it is told of on `restart` — drops the unit if
it holds it and leaves no picture open.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, mux

from blk import Block
from ps import SPS_WORD, field, width
from spire_hier import block
from tables import ndf

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

E_SYNTAX, E_ADDR, E_RBSP = 3, 9, 10

(IDLE, SLICE, RUN, SKIP, SMORE, MBT, I4, CHR, SUB, REF, MVD, CBP, QPD, QP0, NCQ, BLK, TCT,
 PCMA, PCM, MBEND, SEND) = range(21)
NAMES = ("IDLE SLICE RUN SKIP SMORE MBT I4 CHR SUB REF MVD CBP QPD QP0 NCQ BLK TCT "
         "PCMA PCM MBEND SEND").split()

(T_SLICE, T_SKIP, T_MB, T_I4, T_CHROMA, T_SUB, T_REF, T_MVD, T_CBP, T_QP, T_COEF, T_TC, T_PCM,
 T_MBEND, T_SEND) = range(15)
TOKENS = "SLICE SKIP MB I4 CHROMA SUB REF MVD CBP QP COEF TC PCM MBEND SEND".split()

# the residual's blocks in DEC-CAVLC-001's order; the walk's index k is a
# position in this list plus one (0: before the first)
SEQ = [16] + list(range(16)) + [17, 18] + list(range(20, 28))

# the token each state sends, the states that send one
KIND = {SLICE: T_SLICE, SKIP: T_SKIP, MBT: T_MB, I4: T_I4, CHR: T_CHROMA, SUB: T_SUB, REF: T_REF,
        MVD: T_MVD, CBP: T_CBP, QPD: T_QP, QP0: T_QP, TCT: T_TC, PCM: T_PCM, MBEND: T_MBEND,
        SEND: T_SEND, BLK: T_COEF}


def _zx(x, w):
    return Const(0, UInt(w)) | x


def _se(v):
    """se(v) of the ue(v) value `v`: (positive, magnitude), the magnitude 32 bits."""
    return v[0], (_zx(v, 33) + v[0])[1:33]


class SliceData(Component):
    def __init__(self):
        self.io = IORecord(
            unit=Input(Bool()), win=Input(UInt(64)), avail=Input(UInt(7)), ended=Input(Bool()),
            left=Input(UInt(16)), aligned=Input(Bool()),
            ue_value=Input(UInt(32)), ue_length=Input(UInt(7)), ue_too_long=Input(Bool()),
            hdr_valid=Input(Bool()), h_first_mb=Input(UInt(13)), h_p=Input(Bool()), h_idr=Input(Bool()),
            h_nref=Input(UInt(4)), h_qp=Input(UInt(6)), h_sps=Input(UInt(width(SPS_WORD))),
            restart=Input(Bool()),
            mine=Output(Bool()), take=Output(Bool()), n=Output(UInt(7)), drop=Output(Bool()),
            nc_req=Output(Bool()), nc_blk=Output(UInt(5)), nc_valid=Input(Bool()), nc=Input(UInt(5)),
            t_valid=Output(Bool()), t_ready=Input(Bool()), t_kind=Output(UInt(4)),
            t_a=Output(UInt(14)), t_b=Output(UInt(17)),
            send=Output(Bool()), send_a=Output(UInt(14)), send_b=Output(UInt(17)),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
            pic_open=Output(Bool()), pic_done=Output(UInt(13)), pic_idr=Output(Bool()),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        state = Register(UInt(5), init=IDLE, name="sd_state")
        a = Register(UInt(14), init=0, name="sd_addr")
        total = Register(UInt(14), init=0, name="sd_total")
        p = Register(Bool(), init=0, name="sd_p")
        nref = Register(UInt(4), init=0, name="sd_nref")
        qp = Register(UInt(6), init=0, name="sd_qp")
        mbt = Register(UInt(5), init=0, name="sd_mb_type")
        inter = Register(Bool(), init=0, name="sd_inter")
        i16 = Register(Bool(), init=0, name="sd_i16")
        cbpl = Register(UInt(4), init=0, name="sd_cbp_luma")
        cbpc = Register(UInt(2), init=0, name="sd_cbp_chroma")
        cnt = Register(UInt(9), init=0, name="sd_count")
        sidx = Register(UInt(2), init=0, name="sd_sub_idx")
        comp = Register(Bool(), init=0, name="sd_comp")
        subs = [Register(UInt(2), init=0, name=f"sd_sub{k}") for k in range(4)]
        run = Register(UInt(14), init=0, name="sd_run")
        bi = Register(UInt(5), init=0, name="sd_blk")
        tch = Register(UInt(5), init=0, name="sd_tc")
        newpic = Register(Bool(), init=0, name="sd_newpic")
        popen = Register(Bool(), init=0, name="sd_pic_open")
        pdone = Register(UInt(14), init=0, name="sd_pic_done")
        pidr = Register(Bool(), init=0, name="sd_pic_idr")

        at = {s: state == s for s in range(21)}

        def any_of(states):
            acc = _B(0)
            for s in states:
                acc = acc | at[s]
            return acc

        w = io.win
        v = io.ue_value
        pos, mag = _se(v)

        # ---------------------------------------------------------------- the read
        ref1 = nref == 1                                        # te(v) with cMax 1 is one bit
        is_ue = any_of((RUN, MBT, CHR, SUB, MVD, CBP, QPD)) | (at[REF] & ~ref1)
        addr_bad = at[MBT] & (a >= total)                       # before mb_type is read
        need = mux(is_ue, mux(io.ue_too_long, _U(32, 7), io.ue_length), _U(0, 7))
        need = mux(at[REF] & ref1, _U(1, 7), need)
        need = mux(at[I4], mux(w[63], _U(1, 7), _U(4, 7)), need)
        need = mux(at[PCMA] & ~io.aligned, _U(1, 7), need)
        need = mux(at[PCM], _U(8, 7), need)
        need = mux(addr_bad, _U(0, 7), need)
        busy = ~at[IDLE] & ~at[BLK]
        past_end = io.ended & (_zx(need, 16) > io.left)
        known = io.ended | (io.avail != 0)                      # more_rbsp_data() can be told
        more = ~io.ended | (io.left != 0)
        waits_more = any_of((SMORE, MBEND))
        dc_next = (bi == 18) | (bi == 19)                       # a chroma DC block needs no nC
        ncq_ok = dc_next | io.nc_valid
        # every read, and so every refusal, waits for t_ready: behind parse's token
        # register a read never runs ahead of a token not yet taken (D-0019)
        can = (busy & io.unit & (past_end | (need <= io.avail)) & (~waits_more | known)
               & (~at[NCQ] | ncq_ok) & (io.t_ready | at[NCQ]))     # nC's wait reads nothing
        bad_read = past_end | (is_ue & io.ue_too_long)

        # (refuse, its class) of a read that is not a read error, first match wins
        mbt_max = mux(p, _U(30, 32), _U(25, 32))
        qp_ok = mux(pos, mag <= 25, mag <= 26)
        checks = [
            (at[RUN] & ((_zx(a, 33) + v) > _zx(total, 33)), E_ADDR),
            (at[MBT] & (v > mbt_max), E_SYNTAX),
            (any_of((CHR, SUB)) & (v > 3), E_SYNTAX),
            (at[REF] & ~ref1 & (v > _zx(nref, 32)), E_SYNTAX),
            (at[CBP] & (v > 47), E_SYNTAX),
            (at[QPD] & ~qp_ok, E_SYNTAX),
            (at[PCMA] & ~io.aligned & w[63], E_SYNTAX),
        ]
        oor = _B(0)
        oor_code = _U(0, 4)
        for cond, code in reversed(checks):
            oor = oor | cond
            oor_code = mux(cond, _U(code, 4), oor_code)
        own_fail = can & (addr_bad | bad_read | oor)
        own_code = mux(addr_bad, _U(E_ADDR, 4), mux(bad_read, mux(past_end, _U(E_RBSP, 4), _U(E_SYNTAX, 4)),
                                                     oor_code))

        # a refusal elsewhere, told on restart: the unit is dropped if it is this module's
        abort = io.restart & io.unit & (~at[IDLE] | io.hdr_valid)

        # ------------------------------------------------------- the block reader
        bk = block(Block, "h264_blk")
        for k in ("win", "avail", "ended", "left"):
            port = getattr(bk.io, k)
            port <<= getattr(io, k)
        in_blk = at[BLK]
        fail = own_fail | (in_blk & bk.io.err_valid)
        io.err_valid <<= fail
        io.err_code <<= mux(in_blk, bk.io.err_code, own_code)

        # the walk: the next coded block after index `from_`
        def coded(k):
            if k == 1:
                return i16
            if k <= 17:
                return cbpl[(k - 2) >> 2]
            if k <= 19:
                return cbpc != 0
            return cbpc == 2

        from_ = mux(at[QPD], _U(0, 5), bi)
        nxt_blk = _U(0, 5)
        for k in range(27, 0, -1):
            nxt_blk = mux(coded(k) & (from_ < k), _U(k, 5), nxt_blk)
        blk_id = mux(bi == 1, _U(16, 5), mux(bi < 18, (bi - 2)[0:5], mux(bi < 20, (bi - 1)[0:5], bi)))
        io.nc_req <<= at[NCQ] & ~dc_next
        io.nc_blk <<= blk_id
        bk.io.nc <<= io.nc
        bk.io.dc <<= dc_next
        bk.io.ac <<= (bi >= 20) | ((bi >= 2) & (bi < 18) & i16)
        bk.io.c_ready <<= io.t_ready

        # ------------------------------------------------------------- the tokens
        emits = any_of(tuple(s for s in KIND if s != BLK))
        own_emit = can & ~own_fail & emits
        io.t_valid <<= mux(in_blk, bk.io.c_valid, own_emit)
        go = can & ~own_fail & (~emits | io.t_ready)
        bk.io.start <<= at[NCQ] & go
        bk.io.abort <<= abort

        kind = _U(0, 4)
        for s, t in KIND.items():
            kind = mux(at[s], _U(t, 4), kind)
        io.t_kind <<= kind

        itype = mux(p, (v - 5)[0:5], v[0:5])                    # the I-slice mb_type, in MBT
        cbp_tab = {"intra": ndf.coded_block_pattern()["intra"], "inter": ndf.coded_block_pattern()["inter"]}
        cbp_val = _U(0, 6)
        for k in range(48):
            cbp_val = mux(v == k, mux(inter, _U(cbp_tab["inter"][k], 6), _U(cbp_tab["intra"][k], 6)), cbp_val)
        sum_pos = (_zx(qp, 7) + mag[0:7])[0:7]
        qp_new = mux(pos, mux(sum_pos >= 52, (sum_pos - 52)[0:6], sum_pos[0:6]),
                     mux(_zx(qp, 32) >= mag, (qp - mag[0:6])[0:6], (qp + 52 - mag[0:6])[0:6]))
        mvd = mux(pos, mux(mag > 65535, _U(65535, 17), mag[0:17]),
                  mux(mag > 65536, _U(1 << 16, 17), (_U(0, 17) - mag[0:17])[0:17]))

        ta = _zx(a, 14)
        ta = mux(any_of((I4, SUB, REF, PCM)), _zx(cnt, 14), ta)
        ta = mux(at[MVD], ((_zx(cnt[0:2], 14) << 3) | (_zx(sidx, 14) << 1) | _zx(comp, 14))[0:14], ta)
        ta = mux(at[TCT], _zx(blk_id, 14), ta)
        ta = mux(in_blk, ((_zx(blk_id, 14) << 4) | _zx(bk.io.c_pos, 14))[0:14], ta)
        io.t_a <<= ta
        tb = _U(0, 17)
        tb = mux(at[SLICE], _zx(newpic, 17), tb)
        tb = mux(at[MBT], _zx(v[0:5], 17), tb)
        tb = mux(at[I4], mux(w[63], _U(8, 17), _zx((w >> 60)[0:3], 17)), tb)
        tb = mux(any_of((CHR, SUB)), _zx(v[0:2], 17), tb)
        tb = mux(at[REF], mux(ref1, _zx(~w[63], 17), _zx(v[0:4], 17)), tb)
        tb = mux(at[MVD], mvd, tb)
        tb = mux(at[CBP], _zx(cbp_val, 17), tb)
        tb = mux(at[QPD], _zx(qp_new, 17), tb)
        tb = mux(at[QP0], _zx(qp, 17), tb)
        tb = mux(at[TCT], _zx(tch, 17), tb)
        tb = mux(at[PCM], _zx(w[56:64], 17), tb)
        tb = mux(at[SEND], _zx(a == total, 17), tb)
        # the slice-end token on its own, from registers only, for parse's
        # token stage to pass on without holding it (D-0019); offered exactly
        # when t_valid is in SEND
        io.send <<= at[SEND] & io.unit
        io.send_a <<= _zx(a, 14)
        io.send_b <<= _zx(a == total, 17)
        tb = mux(in_blk, bk.io.c_level, tb)
        io.t_b <<= tb

        # ---------------------------------------------------- where each read goes
        npart_last = mux(mbt == 0, _U(0, 9), mux(mbt < 3, _U(1, 9), _U(3, 9)))
        sub_t = mux(cnt[0:2] == 0, subs[0], mux(cnt[0:2] == 1, subs[1], mux(cnt[0:2] == 2, subs[2], subs[3])))
        sub_last = mux(mbt < 3, _U(0, 2), mux(sub_t == 0, _U(0, 2), mux(sub_t == 3, _U(3, 2), _U(1, 2))))
        reads_ref = nref != 0
        inter_v = p & (v < 5)
        after_mb = mux(p, _U(RUN, 5), _U(MBT, 5))
        to_walk = mux(nxt_blk == 0, _U(MBEND, 5), _U(NCQ, 5))
        nxt = _U(IDLE, 5)
        table = {
            SLICE: mux(p, _U(RUN, 5), _U(MBT, 5)),
            RUN: mux(v == 0, _U(MBT, 5), _U(SKIP, 5)),
            SKIP: mux(run == 1, _U(SMORE, 5), _U(SKIP, 5)),
            SMORE: mux(more, _U(MBT, 5), _U(SEND, 5)),
            MBT: mux(inter_v, mux(v < 3, mux(reads_ref, _U(REF, 5), _U(MVD, 5)), _U(SUB, 5)),
                     mux(itype == 25, _U(PCMA, 5), mux(itype == 0, _U(I4, 5), _U(CHR, 5)))),
            I4: mux(cnt == 15, _U(CHR, 5), _U(I4, 5)),
            CHR: mux(i16, _U(QPD, 5), _U(CBP, 5)),
            SUB: mux(cnt == 3, mux((mbt == 3) & reads_ref, _U(REF, 5), _U(MVD, 5)), _U(SUB, 5)),
            REF: mux(cnt == npart_last, _U(MVD, 5), _U(REF, 5)),
            MVD: mux(comp & (sidx == sub_last) & (cnt == npart_last), _U(CBP, 5), _U(MVD, 5)),
            CBP: mux(cbp_val == 0, _U(QP0, 5), _U(QPD, 5)),
            QPD: to_walk,
            QP0: _U(MBEND, 5),
            NCQ: _U(BLK, 5),
            TCT: to_walk,
            PCMA: mux(io.aligned, _U(PCM, 5), _U(PCMA, 5)),
            PCM: mux(cnt == 383, _U(QP0, 5), _U(PCM, 5)),
            MBEND: mux(more, after_mb, _U(SEND, 5)),
            SEND: _U(IDLE, 5),
        }
        for s, t in table.items():
            nxt = mux(at[s], t, nxt)

        start = at[IDLE] & io.unit & io.hdr_valid & ~io.restart
        done = go & at[SEND]
        io.mine <<= io.unit & (~at[IDLE] | io.hdr_valid)
        io.drop <<= done | fail | abort
        # bits are taken whether or not the read is refused: a refusal drops the
        # unit, and the bit reader drops before it takes (D-0019)
        io.take <<= mux(in_blk, bk.io.take, can & (~emits | io.t_ready) & (need != 0))
        io.n <<= mux(in_blk, bk.io.n, need)
        io.pic_open <<= popen
        io.pic_done <<= pdone[0:13]
        io.pic_idr <<= pidr

        i_slice_cbp = (itype - 1)[0:5]                          # Intra_16x16: (m - 1)
        u12 = mux(i_slice_cbp >= 12, (i_slice_cbp - 12)[0:5], i_slice_cbp)
        with if_(start):
            state <<= _U(SLICE, 5)
            a <<= _zx(io.h_first_mb, 14)
            qp <<= io.h_qp
            p <<= io.h_p
            nref <<= io.h_nref
            wm = _zx(field(io.h_sps, SPS_WORD, "wm1"), 8) + 1
            hm = _zx(field(io.h_sps, SPS_WORD, "hm1"), 8) + 1
            total <<= (wm[0:8] * hm[0:8])[0:14]
            newpic <<= ~popen
            with if_(~popen):
                popen <<= _B(1)
                pidr <<= io.h_idr
                pdone <<= _U(0, 14)
        with if_(go):
            state <<= nxt
            with if_(at[RUN] & (v != 0)):
                run <<= v[0:14]
            with if_(at[SKIP]):
                a <<= (a + 1)[0:14]
                run <<= (run - 1)[0:14]
            with if_(at[MBT]):
                mbt <<= v[0:5]
                inter <<= inter_v
                i16 <<= ~inter_v & (itype != 0) & (itype != 25)
                cnt <<= _U(0, 9)
                sidx <<= _U(0, 2)
                comp <<= _B(0)
                cbpl <<= mux(i_slice_cbp >= 12, _U(15, 4), _U(0, 4))
                cbpc <<= mux(u12 >= 8, _U(2, 2), mux(u12 >= 4, _U(1, 2), _U(0, 2)))
            with if_(any_of((I4, PCM))):
                cnt <<= (cnt + 1)[0:9]
            with if_(at[SUB]):
                for k in range(4):
                    with if_(cnt == k):
                        subs[k] <<= v[0:2]
                cnt <<= mux(cnt == 3, _U(0, 9), (cnt + 1)[0:9])
            with if_(at[REF]):
                cnt <<= mux(cnt == npart_last, _U(0, 9), (cnt + 1)[0:9])
            with if_(at[MVD]):
                comp <<= ~comp
                with if_(comp):
                    sidx <<= mux(sidx == sub_last, _U(0, 2), (sidx + 1)[0:2])
                    with if_(sidx == sub_last):
                        cnt <<= (cnt + 1)[0:9]
            with if_(at[CBP]):
                cbpl <<= cbp_val[0:4]
                cbpc <<= cbp_val[4:6]
            with if_(at[QPD]):
                qp <<= qp_new
            with if_(any_of((QPD, TCT))):
                bi <<= nxt_blk
            with if_(at[PCMA] & io.aligned):
                cnt <<= _U(0, 9)
            with if_(at[MBEND]):
                a <<= (a + 1)[0:14]
            with if_(at[SEND]):
                pdone <<= a
                with if_(a == total):
                    popen <<= _B(0)
        with if_(in_blk & bk.io.done):
            state <<= _U(TCT, 5)
            tch <<= bk.io.tc
        with if_(fail | abort | (io.restart & at[IDLE])):
            state <<= _U(IDLE, 5)
            popen <<= _B(0)
            pdone <<= _U(0, 14)
