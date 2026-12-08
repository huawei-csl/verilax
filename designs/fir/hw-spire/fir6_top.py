"""6-Tap Fixed-Point Systolic FIR in Spire HDL — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

The same block as `designs/fir/hw/fir6_top.py`, written in a second HDL so the
two front ends can be compared on one design (TODO #168). It is fir's Spire
variant: `scripts/flow.sh --design fir --hdl spire` builds it, and
`hdl/scripts/gen-rtl.sh` emits it as `fir6_top`. The five things ARCH-BLOCK-001
lists, as `fir6_top.py` lists them:

  1. a chain of six identical cells (`mac_cell.py`), each holding its partial
     sum as a carry-save (sum, carry) pair (D-0014) behind one stage register
     cut (D-0015);
  2. the net that presents `x_data` to all six in the same cycle;
  3. the valid pipeline `v1 -> v2 -> y_valid`, `v1` every cell's accumulator
     enable;
  4. the one carry-propagate adder, `s[0] + k[0]`;
  5. the W-bit output register behind it, which is `y_data`, sign-extended.

Same ports (IO-SIG-001: clk, rst, x_valid, x_data[8], c_shift, c_in[8],
y_valid, y_data[32]), same latency (FIR-LAT-001: 3), same flip-flops (CON-RES-001:
717), same reset (ARCH-RESET-001: synchronous, active high, one cycle, zero into
every register). The clock and the reset are not ports declared here: Spire
attaches them when it emits, in the style `rtl-spire.reset` in
`designs/fir/design.yaml` names — synchronous `rst`, pyCircuit's own.

The experiment this came from, `designs/fir/experiments/spire/gen.py cs`, had
to write the reset out as an ordinary input muxed into every register and
rename it on emission, because Spire 0.4.0 had only an asynchronous reset
(P-0011). The pinned Spire has `spire.Reset`, so the registers here are
ordinary Spire registers with `init=0`.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, cat

from mac_cell import ACC_W, COEF_W, SAMPLE_W, mac_cell, register

N_TAPS = 6          # PRM-TAPS-001
RESULT_W = 32       # IO-SIG-001: y_data is 32 bits (D-0004)
LATENCY = 3         # FIR-LAT-001, D-0015


class Fir6Top(Component):
    def __init__(self):
        self.io = IORecord(
            x_valid=Input(Bool()),
            x_data=Input(UInt(SAMPLE_W)),
            c_shift=Input(Bool()),
            c_in=Input(UInt(COEF_W)),
            y_valid=Output(Bool()),
            y_data=Output(UInt(RESULT_W)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io

        # ── 3, the valid pipeline: v1 -> v2 -> y_valid ───────────────
        # Reset-low, so a sample in flight at a reset is never accumulated
        # (FIR-RESET-001).
        v1 = register(Bool(), io.x_valid, name="v1")
        v2 = register(Bool(), v1, name="v2")
        y_valid = register(Bool(), v2, name="y_valid_q")
        assert LATENCY == 3

        # ── 1 + 2. The chain, and the broadcast net that feeds it ────
        # Cell 5's upstream pair is two constant zeros (MAC-REC-001 line 1)
        # and its upstream coefficient the port c_in; both edges then run
        # cell k+1 -> cell k (DEF-CELL-001, IO-COEF-001).
        zero = Const(0, UInt(ACC_W))
        s_up, k_up, c_up = zero, zero, io.c_in
        for k in reversed(range(N_TAPS)):
            s_up, k_up, c_up = mac_cell(k, x_data=io.x_data, acc_en=v1, c_in=c_up,
                                        c_shift=io.c_shift, s_up=s_up, k_up=k_up)

        # ── 4 + 5. The one adder, into the output register ───────────
        # r[0] = s[0] + k[0], modulo 2^W and exact (FIR-RANGE-001,
        # PRM-ACCW-001); loaded every cycle (IO-NOBP-001).
        y_q = register(UInt(ACC_W), (s_up + k_up)[0:ACC_W], name="y_q")

        io.y_valid <<= y_valid
        # D-0004: y_data is the W-bit result sign-extended to 32 bits.
        io.y_data <<= cat(y_q, *([y_q[ACC_W - 1]] * (RESULT_W - ACC_W)))
