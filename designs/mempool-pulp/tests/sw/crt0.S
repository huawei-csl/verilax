# MemPool test runtime: every core boots here, from the boot ROM's jump to
# 0x8000_0000 (D-0013, D-0022). Each core's stack is the top of its own share of its tile's
# sequential region (ADDR-USE-001), so stack traffic never leaves the tile.
  .section .text.init, "ax"
  .global _start
_start:
  mv    a1, t0              # the boot ROM's jump register: main's second argument
  csrr  t0, mhartid
  li    t1, CORES_PER_TILE
  divu  t2, t0, t1            # global tile index
  remu  t3, t0, t1            # core within the tile
  li    t4, SEQ_BYTES
  addi  t5, t2, 1
  mul   t5, t5, t4            # end of this tile's sequential region
  li    t6, (SEQ_BYTES / CORES_PER_TILE)
  mul   t3, t3, t6
  sub   sp, t5, t3
  mv    a0, t0
  call  main
  # core 0 ends the run with main's result; every other core sleeps
  csrr  t0, mhartid
  bnez  t0, 2f
  slli  a0, a0, 1
  ori   a0, a0, 1
  li    t1, 0x40000000
  sw    a0, 0(t1)
2:
  wfi
  j     2b
