/* CVA6-Ara — CoreMark linker script for XiangShan's DiffTest `emu` (TODO #95.4/#95.5).
 *
 * This board is NOT one of our SoCs. It targets the simulator XiangShan ships
 * (`hw/vendor/xiangshan/build/emu`, built from difftest + a verilated SimTop),
 * so that the *same* CoreMark sources, compiler and flags used for CVA6 (#47)
 * and BOOM (#30) can be measured on a third microarchitecture.
 *
 * The emu's memory is a single flat region: difftest's `ram.cpp` mmaps
 * DEFAULT_EMU_RAM_SIZE (256 MiB) at PMEM_BASE = 0x8000_0000 and loads the raw
 * `-i <image>.bin` there, byte 0 of the image landing on 0x8000_0000, which is
 * also where the core's reset vector points. So:
 *
 *   - everything (text, rodata, data, bss, stack) is RAM-resident at
 *     0x8000_0000 — no ROM, no LMA/VMA split, no copy loop (like the BOOM
 *     board, unlike the CVA6 one);
 *   - `_start` MUST be the first word of the image;
 *   - the region is cacheable and executable by XiangShan's PMA
 *     (`system/SoC.scala` PMAConfigs: the TOR entry topped at 0x8000_0000_0000
 *     covers [0x8000_0000, …) with c/x/w/r), so the hot loop runs cached — the
 *     same condition #47 went to some trouble to arrange on our own SoCs.
 *
 * LENGTH is 8 MiB, not the emu's full 256 MiB: it only has to bound
 * __stack_top, and keeping it small keeps the stack near the image (CoreMark
 * uses MEM_STACK, so its ~2 KiB working set sits on the stack).
 *
 * The console is the SimMMIO UARTLite at 0x4060_0000 (see ../../port/core_portme.c);
 * it is outside this MEMORY map on purpose — it is a device, not storage.
 */

OUTPUT_ARCH("riscv")
ENTRY(_start)

MEMORY {
  RAM (rwx) : ORIGIN = 0x80000000, LENGTH = 8M
}

PROVIDE(__stack_size = 64K);

SECTIONS {
  /* The emu's reset vector is 0x8000_0000 — .text.init must be the first word. */
  .text : {
    KEEP(*(.text.init))
    *(.text .text.*)
  } > RAM

  .rodata : {
    *(.rodata .rodata.*)
    *(.srodata .srodata.*)
  } > RAM

  .data : {
    __data_start = .;
    *(.data .data.*)
    . = ALIGN(8);
    PROVIDE(__global_pointer$ = . + 0x800);
    *(.sdata .sdata.*)
    __data_end = .;
  } > RAM

  /* NOLOAD, so it does not inflate the raw .bin the emu loads; crt0 zeroes it. */
  .bss (NOLOAD) : {
    . = ALIGN(8);
    __bss_start = .;
    *(.sbss .sbss.*)
    *(.bss .bss.*)
    *(COMMON)
    . = ALIGN(8);
    __bss_end = .;
  } > RAM

  . = ALIGN(16);
  __stack_top = ORIGIN(RAM) + LENGTH(RAM);

  /DISCARD/ : { *(.comment) *(.note .note.*) }
}
