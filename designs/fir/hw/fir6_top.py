"""6-Tap Fixed-Point Systolic FIR — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

in exact integer arithmetic over signed 8-bit samples and coefficients
(CHR-INTENT-001, FIR-TF-001, FIR-EXACT-001), one sample accepted per clock
cycle indefinitely (FIR-RATE-001), result available `LATENCY` = 3 cycles later
(FIR-LAT-001, D-0015).

ARCH-BLOCK-001 says the block MUST consist of exactly five things, and this
file is those five:

  1. a chain of six identical `mac_cell`s (ARCH-CHAIN-001, MAC-CELL-001), each
     holding its partial sum as a carry-save (sum, carry) pair (D-0014) and
     cutting its tree once with a stage register (D-0015);
  2. the net that presents `x_data` to all six of them in the same cycle — the
     one non-local wire in the block, and the price of the transposed form
     (DEF-TRANSPOSED-001, D-0001);
  3. the valid pipeline, three 1-bit registers `v1 -> v2 -> y_valid`
     delaying `x_valid` by three cycles; `v1` is every cell's accumulator
     enable;
  4. the one carry-propagate adder in the block, `s[0] + k[0]`, which resolves
     cell 0's pair — the only place a carry runs the width of a word; its
     carry network is a Kogge-Stone prefix (PRM-CPA-001, D-0016);
  5. the `W`-bit output register behind it, which is `y_data`, sign-extended.

Cycle by cycle, a sample accepted in cycle `t`: its product is formed and half
reduced into every cell's stage register in `t`; added into the pairs in `t+1`
under `v1`; resolved by the adder into the output register in `t+2`; and on
`y_data`, with `y_valid` high, in `t+3`.

There is no state machine, no counter, no arbiter and no queue, which is what
makes FIR-RATE-001 unconditional: a block with nothing to arbitrate has no
condition under which it could stall, so it carries no flow control at all
(IO-NOBP-001, D-0002).

Partial sums travel from cell 5 towards cell 0 and cell 0's accumulator is the
result, so the six instances below run `k = 5 … 0` and thread three signals
down the chain: the pair `(s[k+1], k[k+1])` and the coefficient `c[k+1]`. Cell
5's upstream operands are the port `c_in` and a pair of constant zeros
(MAC-REC-001 line 1).

The ports are the eight IO-SIG-001 lists verbatim. pyCircuit 6 owns the clock
and reset and names them `pyc_clk`/`pyc_rst`, and emits the `FirResult` Struct
as one packed port; `hdl/scripts/gen-rtl.sh` wraps the design in a `fir6_top`
that calls them `clk`/`rst`, `y_valid` and `y_data` — wiring, no logic.

Written by `scripts/ndf2rtl.py` from `designs/fir/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63), and ported to pyCircuit 6's
source language by hand. Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir impl-gate` is the stage that re-measures it.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

from mac_cell import ACC_W, MacCell

RESULT_W = 32       # IO-SIG-001: y_data is 32 bits (D-0004)


@ac.struct
class FirResult:
    """IO-SIG-001's two outputs, which travel together: the result and its strobe."""

    y_valid: ac.u1
    y_data: ac.bits[RESULT_W]


def sext_result(value: ac.bits[ACC_W]) -> ac.bits[RESULT_W]:
    """`value` read as W-bit signed, extended to 32 bits — D-0004's surplus.

    The fourteen surplus bits are copies of the sign bit, written as copies:
    a select between two constants means the same and synthesises to the same
    wires, but `lec.sh` cannot pair a mux of constants in the RTL with the
    bare wire it maps to, and reports the fourteen bits unproven.
    """
    s = value[ACC_W - 1:ACC_W]
    return ac.concat(s, s, s, s, s, s, s, s, s, s, s, s, s, s, value)


