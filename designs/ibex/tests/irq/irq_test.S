# Program for ibex_irq_tb.sv (TODO #177d, ibex Q-001).
#
# Loaded at 0x0, started at 0x80 (BOOT-ADDR-001 with boot_addr_i = 0). mtvec is
# vectored at 0x0 from reset, so 0x00-0x7c is the vector table: entry n jumps to
# the common handler. The main loop enables every interrupt mie has a bit for,
# reports READY, then counts and stores the count for ever; the handler stores
# mip, then mcause, which the bench takes as the acknowledgement and drops the
# interrupt line, and returns.
#
#   0x10000  ACK      the handler's mcause
#   0x10004  MIP      the handler's mip
#   0x10008  READY    interrupts enabled
#   0x1000c  COUNT    the main loop's counter
    .option norvc
    .text
    .org 0x00
vectors:
    .rept 32
    j handler
    .endr
    .org 0x80
reset:
    lui   t0, 0x10              # MMIO base, never written again
    li    t1, 0x7fff0888        # MSIE, MTIE, MEIE and the 15 fast enables
    csrw  mie, t1
    csrsi mstatus, 8            # MIE
    sw    zero, 8(t0)           # READY
    li    s0, 0
loop:
    addi  s0, s0, 1
    sw    s0, 12(t0)            # COUNT
    j     loop
handler:
    csrr  a0, mip
    sw    a0, 4(t0)             # MIP
    csrr  a1, mcause
    sw    a1, 0(t0)             # ACK
    mret
