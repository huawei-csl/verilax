"""The cycle reference checked against the golden model before anything uses it.

fir's VER-MODEL-003, rule 2, transposed (TODO #131f): a per-cycle reference
whose agreement with the oracle was never established would let a test compare
a core against two transcriptions of one misreading. There is no RTL for
`rv32i` yet, so this file IS the whole of the `ca` level today; `conform-rtl`
takes it up when an implementation exists.

Sections:

1. independence — it imports the golden model and the stdlib, nothing else;
2. agreement — over the whole corpus, the retire cycles ARE the golden stream,
   one per running cycle, and the halt lands where EXEC-HALT-002 puts it;
3. the data port — every store the port carries, applied lane by lane to a
   word memory, rebuilds the golden model's memory; loads carry we=0, be=0000;
4. reset — nothing on the ports while `rst_ni` is low, and a reset mid-run or
   after a halt restarts from the vector with the registers kept;
5. `compare` — don't-cares, wdata lanes, and ARCH-PORT-001's be/we rule.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from rv32i_corpus import DATA, corpus, enc, expected
from rv32i_cycle import Cycle, PORTS, compare, cycle_stream, simulate
from rv32i_model import (FAULT_ECALL, FAULT_LOAD_MISALIGNED, FAULT_NONE,
                         MASK32, RESET_VECTOR as R, Halt, Retire, RV32I, decode)

HERE = Path(__file__).resolve().parent
CORPUS = corpus()


def _stream(program, **kw):
    return cycle_stream(program.words, program.regs, memory=program.memory, **kw)


# ── 1. independence ──────────────────────────────────────────────────────────

def test_the_reference_imports_only_the_golden_model():
    tree = ast.parse((HERE / "rv32i_cycle.py").read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module or "")
    assert found <= {"__future__", "typing", "rv32i_model"}


# ── 2. agreement with the golden model ───────────────────────────────────────

@pytest.mark.parametrize("program", CORPUS, ids=[p.name for p in CORPUS])
def test_the_running_cycles_are_the_golden_stream(program):
    """VER-STREAM-001's two joins: event n is instruction n and cycle n after
    the release of reset. Each running cycle before the halt retires exactly
    one instruction (EXEC-CPI-001) at the address it drives on imem_addr_o."""
    golden = expected(program)
    assert isinstance(golden[-1], Halt)
    cycles = _stream(program)
    assert [c.rst_n for c in cycles[:1]] == [0]
    running = cycles[1:]
    # the golden stream, one event per running cycle, then one halted cycle
    assert [c.event for c in running[:-1]] == golden
    assert running[-1].event is None and running[-1].halt == 1
    for c, event in zip(running, golden):
        assert c.imem_addr == event.pc
        assert c.halt == 0 and c.fault == FAULT_NONE           # EXEC-HALT-003
    # EXEC-HALT-002: the detect cycle completes nothing on the data port, and
    # fault_o carries the cause from the next edge on
    assert running[-2].dmem_req == 0
    assert running[-1].fault == golden[-1].fault
    assert running[-1].dmem_req == 0


def test_a_halted_core_stays_halted_with_its_cause():
    """EXEC-HALT-001: nothing retires and nothing is accessed until reset."""
    program = CORPUS[0]
    model = RV32I(_image(program), regs=program.regs)
    cycles = simulate(model, [0] + [1] * (len(expected(program)) + 20))
    halted = [c for c in cycles if c.halt]
    assert len(halted) == 20
    assert all(c.event is None and c.dmem_req == 0 and c.fault == FAULT_ECALL
               for c in halted)


def test_a_run_that_hits_its_bound_has_not_halted():
    """VER-STREAM-001: still running, never a pass over the missing tail."""
    spin = [enc("JAL", rd=0, imm=0)]                           # jump to itself
    cycles = cycle_stream(spin, [0] * 32, max_cycles=50)
    assert len(cycles) == 51 and not any(c.halt for c in cycles)


# ── 3. the data port ─────────────────────────────────────────────────────────

def _image(program) -> dict:
    mem = dict(program.memory)
    for i, word in enumerate(program.words):
        for j in range(4):
            mem[(R + 4 * i + j) & MASK32] = (word >> (8 * j)) & 0xFF
    return mem


@pytest.mark.parametrize("program", CORPUS, ids=[p.name for p in CORPUS])
def test_the_stores_on_the_port_rebuild_the_golden_memory(program):
    """MEM-LS-002's lane table against MEM-LS-001's bytes: a memory written
    ONLY through dmem_addr_o/dmem_be_o/dmem_wdata_o, as MEM-DPORT-001 says a
    memory must be, holds after every cycle what the golden model holds."""
    port_mem = _image(program)
    golden = RV32I(_image(program), regs=program.regs)
    for c in _stream(program)[1:]:
        if c.dmem_req and c.dmem_we:
            assert c.dmem_addr % 4 == 0
            for lane in range(4):
                if c.dmem_be >> lane & 1:
                    port_mem[(c.dmem_addr + lane) & MASK32] = \
                        (c.dmem_wdata >> (8 * lane)) & 0xFF
        elif c.dmem_req:
            assert c.dmem_we == 0 and c.dmem_be == 0b0000       # a load
            assert c.dmem_addr % 4 == 0
        if not c.halt:
            golden.step()
        assert {a: v for a, v in port_mem.items() if v} == \
            {a: v for a, v in golden.mem.items() if v}


def test_only_loads_and_stores_request_the_data_port():
    """MEM-DPORT-001: dmem_req_o is 1 only in a cycle that retires one."""
    seen = set()
    for program in CORPUS:
        for c in _stream(program):
            if not isinstance(c.event, Retire):
                assert c.dmem_req == 0
                continue
            name = decode(program.words[(c.imem_addr - R) // 4]).name
            is_access = name in {"LB", "LH", "LW", "LBU", "LHU", "SB", "SH", "SW"}
            assert c.dmem_req == int(is_access), name
            seen.add(name)
    assert {"LB", "LHU", "SW", "SB", "FENCE", "JAL"} <= seen


def test_a_misaligned_load_requests_nothing_in_its_detect_cycle():
    """MEM-LS-002 / EXEC-HALT-002: the check comes before any value reaches
    dmem_req_o."""
    regs = [0] * 32
    regs[1] = DATA + 1
    words = [enc("LW", rd=2, rs1=1, imm=0)]
    cycles = cycle_stream(words, regs)
    detect, halted = cycles[1], cycles[2]
    assert isinstance(detect.event, Halt) and detect.dmem_req == 0
    assert detect.halt == 0 and detect.fault == FAULT_NONE
    assert halted.halt == 1 and halted.fault == FAULT_LOAD_MISALIGNED


def test_a_byte_store_selects_one_lane_per_address():
    regs = [0] * 32
    regs[2] = 0xA5
    for lane in range(4):
        regs[1] = DATA + lane
        c = cycle_stream([enc("SB", rs1=1, rs2=2, imm=0)], regs)[1]
        assert (c.dmem_req, c.dmem_we, c.dmem_addr, c.dmem_be) == \
            (1, 1, DATA, 1 << lane)
        assert (c.dmem_wdata >> (8 * lane)) & 0xFF == 0xA5


# ── 4. reset ─────────────────────────────────────────────────────────────────

def test_reset_issues_nothing_and_clears_the_halt():
    program = CORPUS[0]
    model = RV32I(_image(program), regs=program.regs)
    n = len(expected(program))
    cycles = simulate(model, [0, 0] + [1] * (n + 3) + [0, 0] + [1] * (n + 3))
    for c in cycles:
        if not c.rst_n:
            assert (c.dmem_req, c.halt, c.fault, c.event) == (0, 0, FAULT_NONE, None)
    first, second = cycles[2:2 + n + 3], cycles[2 + n + 3 + 2:]
    # EXEC-RESET-001: resumes from the vector, not from the halt
    assert [c.imem_addr for c in first] == [c.imem_addr for c in second]
    assert second[0].imem_addr == R and first[-1].halt and second[-1].halt


def test_reset_mid_program_keeps_the_registers():
    """EXEC-RESET-001: reset sets pc and clears halt, and does nothing else."""
    words = [enc("ADDI", rd=1, rs1=1, imm=1)] * 4 + [enc("ECALL")]
    model = RV32I(_image_of(words), regs=[0] * 32)
    cycles = simulate(model, [0, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1])
    assert model.regs[1] == 7                     # 3 before the reset, 4 after
    assert [c.imem_addr for c in cycles if c.rst_n][:4] == [R, R + 4, R + 8, R]
    assert cycles[-1].halt and cycles[-1].fault == FAULT_ECALL


def _image_of(words):
    return {(R + 4 * i + j) & MASK32: (w >> (8 * j)) & 0xFF
            for i, w in enumerate(words) for j in range(4)}


# ── 5. compare ───────────────────────────────────────────────────────────────

def _observed(c: Cycle, **override) -> dict:
    ports = {p: (getattr(c, p) if getattr(c, p) is not None else 0) for p in PORTS}
    ports.update(override)
    return ports


def test_compare_skips_dont_cares_and_unselected_lanes():
    regs = [0] * 32
    regs[1], regs[2] = DATA + 2, 0x1234
    store = cycle_stream([enc("SH", rs1=1, rs2=2, imm=0)], regs)[1]
    assert compare(store, _observed(store)) == []
    assert compare(store, _observed(store, dmem_wdata=store.dmem_wdata | 0xFFFF)) == []
    assert compare(store, _observed(store, dmem_wdata=0)) == ["dmem_wdata"]
    assert compare(store, _observed(store, dmem_be=0b0011)) == ["dmem_be"]
    halted = cycle_stream([enc("ECALL")], [0] * 32)[-1]
    assert compare(halted, _observed(halted, imem_addr=0xDEAD0000)) == []
    assert compare(halted, _observed(halted, fault=0)) == ["fault"]


def test_compare_enforces_be_zero_whenever_we_is_zero():
    """ARCH-PORT-001 holds in every cycle, don't-care data port or not."""
    idle = cycle_stream([enc("ECALL")], [0] * 32)[0]           # a reset cycle
    assert compare(idle, _observed(idle, dmem_we=0, dmem_be=0b0001)) == ["dmem_be"]
    assert compare(idle, _observed(idle, dmem_we=1, dmem_be=0b0001)) == []
