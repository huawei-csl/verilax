"""The core against the cycle-accurate reference, every port, every cycle.

VER-CONF-001's differential test as far as a core with ports only can carry it:
every corpus program (rv32i_corpus.py), booted by `rv32i_boot.composite`, is
run on the artifact under test and on `rv32i_cycle` — the golden model stepped
once per cycle and projected onto ARCH-PORT-001 — and every output port is
compared in every cycle, from the reset cycles to the cycle `halt_o` rises.
Results reach the ports through the data port: every load and store address,
every stored lane, every fetch address (so every branch and jump decision),
the halt and its EXEC-HALT-003 cause, and for every program that ends in ECALL
a store of all 31 registers. A register the program computed and never stored
is still compared, there.

Tests that request `sim` are `needs_sim` (conftest.py derives the marker), so
`conform.sh` runs this same file against the emitted Verilog, the mapped netlist
and the routed one.
"""

from __future__ import annotations

import re

import pytest

import rv32i_boot
import rv32i_cycle
import rv32i_model as arch
import rv32i_sim
from rv32i_corpus import corpus

RESET_CYCLES = 2
MAX_RUN = 2000


def _check(expected: list, observed: list) -> list:
    """Every (cycle, port) that differs, plus a length mismatch. Tallies."""
    bad = []
    n = min(len(expected), len(observed))
    for t in range(n):
        diffs = rv32i_cycle.compare(expected[t], observed[t])
        rv32i_sim.TALLY["compared"] += 1
        if diffs:
            rv32i_sim.TALLY["mismatches"] += 1
            bad.append((t, diffs, expected[t], observed[t]))
    if len(expected) != len(observed):
        rv32i_sim.TALLY["mismatches"] += 1
        bad.append(("length", len(expected), len(observed)))
    return bad


def _reference(mem: dict, sched: list, max_after: int) -> list:
    """rv32i_cycle over the same image and the same rst_ni trace the harness gets."""
    model = arch.RV32I(dict(mem), regs=[0] * 32)
    cycles = rv32i_cycle.simulate(model, sched)
    for _ in range(max_after):
        cycles += rv32i_cycle.simulate(model, [1])
        if cycles[-1].halt:
            break
    return cycles


PROGRAMS = corpus()


def test_corpus_every_port_every_cycle(sim):
    """VER-CONF-001 over the whole corpus, at port level (TODO #135)."""
    sched = [0] * RESET_CYCLES
    images = [rv32i_boot.composite(p) for p in PROGRAMS]
    traces = sim.run(rv32i_sim.Job(sched, MAX_RUN, mem) for mem in images)
    failures = []
    for prog, mem, obs in zip(PROGRAMS, images, traces):
        exp = _reference(mem, sched, MAX_RUN)
        assert exp[-1].halt, f"{prog.name}: the reference did not halt within {MAX_RUN}"
        bad = _check(exp, obs)
        if bad:
            failures.append((prog.name, [b[:2] for b in bad[:3]]))
    assert not failures, (f"{len(failures)} of {len(PROGRAMS)} programs disagree; "
                          f"first: {failures[:3]}")


def test_every_halt_cause_is_reached():
    """EXEC-HALT-003: the corpus drives the core to all six causes, and the
    comparison above saw each on `fault_o` (a guard on the corpus's reach)."""
    sched = [0] * RESET_CYCLES
    seen = set()
    for prog in PROGRAMS:
        exp = _reference(rv32i_boot.composite(prog, dump=False), sched, MAX_RUN)
        seen.add(exp[-1].fault)
    assert seen >= {arch.FAULT_ILLEGAL, arch.FAULT_ECALL, arch.FAULT_EBREAK,
                    arch.FAULT_LOAD_MISALIGNED, arch.FAULT_STORE_MISALIGNED,
                    arch.FAULT_FETCH_MISALIGNED}


