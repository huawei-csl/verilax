// axpy, double-buffered (RT-DBUF-001, D-0028): four rounds of 192 elements per
// core; a round's x and y lie side by side in L2 and in its SPM buffer, so one
// transfer brings both in and one takes y back out.
#include "dbuf.h"
#define E (192 * NUM_CORES)                         // elements per round
#define XB(b) ((int32_t *)DATA_BASE + (b) * 2 * E)  // buffer b: [x | y]
#define L2X(r) ((int32_t *)L2DATA + (r) * 2 * E)    // round r in L2: [x | y]
static uint32_t round_in(uint32_t r) { return dma_copy((uint32_t)XB(r % 2), (uint32_t)L2X(r), 8 * E); }
static uint32_t round_out(uint32_t r) { return dma_copy((uint32_t)(L2X(r) + E), (uint32_t)(XB(r % 2) + E), 4 * E); }
static int32_t x_of(uint32_t r, uint32_t i) { return (int32_t)(r * E + i); }

int main(uint32_t id) {
  kernel_init(id);
  const int32_t a = 3;
  for (uint32_t r = 0; r < ROUNDS; r++)
    for (uint32_t i = id; i < E; i += NUM_CORES) { L2X(r)[i] = x_of(r, i); L2X(r)[E + i] = 2 * x_of(r, i) + 1; }
  fence();
  rounds_begin(id);
  const uint32_t own = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  for (uint32_t r = 0; r < ROUNDS; r++) {
    int32_t *x = XB(r % 2), *y = x + E;
    for (uint32_t i = own; i < E; i += WORDS_PER_LINE)
#pragma clang loop unroll(full)
      for (uint32_t w = 0; w < WPC; w++) y[i + w] = p_mac(y[i + w], a, x[i + w]);
    round_barrier(r);
  }
  if (id == 0) kernel_t1 = rdcycle();
  for (uint32_t r = 0; r < ROUNDS; r++)
    for (uint32_t i = id; i < E; i += NUM_CORES)
      if (L2X(r)[E + i] != 5 * x_of(r, i) + 1) { fail(1); break; }
  return report(id, "axpy_db", 2 * E * ROUNDS);
}
