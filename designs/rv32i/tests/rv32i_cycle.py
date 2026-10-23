"""The cycle-accurate (`ca`) reference for RV32I — every output port, every cycle.

The golden model (`rv32i_model.py`) is indexed by retired instruction and has
no ports: it cannot say what `dmem_be_o` carries in cycle 7, or what the core
drives while `rst_ni` is low. This module does, for an arbitrary per-cycle
trace of `rst_ni`, and it is cheap for one reason the tree states outright:
EXEC-CPI-001 retires exactly one instruction per clock, so VER-STREAM-001's
two indices coincide — event `n` is cycle `n` after the release of reset — and
stepping the golden model once per running cycle IS the cycle-accurate
architecture. What this module adds is the projection of that step onto the
ports of ARCH-PORT-001, nothing more.

It is subordinate to the golden model in the three ways fir's VER-MODEL-003
states for its own cycle reference, transposed (TODO #131f):

1. **No rule that is not a clause.** Every port value below is a transcription
   of ARCH-PORT-001, MEM-IPORT-001, MEM-DPORT-001, MEM-LS-002, EXEC-HALT-002,
   EXEC-HALT-003 or EXEC-RESET-001, cited where it is used. Architectural
   state is never computed here: the golden model's `step` is the only
   execution, so the two cannot disagree about a result — only about when.
2. **Agreement first.** `test_rv32i_cycle.py` establishes that the per-cycle
   stream, read back at its retire cycles, is the golden model's stream over
   the whole corpus, and that the stores the data port carries rebuild the
   golden model's memory byte for byte, before anything compares a core
   against it.
3. **The oracle where it can see.** A conformance test of architectural
   results uses `rv32i_model.expected_stream`; this reference is for what the
   oracle cannot express — port values per cycle, reset mid-program, the
   cycles after a halt.

Two readings of the tree, stated because a port-level comparison turns on
them:

* **The first running cycle.** While `rst_ni` is low `pc` holds the reset
  vector (CORE-PC-002, EXEC-RESET-001); a cycle sampled with `rst_ni` high
  fetches and retires the instruction at `pc`. So the first cycle after the
  release retires instruction 0 — VER-STREAM-001's "event `n` is clock cycle
  `n` after the release of reset", counted from 0.
* **During reset** the halt flag is clear (EXEC-HALT-002: cleared by reset,
  asynchronously asserted per ARCH-PORT-001), so `halt_o` is 0 and `fault_o`
  is 000, and no access is issued (EXEC-RESET-001): `dmem_req_o` is 0.

A field the tree leaves unconstrained in a cycle is `None` — a declared
don't-care, never a guessed value — and `compare` skips it. `dmem_wdata_o` is
cared about only in the lanes `dmem_be_o` selects (MEM-LS-002).

Stdlib and the golden model only; no implementation, no repository import.
"""

from __future__ import annotations

from typing import Iterable, NamedTuple

import rv32i_model as arch
from rv32i_model import MASK32, RESET_VECTOR, Halt, RV32I, decode

# MEM-LS-002's widths, keyed by the golden model's instruction names.
_LOADS = {"LB": 1, "LBU": 1, "LH": 2, "LHU": 2, "LW": 4}
_STORES = {"SB": 1, "SH": 2, "SW": 4}


class Cycle(NamedTuple):
    """One clock cycle: the input this reference was given, every output port
    of ARCH-PORT-001 (`None` = don't-care), and the architectural event the
    cycle produced — a Retire, the Halt detected in it, or None. `event` is
    not a port; it is the join to the golden model's stream."""

    rst_n: int
    imem_addr: int | None
    dmem_req: int
    dmem_we: int | None
    dmem_addr: int | None
    dmem_be: int | None
    dmem_wdata: int | None
    halt: int
    fault: int
    event: object


def _idle(rst_n: int, halt: int, fault: int) -> Cycle:
    """A cycle with no access on the data port: reset, or halted."""
    return Cycle(rst_n, None, 0, None, None, None, None, halt, fault, None)


