// VER-DMA-001 (Fig. 10, TODO #141n): one DMA transfer at a time, 8 KiB to
// 512 KiB in doublings, each first L2 -> SPM and then SPM -> L2, core 0 alone.
// The program only launches and waits; the bench times every transfer from
// the frontend's START to its DONE and counts the group ports' beats
// (`[tb] dma <id> ...`). Each launch is announced as `xfer <id> <in|out>
// <bytes>` so the two can be joined. A size that does not fit in the SPM's
// interleaved region above the shared variables is skipped. The data is
// whatever L2 and the SPM hold: dma.c checks what the DMA moves.
#include "runtime.h"
#define DMA       ((volatile uint32_t *)0x40001000u)
#define DMA_STATUS 3                                      // D-0004's map, as dma.c
#define DMA_LAUNCH 5                                      // transfer_id: reading it launches
#define LINE      (NUM_TILES * 64)
#define SPM_BYTES (NUM_TILES * 16 * 1024)                 // 16 banks of 1 KiB per tile
#define SPM_BUF   (NUM_TILES * SEQ_BYTES + LINE)          // interleaved, line-aligned
#define L2_BUF    0x80400000u                             // 4 MiB into L2, past the program

static uint32_t dma_run(uint32_t d, uint32_t s, uint32_t len) {
  DMA[0] = s; DMA[1] = d; DMA[2] = len;
  fence();
  uint32_t id = DMA[DMA_LAUNCH];
  while ((int32_t)(DMA[DMA_STATUS] - id) < 0) ;
  return id;
}

int main(uint32_t id) {
  if (id != 0) return 0;
  for (uint32_t kib = 8; kib <= 512; kib *= 2) {
    uint32_t len = kib * 1024;
    if (SPM_BUF + len > SPM_BYTES) break;
    uint32_t a = dma_run(SPM_BUF, L2_BUF, len);
    puts_("xfer "); putu(a); puts_(" in "); putu(len); puts_("\n");
    uint32_t b = dma_run(L2_BUF, SPM_BUF, len);
    puts_("xfer "); putu(b); puts_(" out "); putu(len); puts_("\n");
  }
  return 0;
}
