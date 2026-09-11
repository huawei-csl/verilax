"""One stage of the transposed chain — the multiply-accumulate cell, MAC-CELL-001.

Four elements and nothing else: a coefficient register, one signed multiplier,
one adder and one accumulator register. Six of these make the whole datapath
(ARCH-BLOCK-001); the block has no control logic to put anywhere else.

    c[k]  <- c_in                                  when c_shift   (IO-COEF-001)
    p      = c[k] * x_data      exact, combinational, Wc+Wx bits
    s      = sext(p) + r_up
    r[k]  <- s                                     when x_valid   (FIR-ADV-001)

`r_up` is the upstream neighbour's accumulator, `r[k+1]`; `c_in` is the upstream
neighbour's coefficient register, `c[k+1]`. Both come from cell `k+1`, which is
D-0003's point — the coefficient chain reuses the adjacency the datapath already
has, so a cell's only non-local connection is the broadcast sample net.

The two enables are independent and IO-COEF-003 forbids them being high in the
same cycle: the coefficient register is an operand of the multiplier, so a cell
that shifts and multiplies at one edge has no defined coefficient for that
product. Nothing in this file enforces that — it is a contract on the producer,
and `tests/test_coef.py` checks that the testbench's interface assertion flags a
violation rather than the hardware giving it a defined result.

Written by `scripts/ndf2rtl.py` from `designs/fir/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

from pycircuit import (
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    compile_cycle_aware,
    wire_of,
)

from fir_params import ACC_W_DEFAULT, COEF_W, SAMPLE_W
from widths import sext_to


def _in(io, key, m, domain, prefix, width):
    if io is not None and key in io:
        return io[key]
    return cas(domain, m.input(f"{prefix}_{key}", width=width), cycle=0)


def mac_cell(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    inputs: dict | None = None,
    acc_w: int = ACC_W_DEFAULT,
    up_w: int = ACC_W_DEFAULT,
    coef_w: int = COEF_W,
    sample_w: int = SAMPLE_W,
    prefix: str = "mac_cell",
) -> dict:
    """One cell. `acc_w` is `W(k)`, `up_w` is `W(k+1)` — PRM-ACCW-001.

    The two differ only under the tapered option, where cell `k` is one or two
    bits wider than its upstream neighbour. Under the uniform default they are
    equal for every cell, so `fir6_top` asks for one specialisation and the
    netlist carries ONE `mac_cell` module instantiated six times — which is
    MAC-CELL-001's "the six cells MUST be identical in structure", held
    structurally rather than by inspection.
    """
    product_w = coef_w + sample_w                   # MAC-CELL-001: 8x8 -> 16b signed

    x_data  = _in(inputs, "x_data",  m, domain, prefix, sample_w)
    x_valid = _in(inputs, "x_valid", m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_w)
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    r_up    = _in(inputs, "r_up",    m, domain, prefix, up_w)

    # ── State ────────────────────────────────────────────────────────
    # Both reset to zero at one clock edge (ARCH-RESET-001, D-0005): the
    # post-reset block is the exact zero filter over an all-zero history, and
    # that cleared accumulator is the `n = -1` base case of MAC-EQV-001 — which
    # is why FIR-RESET-001 can promise an exact `y[0]` with no fill transient.
    coef = domain.signal(width=coef_w, reset_value=0, name=f"{prefix}_c")
    acc  = domain.signal(width=acc_w,  reset_value=0, name=f"{prefix}_r")

    # ── Multiply, exactly ────────────────────────────────────────────
    # `pyc.mul` returns one operand's width, so both factors are sign-extended
    # to `Wc + Wx` first and the product is then the full signed product —
    # FIR-EXACT-001 allows no truncated product. It always fits, and only just:
    # |c*x| <= 128 * 128 = 2^14 while int16 reaches 2^15 - 1 (FIR-RANGE-001), so
    # the attainable +16384 needs the sixteenth bit.
    product = sext_to(coef, product_w) * sext_to(x_data, product_w)

    # ── Accumulate, exactly ──────────────────────────────────────────
    # MAC-REC-001: r[k][n] = c[k]*x[n] + r[k+1][n-1]. `r_up` is the value the
    # upstream neighbour registered on the previous *accepted* sample, because
    # both accumulators advance only when x_valid is high (FIR-ADV-001).
    total = sext_to(product, acc_w) + sext_to(r_up, acc_w)

    outs = {"r": acc, "c": coef}

    if inputs is None:
        for k, v in outs.items():
            m.output(f"{prefix}_{k}", wire_of(v))

    # ── Register writes ──────────────────────────────────────────────
    # One guarded write per register, so each is a single driver. The enables
    # are the whole of this block's control: `x_valid` advances the datapath
    # state exactly once per accepted sample and at no other time (FIR-ADV-001,
    # DEF-SAMPLE-001), `c_shift` moves the coefficient chain one place
    # (IO-COEF-001). An idle cycle asserts neither and changes nothing.
    coef.assign(c_in, when=c_shift)
    acc.assign(total, when=x_valid)

    return outs


mac_cell.__pycircuit_name__ = "mac_cell"


if __name__ == "__main__":
    print(compile_cycle_aware(mac_cell, name="mac_cell", eager=True,
                              acc_w=ACC_W_DEFAULT, up_w=ACC_W_DEFAULT,
                              coef_w=COEF_W, sample_w=SAMPLE_W).emit_mlir())
