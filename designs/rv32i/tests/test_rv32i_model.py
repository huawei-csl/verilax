"""The golden model and its corpus, checked against the clauses that own them.

No implementation exists to run VER-CONF-001's differential test against, so
what CAN be established today is every property of the harness half — the same
split fir's VER-SELF-001 makes: every future conformance test will compare an
implementation against this model over this corpus, so a defect here poisons
all of them, and only a test of the model itself can catch it.

Sections, in the order the risk was argued:

1. independence — the model reads no implementation, structurally checked;
2. decode is the complement of a positive match (EXEC-DEC-001), not opcode-only;
3. instruction semantics at the boundaries the clauses call out;
4. the halt path: five conditions, their EXEC-HALT-003 codes, and the
   nothing-completes rule of EXEC-HALT-002;
5. the event stream has VER-CONF-001's shape — per instruction, all 32
   registers and `pc`, never only final state;
6. the corpus: reproducible from its seed, floors on its coverage, and the
   encoder/decoder mutual pin between its two independent transcriptions.
"""

from __future__ import annotations

import ast
from pathlib import Path

import rv32i_corpus as corpus_mod
import rv32i_model as arch
from rv32i_corpus import (ALL_INSTRUCTIONS, ILLEGAL_WORDS, corpus, enc,
                          expected)
from rv32i_model import (FAULT_EBREAK, FAULT_ECALL, FAULT_FETCH_MISALIGNED,
                         FAULT_ILLEGAL, FAULT_LOAD_MISALIGNED,
                         FAULT_STORE_MISALIGNED, Halt, Retire, RV32I, decode,
                         expected_stream)

HERE = Path(__file__).resolve().parent

# Every program is placed at the reset vector (PRM-RESET-001), so a pc this file
# states is an offset from it.
R = arch.RESET_VECTOR

STDLIB_OK = {"typing", "__future__"}


# ── 1. independence ──────────────────────────────────────────────────────────

def _imports(path: Path) -> set:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module or "")
    return found


def test_the_model_imports_no_implementation():
    """A model that read an implementation could not disagree with it. The
    check is structural, on the module itself, because no run can observe a
    missing import."""
    assert _imports(HERE / "rv32i_model.py") <= STDLIB_OK


def test_the_corpus_imports_only_the_model():
    assert _imports(HERE / "rv32i_corpus.py") <= STDLIB_OK | {"rv32i_model"}


def _clause_default(clause_id: str) -> int:
    """The `default=` an option clause of this tree states, read out of the
    clause by the repository's NDF parser rather than copied here."""
    import sys
    repo = HERE.parents[2]
    sys.path.insert(0, str(repo / "scripts"))
    import ndf
    for path in sorted((HERE.parent / "ndf").rglob("*.md")):
        for clause in ndf._parse_file(str(path), path.read_text())[0]:
            if clause.id == clause_id:
                return int(clause.meta["default"], 0)
    raise AssertionError(f"{clause_id} not found in the tree")


def _assigned(path: Path, name: str) -> int:
    """A top-level `NAME = literal` of a module, read without importing it."""
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and [t.id for t in node.targets
                                             if isinstance(t, ast.Name)] == [name]:
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not assigned in {path}")


def test_the_reset_vector_is_the_clauses_in_the_model_and_the_core():
    """PRM-RESET-001 owns the value (D-0008 moved it). The model and the core
    each hold a literal, as a synthesis-time constant must; both are held to
    the clause here, so the clause moving without them, or either without the
    other, fails rather than leaving two programs placed at different
    addresses."""
    vector = _clause_default("PRM-RESET-001")
    assert vector % 4 == 0
    assert arch.RESET_VECTOR == vector
    params = HERE.parent / "hw" / "rv32i_params.py"
    assert _assigned(params, "RESET_VECTOR") == vector
    assert _assigned(params, "RESET_PC_WORD") == vector >> 2


# ── 2. decode — EXEC-DEC-001 / ENC-MAP-001 / EXEC-ILL-001 ────────────────────

def test_every_directed_illegal_encoding_is_rejected():
    """The encodings an opcode-only decoder wrongly accepts (VER-HALT-001)."""
    for label, word in ILLEGAL_WORDS.items():
        assert decode(word) is None, label


def test_op_funct7_is_checked_exhaustively():
    """All 128 funct7 values for ADD's row: exactly two decode (ADD and SUB),
    126 halt — VER-ENC-001's sweep, at the one row where M lives next door."""
    legal = set()
    for funct7 in range(128):
        word = enc("ADD", 5, 1, 2) | (funct7 << 25)
        got = decode(word)
        if got is not None:
            legal.add((funct7, got.name))
    assert legal == {(0b0000000, "ADD"), (0b0100000, "SUB")}


