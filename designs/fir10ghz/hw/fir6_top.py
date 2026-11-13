"""6-Tap Fixed-Point Systolic FIR — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

in exact integer arithmetic over signed 8-bit samples and coefficients
(CHR-INTENT-001, FIR-TF-001, FIR-EXACT-001), one sample accepted per clock
cycle indefinitely (FIR-RATE-001), result available `LATENCY` = 6 cycles later
(FIR-LAT-001, D-0015, D-0017, D-0021: the sample is registered at the boundary,
in every cell, and its valid bit here).

ARCH-BLOCK-001 says the block MUST consist of exactly five things, and this
file is those five:

  1. a chain of six identical `mac_cell`s (ARCH-CHAIN-001, MAC-CELL-001), each
     holding its partial sum as a carry-save (sum, carry) pair (D-0014) and
     cutting its tree twice with stage registers (D-0015, D-0017);
  2. the net that presents `x_data` to all six of them in the same cycle — the
     one non-local wire in the block, and the price of the transposed form
     (DEF-TRANSPOSED-001, D-0001);
  3. the valid pipeline, five 1-bit registers `v1 -> v2 -> v3 -> v4 ->
     y_valid` delaying `x_valid` by five cycles; `v1` goes to every cell,
     which registers its own copy of `v2` as its accumulator enable (D-0019);
  4. the one carry-propagate adder in the block, `s[0] + k[0]`, which resolves
     cell 0's pair in two stages (D-0017): the low half and its carry out in
     one cycle, registered with the pair's high halves, and the high half with
     that carry in the next — the only place a carry runs further than a bit;
  5. the `W`-bit output register behind it, which is `y_data`, sign-extended.

Cycle by cycle, a sample accepted in cycle `t`: its product is formed and
reduced to four rows in every cell's first stage register in `t`, to two rows
in the second in `t+1`; added into the pairs in `t+2` under `v2`; the low half
of cell 0's pair resolved in `t+3`, the high half into the output register in
`t+4`; and on `y_data`, with `y_valid` high, in `t+5`.

There is no state machine, no counter, no arbiter and no queue, which is what
makes FIR-RATE-001 unconditional: a block with nothing to arbitrate has no
condition under which it could stall, so it carries no flow control at all
(IO-NOBP-001, D-0002).

Partial sums travel from cell 5 towards cell 0 and cell 0's accumulator is the
result, so the six instances below run `k = 5 … 0` and threads three signals down it:
the pair `(s[k+1], k[k+1])` and the coefficient `c[k+1]`. Cell 5's upstream
operands are the port `c_in` and a pair of constant zeros (MAC-REC-001 line 1).

The ports are the eight IO-SIG-001 lists verbatim. pyCircuit 6 owns the clock
and reset and names them `pyc_clk`/`pyc_rst`, and emits the `FirResult` Struct
as one packed port; `hdl/scripts/gen-rtl.sh` wraps the design in a `fir6_top`
that calls them `clk`/`rst`, `y_valid` and `y_data` — wiring, no logic.

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63), and ported to pyCircuit 6's
source language by hand (TODO #159b). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir10ghz impl-gate` is the stage that re-measures it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

from mac_cell import ACC_W, BitReg, MacCell, booth_encode

RESULT_W = 32       # IO-SIG-001: y_data is 32 bits (D-0004)


@ac.struct
class FirResult:
    """IO-SIG-001's two outputs, which travel together: the result and its strobe."""

    y_valid: ac.u1
    y_data: ac.bits[RESULT_W]


def plus_one4(a: ac.bits[4], b: ac.bits[4]) -> ac.bits[4]:
    """a + b + 1 as ONE two-operand add, the 1 as carry-in: {a, 1} + {b, 1}
    = 2 (a + b + 1), bits [4:1] -- not a 3:2 layer in front of one."""
    one: ac.u1 = 1
    total = ac.concat(a, one) + ac.concat(b, one)
    return total[1:5]


def plus_one3(a: ac.bits[3], b: ac.bits[3]) -> ac.bits[3]:
    """`plus_one4` for the high chunk, modulo its width (r[0]'s carry out is dropped)."""
    one: ac.u1 = 1
    total = ac.concat(a, one) + ac.concat(b, one)
    return total[1:4]


def resolve(c: ac.u1, lo: ac.bits[15], h0: ac.bits[3], h1: ac.bits[3]) -> ac.bits[ACC_W]:
    """The adder's last select stage: the carry picks the high chunk (D-0031)."""
    h = h1 if c else h0
    return ac.concat(h, lo)