def cpa_kogge_stone_or(a: ac.bits[ACC_W], b: ac.bits[ACC_W]) -> ac.bits[ACC_W]:
    """`a + b` modulo 2^W through a Kogge-Stone prefix over (g, t), PRM-CPA-001.

    The network runs on the transmit `t = a | b`, not on the propagate `a ^ b`:
    ORFS's `extract_fa` folds each `a ^ b` with its `a & b` into a half-adder
    cell, ASAP7 has one weak half adder, and on `+` that cell's output drove the
    whole prefix network (D-0016). Here the propagate feeds only the final XOR
    of its own bit. Five levels span 32 bits, enough for W = 18; a shift brings
    in zeros, which is a carry-in of 0. Written level by level: capture admits
    no loop over a list.
    """
    g0 = a & b
    t0 = a | b
    g1 = g0 | (t0 & (g0 << 1))
    t1 = t0 & (t0 << 1)
    g2 = g1 | (t1 & (g1 << 2))
    t2 = t1 & (t1 << 2)
    g4 = g2 | (t2 & (g2 << 4))
    t4 = t2 & (t2 << 4)
    g8 = g4 | (t4 & (g4 << 8))
    t8 = t4 & (t4 << 8)
    g16 = g8 | (t8 & (g8 << 16))
    return (a ^ b) ^ (g16 << 1)


@ac.module
def Fir6Top(x_valid: ac.u1, x_data: ac.u8, c_shift: ac.u1, c_in: ac.u8) -> FirResult:
    # ── 3, the valid pipeline: v1 -> v2 -> y_valid ───────────────────
    # v1 is x_valid one cycle late, the accumulator enable: the chain's state
    # moves once per accepted sample, in the cycle after it is accepted — when
    # its rows sit in the stage registers (FIR-ADV-001). Reset-low, so a sample
    # in flight at a reset is never accumulated (FIR-RESET-001).
    v1: ac.u1 = 0
    v2: ac.u1 = 0
    y_valid: ac.u1 = 0
    # ── 5, the W-bit output register ─────────────────────────────────
    y_q: ac.bits[ACC_W] = 0

    # ── 1 + 2. The chain, and the broadcast net that feeds it ────────
    # `x_data` and `v1` go to every cell unchanged and in the same cycle —
    # that is the broadcast of ARCH-CHAIN-001, fan-out six, written as the same
    # two values in every call rather than as a wire this file has to name.
    # Cell 5 has no upstream cell, so its pair is two constant zeros
    # (MAC-REC-001 line 1). Feeding literal zeros keeps the six cells one
    # module, and synthesis folds the two dead rows out of cell 5's tree.
    # DEF-CELL-001: cell k reads the partial sum of cell k+1, and IO-COEF-001
    # shifts c[k] <- c[k+1]; both edges run cell k+1 -> cell k.
    cell5 = MacCell(x_data, v1, c_in, c_shift, 0, 0)
    s5, k5, c5 = cell5
    cell4 = MacCell(x_data, v1, c5, c_shift, s5, k5)
    s4, k4, c4 = cell4
    cell3 = MacCell(x_data, v1, c4, c_shift, s4, k4)
    s3, k3, c3 = cell3
    cell2 = MacCell(x_data, v1, c3, c_shift, s3, k3)
    s2, k2, c2 = cell2
    cell1 = MacCell(x_data, v1, c2, c_shift, s2, k2)
    s1, k1, c1 = cell1
    cell0 = MacCell(x_data, v1, c1, c_shift, s1, k1)
    s0, k0, c0 = cell0

    # FIR-LAT-001: y_valid is x_valid delayed by three cycles, nothing more. No
    # enable and no condition, so it is high in exactly the cycles that come
    # LATENCY after an accepted sample (IO-RES-001); the pipeline free-runs, so
    # a result in flight arrives whatever the input does meanwhile. The
    # assignments run oldest stage first, so each reads its predecessor's
    # current value.
    @ac.rule
    def valid_pipeline() -> None:
        y_valid = v2
        v2 = v1
        v1 = x_valid

    # ── 4. The one carry-propagate adder ─────────────────────────────
    # Cell 0's partial sum r[0] = s[0] + k[0], into the output register, which
    # loads every cycle — a pipeline stage, not a buffer (IO-NOBP-001). The add
    # is modulo 2^W and exact, because r[0] fits W signed bits (FIR-RANGE-001,
    # PRM-ACCW-001); y_data is the register sign-extended, combinationally.
    # The carry network is PRM-CPA-001's `kogge-stone-or` (D-0016), not the
    # `+` the synthesis tool would choose a network for.
    @ac.rule
    def resolve() -> None:
        y_q = cpa_kogge_stone_or(s0, k0)

    return FirResult(y_valid=y_valid, y_data=sext_result(y_q))
