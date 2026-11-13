"""Minimal RV32I core — single-cycle, Harvard, no CSRs (ARCH-TOP-001).

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test
(TODO #135), from `designs/rv32i/ndf/` alone; not emitted by that script, and
ported to pyCircuit 6's source language by hand. Committed source, read and
reviewed as if a person had typed it. Every structure below names the clause it
implements.

One instruction per clock (EXEC-CPI-001), as one settling combinational chain
(EXEC-CPI-002):

    pc -> imem_addr_o -> imem_rdata_i -> decode + immediates (EXEC-DEC-001,
    ENC-IMM-001) -> register read (CORE-RF-002) -> ALU / address adder
    (CORE-ALU-001, CORE-SHIFT-001) -> dmem_* -> dmem_rdata_i -> load extract
    (MEM-LS-002) -> write-back, captured by the edge that ends the cycle.

The sequential state is exactly ARCH-TOP-001's: `pc`, the 31 registers
`x1`..`x31`, and the halt flag (with its EXEC-HALT-003 cause beside it, which
is the flag's payload, not a pipeline register). There is no pipeline register,
queue, buffer or bypass anywhere.

What pyCircuit 6 decides rather than this file, recorded in
`designs/rv32i/ndf/open/Q-009.md`:

* the clock and reset are the compiler's, not the source's: every stateful
  Module gets generated `pyc_clk` / `pyc_rst` ports (active-high,
  synchronous), which `hdl/scripts/gen-rtl.sh`'s wrapper names `clk` / `rst`,
  where ARCH-PORT-001 names `clk_i` / `rst_ni` (active-low, asynchronous
  assertion). `pc`, the halt flag and its cause take their reset values at
  the first rising edge with `rst` high.
* the source cannot read the reset. `pyc_rst` is a reserved name ("reserved
  physical domain port name 'pyc_rst'") and there is no expression for it, so
  what EXEC-RESET-001 asks of the ports while reset is asserted, before its
  first edge, is done outside this file: `rtl.in-reset` in design.yaml has the
  generated wrapper feed the core a NOP on `imem_rdata_i` (no register write,
  no data access, no halt) and hold `halt_o` / `fault_o` at 0 / 000 while
  `rst` is high (hdl/scripts/pyc_export.py, TODO #159a).
* every Module-scope state variable and every Table entry is a DFF/DFFE with
  a reset to its initializer, and an initializer must be a compile-time value —
  there is no state that reset leaves alone. The register file must NOT be
  cleared by reset (CORE-RF-003, EXEC-RESET-001, D-0006). The one primitive
  whose contents reset retains, `ac.byte_mem`, is refused by the physical RTL
  export `gen-rtl.sh` uses ("physical RTL supports only DFF/DFFE storage
  primitives"; its access Rules already fail with "physical RTL requires
  managed execution for non-guard controls"), and it has one read port where
  CORE-RF-001 asks for two. So the register file is a Table,
  `regs: ac.table[31, ac.u32]` — 31 flip-flop words, `xN` at entry N-1, `x0`
  no cell at all (CORE-RF-002), two combinational indexed reads and one
  write at the edge: the organisation the earlier list of 31 registers had.
  It is declared without an initializer, which is how pyCircuit 6 (this
  repository's pin) spells a register with no reset: reset leaves every word
  as it was (CORE-RF-003), in the RTL and the netlist alike.
"""

# ruff: noqa: F823 -- the Rules below update Module-owned state.
import pycircuit as ac

