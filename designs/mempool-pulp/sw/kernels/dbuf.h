// The double-buffered rounds of RT-DBUF-001 (D-0018 item 4, D-0028): four
// compute rounds over two SPM buffers, the data streamed from L2 by the DMA.
// The cores meet at a barrier after every round; the last core to arrive
// programs the transfers — the finished round's results out, the input of the
// round after next into the buffer just freed — and waits for the next round's
// input before it wakes the rest. Transfers complete in launch order, so a
// buffer's input is never written before its results have been read out.
#ifndef DBUF_H
#define DBUF_H
#include "kernel.h"

#define ROUNDS 4
#define DMA_REG ((volatile uint32_t *)0x40001000u)
#define L2DATA  0x80100000u                    // the streamed data, above the program

L1 volatile uint32_t db_count;
L1 volatile uint32_t db_last;                  // the id of the last transfer started

static inline uint32_t dma_copy(uint32_t dst, uint32_t src, uint32_t len) {
  DMA_REG[0] = src; DMA_REG[1] = dst; DMA_REG[2] = len;
  fence();
  return db_last = DMA_REG[5];                 // transfer_id: reading it launches (D-0004)
}
// status: the id of the last transfer completed
static inline void dma_wait(uint32_t id) { while ((int32_t)(DMA_REG[3] - id) < 0) ; }

// the kernel provides these: start round r's input (returns its id, 0 if
// none) and round r's output (likewise)
static uint32_t round_in(uint32_t r);
static uint32_t round_out(uint32_t r);
static uint32_t in_id[ROUNDS];                 // in L2: written by whichever core is last

// the barrier after round r (r = ROUNDS - 1: the final write-back)
static void round_barrier(uint32_t r) {
  uint32_t n = __atomic_fetch_add(&db_count, 1, __ATOMIC_ACQ_REL);
  if (n == NUM_CORES - 1) {
    db_count = 0;
    round_out(r);
    if (r + 2 < ROUNDS) in_id[r + 2] = round_in(r + 2);
    if (r + 1 < ROUNDS) dma_wait(in_id[r + 1]);
    else dma_wait(db_last);
    fence();
    *CTRL_WAKE = 0xffffffffu;
  }
  asm volatile("wfi" ::: "memory");
}

// the initial transfer-only phase, by core 0, timed from its start
static void rounds_begin(uint32_t id) {
  barrier();
  if (id == 0) {
    kernel_t0 = rdcycle();
    in_id[0] = round_in(0);
    in_id[1] = round_in(1);
    dma_wait(in_id[0]);
  }
  barrier();
}
#endif