def test_system_requires_the_whole_word():
    """ECALL and EBREAK are exact words; every other SYSTEM encoding is Zicsr
    or privileged and MUST be illegal (ENC-MAP-001, ISA-DEV-002)."""
    assert decode(0x00000073).name == "ECALL"
    assert decode(0x00100073).name == "EBREAK"
    for word in (0x00200073,               # imm = 2
                 0x00000173,               # rd != 0
                 0x00008073,               # rs1 != 0
                 0x00001073):              # funct3 != 0 (CSRRW x0)
        assert decode(word) is None, hex(word)


def test_every_fence_flavour_decodes_and_all_execute_identically():
    """ENC-FENCE-001: every fm/pred/succ/rs1/rd value is a legal FENCE; all are
    the same no-operation (EXEC-FENCE-001)."""
    for imm12, rs1, rd in ((0x0FF, 0, 0), (0x833, 0, 0), (0x010, 0, 0),
                           (0xFFF, 31, 31), (0x000, 0, 0)):
        word = enc("FENCE", rd, rs1, imm=imm12)
        assert decode(word).name == "FENCE", hex(word)
        events = expected_stream([word], [0] * 32)
        assert events[0] == Retire(R, tuple([0] * 32), R + 4)


def test_hint_encodings_are_their_base_instructions_not_illegal():
    """ISA-HINT-001: an ADDI/ADD/LUI writing x0 decodes as itself."""
    for word in (enc("ADDI", 0, 1, imm=5), enc("ADD", 0, 1, 2),
                 enc("LUI", 0, imm=0x1000), enc("AUIPC", 0, imm=0x1000)):
        assert decode(word) is not None, hex(word)


# ── 3. semantics at the boundaries the clauses call out ──────────────────────

def _one(word: int, regs=None, memory=None):
    """Run one instruction from a stated state; return the event."""
    return expected_stream([word], regs or [0] * 32, memory=memory)[0]


def _reg(event: Retire, n: int) -> int:
    return event.regs[n]


def test_sltiu_sign_extends_then_compares_unsigned():
    """EXEC-INT-001 point 1, both of the clause's own examples."""
    regs = [0] * 32
    regs[1] = 0
    assert _reg(_one(enc("SLTIU", 5, 1, imm=1), regs), 5) == 1
    regs[1] = 7
    assert _reg(_one(enc("SLTIU", 5, 1, imm=-1), regs), 5) == 1
    regs[1] = 0xFFFFFFFF
    assert _reg(_one(enc("SLTIU", 5, 1, imm=-1), regs), 5) == 0


def test_shifts_fill_the_stated_bit_and_use_five_bits_of_rs2():
    regs = [0] * 32
    regs[1] = 0x80000001
    assert _reg(_one(enc("SRAI", 5, 1, imm=1), regs), 5) == 0xC0000000
    assert _reg(_one(enc("SRLI", 5, 1, imm=1), regs), 5) == 0x40000000
    assert _reg(_one(enc("SRAI", 5, 1, imm=0), regs), 5) == 0x80000001
    regs[2] = 32                            # EXEC-INT-001 point 3: shifts by 0
    assert _reg(_one(enc("SLL", 5, 1, 2), regs), 5) == 0x80000001
    regs[2] = 0xFFFFFFE1                    # [4:0] = 1
    assert _reg(_one(enc("SRA", 5, 1, 2), regs), 5) == 0xC0000000


def test_arithmetic_wraps_and_never_faults():
    regs = [0] * 32
    regs[1], regs[2] = 0x7FFFFFFF, 1
    assert _reg(_one(enc("ADD", 5, 1, 2), regs), 5) == 0x80000000
    regs[1], regs[2] = 0, 1
    assert _reg(_one(enc("SUB", 5, 1, 2), regs), 5) == 0xFFFFFFFF


def test_loads_extend_exactly_where_the_two_extensions_differ():
    """MEM-LS-001: LB of 0x80 and LBU of 0x80 are distinguished."""
    regs = [0] * 32
    regs[1] = corpus_mod.DATA
    mem = {corpus_mod.DATA: 0x80, corpus_mod.DATA + 1: 0x80}
    assert _reg(_one(enc("LB", 5, 1, imm=0), regs, mem), 5) == 0xFFFFFF80
    assert _reg(_one(enc("LBU", 5, 1, imm=0), regs, mem), 5) == 0x00000080
    assert _reg(_one(enc("LH", 5, 1, imm=0), regs, mem), 5) == 0xFFFF8080
    assert _reg(_one(enc("LHU", 5, 1, imm=0), regs, mem), 5) == 0x00008080


