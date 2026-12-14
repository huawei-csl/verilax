"""6-Tap Fixed-Point Systolic FIR, 10 GHz fork, in Spire HDL — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

The same block as `designs/fir10ghz/hw/fir6_top.py`, written in a second HDL
so the two front ends can be compared on one design at a clock where a few
picoseconds decide (TODO #168g). It is fir10ghz's Spire variant:
`scripts/flow.sh --design fir10ghz --hdl spire` builds it, and
`hdl/scripts/gen-rtl.sh` emits it as `fir6_top`. The five things
ARCH-BLOCK-001 lists, as `fir6_top.py` lists them:

  1. a chain of six identical cells (`mac_cell.py`), the sample and the
     enable travelling down it one cell a cycle (D-0031);
  2. the sample's entry into the chain, registered at the boundary (D-0021);
  3. the valid pipeline: `x_valid_q -> v1 -> v2 -> v3 -> v4` ahead of the
     chain, `v_o0 .. v_o3 -> y_valid` behind it;
  4. the one carry-propagate adder, `s[0] + k[0]`, a conditional-sum adder
     of six 3-bit chunks whose select chain is cut into three stages (D-0019,
     D-0031);
  5. the W-bit output register behind it, which is `y_data`, sign-extended
     from three copies of its sign bit (D-0004, D-0031).

Same ports (IO-SIG-001), same latency (FIR-LAT-001: 16), the same registers,
each with or without reset as `hw/` has it (ARCH-RESET-001, D-0028, D-0029:
only the valid bits and the enables have one), and the same copies kept apart
(`keep=True`, where `hw/` keeps a module's hierarchy). The clock and the reset
are not ports declared here: Spire attaches them when it emits, in the style
`rtl-spire.reset` in `designs/fir10ghz/design.yaml` names — synchronous `rst`,
pyCircuit's own.
"""

from __future__ import annotations

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, cat, mux

from mac_cell import ACC_W, COEF_W, SAMPLE_W, booth_encode, mac_cell, register, zext

N_TAPS = 6          # PRM-TAPS-001
RESULT_W = 32       # IO-SIG-001: y_data is 32 bits (D-0004)
LATENCY = 16        # FIR-LAT-001: x_valid_q, four product stages, two accumulate, a cell each, four adder


def _add(a, b, width):
    """`a + b` modulo 2^width, both zero-extended first — pyCircuit's same-width `+`."""
    return (zext(a, width) + zext(b, width))[0:width]


def _plus_one(a, b, width):
    """`a + b + 1` modulo 2^width as one two-operand add, the 1 as carry-in:
    {a, 1} + {b, 1} = 2 (a + b + 1) — `plus_one4`/`plus_one3`."""
    one = Const(1, UInt(1))
    return _add(cat(one, zext(a, width)), cat(one, zext(b, width)), width + 1)[1:width + 1]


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

        # ── 0 + 3. The valid bit, registered (D-0021), and the valid pipeline
        # ahead of the chain; reset-low, so a sample in flight at a reset is
        # never accumulated (FIR-RESET-001).
        x_valid_q = register(Bool(), io.x_valid, name="x_valid_q", reset=True)
        v1 = register(Bool(), x_valid_q, name="v1", reset=True)
        v2 = register(Bool(), v1, name="v2", reset=True)
        v3 = register(Bool(), v2, name="v3", reset=True)
        v4 = register(Bool(), v3, name="v4", reset=True)

        # The coefficient port registered (D-0032), no reset, and one copy of
        # `c_shift` a cell, kept apart (`BitReg`).
        c_in_q = register(UInt(COEF_W), io.c_in, name="c_in_q")
        sh = [register(Bool(), io.c_shift, name=f"sh{k}", keep=True) for k in range(N_TAPS)]

        # ── 1 + 2. The chain: cell 5's pair two constant zeros (MAC-REC-001
        # line 1), its coefficient the encoded port (D-0023), its sample the
        # port and its enable `v4`; every edge then runs cell k+1 -> cell k.
        zero = Const(0, UInt(ACC_W))
        s_up, k_up, c_up, x_up, e_up = zero, zero, booth_encode(c_in_q), io.x_data, v4
        for k in reversed(range(N_TAPS)):
            s_up, k_up, c_up, x_up, e_up = mac_cell(
                k, x_data=x_up, acc_v=e_up, c_in=c_up, c_shift=sh[k], s_up=s_up, k_up=k_up)
        s0, k0, e0 = s_up, k_up, e_up

        # ── 3, the rest: one valid bit for cell 0's load, one per adder stage.
        v_o0 = register(Bool(), e0, name="v_o0", reset=True)
        v_o1 = register(Bool(), v_o0, name="v_o1", reset=True)
        v_o2 = register(Bool(), v_o1, name="v_o2", reset=True)
        v_o3 = register(Bool(), v_o2, name="v_o3", reset=True)
        y_valid_q = register(Bool(), v_o3, name="y_valid_q", reset=True)
        assert LATENCY == 1 + 4 + 2 + (N_TAPS - 1) + 4

        # ── 4. The conditional-sum adder (D-0019, D-0031). Stage 1: the low
        # chunk's sum and carry out, every other chunk's two candidate sums —
        # without and with a carry in — the middle ones one bit wider (their
        # carry out), the high one modulo its width. `oa` is laid out as
        # `hw/`'s is, low first: lo 0-2, c 3, m1 4-11, m2 12-19, m3 20-27,
        # m4 28-35, h 36-41.
        def chunk(x, i):
            return x[3 * i:3 * i + 3]

        low = _add(chunk(s0, 0), chunk(k0, 0), 4)
        mids = []
        for i in range(1, 5):
            a, b = chunk(s0, i), chunk(k0, i)
            mids += [_add(a, b, 4), _plus_one(a, b, 4)]
        h_a, h_b = chunk(s0, 5), chunk(k0, 5)
        oa_d = cat(low[0:3], low[3], *mids, _add(h_a, h_b, 3), _plus_one(h_a, h_b, 3))
        oa = register(UInt(42), oa_d, name="oa")

        # Select stage 1: the low carry picks m1, its carry m2; registered with
        # the candidates not yet chosen. oc0: lo 0-8, c 9, m3 10-17, m4 18-25, h 26-31.
        m1 = mux(oa[3], oa[8:12], oa[4:8])
        m2 = mux(m1[3], oa[16:20], oa[12:16])
        oc0 = register(UInt(32), cat(oa[0:3], m1[0:3], m2[0:3], m2[3], oa[20:36], oa[36:42]),
                       name="oc0")
        # Select stage 2: m3, m4. oc1: lo 0-14, c 15, h 16-21.
        m3 = mux(oc0[9], oc0[14:18], oc0[10:14])
        m4 = mux(m3[3], oc0[22:26], oc0[18:22])
        oc1 = register(UInt(22), cat(oc0[0:9], m3[0:3], m4[0:3], m4[3], oc0[26:32]), name="oc1")
        # Select stage 3: the high chunk, into the output register.
        total = cat(oc1[0:15], mux(oc1[15], oc1[19:22], oc1[16:19]))

        # ── 5. The output register, and three copies of its sign (D-0031).
        y_q = register(UInt(ACC_W), total, name="y_q")
        ysign = [register(Bool(), total[ACC_W - 1], name=f"ysign{i}", keep=True) for i in range(3)]

        io.y_valid <<= y_valid_q
        # D-0004: y_data is the W-bit result sign-extended to 32 bits, five
        # ports a copy at most (ysign2 drives the top four).
        io.y_data <<= cat(y_q, *([ysign[0]] * 5), *([ysign[1]] * 5), *([ysign[2]] * 4))
