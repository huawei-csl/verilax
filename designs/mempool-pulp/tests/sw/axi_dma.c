// The DMA's time against the AXI tree's radix (VER-AXI-001, TODO #141m): core
// 0 alone copies 16, 64 and 256 KiB from L2 into the interleaved SPM and back
// out, each transfer timed from its START to its DONE, and prints one line per
// size: `axi_dma <KiB> in <cycles> out <cycles>`. The first and last word of
// each copy are checked. A measurement, not a test: it is not in PROGRAMS,
// and it needs the 256-core cluster's 1 MiB SPM for the largest size.
#include "runtime.h"
#define DMA     ((volatile uint32_t *)0x40001000u)
#define DMA_STATUS 3                                  // D-0004's map, as dma.c
#define DMA_LAUNCH 5                                  // transfer_id: reading it launches
#define LINE    (NUM_TILES * 64)
#define SPM_BUF (NUM_TILES * SEQ_BYTES + 2 * LINE)    // interleaved, above the shared variables
#define MAXB    (256u * 1024u)
static volatile uint32_t src[MAXB / 4] __attribute__((aligned(64)));
static volatile uint32_t dst[MAXB / 4] __attribute__((aligned(64)));

static uint32_t dma_start(uint32_t d, uint32_t s, uint32_t len) {
  DMA[0] = s; DMA[1] = d; DMA[2] = len;
  fence();
  return DMA[DMA_LAUNCH];
}
static void dma_wait(uint32_t id) { while ((int32_t)(DMA[DMA_STATUS] - id) < 0) ; }

int main(uint32_t id) {
  if (id != 0) return 0;
  int err = 0;
  volatile uint32_t *spm = (volatile uint32_t *)SPM_BUF;
  const uint32_t room = NUM_TILES * 16 * 256 * 4 - SPM_BUF;
  for (uint32_t kib = 16; kib <= 256; kib *= 4) {
    const uint32_t n = kib * 1024;
    if (n > room) break;
    src[0] = 0xa000u + kib; src[n / 4 - 1] = 0xb000u + kib;
    fence();
    uint32_t t0 = rdcycle();
    dma_wait(dma_start((uint32_t)spm, (uint32_t)src, n));
    uint32_t t1 = rdcycle();
    dma_wait(dma_start((uint32_t)dst, (uint32_t)spm, n));
    uint32_t t2 = rdcycle();
    if (spm[0] != src[0] || spm[n / 4 - 1] != src[n / 4 - 1]) err |= 1;
    if (dst[0] != src[0] || dst[n / 4 - 1] != src[n / 4 - 1]) err |= 2;
    puts_("axi_dma "); putu(kib); puts_(" in "); putu(t1 - t0); puts_(" out "); putu(t2 - t1);
    puts_("\n");
  }
  puts_(err ? "axi_dma FAIL " : "axi_dma ok "); putu(err); puts_("\n");
  return err;
}