def test_a_partial_store_leaves_every_unaddressed_byte_unchanged():
    """MEM-LS-002 via the architecture: SB into lane 2 of a pre-filled word."""
    words = [enc("SW", 0, 1, 2, imm=0), enc("SB", 0, 1, 3, imm=2),
             enc("LW", 5, 1, imm=0), enc("ECALL")]
    regs = [0] * 32
    regs[1], regs[2], regs[3] = corpus_mod.DATA, 0xA5A5A5A5, 0x11
    events = expected_stream(words, regs)
    assert _reg(events[2], 5) == 0xA511A5A5


def test_branch_signedness_is_the_comparisons_not_the_operands():
    """EXEC-BR-001: BLT and BLTU disagree exactly on the wraparound pair."""
    regs = [0] * 32
    regs[1], regs[2] = 0x80000000, 1
    taken = enc("BLT", 0, 1, 2, imm=8)
    assert _one(taken, regs).next_pc == R + 8      # signed: -2^31 < 1
    assert _one(enc("BLTU", 0, 1, 2, imm=8), regs).next_pc == R + 4


def test_jalr_clears_bit0_and_links_before_the_target():
    regs = [0] * 32
    regs[1] = R + 8
    event = _one(enc("JALR", 5, 1, imm=1), regs)   # odd target: NOT a halt
    assert isinstance(event, Retire)
    assert event.next_pc == R + 8 and _reg(event, 5) == R + 4
    event = _one(enc("JALR", 1, 1, imm=0), regs)   # JALR x1, x1, 0
    assert event.next_pc == R + 8 and _reg(event, 1) == R + 4


def test_auipc_adds_to_its_own_pc_not_pc_plus_4():
    words = [enc("ADDI", 0, 0, imm=0), enc("AUIPC", 5, imm=0x1000),
             enc("ECALL")]
    events = expected_stream(words, [0] * 32)
    assert _reg(events[1], 5) == (R + 0x1004) & arch.MASK32  # pc of the AUIPC itself


def test_x0_reads_zero_discards_writes_and_suppresses_nothing():
    """CORE-RF-001 and ISA-HINT-001's sharpest case."""
    event = _one(enc("ADDI", 0, 0, imm=7))
    assert event.regs[0] == 0                      # the write is discarded
    regs = [0] * 32
    regs[1] = corpus_mod.DATA
    event = _one(enc("LW", 0, 1, imm=2), regs)     # rd = x0, misaligned:
    assert event == Halt(R, FAULT_LOAD_MISALIGNED)  # the access still happens


# ── 4. the halt path — EXEC-HALT-001/002/003 ─────────────────────────────────

def test_each_halt_condition_reports_its_own_code():
    regs = [0] * 32
    regs[1] = corpus_mod.DATA
    cases = [
        (enc("ECALL"), FAULT_ECALL),
        (enc("EBREAK"), FAULT_EBREAK),
        (0xFFFFFFFF, FAULT_ILLEGAL),
        (enc("LW", 5, 1, imm=1), FAULT_LOAD_MISALIGNED),
        (enc("SH", 0, 1, 2, imm=1), FAULT_STORE_MISALIGNED),
        (enc("JAL", 0, imm=6), FAULT_FETCH_MISALIGNED),
    ]
    for word, fault in cases:
        assert _one(word, list(regs)) == Halt(R, fault), hex(word)


def test_the_offending_instruction_does_not_complete():
    """EXEC-HALT-002: suppression is complete — no register write, no memory
    write, pc holds the offender's address."""
    regs = [0] * 32
    regs[1], regs[2] = corpus_mod.DATA, 0xDEADBEEF
    mem = {corpus_mod.DATA + i: 0x55 for i in range(8)}
    model = RV32I(dict(mem), regs=regs)
    model.mem.update({R + i: (enc("SW", 0, 1, 2, imm=2) >> (8 * i)) & 0xFF
                      for i in range(4)})
    event = model.step()
    assert event == Halt(R, FAULT_STORE_MISALIGNED)
    assert model.pc == R and model.halted
    for i in range(8):                     # not even the aligned byte lanes
        assert model.mem[corpus_mod.DATA + i] == 0x55


