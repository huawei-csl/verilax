"""Minimal RV32I core in Spire HDL — single-cycle, Harvard, no CSRs (ARCH-TOP-001).

The same core as `designs/rv32i/hw/rv32i_core.py`, written in a second HDL so
the two front ends can be compared on a control-heavy design (TODO #168h). It
is rv32i's Spire variant: `scripts/flow.sh --design rv32i --hdl spire` builds
it, and `hdl/scripts/gen-rtl.sh` emits it as `rv32i_core`. Structure for
structure it is `hw/`: the same decode, immediates, two AND-OR read ports on
the one-hot decode of the field, the one barrel shifter serving all three
shifts, the separate `pc + 4` adder, the same halt priority and the same data
port gating (TODO #161's cuts included). `hw/rv32i_core.py`'s docstring and
comments say why each is what it is; this file says only how Spire spells it.

State, as ARCH-TOP-001 lists it: `pc_q` (pc's word index, CORE-PC-001), the
halt flag and its cause, and `x1`..`x31` — 31 registers that reset leaves alone
(CORE-RF-003, EXEC-RESET-001, D-0006): Spire's `reset=False`, a clock-only
always block. `x0` has no cell (CORE-RF-002).

The reset is pyCircuit's, like for like (decided 2026-12-16): synchronous,
active high, named `rst` — `rtl-spire.reset: sync` in `../design.yaml`. What
EXEC-RESET-001 asks of the ports while it is asserted (a NOP read, no data
access, `halt_o`/`fault_o` at 0/000) is `rtl.in-reset`, which this source
cannot apply because it cannot read the reset Spire attaches;
`hdl/scripts/spire_export.py` applies it in a wrapper around this module, as
`pyc_export.py` does around pyCircuit's.

Spelling, against `hw/`: Spire's `cat` takes its parts LOW first (pyCircuit's
`ac.concat` takes them high first); `x[a:b]` is bits a..b-1 in both; `+` and
`-` widen by one bit, so every sum is cut back to 32; `mux(s, a, b)` is
`a if s else b`.
"""

from __future__ import annotations

import sys
from pathlib import Path

from spire import Bool, Component, IORecord, Input, Output, UInt
from spire.expr import Const, Register, cat, mux

# The constants are hw/'s, read from the one file that quotes them from their
# clauses: plain Python, so Spire's interpreter imports it as well.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hw"))
from rv32i_params import (  # noqa: E402
    FAULT_EBREAK,
    FAULT_ECALL,
    FAULT_FETCH_MISALIGNED,
    FAULT_ILLEGAL,
    FAULT_LOAD_MISALIGNED,
    FAULT_STORE_MISALIGNED,
    OPC_AUIPC,
    OPC_BRANCH,
    OPC_JAL,
    OPC_JALR,
    OPC_LOAD,
    OPC_LUI,
    OPC_MISC_MEM,
    OPC_OP,
    OPC_OP_IMM,
    OPC_STORE,
    RESET_PC_WORD,
    WORD_EBREAK,
    WORD_ECALL,
)

NREGS = 31          # x1..x31 (CORE-RF-001); x0 has no cell


def k(value, width):
    return Const(value, UInt(width))


def ones(width):
    return k((1 << width) - 1, width)


def zeros(width):
    return k(0, width)


def add32(a, b):
    return (a + b)[0:32]


def sub32(a, b):
    return (a - b)[0:32]


# ── immediates, ENC-IMM-001 — wiring plus sign extension ────────────────────

def sext(v, width):
    """`v` sign-extended to 32 bits."""
    return cat(v, mux(v[width - 1], ones(32 - width), zeros(32 - width)))


def imm_b_of(ins):
    return sext(cat(zeros(1), ins[8:12], ins[25:31], ins[7], ins[31]), 13)


def imm_u_of(ins):
    return cat(zeros(12), ins[12:32])


def imm_j_of(ins):
    return sext(cat(zeros(1), ins[21:31], ins[20], ins[12:20], ins[31]), 21)


