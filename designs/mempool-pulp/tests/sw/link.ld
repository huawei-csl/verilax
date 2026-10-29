/* MemPool test programs: code and data in L2, shared variables in the SPM's
   interleaved region, above every tile's sequential region (ADDR-HYB-001).
   SPM_SHARED is the first interleaved byte: NUM_TILES * SEQ_BYTES. */
OUTPUT_ARCH("riscv")
ENTRY(_start)
MEMORY {
  L2  (rwx) : ORIGIN = 0x80000000, LENGTH = 16M
  SPM (rw)  : ORIGIN = SPM_SHARED,  LENGTH = SPM_SHARED_LEN
}
SECTIONS {
  .text : { *(.text.init) *(.text*) } > L2
  .rodata : { *(.rodata*) *(.srodata*) } > L2
  .data : { *(.data*) *(.sdata*) } > L2
  .bss : { *(.bss*) *(.sbss*) *(COMMON) } > L2
  .l1 (NOLOAD) : { *(.l1*) } > SPM
}