def test_a_not_taken_branch_never_checks_its_discarded_target():
    event = _one(enc("BNE", 0, 0, 0, imm=6))       # misaligned, not taken
    assert isinstance(event, Retire) and event.next_pc == R + 4


# ── 5. the stream has VER-CONF-001's shape ───────────────────────────────────

def test_every_retire_carries_all_32_registers_and_the_pc():
    """Per instruction, never only at the end — the clause's own words."""
    program = corpus()[0]
    events = expected(program)
    assert isinstance(events[-1], Halt)
    for event in events[:-1]:
        assert isinstance(event, Retire)
        assert len(event.regs) == 32
        assert event.regs[0] == 0
        assert event.next_pc % 4 == 0


def test_one_event_per_retired_instruction():
    """EXEC-CPI-001 transposed to the model: a straight-line program of N
    instructions produces exactly N-1 retires and one halt."""
    words = [enc("ADDI", 5, 0, imm=1)] * 7 + [enc("ECALL")]
    events = expected_stream(words, [0] * 32)
    assert len(events) == 8
    assert [e.pc for e in events] == [R + 4 * i for i in range(8)]


# ── 5b. totality, encoding fidelity, and the two-runs rule — VER-SELF-001 ────

def test_totality_every_word_retires_or_halts():
    """VER-SELF-001 criterion 2: over a large random sample of 32-bit words,
    the model itself never fails to answer — every word either retires or halts
    with a code EXEC-HALT-003 defines."""
    rng = corpus_mod.SplitMix64(7)
    codes = {FAULT_ILLEGAL, FAULT_ECALL, FAULT_EBREAK, FAULT_LOAD_MISALIGNED,
             FAULT_STORE_MISALIGNED, FAULT_FETCH_MISALIGNED}
    for _ in range(10_000):
        word = rng.draw() & 0xFFFFFFFF
        event = expected_stream([word], [0] * 32, max_steps=1)[0]
        if isinstance(event, Halt):
            assert event.fault in codes, hex(word)
        else:
            assert isinstance(event, Retire), hex(word)


# ENC-IMM-001's "read as a map" table: (instruction bit, immediate bit) pairs
# per format, with the immediate's width — a THIRD transcription of the clause,
# checked against the model's concatenation form, one set bit at a time.
_IMM_MAP = {
    "I": ([(20 + i, i) for i in range(11)] + [(31, 11)], 12),
    "S": ([(7 + i, i) for i in range(5)]
          + [(25 + i, 5 + i) for i in range(6)] + [(31, 11)], 12),
    "B": ([(8 + i, 1 + i) for i in range(4)]
          + [(25 + i, 5 + i) for i in range(6)] + [(7, 11)] + [(31, 12)], 13),
    "U": ([(12 + i, 12 + i) for i in range(20)], 0),
    "J": ([(21 + i, 1 + i) for i in range(10)] + [(20, 11)]
          + [(12 + i, 12 + i) for i in range(8)] + [(31, 20)], 21),
}
_IMM_BASE = {
    "I": lambda: enc("ADDI", 5, 1, imm=0),
    "S": lambda: enc("SW", 0, 1, 2, imm=0),
    "B": lambda: enc("BEQ", 0, 1, 2, imm=0),
    "U": lambda: enc("LUI", 5, imm=0),
    "J": lambda: enc("JAL", 5, imm=0),
}


def test_each_immediate_bit_maps_to_exactly_its_instruction_bit():
    """VER-SELF-001 criterion 3: one instruction bit set at a time produces
    exactly the immediate bit ENC-IMM-001 maps it to — the only test that
    catches a B- or J-immediate wired one position out (VER-ENC-001)."""
    from rv32i_model import sext
    for fmt, (pairs, width) in _IMM_MAP.items():
        base = _IMM_BASE[fmt]()
        assert decode(base).imm == 0, fmt
        for inst_bit, imm_bit in pairs:
            got = decode(base | (1 << inst_bit))
            assert got is not None, (fmt, inst_bit)
            want = (1 << imm_bit) if width == 0 else sext(1 << imm_bit, width)
            assert got.imm == want, (fmt, inst_bit, imm_bit, hex(got.imm))


