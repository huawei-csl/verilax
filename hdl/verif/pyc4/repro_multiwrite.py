"""Minimal reproducer — multiple guarded writes to one cycle-aware signal.

This is the smallest design that exhibits the pattern a multi-port free list
uses — one guarded write to the same signal per enqueue port:

    for i in range(enq_width):
        fifo[s].assign(free_tag[i], when=hit & free_valid[i])

i.e. **N guarded writes to the same signal in one cycle**, with the intent "whichever
guard is true supplies the value; if none is true the signal keeps its current value".

Run standalone to dump MLIR:

    PYTHONPATH=toolchains/pycircuit/compiler/frontend \\
        python hdl/verif/pyc4/repro_multiwrite.py > repro.mlir

What to look for in the MLIR: one `pyc.wire` named `slot__next`, one `pyc.reg` whose `d`
is that wire, and then **N independent** `pyc.assign %slot__next, mux(c_i, v_i, %cur)` ops
— every mux defaulting to the register's *current* value rather than chaining onto the
previous assign's result. That non-chaining is the defect; see ./README.md.
"""

from __future__ import annotations

from pycircuit import (  # type: ignore[import-not-found]
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    compile_cycle_aware,
    wire_of,
)

#: Number of guarded write ports. 3 is enough to show the bug (>=2 triggers it); the
#: A six-port scalar free list is the case this reduces.
N_PORTS = 3
WIDTH = 8
RESET_VALUE = 0xA5


def multiwrite(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    n_ports: int = N_PORTS,
    width: int = WIDTH,
    reset_value: int = RESET_VALUE,
    prefix: str = "mw",
    inputs: dict | None = None,
) -> dict:
    """One register, `n_ports` guarded writes, keep-current default.

    Intended semantics (what the DSL's `assign(when=)` reads as, and what the Python
    reference model in reference_model.py implements): later guards override earlier
    ones; if no guard is true the register holds.
    """

    def _in(key: str, w: int):
        if inputs is not None and key in inputs:
            return inputs[key]
        return cas(domain, m.input(f"{prefix}_{key}", width=w), cycle=0)

    we = [_in(f"we{i}", 1) for i in range(n_ports)]
    data = [_in(f"data{i}", width) for i in range(n_ports)]

    slot = domain.signal(width=width, reset_value=reset_value, name=f"{prefix}_slot")

    outs = {"slot": slot}
    if inputs is None:
        for k in outs:
            m.output(f"{prefix}_{k}", wire_of(outs[k]))

    # ── sequential update ────────────────────────────────────────────
    domain.next()

    # The defect's pattern, verbatim in shape: N guarded assigns to one signal.
    for i in range(n_ports):
        slot.assign(data[i], when=we[i])

    return outs


multiwrite.__pycircuit_name__ = "multiwrite"


def build_mlir(n_ports: int = N_PORTS, width: int = WIDTH,
               reset_value: int = RESET_VALUE, hierarchical: bool = True) -> str:
    """Emit MLIR for the repro.

    `hierarchical=True` is required for anything that feeds `pycc`: the cycle-aware
    emitter stamps the per-func metadata pycc demands (`pyc.struct.collections`,
    `pyc.kind`, `pyc.base`, …) only in hierarchical mode. Flat mode emits readable MLIR
    that pycc rejects with `[PYC952]` — same trap `sim/scripts/gen.sh` documents.
    """
    return compile_cycle_aware(
        multiwrite,
        name="multiwrite",
        eager=True,
        hierarchical=hierarchical,
        n_ports=n_ports,
        width=width,
        reset_value=reset_value,
        prefix="mw",
    ).emit_mlir()


if __name__ == "__main__":
    import sys

    print(build_mlir(hierarchical="--flat" not in sys.argv))
