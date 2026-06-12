# CVA6-Ara — hello_world startup (crt0)
#
# Minimal bare-metal boot for the CVA6 + Ara SoC:
#   1. set up gp and the stack;
#   2. enable the FP and *vector* units in mstatus (Ara is off at reset);
#   3. copy .data ROM->RAM, zero .bss;
#   4. call main();
#   5. park the core, leaving main()'s return code in a0.
#
# Entry is at the SoC reset vector (see hw/spec -> CVA6ARA_RESET_VECTOR).

  .section .text.init, "ax"
  .globl _start
_start:
  # Global pointer (needed for gp-relative .sdata access).
  .option push
  .option norelax
  la    gp, __global_pointer$
  .option pop

  # Stack grows down from the top of RAM. __stack_top sits >2 GiB from this code
  # in ROM, out of `la`'s PC-relative reach, so load the absolute address from a
  # ROM literal instead.
  la    t0, _stack_top_ptr
  ld    sp, 0(t0)

  # Enable FP (FS) and Vector (VS) state: write 0b11 (Dirty) to both fields.
  # mstatus.FS = bits [14:13], mstatus.VS = bits [10:9].
  li    t0, (0x3 << 13) | (0x3 << 9)
  csrs  mstatus, t0

  # Copy initialized data from its load address in ROM to RAM.
  la    t0, __data_lma          # source (ROM)
  la    t1, __data_start        # dest   (RAM)
  la    t2, __data_end
1:
  bgeu  t1, t2, 2f
  lw    t3, 0(t0)
  sw    t3, 0(t1)
  addi  t0, t0, 4
  addi  t1, t1, 4
  j     1b
2:

  # Zero .bss.
  la    t0, __bss_start
  la    t1, __bss_end
3:
  bgeu  t0, t1, 4f
  sw    zero, 0(t0)
  addi  t0, t0, 4
  j     3b
4:

  # Run.
  li    a0, 0                   # argc
  li    a1, 0                   # argv
  call  main

  # main() returned; exit code is already in a0. Signal end-of-computation by
  # writing (code << 1) | 1 to the CSR EXIT register (the testbench finishes
  # with status = EXIT >> 1), then park the core.
_exit:
  slli  t1, a0, 1
  ori   t1, t1, 1
  li    t0, 0x4000000c          # CVA6ARA_CSR_BASE + CSR_EXIT_REG_OFFSET
  sw    t1, 0(t0)
1:
  wfi
  j     1b

  # ROM literal pool for absolute addresses out of `la`'s reach.
  .balign 8
_stack_top_ptr:
  .dword __stack_top
