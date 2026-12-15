"""Every constant `rv32i_core.py` uses, quoted from the clause that owns it.

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test
(TODO #135), from `designs/rv32i/ndf/` alone; not emitted by that script.

A pyCircuit 6 source unit of its own: `rv32i_core.py` imports these names, so
`gen-rtl.sh` compiles this file first and the core reads the published
declarations. Capture admits only top-level `NAME = literal` constants, so the
opcode column is one name per row rather than a table, and nothing here is
computed.
"""

XLEN = 32           # ARCH-STATE-001: 32-bit registers and pc
NREGS = 32          # CORE-RF-001: x0..x31, x0 a forced zero

# PRM-RESET-001 — default 0x80000000 since D-0008 (0x00000000 before it), a
# synthesis-time constant, a multiple of 4.
# `pc`'s two low bits are not stored (CORE-PC-001), so the register holds the
# vector shifted right by two: RESET_PC_WORD = RESET_VECTOR >> 2.
RESET_VECTOR = 0x80000000
RESET_PC_WORD = 0x20000000

# EXEC-HALT-003 — the fault encoding, verbatim. 111 MUST NOT be driven.
FAULT_NONE = 0b000
FAULT_ILLEGAL = 0b001
FAULT_ECALL = 0b010
FAULT_EBREAK = 0b011
FAULT_LOAD_MISALIGNED = 0b100
FAULT_STORE_MISALIGNED = 0b101
FAULT_FETCH_MISALIGNED = 0b110

# ENC-MAP-001 — the opcode column.
OPC_LUI = 0b0110111
OPC_AUIPC = 0b0010111
OPC_JAL = 0b1101111
OPC_JALR = 0b1100111
OPC_BRANCH = 0b1100011
OPC_LOAD = 0b0000011
OPC_STORE = 0b0100011
OPC_OP_IMM = 0b0010011
OPC_OP = 0b0110011
OPC_MISC_MEM = 0b0001111
OPC_SYSTEM = 0b1110011

# ENC-MAP-001 — the two SYSTEM words this core decodes, matched whole.
WORD_ECALL = 0x00000073
WORD_EBREAK = 0x00100073
