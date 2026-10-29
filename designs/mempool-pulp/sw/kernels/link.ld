/* The kernels: code and constants in L2; the shared words at the bottom of
   tile 0's sequential region, below core 0's stack, because the data sets
   fill the interleaved region (D-0012, kernel.h). */
OUTPUT_ARCH("riscv")
ENTRY(_start)
MEMORY {
  L2   (rwx) : ORIGIN = 0x80000000, LENGTH = 16M
  SEQ0 (rw)  : ORIGIN = 0x40,       LENGTH = 0xC0
}
SECTIONS {
  .text : { *(.text.init) *(.text*) } > L2
  .rodata : { *(.rodata*) *(.srodata*) } > L2
  PROVIDE(__ro_end = .);               /* code and constants end here */
  .data : { *(.data*) *(.sdata*) } > L2
  .bss : { *(.bss*) *(.sbss*) *(COMMON) } > L2
  .l1 (NOLOAD) : { *(.l1*) } > SEQ0
}
