"""scripts/ndf2programs.py: the floor table a tree states, and the gate that measures a corpus against it.

The gate decides when an agent-written corpus is done, so each of its verdicts is
pinned here against a corpus that is wrong in exactly one way: a program that
reads a register it never wrote, a stream that is not the model's, a program
that never halts, a floor obligation nothing reaches. rv32i's own corpus is the
calibration: it meets its floor.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "designs/rv32i/tests"))

import ndf2programs as NP  # noqa: E402
import ndf_surface as NS  # noqa: E402
import rv32i_corpus as RC  # noqa: E402
import rv32i_model as RM  # noqa: E402


@pytest.fixture(scope="module")
def floor() -> NP.Floor:
    return NP.read_floor("rv32i")


def _assess(floor, entries, expected=RC.expected):
    return NP.assess(floor, RM, lambda: entries, expected)


def _prog(name, words, memory=None, live=(), **regs):
    rng = RC.SplitMix64(7)
    full = [0] + [rng.draw() & 0xFFFFFFFF for _ in range(31)]
    for k, v in regs.items():
        full[int(k[1:])] = v
    return RC.Program(name, words + [RC.ECALL], full, memory or {}, tuple(live))


# --------------------------------------------------------------- the tree

def test_rv32i_states_its_floor_in_ver_corpus_001(floor):
    assert floor.clause == "VER-CORPUS-001"
    assert floor.model_clause == "VER-MODEL-001"
    assert floor.model == "designs/rv32i/tests/rv32i_model.py"
    assert len(NP.members(floor, ["every"])) == 40              # ISA-SET-001
    assert set(NP.members(floor, ["every"])) == RC.ALL_INSTRUCTIONS


def test_a_malformed_row_is_a_tree_error_not_a_narrower_floor():
    clauses = NS.load_clauses(REPO / "designs/rv32i/ndf")
    head = ["corpus", "(program, initial state, expected stream)", "model VER-MODEL-001",
            "VER-CORPUS-001"]
    group = ["group", "alu", "ADD SUB"]
    for bad in (["floor", "nosuch", "rs1", "0", "X-1"],        # an unstated group
                ["floor", "alu", "rs9", "0", "X-1"],           # no such operand
                ["floor", "alu", "x[rs1]~x[rs2]", "less", "X-1"],
                ["floor", "alu", "executed", "some", "X-1"],
                ["floor", "alu", "imm", "zero", "X-1"],
                ["floor", "alu", "imm", "X-1"]):               # a column short
        with pytest.raises(NP.TreeError):
            NP.parse_floor("T", [head, group, bad], clauses)
    with pytest.raises(NP.TreeError):
        NP.parse_floor("T", [head[:2] + ["VER-CORPUS-001"], group], clauses)
    with pytest.raises(NP.TreeError):                          # the model clause has no model=
        NP.parse_floor("T", [head[:2] + ["model VER-CONF-001", "VER-CORPUS-001"], group,
                             ["floor", "alu", "rd", "0", "X-1"]], clauses)


def test_a_tree_with_no_table_is_unstated():
    with pytest.raises(NP.Unstated):
        NP.read_floor("cv32e40p")


# --------------------------------------------------------------- the measurement

def test_rv32i_corpus_meets_its_floor(floor):
    m = _assess(floor, RC.corpus())
    assert not (m["shape"] or m["attached"] or m["running"] or m["undefined"])
    missed = [r for r in m["floor"] if not r["met"]]
    assert not missed, missed
    assert len(m["floor"]) == 296


def test_a_missing_program_is_named_as_the_obligation_it_leaves(floor):
    entries = [p for p in RC.corpus() if p.name != "JALR-rs1-x0-absolute"]
    missed = [(r["instr"], r["operand"], r["value"])
              for r in _assess(floor, entries)["floor"] if not r["met"]]
    assert missed == [("JALR", "rs1", "0")]


def test_reading_a_register_outside_live_fails_undefined(floor):
    # ADD x5, x1, x2 with x2 neither written nor named live: its value is junk.
    bad = _prog("reads-x2", [RC.enc("ADD", 5, 1, 2)], live=(1,), x1=3)
    good = _prog("names-x2", [RC.enc("ADD", 5, 1, 2)], live=(1, 2), x1=3, x2=4)
    m = _assess(floor, [bad, good])
    assert [u.split(":")[0] for u in m["undefined"]] == ["reads-x2"]


def test_a_branch_on_junk_moves_the_pc_sequence(floor):
    bad = _prog("branches-on-x9", [RC.enc("BEQ", 0, 9, 0, imm=8), RC.enc("ADDI", 5, 0, imm=1)],
                x9=0)
    assert _assess(floor, [bad])["undefined"]


def test_a_stream_that_is_not_the_models_fails_attached(floor):
    p = _prog("p", [RC.enc("ADDI", 5, 0, imm=1)])

    def forged(entry):
        s = RC.expected(entry)
        return s[:-1] + [RM.Halt(s[-1].pc, RM.FAULT_EBREAK)]
    m = _assess(floor, [p], expected=forged)
    assert m["attached"] and m["attached"][0].startswith("p: event 1")


def test_a_program_that_never_halts_is_still_running(floor):
    spin = RC.Program("spin", [RC.enc("JAL", 0, imm=0)], [0] * 32, {}, ())
    m = _assess(floor, [spin], expected=lambda e: RM.expected_stream(
        e.words, e.regs, memory=e.memory, max_steps=NP.BOUND))
    assert m["running"] == ["spin"]


def test_an_entry_without_the_triples_shape_stops_at_corpus(floor):
    m = _assess(floor, [("w", [0x13])])
    assert m["shape"]


def test_operands_are_read_with_the_models_decode():
    ins = RM.decode(RC.enc("SRAI", 5, 1, imm=31))
    pre = [0, 0x80000000] + [0] * 30
    assert NP._matches("imm[4:0]", "31", ins, pre)
    assert NP._matches("x[rs1][31]", "1", ins, pre)
    slti = RM.decode(RC.enc("SLTI", 5, 1, imm=-2048))
    assert NP._matches("imm", "-2048", slti, pre)
    assert NP._matches("x[rs1]~imm", "sign-split", slti, [0, 0x7FFFFFFF] + [0] * 30) is True
    assert NP._matches("x[rs1]~imm", "sign-split", slti, [0, 0xFFFFFFFF] + [0] * 30) is False


# --------------------------------------------------------------- the survey

def test_every_compute_design_has_its_verdict():
    """Which trees state a floor. Changing a verdict here means a tree changed."""
    py = sys.executable
    got = {n: NP.verdict(n, py)[0]
           for n in ("rv32i", "cv32e40p", "ibex", "xiangshan", "cva6-ara", "mempool-pulp")}
    assert got == {"rv32i": "green", "cv32e40p": "unstated", "ibex": "unstated",
                   "xiangshan": "unstated", "cva6-ara": "n/a", "mempool-pulp": "unstated"}
