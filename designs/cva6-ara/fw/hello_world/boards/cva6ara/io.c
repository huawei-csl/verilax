// CVA6-Ara — hello_world I/O for the native cva6ara_soc.
//
// Uses the SoC's own UART, addressed through the generated HW/SW contract
// (sw/include/uart.h offsets + the variant memory map), not magic numbers.
//
// NOTE: cva6ara_soc has no integrated top/simulator yet, so this board builds
// but cannot be run. The runnable board today is boards/ara_soc/. See README.

#include <stdint.h>

#include "io.h"
#include "uart.h"                          // generated UART register offsets
#include "variants/baseline_cva6/memory_map.h"  // CVA6ARA_UART_BASE et al.

static volatile uint32_t *const UART = (volatile uint32_t *)(uintptr_t)CVA6ARA_UART_BASE;

static inline uint32_t uart_rd(uint32_t off) { return UART[off / 4]; }
static inline void uart_wr(uint32_t off, uint32_t val) { UART[off / 4] = val; }

static void io_putc(char c) {
  while (uart_rd(UART_STATUS_REG_OFFSET) & (1u << UART_STATUS_TX_FULL_BIT))
    ;  // spin while TX FIFO is full
  uart_wr(UART_TXDATA_REG_OFFSET, (uint8_t)c);
}

void io_puts(const char *s) {
  for (; *s; ++s) io_putc(*s);
}

void io_putd(int32_t v) {
  char buf[12];
  int i = 0;
  uint32_t u = (v < 0) ? (io_putc('-'), (uint32_t)(-(int64_t)v)) : (uint32_t)v;
  do {
    buf[i++] = (char)('0' + (u % 10u));
    u /= 10u;
  } while (u);
  while (i) io_putc(buf[--i]);
}
