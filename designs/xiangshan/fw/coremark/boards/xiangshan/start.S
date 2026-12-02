# CVA6-Ara — CoreMark startup (crt0) for XiangShan's DiffTest `emu` (#H95.4/#H95.5).
#
# Mirrors fw/hello_world/boards/boom/start.S — the program is RAM-resident, so
# there is no ROM->RAM copy — with exactly one target-specific difference: how
# the run ENDS.
#
#   1. park any hart but 0 (MinimalConfig is single-core, but be safe);
#   2. set gp and sp;
#   3. enable the FP unit in mstatus (rv64gc: FP yes, vector NO — see below);
#   4. zero .bss (NOLOAD, so the loaded image does not cover it);
#   5. call main();
#   6. execute XiangShan's custom trap instruction, which is what makes the
#      simulator stop *and print the cycle/instruction counts*.
#
# THE EXIT PATH IS THE INTERESTING PART. Our SoCs end a run by writing the EXIT
# CSR at 0x4000_000c; XiangShan has no such register. Its runs end on a custom
# "XS trap" instruction — NOT `ebreak`, not `ecall`:
#
#   BitPat("b000000000000?????000000001101011")   (DecodeUnit.scala:382)
#     opcode 0x6b, funct3 = 0, rd = 0, imm[11:0] = 0, rs1 = <any>
#
# decoded to FuType.alu / ALUOpType.xstrap (:385). Committing it raises
# `isXSTrap` in the ROB, which drives `DiffTrapEvent.hasTrap` **together with
# cycleCnt and instrCnt** (backend/rob/Rob.scala:1813-1830) — i.e. this
# instruction is the only reason the emu prints
# `Core-0 instrCnt = …, cycleCnt = …, IPC = …` at all
# (difftest/src/test/csrc/difftest/difftest.cpp:802-806).
#
# With rs1 = a0 (x10) the word is 0x0005006b, which is what we emit below.
#
# ⚠ Do NOT read the emu's exit code as main()'s return value. The decode gives
# the op two *immediate* sources (`SrcType.imm, SrcType.imm, SelImm.IMM_I`) and
# the pattern pins imm[11:0] to 0, so `DiffTrapEvent.code` — taken from the
# ALU's wdata — carries 0 regardless of a0, and difftest maps code 0 to
# STATE_GOODTRAP (difftest.h:90-97, common.h:48). Every run therefore reports
# "HIT GOOD TRAP". Correctness of the benchmark comes from the two channels that
# do carry it: CoreMark's own CRC check, printed over the UART
# ("Correct operation validated"), and DiffTest itself, which compares every
# committed instruction against the NEMU golden model. a0 is placed in rs1
# anyway, so the intent is recorded in the instruction if upstream ever wires it.

  .section .text.init, "ax"
  .globl _start
_start:
  # Secondary harts have nothing to do — park them.
  csrr  t0, mhartid
  bnez  t0, _park

  # Global pointer (gp-relative .sdata access).
  .option push
  .option norelax
  la    gp, __global_pointer$
  .option pop

  # Stack grows down from the top of the declared RAM window. Everything is
  # inside one region here, so a plain `la` reaches it.
  la    sp, __stack_top

  # Enable FP (mstatus.FS[14:13] = Dirty). CoreMark's report formats doubles
  # (cvt.c / modf), so FP must be on. Vector (VS) stays OFF: this binary is
  # rv64gc, the same scalar stream BOOM ran (#H30) — XiangShan implements V, but
  # enabling it here would be an invitation for the compiler's or the library's
  # codegen to diverge from the baselines' instruction stream, which is the one
  # thing this measurement may not do.
  li    t0, (0x3 << 13)
  csrs  mstatus, t0

  # Zero .bss.
  la    t0, __bss_start
  la    t1, __bss_end
1:
  bgeu  t0, t1, 2f
  sd    zero, 0(t0)
  addi  t0, t0, 8
  j     1b
2:

  # Run.
  li    a0, 0                   # argc
  li    a1, 0                   # argv
  call  main

  # main() returned; its value is in a0. End the simulation with the XS trap
  # instruction (rs1 = a0): this is what prints instrCnt/cycleCnt/IPC.
_exit:
  .word 0x0005006b              # XS trap, rs1 = a0  (see the header)
_park:
1:
  wfi
  j     1b
