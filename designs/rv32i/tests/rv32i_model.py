"""The golden RV32I model — the oracle VER-CONF-001 differential-tests against.

An executable transcription of this design's own NDF and nothing else: the
40 instructions of ISA-SET-001 with the semantics of EXEC-U-001, EXEC-INT-001,
EXEC-BR-001, MEM-LS-001 and EXEC-FENCE-001, the exhaustive decode of
EXEC-DEC-001 over ENC-MAP-001's rows, and the five halt conditions of
EXEC-HALT-001 with EXEC-HALT-003's fault codes. Each function cites the clause
it transcribes; a behavior with no clause behind it is a defect here, not a
feature.

What it is FOR (harness.yaml: the `arch-model` role): the model executes a
program from a stated initial architectural state and emits the ordered stream
of architectural events that running it must produce — after every retired
instruction, all 32 general registers and `pc` (VER-CONF-001) — ending, if the
program ends, in the halt event and its cause. A future implementation runs the
same program and the two streams are compared event for event, per instruction
and never only at the end.

What keeps it an oracle rather than a second copy of the design (the properties
fir's VER-MODEL-001 states, transposed):

* **Independence.** It imports nothing from any `rtl/` tree, no pyCircuit, and
  no value measured off an implementation; every constant is a transcription of
  a clause, cited where it is used. `test_rv32i_model.py` checks this
  structurally.
* **Architecture, not mechanism.** State is exactly ARCH-STATE-001's — 32
  registers, `pc`, byte-addressed memory — with no port, no byte-lane table and
  no decoder wiring: MEM-LS-002's lanes are the data port's mechanism, and this
  model reads and writes bytes (MEM-LS-001), which is the architecture.
* **Wrapping is the semantics, not a width.** RV32I results are the low 32 bits
  of the mathematical result (EXEC-INT-001 point 4), so the masking here is a
  transcription rather than an implementation convenience — unlike fir's
  oracle, whose alphabet had to be wider than the block's.
* **Legible.** One function per clause, short enough to be checked against the
  clause by reading it.

Stdlib only, importable from its own directory (`conftest.py` puts it on the
path), no repository imports.
"""

from __future__ import annotations

from typing import NamedTuple

MASK32 = 0xFFFFFFFF

# EXEC-HALT-003 — the fault encoding, verbatim. 111 MUST NOT be driven.
FAULT_NONE = 0b000
FAULT_ILLEGAL = 0b001
FAULT_ECALL = 0b010
FAULT_EBREAK = 0b011
FAULT_LOAD_MISALIGNED = 0b100
FAULT_STORE_MISALIGNED = 0b101
FAULT_FETCH_MISALIGNED = 0b110

# PRM-RESET-001 — default 0x80000000 since D-0008 (0x00000000 before it), a
# multiple of 4.
RESET_VECTOR = 0x80000000


class Retire(NamedTuple):
    """One architectural event of VER-CONF-001's stream: the instruction's own
    address, then — after the write-back — all 32 registers and the next `pc`.
    Per instruction, never only at the end."""

    pc: int
    regs: tuple  # x0 .. x31 after this instruction retired
    next_pc: int


class Halt(NamedTuple):
    """The end of a stream. `pc` holds the address of the offending instruction
    (EXEC-HALT-002) and `fault` its EXEC-HALT-003 code. Nothing follows it:
    a halted core retires nothing until reset (EXEC-HALT-001)."""

    pc: int
    fault: int


def sext(value: int, bits: int) -> int:
    """Sign-extend `bits`-wide `value` to a 32-bit two's-complement pattern."""
    if value & (1 << (bits - 1)):
        value -= 1 << bits
    return value & MASK32


def signed(u: int) -> int:
    """Read a 32-bit pattern as two's complement, for the signed compares."""
    return u - (1 << 32) if u & 0x80000000 else u


# ---------------------------------------------------------------------- decode

class Instr(NamedTuple):
    name: str
    rd: int
    rs1: int
    rs2: int
    imm: int      # the format's immediate per ENC-IMM-001; 0 where none


# ENC-MAP-001's branch, load, store and OP-IMM funct3 rows.
_BRANCH = {0b000: "BEQ", 0b001: "BNE", 0b100: "BLT", 0b101: "BGE",
           0b110: "BLTU", 0b111: "BGEU"}
