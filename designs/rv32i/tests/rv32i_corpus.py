"""The VER-CONF-001 program corpus — programs, and the streams they must produce.

harness.yaml's `program-corpus` role for rv32i: "the code the model hands over,
and the stream it must produce". Each `Program` is a complete initial
architectural state — instruction words at the reset vector, all 32 registers
stated, a memory image — and its expected response is the golden model's event
stream over it (`expected()`), one event per retired instruction carrying all
32 registers and `pc`, ended by the halt and its cause. A future implementation
runs the same program from the same state and the two streams are compared
event for event; comparing only final state is exactly what VER-CONF-001
forbids.

Coverage is the clause's, transcribed: every one of ISA-SET-001's 40
instructions; for each, the boundary operands its semantics turn on — zero,
`0x7fffffff`, `0x80000000`, `0xffffffff`, shift amounts 0 and 31, operand pairs
that differ between the signed and unsigned readings — and `x0` as source and
as destination of every instruction that can name it. The halt paths ride
along: every program ends in a halt (ECALL, or the condition under test), so
every expected stream also pins an EXEC-HALT-003 fault code.

Reproducible from this source alone, the way fir's VER-STIM-002 demands of its
stimulus: the register values a program does not care about are drawn from
`splitmix64` seeded with a constant fixed here, in a stated order — x1..x31
ascending, then the explicit values overwrite theirs — so two runs of
`corpus()` are equal element for element, and `test_rv32i_model.py` checks that
they are. The stated counts are floors: a corpus missing an instruction MUST
fail the coverage test rather than pass a reduced set.

The encoder below is transcribed from ENC-MAP-001 and ENC-IMM-001 directly and
deliberately shares nothing with `rv32i_model.py`'s decoder: the corpus checks
the model's decode and the model checks this encode, which is the same mutual
pin fir's VER-PIN-001 uses between its two transcriptions.
"""

from __future__ import annotations

from typing import NamedTuple

import rv32i_model as arch

SEED = 42          # fixed in the source — VER-STIM-002's reproducibility rule
DATA = 0x00000100  # the data region programs address; far from the code at the reset vector
CODE = arch.RESET_VECTOR  # where a program's word 0 sits: an absolute jump target is CODE + offset

MASK32 = 0xFFFFFFFF
MASK64 = 0xFFFFFFFFFFFFFFFF

# ISA-SET-001's 40 instructions, by the operand shape the encoder needs.
R_OPS = ["ADD", "SUB", "SLL", "SLT", "SLTU", "XOR", "SRL", "SRA", "OR", "AND"]
I_ALU = ["ADDI", "SLTI", "SLTIU", "XORI", "ORI", "ANDI"]
I_SHIFT = ["SLLI", "SRLI", "SRAI"]
LOADS = ["LB", "LH", "LW", "LBU", "LHU"]
STORES = ["SB", "SH", "SW"]
BRANCHES = ["BEQ", "BNE", "BLT", "BGE", "BLTU", "BGEU"]
ALL_INSTRUCTIONS = frozenset(
    R_OPS + I_ALU + I_SHIFT + LOADS + STORES + BRANCHES
    + ["LUI", "AUIPC", "JAL", "JALR", "FENCE", "ECALL", "EBREAK"])
assert len(ALL_INSTRUCTIONS) == 40                             # ISA-SET-001

# VER-CONF-001's boundary operands for a 32-bit register...
REG_BOUNDARY = [0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]
# ...their 12-bit counterparts for an I/S-immediate (2047 = max, -2048 = min)...
IMM_BOUNDARY = [0, 1, 2047, -2048, -1]
# ...the shift amounts named by the clause, and 1 so a fill is visible...
SHAMTS = [0, 1, 31]
# ...and pairs the signed and unsigned compares disagree about.
COMPARE_PAIRS = [(0x80000000, 1), (0xFFFFFFFF, 0), (0x7FFFFFFF, 0x80000000),
                 (5, 5)]


class SplitMix64:
    """The stimulus PRNG, transcribed from fir's VER-PRNG-001 statement of
    splitmix64 — one algorithm for every design's harness, re-implementable
    from the clause alone."""

    def __init__(self, seed: int):
        self.s = seed & MASK64

    def draw(self) -> int:
        self.s = (self.s + 0x9E3779B97F4A7C15) & MASK64
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return (z ^ (z >> 31)) & MASK64