def _ports(model: RV32I) -> tuple:
    """MEM-DPORT-001 / MEM-LS-002 for the instruction at `pc`, read from the
    state the cycle began with (MEM-TIME-001). Returns (req, we, addr, be,
    wdata) as the port would carry them if the access completes."""
    instr = decode(model._read(model.pc, 4))                    # MEM-IPORT-001
    if instr is None or (instr.name not in _LOADS and instr.name not in _STORES):
        return 0, None, None, None, None                        # no access
    ea = (model.regs[instr.rs1] + instr.imm) & MASK32           # MEM-LS-001
    addr = ea & ~0b11 & MASK32                                  # bits [1:0] forced to 0
    lane = ea & 0b11
    if instr.name in _LOADS:
        return 1, 0, addr, 0b0000, None                         # we=0, be=0000
    width = _STORES[instr.name]
    be = ((1 << width) - 1) << lane                             # MEM-LS-002's table
    # rs2's low bytes placed in the addressed lanes; the other lanes are
    # unspecified (MEM-LS-002) and `compare` reads only those `be` selects.
    wdata = (model.regs[instr.rs2] << (8 * lane)) & MASK32
    return 1, 1, addr, be, wdata


def simulate(model: RV32I, rst_n: Iterable[int],
             reset_vector: int = RESET_VECTOR) -> list:
    """One Cycle per element of `rst_n`, in order. `model` holds the memory
    image and all 32 registers; reset never touches either (EXEC-RESET-001)."""
    cycles: list = []
    for r in rst_n:
        if not r:                                               # EXEC-RESET-001:
            model.pc = reset_vector                             # pc set, halt
            model.halted, model.fault = False, arch.FAULT_NONE  # cleared, and
            cycles.append(_idle(0, 0, arch.FAULT_NONE))         # nothing else
            continue
        if model.halted:                                        # EXEC-HALT-002:
            # halt_o high, fault_o held, no data access; imem_addr_o MAY hold
            # pc, and nothing observes it, so it is not compared.
            cycles.append(_idle(1, 1, model.fault))
            continue
        pc = model.pc                                           # MEM-IPORT-001
        req, we, addr, be, wdata = _ports(model)
        event = model.step()                                    # EXEC-CPI-001
        if isinstance(event, Halt):
            # EXEC-HALT-002: the detect cycle completes nothing — dmem_req_o
            # is 0 — and the flag is set only at the edge that ends it, so
            # halt_o is still 0 and fault_o still 000 (EXEC-HALT-003).
            cycles.append(Cycle(1, pc, 0, None, None, None, None,
                                0, arch.FAULT_NONE, event))
        else:
            cycles.append(Cycle(1, pc, req, we, addr, be, wdata,
                                0, arch.FAULT_NONE, event))
    return cycles


def cycle_stream(words: list, regs: list, memory: dict | None = None,
                 reset_cycles: int = 1, max_cycles: int = 10_000,
                 reset_vector: int = RESET_VECTOR) -> list:
    """The per-cycle counterpart of `rv32i_model.expected_stream`: `words` at
    the reset vector, `reset_cycles` cycles with `rst_ni` low, then running
    until the first cycle with `halt_o` high, or `max_cycles` running cycles.
    A stream that hits the bound has no halted cycle and is still running
    (VER-STREAM-001), never a pass over its tail."""
    mem = dict(memory or {})
    for i, word in enumerate(words):
        for j in range(4):
            mem[(reset_vector + 4 * i + j) & MASK32] = (word >> (8 * j)) & 0xFF
    model = RV32I(mem, regs=regs, reset_vector=reset_vector)
    cycles = simulate(model, [0] * reset_cycles, reset_vector)
    for _ in range(max_cycles):
        cycles += simulate(model, [1], reset_vector)
        if cycles[-1].halt:
            break
    return cycles


PORTS = ("imem_addr", "dmem_req", "dmem_we", "dmem_addr", "dmem_be",
         "dmem_wdata", "halt", "fault")


def compare(expected: Cycle, observed: dict) -> list:
    """The port names on which `observed` (port name -> value, one cycle of a
    core) differs from `expected`. `None` in `expected` is a don't-care, and
    `dmem_wdata` is compared in the lanes `dmem_be` selects only."""
    diffs = []
    for port in PORTS:
        want = getattr(expected, port)
        if want is None:
            continue
        got = observed[port]
        if port == "dmem_wdata":
            lanes = sum(0xFF << (8 * i) for i in range(4) if expected.dmem_be >> i & 1)
            want, got = want & lanes, got & lanes
        if got != want:
            diffs.append(port)
    # ARCH-PORT-001: dmem_be_o is 0000 whenever dmem_we_o is 0, in every cycle,
    # including the ones whose data-port fields are otherwise don't-cares.
    if observed.get("dmem_we") == 0 and observed.get("dmem_be", 0) != 0 \
            and "dmem_be" not in diffs:
        diffs.append("dmem_be")
    return diffs
