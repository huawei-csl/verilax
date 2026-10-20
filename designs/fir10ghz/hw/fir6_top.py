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
     cell 0's pair — the only place a carry runs the width of a word;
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
result, so the loop below runs `k = 5 … 0` and threads three signals down it:
the pair `(s[k+1], k[k+1])` and the coefficient `c[k+1]`. Cell 5's upstream
operands are the port `c_in` and a pair of constant zeros (MAC-REC-001 line 1).

Written by `scripts/ndf2rtl.py` from `designs/fir10ghz/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir10ghz/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir10ghz impl-gate` is the stage that re-measures it.
"""

from __future__ import annotations

import sys

from pycircuit import (
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    compile_cycle_aware,
    wire_of,
)

from fir_params import (
    LATENCY,
    ACC_MINIMUM,
    ACC_MODE_DEFAULT,
    ACC_TAPERED,
    ACC_UNIFORM,
    COEF_W,
    N_TAPS,
    RESULT_W,
    SAMPLE_W,
    acc_widths,
)
from mac_cell import mac_cell
from widths import sext_to


_CELL_MODULES: dict = {}


def _cell_module(acc_w: int, coef_w: int, sample_w: int):
    """The one `mac_cell` specialisation a build asks for.

    pyCircuit keys its hierarchical module cache on the callable and its kwargs
    but names the emitted module from `__pycircuit_name__` alone. Every cell
    takes the same width since D-0014, so a build has exactly one shape and the
    module is `mac_cell`, instantiated six times — identical down to the width,
    which the tapered option (2026-09-18 to 2026-10-05) had given up.
    """
    key = (acc_w, coef_w, sample_w)
    if key not in _CELL_MODULES:
        def cell(m, domain, *, inputs=None, prefix="mac_cell"):
            return mac_cell(m, domain, inputs=inputs, acc_w=acc_w,
                            coef_w=coef_w, sample_w=sample_w, prefix=prefix)
        cell.__pycircuit_name__ = "mac_cell"
        _CELL_MODULES[key] = cell
    return _CELL_MODULES[key]


def _in(io, key, m, domain, prefix, width):
    """Top-level port, or the parent's signal when this module is composed.

    `prefix` is empty at the top so the ports are the eight names IO-SIG-001
    lists verbatim — `x_valid`, `x_data`, `y_valid`, `y_data`, `c_shift`,
    `c_in`, plus the `clk`/`rst` pair pyCircuit adds for the clock domain. That
    clause says the block MUST present exactly these signals and no others, so
    a `dv_`-style prefix would put it out of conformance.
    """
    if io is not None and key in io:
        return io[key]
    name = f"{prefix}_{key}" if prefix else key
    return cas(domain, m.input(name, width=width), cycle=0)


def fir6_top(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    inputs: dict | None = None,
    taps: int = N_TAPS,               # PRM-TAPS-001: N, default=6
    sample_w: int = SAMPLE_W,         # PRM-WIDTH-001: Wx, default=8
    coef_w: int = COEF_W,             # PRM-WIDTH-001: Wc, default=8
    result_w: int = RESULT_W,         # IO-SIG-001: y_data is 32 bits (D-0004)
    acc_mode: str = ACC_MODE_DEFAULT,  # PRM-ACCW-001: W, default=18 (minimum)
    prefix: str = "",
) -> dict:
    if acc_mode == ACC_TAPERED:
        raise ValueError(
            "PRM-ACCW-001: tapered accumulators are not buildable since D-0014 — "
            "a carry-save pair cannot be sign-extended half by half")
    acc_w = acc_widths(acc_mode, taps=taps, sample_w=sample_w, coef_w=coef_w)[0]

    # ── The signal surface, IO-SIG-001 ───────────────────────────────
    x_valid = _in(inputs, "x_valid", m, domain, prefix, 1)
    x_data  = _in(inputs, "x_data",  m, domain, prefix, sample_w)
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_w)

    # ── 3, first stage. v1: x_valid one cycle late, the accumulator enable ──
    # FIR-ADV-001: the chain's state moves once per accepted sample, in the
    # cycle after it is accepted — when its rows sit in the stage registers.
    # Reset-low, so a sample in flight at a reset is never accumulated
    # (FIR-RESET-001).
    def _valid(name):
        return domain.signal(width=1, reset_value=0,
                             name=f"{prefix}_{name}" if prefix else name)

    v1 = _valid("v1")
    v1 <<= x_valid

    # ── 1 + 2. The chain, and the broadcast net that feeds it ────────
    # `x_data` and `v1` go to every cell unchanged and in the same cycle —
    # that is the broadcast of ARCH-CHAIN-001, fan-out `taps`, written here as
    # the same two signals appearing in every call rather than as a wire this
    # file has to name.
    #
    # Cell 5 has no upstream cell, so its pair is two constant zeros
    # (MAC-REC-001 line 1). Feeding literal zeros keeps the six cells one
    # module, and synthesis folds the two dead rows out of cell 5's tree for
    # free.
    zero = cas(domain, m.const(0, width=acc_w), cycle=0)
    s_up, k_up = zero, zero
    c_up = c_in
    cell_module = _cell_module(acc_w, coef_w, sample_w)

    for k in reversed(range(taps)):
        cell = domain.call(
            cell_module,
            inputs={
                "x_data":  x_data,
                "acc_en":  v1,
                "c_in":    c_up,
                "c_shift": c_shift,
                "s_up":    s_up,
                "k_up":    k_up,
            },
            prefix=f"{prefix}_cell{k}" if prefix else f"cell{k}",
        )
        # DEF-CELL-001: cell k reads the partial sum of cell k+1, and
        # IO-COEF-001 shifts c[k] <- c[k+1]. Both edges run cell k+1 -> cell k,
        # so one loop carries both.
        s_up, k_up, c_up = cell["s"], cell["k"], cell["c"]

    # ── 3, the rest. y_valid: x_valid delayed by three cycles, nothing more ──
    # FIR-LAT-001. No enable and no condition: `y_valid` is high in exactly the
    # cycles that come LATENCY after an accepted sample (IO-RES-001), with no
    # variation and no warm-up. The pipeline free-runs, so a result in flight
    # arrives whatever the input does meanwhile; reset-low, so reset discards
    # the samples in flight (FIR-RESET-001, D-0015).
    v2 = _valid("v2")
    v2 <<= v1
    y_valid = _valid("y_valid_q")
    y_valid <<= v2
    assert LATENCY == 3, "FIR-LAT-001: v1, v2, y_valid_q — three cycles"

    # ── 4 + 5. The result ────────────────────────────────────────────
    # Cell 0's partial sum r[0] = s[0] + k[0], resolved by the one
    # carry-propagate adder in the block into the output register, which
    # loads every cycle — a pipeline stage, not a buffer (IO-NOBP-001). At
    # 250 ps the adder cannot reach the port with the output delay on it, so
    # the port is driven from a register (D-0015). The add is modulo 2^W and
    # exact, because r[0] fits W signed bits (FIR-RANGE-001, PRM-ACCW-001);
    # `y_data` is the register sign-extended to 32 bits, combinationally —
    # D-0004's reading of the surplus. Under the 32-bit explore point the
    # extension is a no-op.
    y_q = domain.signal(width=acc_w, reset_value=0,
                        name=f"{prefix}_y_q" if prefix else "y_q")
    y_q <<= s_up + k_up
    y_data = sext_to(y_q, result_w)

    outs = {"y_valid": y_valid, "y_data": y_data}

    if inputs is None:
        for key, value in outs.items():
            m.output(f"{prefix}_{key}" if prefix else key, wire_of(value))

    return outs


fir6_top.__pycircuit_name__ = "fir6_top"


if __name__ == "__main__":
    hier = "--hierarchical" in sys.argv or "-H" in sys.argv

    # `--acc-mode uniform` builds PRM-ACCW-001's explore point rather than its
    # default. It is here so the clause's other column stays buildable without
    # editing this file: Q-005 was closed by measuring both, CON-RES-001 states
    # both, and a column nobody can rebuild is a number that rots.
    acc_mode = ACC_MODE_DEFAULT
    if "--acc-mode" in sys.argv:
        acc_mode = sys.argv[sys.argv.index("--acc-mode") + 1]
        if acc_mode not in (ACC_MINIMUM, ACC_UNIFORM):
            raise SystemExit(
                f"--acc-mode takes {ACC_MINIMUM!r} or {ACC_UNIFORM!r} "
                f"(PRM-ACCW-001), got {acc_mode!r}")

    circ = compile_cycle_aware(
        fir6_top, eager=True, name="fir6_top", hierarchical=hier,
        acc_mode=acc_mode,
    )
    mlir = circ.emit_mlir()
    print(f"fir6_top: {len(mlir):,} chars MLIR"
          f" ({'hierarchical' if hier else 'flat'}, acc_mode={acc_mode})")
    out_file = "fir6_top.mlir"
    with open(out_file, "w") as f:
        f.write(mlir)
    print(f"Written to {out_file}")