class Program(NamedTuple):
    name: str              # unique, and says what the program establishes
    words: list            # instruction words, placed at the reset vector
    regs: list             # all 32 initial registers, stated (x0 ignored)
    memory: dict           # initial bytes beyond the code itself
    live: tuple = ()       # the registers the program's meaning depends on —
    #                        the rest are CORE-RF-003 junk, and VER-SELF-001's
    #                        two-runs rule varies exactly those


def expected(program: Program, max_steps: int = 1000) -> list:
    """The second stream of the differential test: the golden model's."""
    return arch.expected_stream(program.words, program.regs,
                                memory=program.memory, max_steps=max_steps)


# --------------------------------------------------------------- the encoder
# ENC-MAP-001's rows and ENC-IMM-001's bit maps, written as the assembler
# reads them. Immediates are encoded by wiring, matching the clause's tables.

_OPC = {"LUI": 0b0110111, "AUIPC": 0b0010111, "JAL": 0b1101111,
        "JALR": 0b1100111, "BRANCH": 0b1100011, "LOAD": 0b0000011,
        "STORE": 0b0100011, "OP-IMM": 0b0010011, "OP": 0b0110011,
        "MISC-MEM": 0b0001111, "SYSTEM": 0b1110011}
_F3 = {"JALR": 0b000,
       "BEQ": 0b000, "BNE": 0b001, "BLT": 0b100, "BGE": 0b101,
       "BLTU": 0b110, "BGEU": 0b111,
       "LB": 0b000, "LH": 0b001, "LW": 0b010, "LBU": 0b100, "LHU": 0b101,
       "SB": 0b000, "SH": 0b001, "SW": 0b010,
       "ADDI": 0b000, "SLTI": 0b010, "SLTIU": 0b011, "XORI": 0b100,
       "ORI": 0b110, "ANDI": 0b111,
       "SLLI": 0b001, "SRLI": 0b101, "SRAI": 0b101,
       "ADD": 0b000, "SUB": 0b000, "SLL": 0b001, "SLT": 0b010, "SLTU": 0b011,
       "XOR": 0b100, "SRL": 0b101, "SRA": 0b101, "OR": 0b110, "AND": 0b111}
_F7 = {"SUB": 0b0100000, "SRA": 0b0100000, "SRAI": 0b0100000}


def enc(name: str, rd: int = 0, rs1: int = 0, rs2: int = 0, imm: int = 0) -> int:
    """One ENC-MAP-001 row to one instruction word."""
    if name == "LUI" or name == "AUIPC":
        return (imm & 0xFFFFF000) | (rd << 7) | _OPC[name]
    if name == "JAL":
        i = imm & 0x1FFFFF
        return ((i >> 20) << 31 | ((i >> 1) & 0x3FF) << 21 | ((i >> 11) & 1) << 20
                | ((i >> 12) & 0xFF) << 12 | rd << 7 | _OPC["JAL"])
    if name == "JALR":
        return (imm & 0xFFF) << 20 | rs1 << 15 | rd << 7 | _OPC["JALR"]
    if name in BRANCHES:
        i = imm & 0x1FFF
        return ((i >> 12) << 31 | ((i >> 5) & 0x3F) << 25 | rs2 << 20 | rs1 << 15
                | _F3[name] << 12 | ((i >> 1) & 0xF) << 8 | ((i >> 11) & 1) << 7
                | _OPC["BRANCH"])
    if name in LOADS:
        return ((imm & 0xFFF) << 20 | rs1 << 15 | _F3[name] << 12 | rd << 7
                | _OPC["LOAD"])
    if name in STORES:
        i = imm & 0xFFF
        return ((i >> 5) << 25 | rs2 << 20 | rs1 << 15 | _F3[name] << 12
                | (i & 0x1F) << 7 | _OPC["STORE"])
    if name in I_ALU:
        return ((imm & 0xFFF) << 20 | rs1 << 15 | _F3[name] << 12 | rd << 7
                | _OPC["OP-IMM"])
    if name in I_SHIFT:                        # shamt in [24:20], funct7 fixed
        return (_F7.get(name, 0) << 25 | (imm & 0x1F) << 20 | rs1 << 15
                | _F3[name] << 12 | rd << 7 | _OPC["OP-IMM"])
    if name in R_OPS:
        return (_F7.get(name, 0) << 25 | rs2 << 20 | rs1 << 15 | _F3[name] << 12
                | rd << 7 | _OPC["OP"])
    if name == "FENCE":                        # ENC-FENCE-001: fm|pred|succ
        return (imm & 0xFFF) << 20 | rs1 << 15 | rd << 7 | _OPC["MISC-MEM"]
    if name == "ECALL":
        return 0x00000073                      # the whole word, ENC-MAP-001
    if name == "EBREAK":
        return 0x00100073
    raise ValueError(f"not an ISA-SET-001 instruction: {name}")


