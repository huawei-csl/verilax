"""Minimal RV32I core — single-cycle, Harvard, no CSRs (ARCH-TOP-001).

Written by an agent against `scripts/ndf2rtl.py`'s five-gate acceptance test
(TODO #135), from `designs/rv32i/ndf/` alone; not emitted by that script.
Committed source, read and reviewed as if a person had typed it. Every
structure below names the clause it implements.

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

Two things the pinned pyCircuit decides rather than this file, recorded in
`designs/rv32i/ndf/open/Q-009.md`:

* the clock and reset ports are the domain's `clk` / `rst` — active-high and
  synchronous — where ARCH-PORT-001 names `clk_i` / `rst_ni` (active-low,
  asynchronous assertion). The outputs EXEC-RESET-001 constrains while reset
  is asserted (`dmem_req_o`, `halt_o`, `fault_o`) are gated by `rst`
  combinationally, so they hold in the reset cycle itself, before any edge.
* every `pyc.reg` has a reset input. The register file must NOT be cleared by
  reset (CORE-RF-003, D-0006), so each of its registers is built with its own
  output as its reset value: under `rst` it keeps what it held, which is the
  "undefined, not cleared, not written" CORE-RF-003 and EXEC-RESET-001 ask for.
"""

from __future__ import annotations

import sys

from pycircuit import (
    CycleAwareCircuit,
    CycleAwareDomain,
    cas,
    cat,
    compile_cycle_aware,
    mux,
    wire_of,
)

from rv32i_params import (
    FAULT_EBREAK,
    FAULT_ECALL,
    FAULT_FETCH_MISALIGNED,
    FAULT_ILLEGAL,
    FAULT_LOAD_MISALIGNED,
    FAULT_NONE,
    FAULT_STORE_MISALIGNED,
    NREGS,
    OPC,
    RESET_VECTOR,
    XLEN,
)


def _const(m, domain, value: int, width: int):
    return cas(domain, m.const(value, width=width), cycle=0)


