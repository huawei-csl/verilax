"""The residual block reader of `parse` (ARCH-BLK-001), in Spire HDL.

One block of coefficients (DEC-BLK-001), read on the bit reader's window one
syntax element a cycle with parse's four CAVLC decoders, each a module of its
own (spire_hier): `h264_coeff_token`, `h264_level`, `h264_total_zeros`,
`h264_run_before`.

`start` (while `idle`) names the block: `nc` its nC (0..16) or `dc` for a
chroma DC block (nC = -1, 4 coefficients), else `ac` for 15 coefficients, else
16. The reads, each waiting while it is longer than the window holds and the
unit's last byte is not in:

    CT     coeff_token                 TrailingOnes, TotalCoeff; TotalCoeff <= n
    T1     the trailing ones' signs    u(TrailingOnes) as one read
    LVL    each further level          one a cycle, suffixLength carried
    TZ     total_zeros                 when TotalCoeff < n; TotalCoeff + total_zeros <= n
    RUN    run_before, one a cycle     when zerosLeft > 0, and for every
                                       coefficient but the last

In RUN each cycle sends one coefficient out as a token (`c_valid` /
`c_ready`): its zig-zag position in the block's list (`c_pos`, 0 = the
list's first entry) and its level (`c_level`, 17-bit two's complement),
highest position first; the read waits for `c_ready`. The positions follow
from total_zeros as the runs are read: the first level lands at
TotalCoeff + total_zeros - 1 and each later one run_before + 1 below the one
before. Every position no token names is 0.

At the end `done` pulses with TotalCoeff (`tc`), and the reader is idle
again. A read that runs past the stop bit pulses `err_valid` with class 10,
one no code matches or out of its bound with class 4 (IO-ERR-001), and the
reader is idle: what becomes of the unit is its parent's to decide. `abort`
makes it idle at once, whatever it is reading (the parent dropped the unit).
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.control_structures import if_
from spire.expr import Const, Register, mux

from codes import CoeffToken, Level, RunBefore, TotalZeros
from spire_hier import block

_B = lambda v: Const(v, Bool())
_U = lambda v, w: Const(v, UInt(w))

E_CAVLC, E_RBSP = 4, 10

IDLE, CT, T1, LVL, TZ, RUN = range(6)
NAMES = "IDLE CT T1 LVL TZ RUN".split()


def _zx(x, w):
    return Const(0, UInt(w)) | x


class Block(Component):
    def __init__(self):
        self.io = IORecord(
            win=Input(UInt(64)), avail=Input(UInt(7)), ended=Input(Bool()), left=Input(UInt(16)),
            take=Output(Bool()), n=Output(UInt(7)),
            idle=Output(Bool()), start=Input(Bool()), abort=Input(Bool()),
            nc=Input(UInt(5)), dc=Input(Bool()), ac=Input(Bool()),
            c_valid=Output(Bool()), c_ready=Input(Bool()), c_pos=Output(UInt(4)), c_level=Output(UInt(17)),
            done=Output(Bool()), tc=Output(UInt(5)),
            err_valid=Output(Bool()), err_code=Output(UInt(4)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        state = Register(UInt(3), init=IDLE, name="blk_state")
        col = Register(UInt(3), init=0, name="blk_col")
        isdc = Register(Bool(), init=0, name="blk_dc")
        nmax = Register(UInt(5), init=16, name="blk_n")
        t1 = Register(UInt(2), init=0, name="blk_t1")
        tc = Register(UInt(5), init=0, name="blk_tc")
        i = Register(UInt(5), init=0, name="blk_i")            # the level being read / sent
        suffix = Register(UInt(3), init=0, name="blk_suffix")
        zl = Register(UInt(4), init=0, name="blk_zeros_left")
        pos = Register(UInt(4), init=0, name="blk_pos")
        lv = [Register(UInt(17), init=0, name=f"blk_level{k}") for k in range(16)]

        ct = block(CoeffToken, "h264_coeff_token")
        lvl = block(Level, "h264_level")
        tz = block(TotalZeros, "h264_total_zeros")
        rb = block(RunBefore, "h264_run_before")
        w = io.win
        ct.io.win <<= w[48:64]
        ct.io.col <<= col
        lvl.io.win <<= w[32:64]
        lvl.io.suffix <<= suffix
        lvl.io.plus2 <<= (i == _zx(t1, 5)) & (t1 != 3)
        tz.io.win <<= w[55:64]
        tz.io.tc <<= tc[0:4]
        tz.io.dc <<= isdc
        rb.io.win <<= w[53:64]
        rb.io.zeros_left <<= zl

        at = {s: state == s for s in range(6)}
        last = (i + 1)[0:5] == tc                              # the level being sent is the last
        run_read = at[RUN] & ~last & (zl != 0)

        # the bits each read needs; a code that matches nothing needs 16, the
        # most the model reads before it gives up (Bits.code)
        need = _U(0, 7)
        need = mux(at[CT], mux(ct.io.valid, _zx(ct.io.length, 7), _U(16, 7)), need)
        need = mux(at[T1], _zx(t1, 7), need)
        need = mux(at[LVL], mux(lvl.io.too_long, _U(16, 7), _zx(lvl.io.length, 7)), need)
        need = mux(at[TZ], mux(tz.io.valid, _zx(tz.io.length, 7), _U(16, 7)), need)
        need = mux(run_read, mux(rb.io.valid, _zx(rb.io.length, 7), _U(16, 7)), need)
        busy = ~at[IDLE]
        past_end = io.ended & (_zx(need, 16) > io.left)
        # every read, and so every refusal, waits for c_ready (h264_sd's, D-0019)
        can = busy & (past_end | (need <= io.avail)) & io.c_ready

        bad = (at[CT] & (~ct.io.valid | (_zx(ct.io.tc, 5) > nmax))
               | at[LVL] & lvl.io.too_long
               | at[TZ] & (~tz.io.valid | ((tc + tz.io.value)[0:5] > nmax))
               | run_read & (~rb.io.valid | (rb.io.value > zl)))
        fail = can & (past_end | bad)
        io.err_valid <<= fail
        io.err_code <<= mux(past_end, _U(E_RBSP, 4), _U(E_CAVLC, 4))

        level_i = _U(0, 17)
        for k in range(16):
            level_i = mux(i == k, lv[k], level_i)
        emit = can & ~fail & at[RUN]
        io.c_valid <<= emit
        io.c_pos <<= pos
        io.c_level <<= level_i
        go = can & ~fail & (~at[RUN] | io.c_ready)
        io.take <<= go & (need != 0)
        io.n <<= need

        # where each read goes next
        tc_new = ct.io.tc
        t1_new = ct.io.t1
        after_levels = mux(tc < nmax, _U(TZ, 3), _U(RUN, 3))
        nxt = _U(IDLE, 3)
        nxt = mux(at[CT] & (tc_new != 0), mux(t1_new != 0, _U(T1, 3), _U(LVL, 3)), nxt)
        nxt = mux(at[T1], mux(_zx(t1, 5) == tc, after_levels, _U(LVL, 3)), nxt)
        nxt = mux(at[LVL], mux((i + 1)[0:5] == tc, after_levels, _U(LVL, 3)), nxt)
        nxt = mux(at[TZ], _U(RUN, 3), nxt)
        nxt = mux(at[RUN], mux(last, _U(IDLE, 3), _U(RUN, 3)), nxt)
        # a coeff_token with TotalCoeff 0 ends the block at once
        finish = go & ((at[CT] & (tc_new == 0)) | (at[RUN] & last))
        io.done <<= finish
        io.tc <<= mux(at[CT], _U(0, 5), tc)
        io.idle <<= at[IDLE]

        run = mux(zl == 0, _U(0, 4), rb.io.value)
        into_run = go & ~at[RUN] & (nxt == RUN)
        # the first level lands at TotalCoeff + total_zeros - 1 (total_zeros 0 when TotalCoeff = n)
        first_pos = (tc + mux(at[TZ], _zx(tz.io.value, 5), _U(0, 5)) - 1)[0:4]
        i_next = mux(at[CT], _zx(t1_new, 5), mux(into_run, _U(0, 5), (i + 1)[0:5]))
        with if_(at[IDLE] & io.start):
            state <<= _U(CT, 3)
            isdc <<= io.dc
            nmax <<= mux(io.dc, _U(4, 5), mux(io.ac, _U(15, 5), _U(16, 5)))
            col <<= mux(io.dc, _U(4, 3),
                        mux(io.nc < 2, _U(0, 3), mux(io.nc < 4, _U(1, 3), mux(io.nc < 8, _U(2, 3), _U(3, 3)))))
        with if_(go):
            state <<= nxt
            with if_(at[CT] | at[LVL] | at[RUN] | into_run):
                i <<= i_next
            with if_(at[CT]):
                t1 <<= t1_new
                tc <<= tc_new
                suffix <<= mux((tc_new > 10) & (t1_new != 3), _U(1, 3), _U(0, 3))
                zl <<= _U(0, 4)
            with if_(at[T1]):
                for k in range(3):
                    # sign k is the k-th bit of the read; level k = 1 - 2 sign
                    with if_(t1 > k):
                        lv[k] <<= mux(w[63 - k], _U((1 << 17) - 1, 17), _U(1, 17))
            with if_(at[LVL]):
                for k in range(16):
                    with if_(i == k):
                        lv[k] <<= lvl.io.level
                suffix <<= lvl.io.suffix_next
            with if_(at[TZ]):
                zl <<= tz.io.value
            with if_(into_run):
                pos <<= first_pos
            with if_(at[RUN]):
                pos <<= (pos - _zx(run, 4) - 1)[0:4]
                zl <<= (zl - run)[0:4]
        with if_(fail | io.abort):
            state <<= _U(IDLE, 3)