def word_address(word):
    """A word index with its two zero low bits (CORE-PC-001, MEM-DPORT-001)."""
    return cat(zeros(2), word)


def clear_bit0(v):
    return cat(zeros(1), v[1:32])


# ── ALU, CORE-ALU-001 / CORE-SHIFT-001 ──────────────────────────────────────

def lt_signed(a, b):
    """Signed a < b: the sign bits decide when they differ."""
    return mux(a[31] ^ b[31], a[31], a < b)


def flag32(flag):
    return cat(flag, zeros(31))


def shift_right(x, shamt, fill):
    """CORE-SHIFT-001: five multiplexer stages, one per bit of the shift amount."""
    s = x
    for i in range(5):
        n = 1 << i
        f = mux(fill, ones(n), zeros(n))
        s = mux(shamt[i], cat(s[n:32], f), s)
    return s


def reverse(x):
    """Bit reversal — wiring. SLL is SRL of the reversed operand, reversed back."""
    return cat(*[x[31 - i] for i in range(32)])


def alu_select(f3, add_sub, shift_res, slt_res, sltu_res, a, b):
    """The result by funct3 (CORE-ALU-001)."""
    res = a & b                                             # 111 AND/ANDI
    for code, value in ((6, a | b), (5, shift_res), (4, a ^ b), (3, sltu_res),
                        (2, slt_res), (1, shift_res), (0, add_sub)):
        res = mux(f3 == code, value, res)
    return res


# ── branches, EXEC-BR-001 ───────────────────────────────────────────────────

def branch_cond(f3, a, b):
    """BEQ/BLT/BLTU by f3[2:1]; f3[0] inverts: BNE BGE BGEU."""
    eq = a == b
    ltu = a < b
    lt = lt_signed(a, b)
    hit = mux(f3[2], mux(f3[1], ltu, lt), eq)
    return hit ^ f3[0]


# ── loads and stores, MEM-LS-002 ────────────────────────────────────────────

def store_be(size, lane):
    """The lanes a store of `size` at `lane` writes."""
    byte = mux(lane[1], mux(lane[0], k(8, 4), k(4, 4)), mux(lane[0], k(2, 4), k(1, 4)))
    half = mux(lane[1], k(12, 4), k(3, 4))
    return mux(size == 0, byte, mux(size == 1, half, k(15, 4)))


def store_data(size, v):
    """rs2's low bytes replicated into every lane; `be` picks the ones written."""
    return mux(size == 0, cat(v[0:8], v[0:8], v[0:8], v[0:8]),
               mux(size == 1, cat(v[0:16], v[0:16]), v))


def load_value(size, lane, unsigned_ld, word):
    """MEM-LS-002: the addressed lanes of the loaded word, extended."""
    half = mux(lane[1], word[16:32], word[0:16])
    byte = mux(lane[1], mux(lane[0], word[24:32], word[16:24]),
               mux(lane[0], word[8:16], word[0:8]))
    hval = mux(unsigned_ld, cat(half, zeros(16)), sext(half, 16))
    bval = mux(unsigned_ld, cat(byte, zeros(24)), sext(byte, 8))
    return mux(size == 1, hval, mux(size == 0, bval, word))


# ── register read, CORE-RF-002 ──────────────────────────────────────────────

def read_port(regs, rs):
    """An AND-OR multiplexer on the one-hot decode of the field: `xN` is
    selected by `rs == N`; rs = 0 selects nothing, which is x0's zero."""
    value = zeros(32)
    for i, reg in enumerate(regs):
        value = value | mux(rs == i + 1, reg, zeros(32))
    return value


# ── halt cause, EXEC-HALT-003 ───────────────────────────────────────────────

