// The DMA (DMA-ARCH-001, DMA-SPLIT-001, DMA-BE-001, DMA-SW-001, D-0015,
// D-0025): an L2 array copied into the interleaved SPM starting mid-line and
// ending mid-line three lines on, checked word by word through the cores'
// own loads; copied back out to a second L2 array; then two transfers
// queued back to back, DONE and BUSY checked after both; then eight lines out
// and eight lines in at once, which wraps every backend's slots with lines of
// both directions (the lap bit of D-0025's backend).
#include "runtime.h"
#define DMA     ((volatile uint32_t *)0x40001000u)
#define LINE    (NUM_TILES * 64)
#define SPM_BUF (NUM_TILES * SEQ_BYTES + 2 * LINE)    // interleaved, above the shared variables
#define N       (2 * LINE + 3 * 64)                    // bytes
static volatile uint32_t src[N / 4] __attribute__((aligned(64)));
static volatile uint32_t dst[N / 4] __attribute__((aligned(64)));
static volatile uint32_t big[8 * LINE / 4] __attribute__((aligned(64)));
static volatile uint32_t out2[8 * LINE / 4] __attribute__((aligned(64)));

static uint32_t dma_start(uint32_t d, uint32_t s, uint32_t len) {
  DMA[0] = s; DMA[1] = d; DMA[2] = len;
  fence();
  return DMA[3];
}
static void dma_wait(uint32_t id) { while ((int32_t)(DMA[4] - id) < 0) ; }

int main(uint32_t id) {
  if (id != 0) return 0;
  int err = 0;
  volatile uint32_t *spm = (volatile uint32_t *)(SPM_BUF + 64);
  for (uint32_t i = 0; i < N / 4; i++) src[i] = 0x1000u * i + 7;
  fence();
  uint32_t t0 = rdcycle();
  uint32_t a = dma_start((uint32_t)spm, (uint32_t)src, N);
  dma_wait(a);
  uint32_t t1 = rdcycle();
  for (uint32_t i = 0; i < N / 4; i++) if (spm[i] != 0x1000u * i + 7) { err |= 1; break; }
  if (spm[-1] != 0 || spm[N / 4] != 0) err |= 2;     // nothing written outside
  uint32_t b = dma_start((uint32_t)dst, (uint32_t)spm, N);
  dma_wait(b);
  uint32_t t2 = rdcycle();
  for (uint32_t i = 0; i < N / 4; i++) if (dst[i] != src[i]) { err |= 4; break; }
  // two at once: SPM -> L2 of the first line, L2 -> SPM over the second
  for (uint32_t i = 0; i < LINE / 4; i++) src[i] = ~i;
  fence();
  uint32_t c = dma_start((uint32_t)dst, (uint32_t)spm, LINE);
  uint32_t d = dma_start((uint32_t)(spm + LINE / 4), (uint32_t)src, LINE);
  if (d != c + 1 || c != b + 1 || b != a + 1) err |= 8;
  dma_wait(d);
  if (DMA[4] != d || DMA[5] != 0) err |= 16;
  for (uint32_t i = 0; i < LINE / 4; i++)
    if (dst[i] != 0x1000u * i + 7 || spm[LINE / 4 + i] != ~i) { err |= 32; break; }
  // eight lines out and eight lines in, queued back to back
  volatile uint32_t *spm2 = spm + 3 * LINE / 4 - 16;          // line-aligned
  for (uint32_t i = 0; i < 8 * LINE / 4; i++) spm2[i] = 5 * i + 1;
  for (uint32_t i = 0; i < 8 * LINE / 4; i++) big[i] = 7 * i + 2;
  fence();
  uint32_t e = dma_start((uint32_t)out2, (uint32_t)spm2, 8 * LINE);
  uint32_t f = dma_start((uint32_t)(spm2 + 8 * LINE / 4), (uint32_t)big, 8 * LINE);
  dma_wait(f);
  (void)e;
  for (uint32_t i = 0; i < 8 * LINE / 4; i++)
    if (out2[i] != 5 * i + 1 || spm2[8 * LINE / 4 + i] != 7 * i + 2) { err |= 64; break; }
  puts_("dma in "); putu(t1 - t0); puts_(" out "); putu(t2 - t1); puts_(" cycles, ");
  putu(N); puts_(" B");
  puts_(err ? " FAIL " : " ok "); putu(err); puts_("\n");
  return err;
}