_LOAD = {0b000: "LB", 0b001: "LH", 0b010: "LW", 0b100: "LBU", 0b101: "LHU"}
_STORE = {0b000: "SB", 0b001: "SH", 0b010: "SW"}
_OP_IMM = {0b000: "ADDI", 0b010: "SLTI", 0b011: "SLTIU", 0b100: "XORI",
           0b110: "ORI", 0b111: "ANDI"}
_OP = {0b000: ("ADD", "SUB"), 0b001: ("SLL", None), 0b010: ("SLT", None),
       0b011: ("SLTU", None), 0b100: ("XOR", None), 0b101: ("SRL", "SRA"),
       0b110: ("OR", None), 0b111: ("AND", None)}


def _imm_i(w: int) -> int:
    return sext(w >> 20, 12)                                     # ENC-IMM-001 I


def _imm_s(w: int) -> int:
    return sext(((w >> 25) << 5) | ((w >> 7) & 0x1F), 12)        # ENC-IMM-001 S


def _imm_b(w: int) -> int:                                       # ENC-IMM-001 B
    v = (((w >> 31) & 1) << 12) | (((w >> 7) & 1) << 11) \
        | (((w >> 25) & 0x3F) << 5) | (((w >> 8) & 0xF) << 1)
    return sext(v, 13)


def _imm_u(w: int) -> int:
    return w & 0xFFFFF000                                        # ENC-IMM-001 U


def _imm_j(w: int) -> int:                                       # ENC-IMM-001 J
    v = (((w >> 31) & 1) << 20) | (((w >> 12) & 0xFF) << 12) \
        | (((w >> 20) & 1) << 11) | (((w >> 21) & 0x3FF) << 1)
    return sext(v, 21)


def decode(word: int) -> Instr | None:
    """ENC-MAP-001's 40 rows, with EXEC-DEC-001's exhaustive field check.

    Returns None for every other 32-bit value — the complement of a positive
    match, never opcode-only. In particular: any 16-bit parcel (bits [1:0] not
    `11`, which covers the all-zero word ENC-MAP-001 names), the all-ones word
    (opcode 1111111 matches no row), every M/Zicsr/Zifencei encoding, a
    shift with a bad `imm[11:5]`, a register-register operation with a bad
    `funct7`, and a SYSTEM encoding other than the two exact words ENC-MAP-001
    fixes for ECALL and EBREAK.
    """
    word &= MASK32
    if word & 0b11 != 0b11:                       # ENC-FMT-001: a C-extension
        return None                               # parcel, illegal here
    opcode = word & 0x7F
    rd = (word >> 7) & 0x1F
    funct3 = (word >> 12) & 0x7
    rs1 = (word >> 15) & 0x1F
    rs2 = (word >> 20) & 0x1F
    funct7 = word >> 25

    if opcode == 0b0110111:
        return Instr("LUI", rd, 0, 0, _imm_u(word))
    if opcode == 0b0010111:
        return Instr("AUIPC", rd, 0, 0, _imm_u(word))
    if opcode == 0b1101111:
        return Instr("JAL", rd, 0, 0, _imm_j(word))
    if opcode == 0b1100111 and funct3 == 0b000:
        return Instr("JALR", rd, rs1, 0, _imm_i(word))
    if opcode == 0b1100011 and funct3 in _BRANCH:
        return Instr(_BRANCH[funct3], 0, rs1, rs2, _imm_b(word))
    if opcode == 0b0000011 and funct3 in _LOAD:
        return Instr(_LOAD[funct3], rd, rs1, 0, _imm_i(word))
    if opcode == 0b0100011 and funct3 in _STORE:
        return Instr(_STORE[funct3], 0, rs1, rs2, _imm_s(word))
    if opcode == 0b0010011:
        if funct3 in _OP_IMM:
            return Instr(_OP_IMM[funct3], rd, rs1, 0, _imm_i(word))
        # Shift-immediates: imm[11:5] is checked, not ignored (ISA-SET-001).
        if funct3 == 0b001 and funct7 == 0b0000000:
            return Instr("SLLI", rd, rs1, 0, rs2)         # shamt = imm[4:0]
        if funct3 == 0b101 and funct7 == 0b0000000:
            return Instr("SRLI", rd, rs1, 0, rs2)
        if funct3 == 0b101 and funct7 == 0b0100000:
            return Instr("SRAI", rd, rs1, 0, rs2)
        return None
    if opcode == 0b0110011 and funct3 in _OP:
        base, alt = _OP[funct3]
        if funct7 == 0b0000000:
            return Instr(base, rd, rs1, rs2, 0)
        if funct7 == 0b0100000 and alt is not None:
            return Instr(alt, rd, rs1, rs2, 0)
        return None                # 0000001 is the M extension — illegal here
    if opcode == 0b0001111 and funct3 == 0b000:
        # ENC-FENCE-001: every fm/pred/succ/rs1/rd value is a legal FENCE and
        # all execute identically (FENCE.TSO and PAUSE included). funct3 001
        # would be Zifencei's FENCE.I — out of scope, illegal.
        return Instr("FENCE", 0, 0, 0, 0)
    if opcode == 0b1110011:
        # ENC-MAP-001: the whole word, not the opcode — anything else in
        # SYSTEM is Zicsr or privileged, ISA-DEV-002.
        if word == 0x00000073:
            return Instr("ECALL", 0, 0, 0, 0)
        if word == 0x00100073:
            return Instr("EBREAK", 0, 0, 0, 0)
        return None
    return None


