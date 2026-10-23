"""Every constant `rv32i_core.py` uses, quoted from the clause that owns it.

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test
(TODO #135), from `designs/rv32i/ndf/` alone; not emitted by that script.
"""

from __future__ import annotations

XLEN = 32           # ARCH-STATE-001: 32-bit registers and pc
NREGS = 32          # CORE-RF-001: x0..x31, x0 a forced zero

# PRM-RESET-001 — default 0x00000000, a synthesis-time constant.
RESET_VECTOR = 0x00000000

# EXEC-HALT-003 — the fault encoding, verbatim. 111 MUST NOT be driven.
FAULT_NONE = 0b000
FAULT_ILLEGAL = 0b001
FAULT_ECALL = 0b010
FAULT_EBREAK = 0b011
FAULT_LOAD_MISALIGNED = 0b100
FAULT_STORE_MISALIGNED = 0b101
FAULT_FETCH_MISALIGNED = 0b110

# ENC-MAP-001 — the opcode column.
OPC = {
    "LUI": 0b0110111,
    "AUIPC": 0b0010111,
    "JAL": 0b1101111,
    "JALR": 0b1100111,
    "BRANCH": 0b1100011,
    "LOAD": 0b0000011,
    "STORE": 0b0100011,
    "OP-IMM": 0b0010011,
    "OP": 0b0110011,
    "MISC-MEM": 0b0001111,
    "SYSTEM": 0b1110011,
}