def _read_port(entries, addr):
    """A combinational 32:1 read multiplexer (CORE-RF-002), as a balanced tree
    on the five address bits. `entries[0]` is the constant zero of `x0`: the
    zero is forced in the read decode, not stored (CORE-RF-002)."""
    level = list(entries)
    for bit in range(5):
        sel = addr[bit]
        level = [mux(sel, level[2 * i + 1], level[2 * i]) for i in range(len(level) // 2)]
    return level[0]


def _shift_right(m, domain, x, shamt, fill):
    """CORE-SHIFT-001: a barrel shifter, five multiplexer stages, one per bit of
    the shift amount; `fill` is 0 for SRL and `x[31]` for SRA."""
    # The fill is a mux of two constants rather than `fill.sext(k)`: the pinned
    # pycc lowers a sign extension of a 1-bit value to a bit-select of a scalar
    # (`w[0]` on a `wire w`), which Verilator rejects.
    for bit in range(5):
        k = 1 << bit
        ones = cas(domain, m.const((1 << k) - 1, width=k), cycle=0)
        zeros = cas(domain, m.const(0, width=k), cycle=0)
        shifted = cat(mux(fill, ones, zeros), x[k:XLEN])
        x = mux(shamt[bit], shifted, x)
    return x


def _reverse(x):
    """Bit reversal — wiring, no logic. SLL is SRL of the reversed operand,
    reversed back, so the one barrel shifter serves all three shifts."""
    return cat(*[x[i] for i in range(XLEN)])


def rv32i_core(
    m: CycleAwareCircuit,
    domain: CycleAwareDomain,
    *,
    inputs: dict | None = None,
    reset_vector: int = RESET_VECTOR,      # PRM-RESET-001
    prefix: str = "",
) -> dict:
    assert reset_vector % 4 == 0, "PRM-RESET-001: a multiple of 4"
    zero32 = _const(m, domain, 0, XLEN)
    rst = cas(domain, domain.create_reset(), cycle=0)

    # ── ports, ARCH-PORT-001 ────────────────────────────────────────────
    ins = cas(domain, m.input("imem_rdata_i", width=XLEN), cycle=0)
    dmem_rdata = cas(domain, m.input("dmem_rdata_i", width=XLEN), cycle=0)

    # ── state, ARCH-TOP-001 ─────────────────────────────────────────────
    # pc's two low bits are always zero (CORE-PC-001), so only [31:2] is stored.
    pc_hi = domain.signal(width=XLEN - 2, reset_value=reset_vector >> 2, name="pc_q")
    halted = domain.signal(width=1, reset_value=0, name="halt_q")          # EXEC-HALT-002
    fault = domain.signal(width=3, reset_value=FAULT_NONE, name="fault_q")  # EXEC-HALT-003
    pc = cat(pc_hi, _const(m, domain, 0, 2))

    # ── decode, EXEC-DEC-001 / ENC-FMT-001 ──────────────────────────────
    opcode = ins[0:7]
    rd = ins[7:12]
    f3 = ins[12:15]
    rs1 = ins[15:20]
    rs2 = ins[20:25]
    f7 = ins[25:32]
    bit30 = ins[30]

    def is_(sig, value):
        return sig == value

    f3_in = lambda *vals: _any([is_(f3, v) for v in vals])  # noqa: E731

    op_lui = is_(opcode, OPC["LUI"])
    op_auipc = is_(opcode, OPC["AUIPC"])
    op_jal = is_(opcode, OPC["JAL"])
    op_jalr = is_(opcode, OPC["JALR"]) & is_(f3, 0)
    op_branch = is_(opcode, OPC["BRANCH"]) & f3_in(0, 1, 4, 5, 6, 7)
    op_load = is_(opcode, OPC["LOAD"]) & f3_in(0, 1, 2, 4, 5)
    op_store = is_(opcode, OPC["STORE"]) & f3_in(0, 1, 2)
    f7_zero = is_(f7, 0)
    f7_alt = is_(f7, 0b0100000)
    # OP-IMM: the shift-immediates check imm[11:5] exactly (ENC-MAP-001).
    op_imm = is_(opcode, OPC["OP-IMM"]) & (
        f3_in(0, 2, 3, 4, 6, 7)
        | (is_(f3, 1) & f7_zero)
        | (is_(f3, 5) & (f7_zero | f7_alt)))
    # OP: funct7 0000000 everywhere, 0100000 only for SUB and SRA; 0000001 (M)
    # and everything else is illegal (EXEC-ILL-001).
    op_reg = is_(opcode, OPC["OP"]) & (f7_zero | (f7_alt & f3_in(0, 5)))
    op_fence = is_(opcode, OPC["MISC-MEM"]) & is_(f3, 0)                  # ENC-FENCE-001
    op_ecall = is_(ins, 0x00000073)                                        # whole word
    op_ebreak = is_(ins, 0x00100073)
    legal = _any([op_lui, op_auipc, op_jal, op_jalr, op_branch, op_load, op_store,
                  op_imm, op_reg, op_fence, op_ecall, op_ebreak])

    # ── immediates, ENC-IMM-001 — wiring plus sign extension ────────────
    zero1 = _const(m, domain, 0, 1)
    imm_i = ins[20:32].sext(XLEN)
    imm_s = cat(ins[25:32], ins[7:12]).sext(XLEN)
    imm_b = cat(ins[31], ins[7], ins[25:31], ins[8:12], zero1).sext(XLEN)
    imm_u = cat(ins[12:32], _const(m, domain, 0, 12))
    imm_j = cat(ins[31], ins[12:20], ins[20], ins[21:31], zero1).sext(XLEN)

    # ── register file, CORE-RF-001/002/003 ──────────────────────────────
    # Declared before the write-back is known; the write side is wired below.
    rf_wen_w = [m.new_wire(width=1) for _ in range(NREGS)]
    rf_wd_w = m.new_wire(width=XLEN)
    regs = [zero32]
    for i in range(1, NREGS):
        nxt = m.new_wire(width=XLEN)
        ini = m.new_wire(width=XLEN)
        r = m.reg(domain._cd.clk, domain._cd.rst, rf_wen_w[i], nxt, ini)
        m.assign(ini, r.q)                     # reset holds: CORE-RF-003
        m.assign(nxt, rf_wd_w)
        regs.append(cas(domain, m.named(r.q, f"x{i}"), cycle=0))
    rv1 = _read_port(regs, rs1)
    rv2 = _read_port(regs, rs2)

    # ── ALU, CORE-ALU-001 ───────────────────────────────────────────────
    opb = mux(op_reg, rv2, imm_i)
    is_sub = op_reg & is_(f3, 0) & bit30
    add_res = rv1 + opb
    sub_res = rv1 - opb
    slt_res = rv1.slt(opb).zext(XLEN)
    sltu_res = rv1.ult(opb).zext(XLEN)
    shamt = opb[0:5]
    is_sra = is_(f3, 5) & bit30
    is_sll = is_(f3, 1)
    sh_in = mux(is_sll, _reverse(rv1), rv1)
    sh_out = _shift_right(m, domain, sh_in, shamt, rv1[31] & is_sra)
    shift_res = mux(is_sll, _reverse(sh_out), sh_out)
    alu_by_f3 = [
        mux(is_sub, sub_res, add_res),   # 000 ADD/SUB/ADDI
        shift_res,                       # 001 SLL/SLLI
        slt_res,                         # 010 SLT/SLTI
        sltu_res,                        # 011 SLTU/SLTIU
        rv1 ^ opb,                       # 100 XOR/XORI
        shift_res,                       # 101 SRL/SRA/SRLI/SRAI
        rv1 | opb,                       # 110 OR/ORI
        rv1 & opb,                       # 111 AND/ANDI
    ]
    alu_res = alu_by_f3[0]
    for v in range(1, 8):
        alu_res = mux(is_(f3, v), alu_by_f3[v], alu_res)

    # ── branches and jumps, EXEC-BR-001 ─────────────────────────────────
    pc4 = pc + 4                                               # CORE-PC-002: own adder
    pc_off = mux(op_jal, imm_j, mux(op_auipc, imm_u, imm_b))
    pc_imm = pc + pc_off                                       # JAL, branches, AUIPC
    agu = rv1 + mux(op_store, imm_s, imm_i)                    # loads, stores, JALR
    br_eq = rv1 == rv2
    br_lt = rv1.slt(rv2)
    br_ltu = rv1.ult(rv2)
    cond = mux(f3[2],
               mux(f3[1], br_ltu, br_lt),
               br_eq) ^ f3[0]                                  # f3[0] inverts: BNE BGE BGEU
    taken = op_jal | op_jalr | (op_branch & cond)
    jalr_t = cat(agu[1:XLEN], zero1)                           # (rs1 + imm) & ~1
    target = mux(op_jalr, jalr_t, pc_imm)
    fetch_mis = taken & target[1]                              # only bit 1 can be at fault

    # ── loads and stores, MEM-LS-001/002, MEM-ALIGN-001 ─────────────────
    size = f3[0:2]                                             # 00 byte, 01 half, 10 word
    lane = agu[0:2]
    is_byte = is_(size, 0)
    is_half = is_(size, 1)
    is_word = is_(size, 2)
    mis = (is_half & lane[0]) | (is_word & (lane != 0))
    load_mis = op_load & mis
    store_mis = op_store & mis

    # ── halt, EXEC-HALT-001/002/003 ─────────────────────────────────────
    halt_cond = ~legal | op_ecall | op_ebreak | load_mis | store_mis | fetch_mis
    cause = _const(m, domain, FAULT_FETCH_MISALIGNED, 3)
    for flag, code in ((store_mis, FAULT_STORE_MISALIGNED),
                       (load_mis, FAULT_LOAD_MISALIGNED),
                       (op_ebreak, FAULT_EBREAK),
                       (op_ecall, FAULT_ECALL),
                       (~legal, FAULT_ILLEGAL)):
        cause = mux(flag, _const(m, domain, code, 3), cause)
    running = ~halted & ~rst                                   # EXEC-RESET-001
    commit = running & ~halt_cond                              # EXEC-HALT-002

    # Data port, MEM-DPORT-001: one access, only in a cycle that retires it.
    access = commit & (op_load | op_store)
    store = commit & op_store
    be_raw = mux(is_word, _const(m, domain, 0b1111, 4),
                 mux(is_half,
                     mux(lane[1], _const(m, domain, 0b1100, 4), _const(m, domain, 0b0011, 4)),
                     mux(lane[1],
                         mux(lane[0], _const(m, domain, 0b1000, 4), _const(m, domain, 0b0100, 4)),
                         mux(lane[0], _const(m, domain, 0b0010, 4), _const(m, domain, 0b0001, 4)))))
    be = mux(store, be_raw, _const(m, domain, 0, 4))           # 0000 whenever we = 0
    b0 = rv2[0:8]
    h0 = rv2[0:16]
    wdata = mux(is_word, rv2,
                mux(is_half, cat(h0, h0), cat(b0, b0, b0, b0)))  # replicated into lanes
    daddr = cat(agu[2:XLEN], _const(m, domain, 0, 2))           # word address

    # Load extract and extend, MEM-LS-002.
    half = mux(lane[1], dmem_rdata[16:32], dmem_rdata[0:16])
    byte = mux(lane[1],
               mux(lane[0], dmem_rdata[24:32], dmem_rdata[16:24]),
               mux(lane[0], dmem_rdata[8:16], dmem_rdata[0:8]))
    unsigned_ld = f3[2]                                        # LBU, LHU
    load_val = mux(is_word, dmem_rdata,
                   mux(is_half,
                       mux(unsigned_ld, half.zext(XLEN), half.sext(XLEN)),
                       mux(unsigned_ld, byte.zext(XLEN), byte.sext(XLEN))))

    # ── write-back ──────────────────────────────────────────────────────
    link = op_jal | op_jalr
    wb = mux(op_lui, imm_u,
             mux(op_auipc, pc_imm,
                 mux(link, pc4,
                     mux(op_load, load_val, alu_res))))
    writes_rd = op_lui | op_auipc | link | op_load | op_imm | op_reg
    rf_we = commit & writes_rd                                 # rd = x0 discards below
    m.assign(rf_wd_w, wire_of(wb))
    for i in range(1, NREGS):
        m.assign(rf_wen_w[i], wire_of(rf_we & is_(rd, i)))

    pc_next = mux(taken, target, pc4)
    pc_hi_next = mux(commit, pc_next[2:XLEN], pc_hi)           # halted: pc holds
    set_halt = running & halt_cond
    halted_next = halted | set_halt
    fault_next = mux(set_halt, cause, fault)

    # Outputs EXEC-RESET-001 constrains while reset is asserted are gated by it
    # in the same cycle: no access, halt_o low, fault_o 000.
    outs = {
        "imem_addr_o": pc,
        "dmem_addr_o": daddr,
        "dmem_wdata_o": wdata,
        "dmem_be_o": be,
        "dmem_we_o": store,
        "dmem_req_o": access,
        "halt_o": halted & ~rst,
        "fault_o": mux(rst, _const(m, domain, FAULT_NONE, 3), fault),
    }

    # ── the edge that ends the cycle ────────────────────────────────────
    # Every next-state value is computed above, before next(): an expression
    # built after it would read a balance register (gen-rtl.sh, TODO #73).
    domain.next()
    pc_hi <<= pc_hi_next
    halted <<= halted_next
    fault <<= fault_next

    for key, value in outs.items():
        m.output(key, wire_of(value))
    return outs


def _any(flags):
    acc = flags[0]
    for f in flags[1:]:
        acc = acc | f
    return acc


rv32i_core.__pycircuit_name__ = "rv32i_core"


if __name__ == "__main__":
    hier = "--hierarchical" in sys.argv or "-H" in sys.argv
    circ = compile_cycle_aware(rv32i_core, eager=True, name="rv32i_core",
                               hierarchical=hier)
    mlir = circ.emit_mlir()
    print(f"rv32i_core: {len(mlir):,} chars MLIR ({'hierarchical' if hier else 'flat'})")
    with open("rv32i_core.mlir", "w") as f:
        f.write(mlir)
    print("Written to rv32i_core.mlir")
