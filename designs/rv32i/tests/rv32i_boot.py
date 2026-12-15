"""Turn a corpus program into something a core with ports only can be judged on.

A corpus `Program` (rv32i_corpus.py) states all 32 initial registers. A core has
no way to be handed them — CORE-RF-003 leaves the registers undefined after
reset, and ARCH-PORT-001 has no debug port — so the harness has the core load
them itself, and makes the results observable on the data port at the end:

    R          the program, with word 0 replaced by `JAL x0, BOOT`
    BOOT       x2 = R; x1 = word 0; SW x1, 0(x2)  restore the program's word 0
               LUI/ADDI x1..x31 = the stated regs  every register, in order
               JAL x0, R                           enter the program at the reset vector
    DUMP       SW x1..x31, DUMP_AT+4i(x0); ECALL   only when the program ends in ECALL:
                                                   that ECALL becomes `JAL x0, DUMP`

R is the reset vector (PRM-RESET-001, the model's `RESET_VECTOR`), and BOOT
and DUMP sit a fixed distance above it, inside one `JAL`'s reach. Word 0 is
restored through a base register because `R` is not reachable from `x0` by a
12-bit offset when it is not 0; x2 is loaded again with the program's own
value straight after.

The program itself runs at its own addresses, so `AUIPC`, `JAL` links and any
absolute target it builds mean what the corpus meant. The comparison does not
rest on that, though: the reference (rv32i_cycle.py) runs the SAME composite
image from reset, so the core and the reference execute the same instructions
whatever the composite does, and any port that differs in any cycle is a
finding about the core.
"""

from __future__ import annotations

import rv32i_model as arch
from rv32i_corpus import Program, enc

MASK32 = 0xFFFFFFFF
R = arch.RESET_VECTOR  # where the program and the core's first fetch are
BOOT = (R + 0x8000) & MASK32   # far from the code at R and the data at 0x100
DUMP = (R + 0x9000) & MASK32
DUMP_AT = -0x400       # x0-relative: 0xFFFFFC00.., clear of everything a program uses


def _li(rd: int, value: int) -> list:
    """LUI + ADDI materialising a 32-bit constant (ENC-IMM-001's split)."""
    value &= MASK32
    lo = value & 0xFFF
    if lo & 0x800:
        lo -= 0x1000
    hi = ((value - lo) & MASK32) >> 12
    return [enc("LUI", rd, imm=hi << 12), enc("ADDI", rd, rd, imm=lo)]


def _jal_x0(frm: int, to: int) -> int:
    off = (to - frm) & MASK32
    if off & 0x80000000:
        off -= 1 << 32
    return enc("JAL", 0, imm=off)


def _place(mem: dict, addr: int, words: list) -> None:
    for i, w in enumerate(words):
        for j in range(4):
            mem[(addr + 4 * i + j) & MASK32] = (w >> (8 * j)) & 0xFF


def composite(program: Program, *, dump: bool = True) -> dict:
    """The byte image the core boots: program, boot loader, register dump."""
    words = list(program.words)
    if dump:
        stream = arch.expected_stream(program.words, program.regs,
                                      memory=program.memory, max_steps=1000)
        last = stream[-1] if stream else None
        if isinstance(last, arch.Halt) and last.fault == arch.FAULT_ECALL \
                and 0 <= (last.pc - R) & MASK32 < 4 * len(words):
            words[((last.pc - R) & MASK32) // 4] = _jal_x0(last.pc, DUMP)
    mem = dict(program.memory)
    word0 = words[0]
    boot = _li(2, R) + _li(1, word0) + [enc("SW", 0, 2, 1, imm=0)]
    for r in range(1, 32):
        boot += _li(r, program.regs[r])
    boot.append(_jal_x0(BOOT + 4 * len(boot), R))
    _place(mem, R, [_jal_x0(R, BOOT)] + words[1:])
    _place(mem, BOOT, boot)
    if dump:
        dump_words = [enc("SW", 0, 0, r, imm=DUMP_AT + 4 * r) for r in range(1, 32)]
        dump_words.append(enc("ECALL"))
        _place(mem, DUMP, dump_words)
    return mem


BOOT_CYCLES = 1 + 5 + 62 + 1    # JAL to boot, word 0 (base, value, SW), 31 registers, JAL back