ECALL = enc("ECALL")

# Encodings EXEC-ILL-001 requires to halt as illegal, each the directed case an
# opcode-only decoder wrongly accepts (VER-HALT-001 lists them).
ILLEGAL_WORDS = {
    "all-zero": 0x00000000,                  # named illegal by the base
    "all-ones": 0xFFFFFFFF,                  # named illegal by the base
    "compressed-parcel": 0x00000001,         # bits [1:0] != 11, no C here
    "mul": 0x02520233,                       # OP funct7=0000001 — M extension
    "csrrw": 0x30001073,                     # SYSTEM funct3=001 — Zicsr
    "rdcycle": 0xC0002573,                   # ISA-DEV-002: halts, not a NOP
    "fence.i": 0x0000100F,                   # MISC-MEM funct3=001 — Zifencei
    "slli-bad-funct7": enc("SLLI", 5, 1, imm=1) | (0b0100000 << 25),
    "srli-as-mul-shift": enc("SRLI", 5, 1, imm=1) | (0b0000001 << 25),
    "add-bad-funct7": enc("ADD", 5, 1, 2) | (0b0000010 << 25),
    "system-imm-2": 0x00200073,              # neither ECALL nor EBREAK
}


# --------------------------------------------------------------- the programs

def _regs(rng: SplitMix64, **explicit: int) -> list:
    """All 32 initial registers, stated. Draw order is normative the way
    VER-PRNG-001's is: x1..x31 ascending from the shared stream, then the
    explicit values (`x1=...`) overwrite theirs. x0 is hardwired zero."""
    regs = [0] + [rng.draw() & MASK32 for _ in range(31)]
    for name, value in explicit.items():
        regs[int(name[1:])] = value & MASK32
    return regs


def _pattern_memory() -> dict:
    """16 bytes at DATA a load can tell positions and extensions apart with:
    0x80 and 0x7F in both byte lanes and both half lanes, never symmetric."""
    pattern = [0x80, 0x01, 0x7F, 0xFF, 0x00, 0x80, 0x12, 0xF0,
               0xCE, 0x80, 0x55, 0xAA, 0x7F, 0x00, 0xFF, 0x81]
    return {DATA + i: b for i, b in enumerate(pattern)}


