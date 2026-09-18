"""6-Tap Fixed-Point Systolic FIR — top level, ARCH-BLOCK-001.

    y[n] = SUM over k = 0..5 of c[k] * x[n-k],   x[m] = 0 for m < 0

in exact integer arithmetic over signed 8-bit samples and coefficients
(CHR-INTENT-001, FIR-TF-001, FIR-EXACT-001), one sample accepted per clock
cycle indefinitely (FIR-RATE-001), result available the next cycle
(FIR-LAT-001).

ARCH-BLOCK-001 says the block MUST consist of exactly three things, and this
file is those three:

  1. a chain of six identical `mac_cell`s (ARCH-CHAIN-001, MAC-CELL-001);
  2. the net that presents `x_data` to all six of them in the same cycle — the
     one non-local wire in the block, and the price of the transposed form
     (DEF-TRANSPOSED-001, D-0001);
  3. one 1-bit pipeline register delaying `x_valid` into `y_valid`.

There is no state machine, no counter, no arbiter and no queue, which is what
makes FIR-RATE-001 unconditional: a block with nothing to arbitrate has no
condition under which it could stall, so it carries no flow control at all
(IO-NOBP-001, D-0002).

Partial sums travel from cell 5 towards cell 0 and cell 0's accumulator is the
result, so the loop below runs `k = 5 … 0` and threads two signals down it: the
accumulator `r[k+1]` and the coefficient `c[k+1]`. Cell 5's upstream operands
are the port `c_in` and the constant zero (MAC-REC-001 line 1).

Written by `scripts/ndf2rtl.py` from `designs/fir/ndf/`, in one round against
that script's five-gate acceptance test (TODO #63). Committed source, not a
build artifact: nothing in the flow regenerates this file, `designs/fir/build/`
is where generated files go, and it is read, reviewed and edited exactly as if a
person had typed it — which for its purposes is what happened. Re-running the
generator does not reproduce it byte for byte; what reproduces is the verdict,
and `scripts/flow.sh --design fir impl-gate` is the stage that re-measures it.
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


def _cell_module(name: str, acc_w: int, up_w: int, coef_w: int, sample_w: int):
    """A named specialisation of `mac_cell` for one `(W(k), W(k+1))` pair.

    pyCircuit keys its hierarchical module cache on the callable and its kwargs
    but names the emitted module from `__pycircuit_name__` alone, so two
    specialisations of one function collide with `duplicate module symbol`.
    Giving each width shape its own callable is what keeps them apart.

    Under PRM-ACCW-001's tapered default the shapes differ and each gets its own
    name — five of them at N=6, because two of the six `(W(k), W(k+1))` pairs
    coincide. That is MAC-CELL-001's "identical in composition" made visible in
    the netlist rather than hidden behind a shared symbol: every cell holds the
    same four elements wired the same way, and the name carries the one integer
    that differs.

    Under the uniform explore point there is exactly one shape, the module is
    `mac_cell` and it is instantiated six times — identity down to the width
    rather than only in composition, which is what this design emitted until
    2026-09-18 (D-0009).
    """
    key = (name, acc_w, up_w, coef_w, sample_w)
    if key not in _CELL_MODULES:
        def cell(m, domain, *, inputs=None, prefix=name):
            return mac_cell(m, domain, inputs=inputs, acc_w=acc_w, up_w=up_w,
                            coef_w=coef_w, sample_w=sample_w, prefix=prefix)
        cell.__pycircuit_name__ = name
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
    acc_mode: str = ACC_MODE_DEFAULT,  # PRM-ACCW-001: W(k), default=tapered
    prefix: str = "",
) -> dict:
    widths = acc_widths(acc_mode, taps=taps, sample_w=sample_w, coef_w=coef_w)

    # ── The signal surface, IO-SIG-001 ───────────────────────────────
    x_valid = _in(inputs, "x_valid", m, domain, prefix, 1)
    x_data  = _in(inputs, "x_data",  m, domain, prefix, sample_w)
    c_shift = _in(inputs, "c_shift", m, domain, prefix, 1)
    c_in    = _in(inputs, "c_in",    m, domain, prefix, coef_w)

    # ── 1 + 2. The chain, and the broadcast net that feeds it ────────
    # `x_data` and `x_valid` go to every cell unchanged and in the same cycle —
    # that is the broadcast of ARCH-CHAIN-001, fan-out `taps`, written here as
    # the same two signals appearing in every call rather than as a wire this
    # file has to name.
    #
    # `up_widths[k]` is `W(k+1)`, the width of the partial sum arriving from
    # upstream. Cell `taps-1` has no upstream cell, so its operand is the
    # constant zero (MAC-REC-001 line 1), of its own width. Its adder therefore
    # has one constant input and CON-RES-001 permits an implementation to reduce
    # it to sign extension of the product; feeding a literal zero keeps the six
    # cells one module and leaves that reduction to synthesis, which does it for
    # free.
    up_widths = [widths[k + 1] if k + 1 < taps else widths[taps - 1]
                 for k in range(taps)]
    one_shape = len({(widths[k], up_widths[k]) for k in range(taps)}) == 1

    r_up = cas(domain, m.const(0, width=up_widths[taps - 1]), cycle=0)
    c_up = c_in

    for k in reversed(range(taps)):
        name = ("mac_cell" if one_shape
                else f"mac_cell_w{widths[k]}_{up_widths[k]}")
        cell = domain.call(
            _cell_module(name, widths[k], up_widths[k], coef_w, sample_w),
            inputs={
                "x_data":  x_data,
                "x_valid": x_valid,
                "c_in":    c_up,
                "c_shift": c_shift,
                "r_up":    r_up,
            },
            prefix=f"{prefix}_cell{k}" if prefix else f"cell{k}",
        )
        # DEF-CELL-001: cell k reads the partial sum of cell k+1, and
        # IO-COEF-001 shifts c[k] <- c[k+1]. Both edges run cell k+1 -> cell k,
        # so one loop carries both.
        r_up, c_up = cell["r"], cell["c"]

    # ── 3. y_valid: x_valid delayed by one cycle, nothing more ───────
    # FIR-LAT-001. No enable and no condition: `y_valid` is high in exactly the
    # cycles immediately following an accepted sample (IO-RES-001), which makes
    # latency exactly one cycle for every sample with no variation and no
    # warm-up. Reset-low, so the cycle after reset presents no result.
    y_valid = domain.signal(width=1, reset_value=0,
                            name=f"{prefix}_y_valid_q" if prefix else "y_valid_q")
    y_valid <<= x_valid

    # ── The result ───────────────────────────────────────────────────
    # `y_data` is cell 0's accumulator sign-extended to 32 bits (IO-RES-001).
    # Under PRM-ACCW-001's tapered default the accumulator is 18 bits and the
    # upper 14 are combinational sign extension, not storage — which is exactly
    # D-0004's reading of the surplus. Under the uniform explore point it is
    # already 32 wide and this is a no-op.
    y_data = sext_to(r_up, result_w)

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
        if acc_mode not in (ACC_TAPERED, ACC_UNIFORM):
            raise SystemExit(
                f"--acc-mode takes {ACC_TAPERED!r} or {ACC_UNIFORM!r} "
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