def _written_reg(program, pc: int) -> int:
    """Which register the instruction at `pc` writes (0 = none) — read from the
    program's own words, so the check does not trust the streams it compares."""
    instr = decode(program.words[(pc - R) // 4])
    return instr.rd if instr else 0


def test_two_runs_disagreeing_only_on_dead_registers_agree():
    """VER-SELF-001 criterion 5, over the whole corpus: vary every register the
    entry does not name as live (CORE-RF-003 junk) and the pc sequence and
    every written register must not move — a difference means the program reads
    a value the specification does not define."""
    other = corpus_mod.SplitMix64(0xDEAD)
    for program in corpus():
        junk = [r if i in program.live or i == 0 else other.draw() & 0xFFFFFFFF
                for i, r in enumerate(program.regs)]
        a, b = expected(program), expected(program._replace(regs=junk))
        assert len(a) == len(b), program.name
        written = set(program.live)
        for ea, eb in zip(a, b):
            if isinstance(ea, Halt):
                assert ea == eb, program.name
                continue
            assert ea.pc == eb.pc and ea.next_pc == eb.next_pc, program.name
            written.add(_written_reg(program, ea.pc))
            for r in written:
                assert ea.regs[r] == eb.regs[r], (program.name, r)


# ── 6. the corpus — reproducibility, floors, and the mutual pin ──────────────

def test_the_corpus_reproduces_from_its_source_alone():
    """VER-STIM-002's rule: same seed, same order, same corpus — element for
    element, expected streams included."""
    first, second = corpus(), corpus()
    assert first == second
    for a, b in zip(first[:25], second[:25]):
        assert expected(a) == expected(b)


def test_the_corpus_covers_all_40_instructions():
    """The floor VER-CONF-001 states. A corpus that lost an instruction MUST
    fail here rather than pass a reduced set."""
    seen = set()
    for program in corpus():
        for word in program.words:
            got = decode(word)
            if got is not None:
                seen.add(got.name)
    assert seen == set(ALL_INSTRUCTIONS)


def test_every_program_terminates_with_a_halt_and_states_its_whole_state():
    programs = corpus()
    names = [p.name for p in programs]
    assert len(names) == len(set(names))
    for program in programs:
        assert len(program.regs) == 32, program.name
        events = expected(program)
        assert isinstance(events[-1], Halt), program.name


def test_boundary_operands_appear_for_every_computational_instruction():
    by_name = {p.name: p for p in corpus()}
    for op in corpus_mod.R_OPS:
        for a in corpus_mod.REG_BOUNDARY:
            for b in corpus_mod.REG_BOUNDARY:
                assert f"{op}-{a:08x}-{b:08x}" in by_name
        assert f"{op}-rs1-x0" in by_name and f"{op}-rd-x0" in by_name
    for op in corpus_mod.I_ALU:
        for a in corpus_mod.REG_BOUNDARY:
            for imm in corpus_mod.IMM_BOUNDARY:
                assert f"{op}-{a:08x}-{imm}" in by_name


def test_the_two_transcriptions_pin_each_other():
    """The corpus encoder and the model decoder are transcribed independently
    from ENC-MAP-001; every legal corpus word must decode, and a program named
    for an instruction must open with exactly that instruction — the aliasing
    half of the pin (fir's VER-PIN-001, transposed)."""
    for program in corpus():
        if program.name.startswith("illegal-"):
            assert decode(program.words[0]) is None, program.name
            continue
        names = set()
        for word in program.words:
            got = decode(word)
            assert got is not None, f"{program.name}: {word:#010x}"
            names.add(got.name)
        # A program named for an instruction must actually contain it — the
        # aliasing half of the pin: an encoder that assembled SLTU where SLT
        # was meant leaves every SLT-* program without an SLT.
        meant = program.name.split("-", 1)[0]
        if meant in ALL_INSTRUCTIONS:
            assert meant in names, program.name


def test_directed_encode_decode_round_trip():
    samples = {
        enc("LUI", 3, imm=0xFFFFF000): ("LUI", 3, 0xFFFFF000),
        enc("JAL", 1, imm=-4): ("JAL", 1, (-4) & 0xFFFFFFFF),
        enc("BEQ", 0, 1, 2, imm=-4): ("BEQ", 0, (-4) & 0xFFFFFFFF),
        enc("SW", 0, 1, 2, imm=-8): ("SW", 0, (-8) & 0xFFFFFFFF),
        enc("SRAI", 5, 1, imm=31): ("SRAI", 5, 31),
        enc("LW", 31, 30, imm=2047): ("LW", 31, 2047),
        enc("ADDI", 5, 1, imm=-2048): ("ADDI", 5, (-2048) & 0xFFFFFFFF),
    }
    for word, (name, rd, imm) in samples.items():
        got = decode(word)
        assert got is not None and got.name == name, hex(word)
        assert got.rd == rd and got.imm == imm, hex(word)
