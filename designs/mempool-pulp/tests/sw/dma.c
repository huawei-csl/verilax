// The DMA (mempool:DMA-ARCH-001, mempool:DMA-SPLIT-001, DMA-BE-001,
// DMA-SW-001, D-0004, D-0005): an L2 array copied into the interleaved SPM
// starting mid-line and ending mid-line three lines on, checked word by word
// through the cores' own loads; copied back out to a second L2 array; then two
// transfers queued back to back, status and configuration checked after both;
// then eight lines out and eight lines in at once, which wraps every backend's
// slots with lines of both directions (the lap bit). Then the byte-granular
// transfers of D-0005: source and destination at different offsets in their
// beats and runs, odd lengths, an L2 range across a 4 KiB page, each into and
// out of the SPM with the bytes on either side checked untouched.
#include "runtime.h"
#define DMA     ((volatile uint32_t *)0x40001000u)
#define DMA_STATUS 3                                   // the id of the last transfer completed
#define DMA_CONFIG 4
#define DMA_LAUNCH 5                                   // transfer_id: reading it launches
#define LINE    (NUM_TILES * 64)
#define SPM_BUF (NUM_TILES * SEQ_BYTES + 2 * LINE)    // interleaved, above the shared variables
#define N       (2 * LINE + 3 * 64)                    // bytes
static volatile uint32_t src[N / 4] __attribute__((aligned(64)));
static volatile uint32_t dst[N / 4] __attribute__((aligned(64)));
static volatile uint32_t big[8 * LINE / 4] __attribute__((aligned(64)));
static volatile uint32_t out2[8 * LINE / 4] __attribute__((aligned(64)));
// room for the page-crossing case and for the three-line case below, whose length
// grows with the line: at 64 tiles a line is 4 KiB, and 8 KiB buffers overrun
#define BBUF    (8192 + 2 * LINE)
static volatile uint8_t  bsrc[BBUF] __attribute__((aligned(4096)));
static volatile uint8_t  bdst[BBUF] __attribute__((aligned(4096)));

static uint32_t dma_start(uint32_t d, uint32_t s, uint32_t len) {
  DMA[0] = s; DMA[1] = d; DMA[2] = len;
  fence();
  return DMA[DMA_LAUNCH];
}
static void dma_wait(uint32_t id) { while ((int32_t)(DMA[DMA_STATUS] - id) < 0) ; }
static uint8_t pat(uint32_t i, uint32_t k) { return (uint8_t)(i * 37u + k * 101u + 11u); }

// L2 bsrc[so..so+len) -> SPM at offset po, then SPM -> L2 bdst[d2..d2+len);
// G guard bytes either side are checked untouched at both ends
#define G 9
static int bytes(uint32_t k, uint32_t so, uint32_t po, uint32_t d2, uint32_t len) {
  volatile uint8_t *spm = (volatile uint8_t *)(SPM_BUF + 13 * LINE);
  int err = 0;
  for (uint32_t i = 0; i < len + 2 * G; i++) {
    bsrc[so - G + i] = pat(i, k);
    spm[po - G + i]  = 0xA5;
    bdst[d2 - G + i] = 0x5A;
  }
  fence();
  dma_wait(dma_start((uint32_t)(spm + po), (uint32_t)(bsrc + so), len));
  for (uint32_t i = 0; i < len + 2 * G; i++) {
    uint8_t want = (i < G || i >= len + G) ? 0xA5 : pat(i, k);
    if (spm[po - G + i] != want) { err |= 1; break; }
  }
  dma_wait(dma_start((uint32_t)(bdst + d2), (uint32_t)(spm + po), len));
  for (uint32_t i = 0; i < len + 2 * G; i++) {
    uint8_t want = (i < G || i >= len + G) ? 0x5A : pat(i, k);
    if (bdst[d2 - G + i] != want) { err |= 2; break; }
  }
  return err;
}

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
  if (DMA[DMA_STATUS] != d || DMA[DMA_CONFIG] != 0) err |= 16;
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
  // byte-granular (D-0005): {L2 source offset, SPM offset, L2 destination offset, length}
  static const uint32_t cases[][4] = {
    {  64,   64,  128,            1 },              // one byte
    { 101,  202,  303,            3 },              // within one word, off its start
    {  65,   66,   67,           64 },              // a run's length, across two runs
    {  17,  190,  250,          300 },              // across backends, every offset different
    {  63,    1,  127, LINE + 130 },                // across a line boundary in the SPM
    { 4096 - 37, 5, 4096 - 70, 400 },               // across a 4 KiB page on both L2 sides
    { 200,  200,  200, 2 * LINE + 7 },              // equal offsets, three lines
  };
  uint32_t tb0 = rdcycle();
  for (uint32_t k = 0; k < sizeof cases / sizeof cases[0]; k++)
    if (bytes(k, cases[k][0], cases[k][1], cases[k][2], cases[k][3])) {
      err |= 128;
      puts_("byte case "); putu(k); puts_(" FAIL\n");
    }
  uint32_t tb1 = rdcycle();
  puts_("dma in "); putu(t1 - t0); puts_(" out "); putu(t2 - t1); puts_(" cycles, ");
  putu(N); puts_(" B; byte cases "); putu(tb1 - tb0); puts_(" cycles");
  puts_(err ? " FAIL " : " ok "); putu(err); puts_("\n");
  return err;
}