from rv32i_params import (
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


@ac.struct
class CorePorts:
    """ARCH-PORT-001's outputs, field for field; the wrapper names each port
    after its field."""

    imem_addr_o: ac.u32
    dmem_addr_o: ac.u32
    dmem_wdata_o: ac.u32
    dmem_be_o: ac.u4
    dmem_we_o: ac.u1
    dmem_req_o: ac.u1
    halt_o: ac.u1
    fault_o: ac.u3


# ── immediates, ENC-IMM-001 — wiring plus sign extension ────────────────────

def sext12(v: ac.bits[12]) -> ac.u32:
    high: ac.bits[20] = 1048575 if v[11:12] else 0
    return ac.concat(high, v)


def sext13(v: ac.bits[13]) -> ac.u32:
    high: ac.bits[19] = 524287 if v[12:13] else 0
    return ac.concat(high, v)


def sext21(v: ac.bits[21]) -> ac.u32:
    high: ac.bits[11] = 2047 if v[20:21] else 0
    return ac.concat(high, v)


def sext8(v: ac.u8) -> ac.u32:
    high: ac.bits[24] = 16777215 if v[7:8] else 0
    return ac.concat(high, v)


def sext16(v: ac.u16) -> ac.u32:
    high: ac.u16 = 65535 if v[15:16] else 0
    return ac.concat(high, v)


def imm_b_of(ins: ac.u32) -> ac.u32:
    zero: ac.bits[1] = 0
    return sext13(ac.concat(ins[31:32], ins[7:8], ins[25:31], ins[8:12], zero))


def imm_u_of(ins: ac.u32) -> ac.u32:
    zero: ac.bits[12] = 0
    return ac.concat(ins[12:32], zero)


def imm_j_of(ins: ac.u32) -> ac.u32:
    zero: ac.bits[1] = 0
    return sext21(ac.concat(ins[31:32], ins[12:20], ins[20:21], ins[21:31], zero))


def word_address(word: ac.bits[30]) -> ac.u32:
    """A word index with its two zero low bits: `pc` (CORE-PC-001) and the
    data port's word address (MEM-DPORT-001)."""
    zero: ac.bits[2] = 0
    return ac.concat(word, zero)


def clear_bit0(v: ac.u32) -> ac.u32:
    zero: ac.bits[1] = 0
    return ac.concat(v[1:32], zero)


# ── ALU, CORE-ALU-001 / CORE-SHIFT-001 ──────────────────────────────────────

def lt_signed(a: ac.u32, b: ac.u32) -> ac.u1:
    """Signed a < b: the sign bits decide when they differ, the unsigned
    comparison of the words when they agree."""
    lt: ac.u1 = 1 if a < b else 0
    if a[31:32] != b[31:32]:
        lt = a[31:32]
    return lt


def flag32(flag: ac.u1) -> ac.u32:
    """A comparison's 0 or 1 in bit 0 (CORE-ALU-001's set-less-than)."""
    word: ac.u32 = flag
    return word


def shift_right(x: ac.u32, shamt: ac.u5, fill: ac.u1) -> ac.u32:
    """CORE-SHIFT-001: a barrel shifter, five multiplexer stages, one per bit of
    the shift amount; `fill` is 0 for SRL and `x[31]` for SRA."""
    f1: ac.bits[1] = 1 if fill else 0
    f2: ac.bits[2] = 3 if fill else 0
    f4: ac.bits[4] = 15 if fill else 0
    f8: ac.u8 = 255 if fill else 0
    f16: ac.u16 = 65535 if fill else 0
    s1 = ac.concat(f1, x[1:32]) if shamt[0:1] else x
    s2 = ac.concat(f2, s1[2:32]) if shamt[1:2] else s1
    s4 = ac.concat(f4, s2[4:32]) if shamt[2:3] else s2
    s8 = ac.concat(f8, s4[8:32]) if shamt[3:4] else s4
    s16 = ac.concat(f16, s8[16:32]) if shamt[4:5] else s8
    return s16


def reverse(x: ac.u32) -> ac.u32:
    """Bit reversal — wiring, no logic. SLL is SRL of the reversed operand,
    reversed back, so the one barrel shifter serves all three shifts."""
    return ac.concat(
        x[0:1], x[1:2], x[2:3], x[3:4], x[4:5], x[5:6], x[6:7], x[7:8],
        x[8:9], x[9:10], x[10:11], x[11:12], x[12:13], x[13:14], x[14:15], x[15:16],
        x[16:17], x[17:18], x[18:19], x[19:20], x[20:21], x[21:22], x[22:23], x[23:24],
        x[24:25], x[25:26], x[26:27], x[27:28], x[28:29], x[29:30], x[30:31], x[31:32])


def alu_select(f3: ac.u3, add_sub: ac.u32, shift_res: ac.u32, slt_res: ac.u32,
               sltu_res: ac.u32, a: ac.u32, b: ac.u32) -> ac.u32:
    """The result by funct3 (CORE-ALU-001)."""
    res: ac.u32 = a & b                   # 111 AND/ANDI
    match f3:
        case 0:
            res = add_sub                 # 000 ADD/SUB/ADDI
        case 1:
            res = shift_res               # 001 SLL/SLLI
        case 2:
            res = slt_res                 # 010 SLT/SLTI
        case 3:
            res = sltu_res                # 011 SLTU/SLTIU
        case 4:
            res = a ^ b                   # 100 XOR/XORI
        case 5:
            res = shift_res               # 101 SRL/SRA/SRLI/SRAI
        case 6:
            res = a | b                   # 110 OR/ORI
        case _:
            pass
    return res


# ── branches, EXEC-BR-001 ───────────────────────────────────────────────────

def branch_cond(f3: ac.u3, a: ac.u32, b: ac.u32) -> ac.u1:
    """BEQ/BLT/BLTU by f3[2:1]; f3[0] inverts: BNE BGE BGEU."""
    eq: ac.u1 = 1 if a == b else 0
    ltu: ac.u1 = 1 if a < b else 0
    lt = lt_signed(a, b)
    hit = (ltu if f3[1:2] else lt) if f3[2:3] else eq
    return hit ^ f3[0:1]


# ── loads and stores, MEM-LS-002 ────────────────────────────────────────────

def store_be(size: ac.bits[2], lane: ac.bits[2]) -> ac.u4:
    """The lanes a store of `size` at `lane` writes."""
    be: ac.u4 = 15                                         # word
    if size == 1:
        be = 12 if lane[1:2] else 3                        # half
    elif size == 0:
        if lane[1:2]:
            be = 8 if lane[0:1] else 4
        else:
            be = 2 if lane[0:1] else 1
    return be


def store_data(size: ac.bits[2], v: ac.u32) -> ac.u32:
    """rs2's low bytes replicated into every lane; `be` picks the ones written."""
    data = v
    if size == 1:
        data = ac.concat(v[0:16], v[0:16])
    elif size == 0:
        data = ac.concat(v[0:8], v[0:8], v[0:8], v[0:8])
    return data


def load_value(size: ac.bits[2], lane: ac.bits[2], unsigned_ld: ac.u1,
               word: ac.u32) -> ac.u32:
    """MEM-LS-002: the addressed lanes of the loaded word, extended."""
    half = word[16:32] if lane[1:2] else word[0:16]
    byte = (word[24:32] if lane[0:1] else word[16:24]) if lane[1:2] \
        else (word[8:16] if lane[0:1] else word[0:8])
    value = word
    if size == 1:
        zhalf: ac.u32 = half
        value = zhalf if unsigned_ld else sext16(half)
    elif size == 0:
        zbyte: ac.u32 = byte
        value = zbyte if unsigned_ld else sext8(byte)
    return value


# ── register read, CORE-RF-002 ──────────────────────────────────────────

def read_port(regs: ac.table[31, ac.u32], rs: ac.bits[5]) -> ac.u32:
    """One read port: an AND-OR multiplexer on the one-hot decode of the field.
    `xN` is entry N-1 and is selected by `rs == N`; rs = 0 selects nothing,
    which is x0's zero."""
    value: ac.u32 = 0
    for k in range(31):
        value = value | (regs[k] if rs == k + 1 else 0)
    return value


# ── halt cause, EXEC-HALT-003 ───────────────────────────────────────────────

def halt_cause(illegal: ac.u1, ecall: ac.u1, ebreak: ac.u1, load_mis: ac.u1,
               store_mis: ac.u1) -> ac.u3:
    """One cause, by priority: illegal, ECALL, EBREAK, load misaligned, store
    misaligned, and fetch misaligned when none of the others holds."""
    cause: ac.u3 = FAULT_FETCH_MISALIGNED
    if illegal:
        cause = FAULT_ILLEGAL
    elif ecall:
        cause = FAULT_ECALL
    elif ebreak:
        cause = FAULT_EBREAK
    elif load_mis:
        cause = FAULT_LOAD_MISALIGNED
    elif store_mis:
        cause = FAULT_STORE_MISALIGNED
    return cause


@ac.module
def Rv32iCore(imem_rdata_i: ac.u32, dmem_rdata_i: ac.u32) -> CorePorts:
    # ── state, ARCH-TOP-001 ─────────────────────────────────────────────
    # pc's two low bits are always zero (CORE-PC-001), so only [31:2] is stored.
    pc_q: ac.bits[30] = RESET_PC_WORD                      # PRM-RESET-001
    halt_q: ac.u1 = 0                                      # EXEC-HALT-002
    fault_q: ac.u3 = 0                                     # EXEC-HALT-003, FAULT_NONE
    # The register file, CORE-RF-001: x1..x31 as entry 0..30; x0 has no cell.
    regs: ac.table[31, ac.u32]          # no initializer: no reset (CORE-RF-003)

    pc = word_address(pc_q)
    ins = imem_rdata_i

    # ── decode, EXEC-DEC-001 / ENC-FMT-001 ──────────────────────────────
    opcode = ins[0:7]
    rd = ins[7:12]
    f3 = ins[12:15]
    rs1 = ins[15:20]
    rs2 = ins[20:25]
    f7 = ins[25:32]
    bit30 = ins[30:31]

    op_lui = opcode == OPC_LUI
    op_auipc = opcode == OPC_AUIPC
    op_jal = opcode == OPC_JAL
    op_jalr = opcode == OPC_JALR and f3 == 0
    op_branch = opcode == OPC_BRANCH and f3 != 2 and f3 != 3
    op_load = opcode == OPC_LOAD and f3 != 3 and f3 != 6 and f3 != 7
    op_store = opcode == OPC_STORE and (f3 == 0 or f3 == 1 or f3 == 2)
    f7_zero = f7 == 0
    f7_alt = f7 == 0b0100000
    # OP-IMM: the shift-immediates check imm[11:5] exactly (ENC-MAP-001).
    op_imm = opcode == OPC_OP_IMM and (
        (f3 != 1 and f3 != 5)
        or (f3 == 1 and f7_zero)
        or (f3 == 5 and (f7_zero or f7_alt)))
    # OP: funct7 0000000 everywhere, 0100000 only for SUB and SRA; 0000001 (M)
    # and everything else is illegal (EXEC-ILL-001).
    op_reg = opcode == OPC_OP and (f7_zero or (f7_alt and (f3 == 0 or f3 == 5)))
    op_fence = opcode == OPC_MISC_MEM and f3 == 0                     # ENC-FENCE-001
    op_ecall = ins == WORD_ECALL                                      # whole word
    op_ebreak = ins == WORD_EBREAK
    legal = (op_lui or op_auipc or op_jal or op_jalr or op_branch or op_load
             or op_store or op_imm or op_reg or op_fence or op_ecall or op_ebreak)

    # ── immediates, ENC-IMM-001 ─────────────────────────────────────────
    imm_i = sext12(ins[20:32])
    imm_s = sext12(ac.concat(ins[25:32], ins[7:12]))
    imm_b = imm_b_of(ins)
    imm_u = imm_u_of(ins)
    imm_j = imm_j_of(ins)

    # ── register read, CORE-RF-002 ──────────────────────────────────────
    # Two combinational read ports on the committed entries. x0's zero is
    # forced in the read decode, not stored; `xN` is entry N-1. Each port is
    # an AND-OR multiplexer on the one-hot decode of the field itself: entry k
    # is selected by `rs == k + 1`, a constant compare, so no `rs - 1`
    # decrement sits between imem_rdata_i and the read (TODO #161), and the
    # field 0 selects nothing, which is x0's zero.
    rv1 = read_port(regs, rs1)
    rv2 = read_port(regs, rs2)

    # ── ALU, CORE-ALU-001 ───────────────────────────────────────────────
    opb = rv2 if op_reg else imm_i
    is_sub = op_reg and f3 == 0 and bit30
    add_sub = rv1 - opb if is_sub else rv1 + opb
    slt_res = flag32(lt_signed(rv1, opb))
    sltu_res = flag32(rv1 < opb)
    shamt = opb[0:5]
    is_sra = f3 == 5 and bit30
    is_sll = f3 == 1
    sh_in = reverse(rv1) if is_sll else rv1
    sh_fill = rv1[31:32] if is_sra else 0
    sh_out = shift_right(sh_in, shamt, sh_fill)
    shift_res = reverse(sh_out) if is_sll else sh_out
    alu_res = alu_select(f3, add_sub, shift_res, slt_res, sltu_res, rv1, opb)

    # ── branches and jumps, EXEC-BR-001 ─────────────────────────────────
    pc4 = pc + 4                                               # CORE-PC-002: own adder
    pc_off = imm_j if op_jal else (imm_u if op_auipc else imm_b)
    pc_imm = pc + pc_off                                       # JAL, branches, AUIPC
    agu = rv1 + (imm_s if op_store else imm_i)                 # loads, stores, JALR
    cond = branch_cond(f3, rv1, rv2)
    taken = op_jal or op_jalr or (op_branch and cond)
    jalr_t = clear_bit0(agu)                                   # (rs1 + imm) & ~1
    target = jalr_t if op_jalr else pc_imm
    # Only bit 1 of the target can be at fault, and it needs no full adder:
    # pc's two low bits are zero and every offset's bit 0 is, so pc_imm[1] is
    # the offset's bit 1 and jalr_t[1] is agu[1], a two-bit sum (TODO #161).
    target1 = agu[1:2] if op_jalr else pc_off[1:2]
    link_mis = (op_jal or op_jalr) and target1                 # a jump's own misalignment
    fetch_mis = taken and target1

    # ── loads and stores, MEM-LS-001/002, MEM-ALIGN-001 ─────────────────
    size = f3[0:2]                                             # 00 byte, 01 half, 10 word
    lane = agu[0:2]
    is_half = size == 1
    is_word = size == 2
    mis = (is_half and lane[0:1]) or (is_word and lane != 0)
    load_mis = op_load and mis
    store_mis = op_store and mis

    # ── halt, EXEC-HALT-001/002/003 ─────────────────────────────────────
    illegal = not legal
    halt_cond = illegal or op_ecall or op_ebreak or load_mis or store_mis or fetch_mis
    cause = halt_cause(illegal, op_ecall, op_ebreak, load_mis, store_mis)
    running = not halt_q
    commit = running and not halt_cond                         # EXEC-HALT-002

    # Data port, MEM-DPORT-001: one access, only in a cycle that retires it.
    # A load or store can raise only its own misalignment of the six halt
    # conditions (it is legal, not ECALL/EBREAK, and not a jump or branch), so
    # `commit and op_load` is `running and op_load and not load_mis`. Written
    # that way the branch comparator and the target adder stay off the
    # port's path (TODO #161).
    load_ok = running and op_load and not load_mis
    store = running and op_store and not store_mis
    access = load_ok or store
    be = store_be(size, lane) if store else 0                  # 0000 whenever we = 0
    wdata = store_data(size, rv2)
    daddr = word_address(agu[2:32])                            # word address

    # Load extract and extend, MEM-LS-002.
    load_val = load_value(size, lane, f3[2:3], dmem_rdata_i)   # f3[2]: LBU, LHU

    # ── write-back ──────────────────────────────────────────────────────
    link = op_jal or op_jalr
    wb = imm_u if op_lui else (
        pc_imm if op_auipc else (
            pc4 if link else (
                load_val if op_load else alu_res)))
    writes_rd = op_lui or op_auipc or link or op_load or op_imm or op_reg
    # `commit and writes_rd`: of the halt conditions only load_mis and a
    # jump's own misalignment can hold for an instruction that writes rd (see
    # the data port above, TODO #161).
    rf_we = running and writes_rd and not load_mis and not link_mis and rd != 0
    below_rd = rd - 1

    pc_next = target if taken else pc4
    set_halt = running and halt_cond

    # ── the edge that ends the cycle ────────────────────────────────────
    # Every next-state value is computed above; the Rules read committed state
    # and their updates take effect together at the edge. A register write is
    # the edge's, so a read in the same cycle sees the old value (CORE-RF-001's
    # read-before-write, with no bypass). `xN` is entry N-1; rd = 0 never
    # writes, so the index's x0 arm is never used. The write keeps the
    # decremented index: rd is a field of imem_rdata_i and settles long before
    # wb, and a Rule loop over the 31 entries lowers to 31 chained whole-Table
    # updates, which yosys cannot digest (TODO #161).
    @ac.rule
    def write_back() -> None:
        if rf_we:
            regs[below_rd if below_rd < 31 else 0] = wb

    @ac.rule
    def advance() -> None:
        if commit:
            pc_q = pc_next[2:32]                               # halted: pc holds
        if set_halt:
            halt_q = 1
            fault_q = cause

    return CorePorts(
        imem_addr_o=pc,
        dmem_addr_o=daddr,
        dmem_wdata_o=wdata,
        dmem_be_o=be,
        dmem_we_o=1 if store else 0,
        dmem_req_o=1 if access else 0,
        halt_o=halt_q,
        fault_o=fault_q,
    )
