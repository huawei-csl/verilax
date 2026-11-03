# ruff: noqa: F823 -- Module state captured by Rules is compiler-owned.
"""Minimal reproducer — several guarded writes to one register in one cycle.

This is pyCircuit 6 source: `pycircuit compile` captures it, nothing runs it.
`verify_rtl.py` compiles and links it once and emits both backends from that
one linked design.

The pattern it reduces is a multi-port free list issuing one guarded write per
enqueue port to the same storage, in program order:

    if we0: slot = data0
    if we1: slot = data1
    if we2: slot = data2

with the meaning "walk the writes in order, each enabled one overriding the
running value; if none is enabled the register holds" — a later-wins priority
chain, which is what `reference_model.py` states as plain Python.

Why it is still worth checking on the new compiler. The old frontend (the JIT
`CycleAwareDomain` + `pycc`) lowered this to one independent driver per guarded
write, each defaulting to the register's *current* value instead of chaining on
the previous write, so all but the last guard were dead in C++ and the Verilog
was multiply driven (finding F13, fixed upstream at `2d66cf1`). pyCircuit 6 is a
different compiler, not a patched one: Rule capture, sequential-assignment SSA,
owner enables and the DFFE storage child are all new code, and both targets now
come from one verified final IR. Same-cycle multiple assignment to one owner is
exactly where that machinery has to merge proposals in program order — the
place a regression would again be silent in both backends at once. So the
pattern stays the standing check that the toolchain this run trusts still gets
it right.
"""

import pycircuit as ac

#: Number of guarded write ports. Two show the bug; three also catch a lowering
#: that gets the order of a middle write wrong.
N_PORTS = 3
WIDTH = 8
RESET_VALUE = 0xA5


@ac.module
def Multiwrite(  # noqa: N802
    we0: ac.u1,
    data0: ac.bits[WIDTH],
    we1: ac.u1,
    data1: ac.bits[WIDTH],
    we2: ac.u1,
    data2: ac.bits[WIDTH],
) -> ac.bits[WIDTH]:
    """One register, N_PORTS guarded writes in one Rule, hold by default.

    The output is the register's current value (old Q): a write issued in one
    cycle is visible in the next.
    """
    slot: ac.bits[WIDTH] = RESET_VALUE

    @ac.rule
    def write() -> ac.bits[WIDTH]:
        current = slot
        # The defect's pattern, verbatim in shape: N guarded writes to one owner,
        # later ones overriding earlier ones.
        if we0:
            slot = data0
        if we1:
            slot = data1
        if we2:
            slot = data2
        return current

    return write