def halt_cause(illegal, ecall, ebreak, load_mis, store_mis):
    """One cause, by priority: illegal, ECALL, EBREAK, load misaligned, store
    misaligned, and fetch misaligned when none of the others holds."""
    cause = k(FAULT_FETCH_MISALIGNED, 3)
    for cond, code in ((store_mis, FAULT_STORE_MISALIGNED), (load_mis, FAULT_LOAD_MISALIGNED),
                       (ebreak, FAULT_EBREAK), (ecall, FAULT_ECALL), (illegal, FAULT_ILLEGAL)):
        cause = mux(cond, k(code, 3), cause)
    return cause


class Rv32iCore(Component):
    def __init__(self):
        self.io = IORecord(
            imem_rdata_i=Input(UInt(32)),
            dmem_rdata_i=Input(UInt(32)),
            imem_addr_o=Output(UInt(32)),
            dmem_addr_o=Output(UInt(32)),
            dmem_wdata_o=Output(UInt(32)),
            dmem_be_o=Output(UInt(4)),
            dmem_we_o=Output(Bool()),
            dmem_req_o=Output(Bool()),
            halt_o=Output(Bool()),
            fault_o=Output(UInt(3)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io

        # ── state, ARCH-TOP-001 ─────────────────────────────────────────────
        pc_q = Register(UInt(30), init=RESET_PC_WORD, name="pc_q")       # PRM-RESET-001
        halt_q = Register(Bool(), init=0, name="halt_q")                 # EXEC-HALT-002
        fault_q = Register(UInt(3), init=0, name="fault_q")              # EXEC-HALT-003
        regs = [Register(UInt(32), name=f"x{i + 1}", reset=False)       # CORE-RF-003
                for i in range(NREGS)]

        pc = word_address(pc_q)
        ins = io.imem_rdata_i

        # ── decode, EXEC-DEC-001 / ENC-FMT-001 ──────────────────────────────
        opcode = ins[0:7]
        rd = ins[7:12]
        f3 = ins[12:15]
        rs1 = ins[15:20]
        rs2 = ins[20:25]
        f7 = ins[25:32]
        bit30 = ins[30]

        op_lui = opcode == OPC_LUI
        op_auipc = opcode == OPC_AUIPC
        op_jal = opcode == OPC_JAL
        op_jalr = (opcode == OPC_JALR) & (f3 == 0)
        op_branch = (opcode == OPC_BRANCH) & (f3 != 2) & (f3 != 3)
        op_load = (opcode == OPC_LOAD) & (f3 != 3) & (f3 != 6) & (f3 != 7)
        op_store = (opcode == OPC_STORE) & ((f3 == 0) | (f3 == 1) | (f3 == 2))
        f7_zero = f7 == 0
        f7_alt = f7 == 0b0100000
        op_imm = (opcode == OPC_OP_IMM) & (
            ((f3 != 1) & (f3 != 5))
            | ((f3 == 1) & f7_zero)
            | ((f3 == 5) & (f7_zero | f7_alt)))
        op_reg = (opcode == OPC_OP) & (f7_zero | (f7_alt & ((f3 == 0) | (f3 == 5))))
        op_fence = (opcode == OPC_MISC_MEM) & (f3 == 0)                  # ENC-FENCE-001
        op_ecall = ins == WORD_ECALL
        op_ebreak = ins == WORD_EBREAK
        legal = (op_lui | op_auipc | op_jal | op_jalr | op_branch | op_load
                 | op_store | op_imm | op_reg | op_fence | op_ecall | op_ebreak)

        # ── immediates, ENC-IMM-001 ─────────────────────────────────────────
        imm_i = sext(ins[20:32], 12)
        imm_s = sext(cat(ins[7:12], ins[25:32]), 12)
        imm_b = imm_b_of(ins)
        imm_u = imm_u_of(ins)
        imm_j = imm_j_of(ins)

        # ── register read, CORE-RF-002 ──────────────────────────────────────
        rv1 = read_port(regs, rs1)
        rv2 = read_port(regs, rs2)

        # ── ALU, CORE-ALU-001 ───────────────────────────────────────────────
        opb = mux(op_reg, rv2, imm_i)
        is_sub = op_reg & (f3 == 0) & bit30
        add_sub = mux(is_sub, sub32(rv1, opb), add32(rv1, opb))
        slt_res = flag32(lt_signed(rv1, opb))
        sltu_res = flag32(rv1 < opb)
        shamt = opb[0:5]
        is_sra = (f3 == 5) & bit30
        is_sll = f3 == 1
        sh_in = mux(is_sll, reverse(rv1), rv1)
        sh_fill = is_sra & rv1[31]
        sh_out = shift_right(sh_in, shamt, sh_fill)
        shift_res = mux(is_sll, reverse(sh_out), sh_out)
        alu_res = alu_select(f3, add_sub, shift_res, slt_res, sltu_res, rv1, opb)

        # ── branches and jumps, EXEC-BR-001 ─────────────────────────────────
        pc4 = add32(pc, k(4, 32))                                        # CORE-PC-002
        pc_off = mux(op_jal, imm_j, mux(op_auipc, imm_u, imm_b))
        pc_imm = add32(pc, pc_off)
        agu = add32(rv1, mux(op_store, imm_s, imm_i))
        cond = branch_cond(f3, rv1, rv2)
        taken = op_jal | op_jalr | (op_branch & cond)
        jalr_t = clear_bit0(agu)
        target = mux(op_jalr, jalr_t, pc_imm)
        target1 = mux(op_jalr, agu[1], pc_off[1])
        link_mis = (op_jal | op_jalr) & target1
        fetch_mis = taken & target1

        # ── loads and stores, MEM-LS-001/002, MEM-ALIGN-001 ─────────────────
        size = f3[0:2]
        lane = agu[0:2]
        is_half = size == 1
        is_word = size == 2
        mis = (is_half & lane[0]) | (is_word & (lane != 0))
        load_mis = op_load & mis
        store_mis = op_store & mis

        # ── halt, EXEC-HALT-001/002/003 ─────────────────────────────────────
        illegal = ~legal
        halt_cond = illegal | op_ecall | op_ebreak | load_mis | store_mis | fetch_mis
        cause = halt_cause(illegal, op_ecall, op_ebreak, load_mis, store_mis)
        running = ~halt_q
        commit = running & ~halt_cond                                    # EXEC-HALT-002

        # Data port, MEM-DPORT-001.
        load_ok = running & op_load & ~load_mis
        store = running & op_store & ~store_mis
        access = load_ok | store
        be = mux(store, store_be(size, lane), zeros(4))
        wdata = store_data(size, rv2)
        daddr = word_address(agu[2:32])

        load_val = load_value(size, lane, f3[2], io.dmem_rdata_i)

        # ── write-back ──────────────────────────────────────────────────────
        link = op_jal | op_jalr
        wb = mux(op_lui, imm_u, mux(op_auipc, pc_imm, mux(link, pc4,
                 mux(op_load, load_val, alu_res))))
        writes_rd = op_lui | op_auipc | link | op_load | op_imm | op_reg
        rf_we = running & writes_rd & ~load_mis & ~link_mis & (rd != 0)

        pc_next = mux(taken, target, pc4)
        set_halt = running & halt_cond

        # ── the edge that ends the cycle ────────────────────────────────────
        # A register write is the edge's, so a read in the same cycle sees the
        # old value (CORE-RF-001: read-before-write, no bypass).
        for i, reg in enumerate(regs):
            reg <<= mux(rf_we & (rd == i + 1), wb, reg)
        pc_q <<= mux(commit, pc_next[2:32], pc_q)                        # halted: pc holds
        halt_q <<= mux(set_halt, Const(1, Bool()), halt_q)
        fault_q <<= mux(set_halt, cause, fault_q)

        io.imem_addr_o <<= pc
        io.dmem_addr_o <<= daddr
        io.dmem_wdata_o <<= wdata
        io.dmem_be_o <<= be
        io.dmem_we_o <<= store
        io.dmem_req_o <<= access
        io.halt_o <<= halt_q
        io.fault_o <<= fault_q