def corpus() -> list:
    """The whole corpus, in a fixed order, from the fixed seed."""
    rng = SplitMix64(SEED)
    programs: list = []

    def add(name: str, words: list, memory: dict | None = None, **regs: int):
        live = tuple(sorted(int(k[1:]) for k in regs))
        programs.append(Program(name, words + [ECALL], _regs(rng, **regs),
                                memory or {}, live))

    # -- integer computational, register-register: boundary × boundary -------
    for op in R_OPS:
        for a in REG_BOUNDARY:
            for b in REG_BOUNDARY:
                add(f"{op}-{a:08x}-{b:08x}", [enc(op, 5, 1, 2)], x1=a, x2=b)
        add(f"{op}-rs1-x0", [enc(op, 5, 0, 2)], x2=0x1234ABCD)
        add(f"{op}-rs2-x0", [enc(op, 5, 1, 0)], x1=0x1234ABCD)
        add(f"{op}-rd-x0", [enc(op, 0, 1, 2)], x1=7, x2=9)      # a HINT shape
    for op in ("SLL", "SRL", "SRA"):     # a register shift uses rs2[4:0] only
        add(f"{op}-shamt-32", [enc(op, 5, 1, 2)], x1=0x80000001, x2=32)
        add(f"{op}-shamt-junk-high", [enc(op, 5, 1, 2)], x1=0x80000001,
            x2=0xFFFFFFE1)                                     # [4:0] = 1

    # -- integer computational, register-immediate ---------------------------
    for op in I_ALU:
        for a in REG_BOUNDARY:
            for imm in IMM_BOUNDARY:
                add(f"{op}-{a:08x}-{imm}", [enc(op, 5, 1, imm=imm)], x1=a)
        add(f"{op}-rs1-x0", [enc(op, 5, 0, imm=17)])
        add(f"{op}-rd-x0", [enc(op, 0, 1, imm=17)], x1=3)
    for op in I_SHIFT:
        for a in (0x80000001, 0x7FFFFFFF):
            for shamt in SHAMTS:
                add(f"{op}-{a:08x}-by-{shamt}", [enc(op, 5, 1, imm=shamt)], x1=a)
        add(f"{op}-rd-x0", [enc(op, 0, 1, imm=3)], x1=0xF0)
    add("NOP-is-ADDI-x0", [enc("ADDI", 0, 0, imm=0)])          # 0x00000013

    # -- upper immediates -----------------------------------------------------
    for imm20 in (0x00000000, 0x7FFFF000, 0x80000000, 0xFFFFF000):
        add(f"LUI-{imm20:08x}", [enc("LUI", 5, imm=imm20)])
        add(f"AUIPC-{imm20:08x}", [enc("AUIPC", 5, imm=imm20)])
    add("LUI-rd-x0", [enc("LUI", 0, imm=0xABCDE000)])
    add("AUIPC-rd-x0", [enc("AUIPC", 0, imm=0x1000)])

    # -- loads: every lane, both extensions, x0 cases, the address wrap -------
    mem = _pattern_memory()
    for op, width in (("LB", 1), ("LBU", 1), ("LH", 2), ("LHU", 2), ("LW", 4)):
        for off in range(0, 8, width):
            add(f"{op}-lane-{off}", [enc(op, 5, 1, imm=off)], mem, x1=DATA)
        add(f"{op}-negative-offset", [enc(op, 5, 1, imm=-width)], mem,
            x1=DATA + 8)
        add(f"{op}-rd-x0", [enc(op, 0, 1, imm=0)], mem, x1=DATA)
    add("LB-wraps-the-address-space", [enc("LB", 5, 1, imm=0x11)],
        {0x10: 0x93, **mem}, x1=0xFFFFFFFF)      # addr = 0x10 — MEM-LS-001's
    #                                              circular address space
    # Misaligned loads halt with 100 and write nothing — MEM-ALIGN-001. The
    # rd = x0 case is ISA-HINT-001's sharpest: the access still happens.
    for op, bad in (("LH", 1), ("LHU", 3), ("LW", 1), ("LW", 2), ("LW", 3)):
        add(f"{op}-misaligned-{bad}-halts", [enc(op, 5, 1, imm=bad)], mem,
            x1=DATA)
    add("LW-x0-misaligned-still-halts", [enc("LW", 0, 1, imm=2)], mem, x1=DATA)

    # -- stores: every lane, neighbours preserved, misalignment ---------------
    for op, width in (("SB", 1), ("SH", 2), ("SW", 4)):
        for off in range(0, 4, width):
            add(f"{op}-lane-{off}",
                [enc("SW", 0, 1, 2, imm=0),          # pre-fill the word under
                 enc("SW", 0, 1, 2, imm=4),          # test and its neighbour
                 enc(op, 0, 1, 3, imm=off),          # store under test
                 enc("LW", 5, 1, imm=0),             # lanes preserved?
                 enc("LW", 6, 1, imm=4)],            # neighbour untouched?
                x1=DATA, x2=0xA5A5A5A5, x3=0x80FF7E01)
        add(f"{op}-rs2-x0", [enc(op, 0, 1, 0, imm=0), enc("LW", 5, 1, imm=0)],
            _pattern_memory(), x1=DATA)
    for op, bad in (("SH", 1), ("SW", 2)):
        add(f"{op}-misaligned-{bad}-halts", [enc(op, 0, 1, 2, imm=bad)],
            _pattern_memory(), x1=DATA, x2=0xDEADBEEF)

    # -- branches: taken and not, the pairs signedness turns on ---------------
    for op in BRANCHES:
        for a, b in COMPARE_PAIRS:
            add(f"{op}-{a:08x}-vs-{b:08x}",
                [enc(op, 0, 1, 2, imm=8),            # skips the marker if taken
                 enc("ADDI", 5, 0, imm=1),           # marker: retired iff not
                 enc("ADDI", 6, 0, imm=2)], x1=a, x2=b)
        add(f"{op}-x0-vs-x0",
            [enc(op, 0, 0, 0, imm=8), enc("ADDI", 5, 0, imm=1),
             enc("ADDI", 6, 0, imm=2)])
    add("BEQ-backward",
        [enc("JAL", 0, imm=8),                       # 0: over the landing pad
         enc("ADDI", 5, 0, imm=1),                   # 4: the pad sets x5 = 1
         enc("BEQ", 0, 5, 0, imm=-4)],               # 8: backward to 4 once,
        x5=0)                                        #    not taken after
    # A taken target with bit 1 set halts with 110; the same offset not taken
    # retires — EXEC-BR-001's rule that only the taken target is checked.
    add("BEQ-taken-misaligned-halts", [enc("BEQ", 0, 0, 0, imm=6)])
    add("BNE-not-taken-misaligned-retires", [enc("BNE", 0, 0, 0, imm=6)])

    # -- jumps -----------------------------------------------------------------
    add("JAL-links-and-jumps",
        [enc("JAL", 5, imm=8), enc("ADDI", 6, 0, imm=1), enc("ADDI", 7, 0, imm=2)])
    add("JAL-rd-x0", [enc("JAL", 0, imm=8), enc("ADDI", 5, 0, imm=1),
                      enc("ADDI", 6, 0, imm=2)])
    add("JAL-taken-misaligned-halts", [enc("JAL", 5, imm=6)])
    add("JALR-links-and-jumps",
        [enc("JALR", 5, 1, imm=0), enc("ADDI", 6, 0, imm=1),
         enc("ADDI", 7, 0, imm=2)], x1=CODE + 8)
    add("JALR-clears-bit0-no-halt",                  # EXEC-BR-001: not a halt
        [enc("JALR", 5, 1, imm=1), enc("ADDI", 6, 0, imm=1),
         enc("ADDI", 7, 0, imm=2)], x1=CODE + 8)
    add("JALR-bit1-halts", [enc("JALR", 5, 1, imm=2)], x1=CODE + 8)
    add("JALR-x1-x1-is-well-defined",                # link before target
        [enc("JALR", 1, 1, imm=0), enc("ADDI", 6, 0, imm=1),
         enc("ADDI", 7, 0, imm=2)], x1=CODE + 8)
    add("JALR-rd-x0", [enc("JALR", 0, 1, imm=0), enc("ADDI", 6, 0, imm=1),
                       enc("ADDI", 7, 0, imm=2)], x1=CODE + 8)

    # -- FENCE: every flavour is the same no-operation — ENC-FENCE-001 --------
    for label, imm12, rs1, rd in (("plain", 0x0FF, 0, 0),
                                  ("tso", 0x833, 0, 0),
                                  ("pause", 0x010, 0, 0),
                                  ("reserved-fm", 0x4FF, 0, 0),
                                  ("reserved-regs", 0x0FF, 3, 4)):
        add(f"FENCE-{label}", [enc("FENCE", rd, rs1, imm=imm12)])

    # -- the halts themselves --------------------------------------------------
    programs.append(Program("ECALL-halts-010", [ECALL], _regs(rng), {}))
    programs.append(Program("EBREAK-halts-011", [enc("EBREAK")], _regs(rng), {}))
    for label, word in ILLEGAL_WORDS.items():
        programs.append(Program(f"illegal-{label}-halts-001", [word],
                                _regs(rng), {}))

    # -- x0 as the base or shifted source: VER-CONF-001's "x0 as source of every
    # instruction that can name it", which the floor table in VER-CORPUS-001
    # measured short on 2026-12-21. Appended here so every entry above keeps its
    # registers: the PRNG is drawn in program order.
    for op in I_SHIFT:
        add(f"{op}-rs1-x0", [enc(op, 5, 0, imm=3)])
    low = {0x10: 0x80, 0x11: 0xFF, 0x12: 0x7F, 0x13: 0x81}   # x0-relative, MEM-LS-001
    for op in LOADS:
        add(f"{op}-rs1-x0-absolute", [enc(op, 5, 0, imm=0x10)], low)
    for op in STORES:
        add(f"{op}-rs1-x0-absolute",
            [enc(op, 0, 0, 2, imm=0x20), enc("LW", 5, 0, imm=0x20)], x2=0x80FF7E01)
    add("JALR-rs1-x0-absolute",                      # target = imm, link = CODE + 4
        [enc("JALR", 5, 0, imm=0x40), enc("ADDI", 6, 0, imm=1)],
        {0x40 + j: (ECALL >> (8 * j)) & 0xFF for j in range(4)})

    names = [p.name for p in programs]
    assert len(names) == len(set(names)), "program names must stay unique"
    return programs


if __name__ == "__main__":
    progs = corpus()
    events = sum(len(expected(p)) for p in progs)
    print(f"{len(progs)} programs, {events} expected events, seed {SEED}")