# ----------------------------------------------------------------------- model

class RV32I:
    """ARCH-STATE-001's state and one EXEC-CPI-001 step at a time.

    `memory` is the EEI's byte-addressed, circular, little-endian space
    (MEM-LS-001) as a sparse dict; an unwritten byte reads 0, which is a
    property of the harness's memory image, not of the core — CORE-RF-003's
    undefined-register rule is honored by requiring the caller to state all 32
    initial registers explicitly.
    """

    def __init__(self, memory: dict[int, int], regs: list[int] | None = None,
                 reset_vector: int = RESET_VECTOR):
        assert reset_vector % 4 == 0                           # PRM-RESET-001
        self.mem = memory
        self.regs = [r & MASK32 for r in (regs or [0] * 32)]
        self.regs[0] = 0                                       # CORE-RF-001
        self.pc = reset_vector
        self.halted = False
        self.fault = FAULT_NONE

    # -- memory, as the architecture sees it (MEM-LS-001) --------------------
    def _read(self, addr: int, nbytes: int) -> int:
        return sum(self.mem.get((addr + i) & MASK32, 0) << (8 * i)
                   for i in range(nbytes))                     # little-endian

    def _write(self, addr: int, value: int, nbytes: int) -> None:
        for i in range(nbytes):                # SB/SH leave every other byte
            self.mem[(addr + i) & MASK32] = (value >> (8 * i)) & 0xFF

    def _halt(self, fault: int) -> Halt:
        """EXEC-HALT-002: the offending instruction does not complete — no
        register write, no memory write, `pc` does not advance."""
        self.halted = True
        self.fault = fault
        return Halt(self.pc, fault)

    def _retire(self, next_pc: int, rd: int = 0, value: int = 0) -> Retire:
        if rd != 0:                                            # CORE-RF-001:
            self.regs[rd] = value & MASK32                     # x0 discards
        pc = self.pc
        self.pc = next_pc & MASK32
        return Retire(pc, tuple(self.regs), self.pc)

    # -- one instruction (EXEC-CPI-001: also one cycle) -----------------------
    def step(self) -> Retire | Halt:
        assert not self.halted, "a halted core retires nothing until reset"
        word = self._read(self.pc, 4)                          # MEM-IPORT-001
        instr = decode(word)
        if instr is None:                                      # EXEC-ILL-001
            return self._halt(FAULT_ILLEGAL)
        name, rd, rs1, rs2, imm = instr
        a, b = self.regs[rs1], self.regs[rs2]
        seq = (self.pc + 4) & MASK32

        # -- EXEC-U-001 -------------------------------------------------------
        if name == "LUI":
            return self._retire(seq, rd, imm)
        if name == "AUIPC":
            return self._retire(seq, rd, self.pc + imm)        # pc of AUIPC

        # -- EXEC-BR-001: link value is pc + 4 computed before the target; a
        # taken target with bit 1 set halts; a not-taken branch never does. ----
        if name in ("JAL", "JALR") or name in _BRANCH.values():
            if name == "JAL":
                taken, target = True, (self.pc + imm) & MASK32
            elif name == "JALR":
                taken, target = True, (a + imm) & MASK32 & ~1  # bit 0 cleared
            else:
                taken = {"BEQ": a == b, "BNE": a != b,
                         "BLT": signed(a) < signed(b), "BGE": signed(a) >= signed(b),
                         "BLTU": a < b, "BGEU": a >= b}[name]
                target = (self.pc + imm) & MASK32
            if taken and target % 4 != 0:
                return self._halt(FAULT_FETCH_MISALIGNED)
            link = (rd, seq) if name in ("JAL", "JALR") else (0, 0)
            return self._retire(target if taken else seq, *link)

        # -- MEM-LS-001 / MEM-ALIGN-001: check first, access never in part ----
        if name in _LOAD.values():
            width = {"LB": 1, "LBU": 1, "LH": 2, "LHU": 2, "LW": 4}[name]
            addr = (a + imm) & MASK32
            if addr % width != 0:
                return self._halt(FAULT_LOAD_MISALIGNED)
            value = self._read(addr, width)
            if name in ("LB", "LH"):                           # sign-extend
                value = sext(value, 8 * width)
            return self._retire(seq, rd, value)   # rd = x0 still accessed
        if name in _STORE.values():
            width = {"SB": 1, "SH": 2, "SW": 4}[name]
            addr = (a + imm) & MASK32
            if addr % width != 0:
                return self._halt(FAULT_STORE_MISALIGNED)
            self._write(addr, b, width)
            return self._retire(seq)

        # -- ISA-EEI-001: one-way instructions; the halt is their meaning -----
        if name == "ECALL":
            return self._halt(FAULT_ECALL)
        if name == "EBREAK":
            return self._halt(FAULT_EBREAK)

        # -- EXEC-FENCE-001: a no-operation, every encoding of it -------------
        if name == "FENCE":
            return self._retire(seq)

        # -- EXEC-INT-001 ------------------------------------------------------
        if name in ("SLLI", "SRLI", "SRAI"):
            b = imm                                            # shamt
        shamt = b & 0x1F                       # register shifts use rs2[4:0]
        value = {
            "ADDI": lambda: a + imm, "ADD": lambda: a + b,
            "SUB": lambda: a - b,
            "SLTI": lambda: 1 if signed(a) < signed(imm) else 0,
            "SLT": lambda: 1 if signed(a) < signed(b) else 0,
            "SLTIU": lambda: 1 if a < imm else 0,     # imm sign-extended,
            "SLTU": lambda: 1 if a < b else 0,        # compared unsigned
            "ANDI": lambda: a & imm, "AND": lambda: a & b,
            "ORI": lambda: a | imm, "OR": lambda: a | b,
            "XORI": lambda: a ^ imm, "XOR": lambda: a ^ b,
            "SLLI": lambda: a << shamt, "SLL": lambda: a << shamt,
            "SRLI": lambda: a >> shamt, "SRL": lambda: a >> shamt,
            "SRAI": lambda: signed(a) >> shamt,    # sign fill from bit 31
            "SRA": lambda: signed(a) >> shamt,
        }[name]()
        return self._retire(seq, rd, value)


def run(model: RV32I, max_steps: int) -> list:
    """The ordered event stream of a program: one Retire per instruction, in
    program order, ended by the Halt if one occurs within `max_steps`.

    `max_steps` is a harness bound, not architecture — a program that never
    halts runs forever on the real core too. A run that hits the bound returns
    without a Halt, and a caller comparing streams must treat that as "still
    running", never as a pass over the missing tail.
    """
    events: list = []
    for _ in range(max_steps):
        event = model.step()
        events.append(event)
        if isinstance(event, Halt):
            break
    return events


def expected_stream(words: list[int], regs: list[int],
                    memory: dict[int, int] | None = None,
                    reset_vector: int = RESET_VECTOR,
                    max_steps: int = 10_000) -> list:
    """VER-CONF-001's second stream for one program: place `words` at the reset
    vector, state all 32 initial registers, run to the halt."""
    mem = dict(memory or {})
    for i, word in enumerate(words):
        for j in range(4):
            mem[(reset_vector + 4 * i + j) & MASK32] = (word >> (8 * j)) & 0xFF
    return run(RV32I(mem, regs=regs, reset_vector=reset_vector), max_steps)