@ac.module
def Fir6Top(x_valid: ac.u1, x_data: ac.u8, c_shift: ac.u1, c_in: ac.u8) -> FirResult:
    # ── 0 + 3. The sample's valid bit, registered (D-0021), and the valid
    # pipeline ahead of the chain: x_valid_q -> v1 -> v2 -> v3 -> v4 ──────
    # Since D-0020 the input delay is measured from the clock as this block's
    # registers see it, so `x_data` has no insertion credit left to spend
    # behind the port. The sample is registered at the boundary, in cell 5's
    # own `SampleReg` (MAC-CELL-001), and its valid bit here, `x_valid_q`.
    # Since D-0032 `c_in` and `c_shift` are registered at the boundary too, one
    # cycle like the sample: `c_in_q` below, and one copy of `c_shift` a cell
    # (`BitReg`, so the copies stay six flip-flops). The coefficient side then
    # lags the port by the same cycle as the sample side, so no shift IO-COEF-003
    # allows reaches a sample differently. Direct, the port's input delay and
    # the 90-enable tree behind it missed 113 ps on pyCircuit 6 by 2.7 ps (#160).
    #
    # D-0031: one valid bit per product stage behind `x_valid_q`; the last,
    # `v4`, is cell 5's `acc_v`, so cell 5's enable is high in the cycle its
    # stage B loads. Reset-low like every valid bit, so a sample in flight at a
    # reset is never accumulated (FIR-RESET-001).
    x_valid_q: ac.u1 = 0
    v1: ac.u1 = 0
    v2: ac.u1 = 0
    v3: ac.u1 = 0
    v4: ac.u1 = 0
    # ... and behind the chain: cell 0's enable is high in the cycle before its
    # pair loads; one bit for that load, then one for each adder stage.
    v_o0: ac.u1 = 0
    v_o1: ac.u1 = 0
    v_o2: ac.u1 = 0
    v_o3: ac.u1 = 0
    y_valid_q: ac.u1 = 0
    # The coefficient port, registered (D-0032). No reset: what it holds is
    # loaded only under a `c_shift` copy, which samples the port as it does.
    c_in_q: ac.u8  # no initializer: no reset (D-0032)

    # ── 4 + 5. The output adder's registers, and the output register ────
    # None of these registers has a reset since D-0028: each is read only under
    # `y_valid`, which reset clears (ARCH-RESET-001). Six chunks of 3 bits at
    # W = 18 since D-0031 (fir_params.adder_chunks), low first. Stage 1: the low
    # chunk's sum and carry out; each middle chunk's two candidate sums with
    # their carry outs, one bit wider; the high chunk's two modulo its width.
    #
    # Each stage is one packed register (fewer state declarations keep the six
    # cells inside pyCircuit 6's source-check budget), its fields low first:
    #   oa  [42]: lo 0-2, c 3, m1 (two candidates, 4 bits each) 4-11, m2 12-19,
    #             m3 20-27, m4 28-35, h (two of 3 bits) 36-41;
    oa: ac.bits[42]  # no initializer: no reset (D-0028)
    # The select chain cut into stages (fir_params.adder_cuts: 2, 2, 1 levels):
    # at each cut, the bits chosen so far, the carry, and the candidates not
    # yet chosen.
    #   oc0 [32]: lo 0-8, c 9, m3 10-17, m4 18-25, h 26-31;
    #   oc1 [22]: lo 0-14, c 15, h 16-21.
    oc0: ac.bits[32]  # no initializer: no reset (D-0028)
    oc1: ac.bits[22]  # no initializer: no reset (D-0028)
    y_q: ac.bits[ACC_W]  # no initializer: no reset (D-0028)

    # ── 1 + 2. The chain ─────────────────────────────────────────────
    # Cell 5 has no upstream cell, so its pair is two constant zeros
    # (MAC-REC-001 line 1). Feeding literal zeros keeps the six cells one
    # module, and synthesis folds the two dead rows out of cell 5's tree for
    # free.
    #
    # D-0023: a coefficient is Booth-encoded once, where it enters the chain,
    # and travels encoded; cell 5's c_in is the encoded c_in port.
    #
    # DEF-CELL-001: cell k reads the partial sum of cell k+1, and IO-COEF-001
    # shifts c[k] <- c[k+1]; since D-0031 the sample and the enable enter at
    # cell 5 and travel down the chain one cell a cycle, through each cell's
    # own registers of them. Every edge runs cell k+1 -> cell k; only `c_shift`
    # (and the clock and reset) reaches all six.
    # D-0032: each cell's shift enable is its own registered copy of `c_shift`.
    c_code = booth_encode(c_in_q)
    sh5 = BitReg(c_shift)
    sh4 = BitReg(c_shift)
    sh3 = BitReg(c_shift)
    sh2 = BitReg(c_shift)
    sh1 = BitReg(c_shift)
    sh0 = BitReg(c_shift)
    cell5 = MacCell(x_data, v4, c_code, sh5, 0, 0)
    s5, k5, c5, x5, e5 = cell5
    cell4 = MacCell(x5, e5, c5, sh4, s5, k5)
    s4, k4, c4, x4, e4 = cell4
    cell3 = MacCell(x4, e4, c4, sh3, s4, k4)
    s3, k3, c3, x3, e3 = cell3
    cell2 = MacCell(x3, e3, c3, sh2, s3, k3)
    s2, k2, c2, x2, e2 = cell2
    cell1 = MacCell(x2, e2, c2, sh1, s2, k2)
    s1, k1, c1, x1, e1 = cell1
    cell0 = MacCell(x1, e1, c1, sh0, s1, k1)
    s0, k0, c0, x0, e0 = cell0

    # ── 3, the rest. y_valid: x_valid delayed by LATENCY cycles, nothing more ──
    # FIR-LAT-001 (L = 16: x_valid_q, four product stages, one enable a cell --
    # cell 0's one stage after its stage A -- and one valid bit an adder stage).
    # No enable and no condition: `y_valid` is high in exactly the cycles that
    # come LATENCY after an accepted sample (IO-RES-001), with no variation and
    # no warm-up. The pipeline free-runs, so a result in flight arrives whatever
    # the input does meanwhile; reset-low, so reset discards the samples in
    # flight (FIR-RESET-001, D-0015). The assignments run oldest stage first,
    # so each reads its predecessor's current value.
    @ac.rule
    def valid_pipeline() -> None:
        y_valid_q = v_o3
        v_o3 = v_o2
        v_o2 = v_o1
        v_o1 = v_o0
        v_o0 = e0
        v4 = v3
        v3 = v2
        v2 = v1
        v1 = x_valid_q
        x_valid_q = x_valid
        c_in_q = c_in

    # ── 4 + 5. The result ────────────────────────────────────────────
    # Cell 0's partial sum r[0] = s[0] + k[0], resolved by the one
    # carry-propagate adder in the block into the output register, which
    # loads every cycle — a pipeline stage, not a buffer (IO-NOBP-001). A
    # conditional-sum adder (D-0019): the first stage adds the chunks side by
    # side -- the low one, and both possible sums of every other one, without
    # and with a carry in -- and the later stages are only the carries choosing
    # among them, one 2:1 mux level a chunk, no carry chain; since D-0031 that
    # select chain is cut into three stages. The add is modulo 2^W and exact,
    # because r[0] fits W signed bits (FIR-RANGE-001, PRM-ACCW-001).
    # Stage 1 adds the chunks: the low chunk's sum and carry out, and every
    # other chunk's two candidate sums -- without and with a carry in -- the
    # middle ones with their carry outs, the high one modulo its width (r[0]'s
    # carry out is dropped). Select stage 1: the low carry picks the first
    # middle chunk and its carry out, that carry the second; registered with
    # the candidates not yet chosen. Select stage 2: the third and fourth middle
    # chunks. One Rule, oldest stage first so each reads the registers before
    # it as they stand (one Rule is cheaper for pyCircuit 6's source checks
    # than three).
    @ac.rule
    def adder() -> None:
        m3 = oc0[14:18] if oc0[9:10] else oc0[10:14]
        m4 = oc0[22:26] if m3[3:4] else oc0[18:22]
        oc1 = ac.concat(oc0[26:32], m4[3:4], m4[0:3], m3[0:3], oc0[0:9])
        m1 = oa[8:12] if oa[3:4] else oa[4:8]
        m2 = oa[16:20] if m1[3:4] else oa[12:16]
        oc0 = ac.concat(oa[36:42], oa[20:36], m2[3:4], m2[0:3], m1[0:3], oa[0:3])
        s_lo: ac.bits[4] = s0[0:3]
        k_lo: ac.bits[4] = k0[0:3]
        low = s_lo + k_lo
        s_m1: ac.bits[4] = s0[3:6]
        k_m1: ac.bits[4] = k0[3:6]
        s_m2: ac.bits[4] = s0[6:9]
        k_m2: ac.bits[4] = k0[6:9]
        s_m3: ac.bits[4] = s0[9:12]
        k_m3: ac.bits[4] = k0[9:12]
        s_m4: ac.bits[4] = s0[12:15]
        k_m4: ac.bits[4] = k0[12:15]
        s_h = s0[15:18]
        k_h = k0[15:18]
        oa = ac.concat(plus_one3(s_h, k_h), s_h + k_h,
                       plus_one4(s_m4, k_m4), s_m4 + k_m4,
                       plus_one4(s_m3, k_m3), s_m3 + k_m3,
                       plus_one4(s_m2, k_m2), s_m2 + k_m2,
                       plus_one4(s_m1, k_m1), s_m1 + k_m1,
                       low[3:4], low[0:3])

    # Select stage 3: the high chunk, into the output register. `total` is the
    # register's input, so the sign copies below load with it.
    total = resolve(oc1[15:16], oc1[0:15], oc1[16:19], oc1[19:22])

    @ac.rule
    def adder_out() -> None:
        y_q = total

    # D-0031: `y_data` is the output register sign-extended to 32 bits, as
    # D-0004 reads the surplus -- from copies of the sign bit, five ports each
    # at most. One flip-flop's sign driving 15 ports through one inverter
    # missed the output delay at 115 ps.
    sign = total[17:18]
    ysign0 = BitReg(sign)
    ysign1 = BitReg(sign)
    ysign2 = BitReg(sign)
    y_data = ac.concat(ysign2, ysign2, ysign2, ysign2,
                       ysign1, ysign1, ysign1, ysign1, ysign1,
                       ysign0, ysign0, ysign0, ysign0, ysign0, y_q)

    return FirResult(y_valid=y_valid_q, y_data=y_data)