# Reset points: before the boot loader restores word 0 (so the restart boots
# again), and twice after the boot (so the restart runs the program on the
# registers the boot left, which reset does not clear — CORE-RF-003). Never
# between the two: the restart would then run the program on registers the
# boot had not written yet, whose values CORE-RF-003 leaves undefined — the
# routed netlist powers up differently from the reference, and both are right.
@pytest.mark.parametrize("at", [2, rv32i_boot.BOOT_CYCLES + 1, rv32i_boot.BOOT_CYCLES + 20])
def test_reset_mid_run_restarts_at_the_vector(sim, at):
    """EXEC-RESET-001: a reset asserted mid-run issues no access, clears the
    halt, and the core restarts at the reset vector."""
    progs = [p for p in PROGRAMS if "ADD" in p.name][:8] or PROGRAMS[:8]
    jobs, exps = [], []
    for prog in progs:
        mem = rv32i_boot.composite(prog)
        sched = [0] * RESET_CYCLES + [1] * at + [0] * 3
        jobs.append(rv32i_sim.Job(sched, MAX_RUN, mem))
        exps.append(_reference(mem, sched, MAX_RUN))
    traces = sim.run(jobs)
    bad = [(p.name, _check(e, o)[:2]) for p, e, o in zip(progs, exps, traces) if _check(e, o)]
    assert not bad, bad


def test_halted_core_holds(sim):
    """EXEC-HALT-002: after the halt, cycle after cycle, `halt_o` stays high,
    `fault_o` holds, and no access is issued — until reset."""
    halting = [p for p in PROGRAMS if p.name.startswith("illegal")][:4] or PROGRAMS[:4]
    jobs, exps = [], []
    for prog in halting:
        mem = rv32i_boot.composite(prog, dump=False)
        sched = [0] * RESET_CYCLES + [1] * (rv32i_boot.BOOT_CYCLES + 40)
        jobs.append(rv32i_sim.Job(sched, 0, mem))
        exps.append(_reference(mem, sched, 0))
    traces = sim.run(jobs)
    for prog, e, o in zip(halting, exps, traces):
        assert e[-1].halt and e[-10].halt, f"{prog.name}: not halted long enough to test"
        assert not _check(e, o), prog.name


# ── ARCH-PORT-001, read off the emitted Verilog ──────────────────────────

# The table, less clk_i/rst_ni: pyCircuit 6 generates its clock and reset ports
# (active-high, synchronous) and gen-rtl.sh's wrapper names them `clk` and `rst`
# — ndf/open/Q-009.md.
PORTS = {
    "imem_addr_o": ("output", 32), "imem_rdata_i": ("input", 32),
    "dmem_addr_o": ("output", 32), "dmem_wdata_o": ("output", 32),
    "dmem_be_o": ("output", 4), "dmem_we_o": ("output", 1),
    "dmem_req_o": ("output", 1), "dmem_rdata_i": ("input", 32),
    "halt_o": ("output", 1), "fault_o": ("output", 3),
}
DEVIATION = {"clk": ("input", 1), "rst": ("input", 1)}


@pytest.mark.needs_rtl
def test_ports_are_arch_port_001():
    text = (rv32i_sim.BUILD / f"{rv32i_sim.TOP}.v").read_text()
    # A non-ANSI header: the names in `module rv32i_core (...)`, each one's
    # direction and width declared in the body -- `input wire [31:0] x;` from
    # sv2v (pyCircuit), `input [31:0] x;` from spire_export.py's wrapper.
    head = re.search(r"^module\s+rv32i_core\s*\((.*?)\);(.*?)^endmodule", text, re.S | re.M)
    assert head, "no rv32i_core module in the emitted Verilog"
    names = re.findall(r"\w+", head.group(1))
    decl = {m.group(3): (m.group(1), int(m.group(2)) + 1 if m.group(2) else 1)
            for m in re.finditer(r"^\s*(input|output)\s+(?:wire\s*)?(?:\[(\d+):0\])?\s*(\w+)\s*;",
                                 head.group(2), re.M)}
    assert set(names) == set(decl), f"header {names} vs declarations {sorted(decl)}"
    got = {name: decl[name] for name in names}
    assert got == {**PORTS, **DEVIATION}
