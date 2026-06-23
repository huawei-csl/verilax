/* CVA6-Ara — hello_world linker script.
 *
 * Mirrors the SoC memory map (hw/spec -> sw/include/variants/baseline_cva6/memory_map.h):
 *   ROM  @ 0x00010000, 64 KiB  -- reset vector, code + read-only data
 *   RAM  @ 0x80000000, 256 KiB -- data, bss, stack
 *
 * .data lives in ROM (LMA) and is copied to RAM (VMA) by start.S.
 * Keep these regions in sync with the spec; do not hand-edit the map elsewhere.
 */

OUTPUT_ARCH("riscv")
ENTRY(_start)

MEMORY {
  ROM (rx)  : ORIGIN = 0x00010000, LENGTH = 64K
  RAM (rwx) : ORIGIN = 0x80000000, LENGTH = 256K
}

PROVIDE(__stack_size = 4K);

SECTIONS {
  /* Reset vector must be the first instruction in ROM. */
  .text : {
    KEEP(*(.text.init))
    *(.text .text.*)
  } > ROM

  .rodata : {
    *(.rodata .rodata.*)
    *(.srodata .srodata.*)
  } > ROM

  /* The sim ELF loader (lowrisc memutil) rejects PT_LOAD segments whose LMA is
   * not aligned to the memory word width (16 B covers up to 4 lanes). */
  . = ALIGN(16);
  __data_lma = .;  /* load address of .data, in ROM */

  /* Initialized data: resident in RAM, loaded from ROM. */
  .data : AT(__data_lma) {
    __data_start = .;
    *(.data .data.*)
    . = ALIGN(8);
    PROVIDE(__global_pointer$ = . + 0x800);
    *(.sdata .sdata.*)
    __data_end = .;
  } > RAM

  .bss (NOLOAD) : {
    __bss_start = .;
    *(.sbss .sbss.*)
    *(.bss .bss.*)
    *(COMMON)
    __bss_end = .;
  } > RAM

  /* Stack at the top of RAM. */
  . = ALIGN(16);
  __stack_top = ORIGIN(RAM) + LENGTH(RAM);

  /DISCARD/ : { *(.comment) *(.note .note.*) }
}
