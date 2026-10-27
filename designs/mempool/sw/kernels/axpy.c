// axpy, y = a·x + y (RT-KERN-001): 384 elements per core, the paper's 98 304
// at 256 cores; each core works on the words of its own banks only (D-0018).
#include "kernel.h"
#define L (384 * NUM_CORES)
#define X ((int32_t *)DATA_BASE)
#define Y (X + L)

int main(uint32_t id) {
  kernel_init(id);
  const int32_t a = 3;
  const uint32_t own = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE)
    for (uint32_t w = 0; w < WPC; w++) { X[i + w] = (int32_t)(i + w); Y[i + w] = 2 * (int32_t)(i + w) + 1; }
  region_begin(id);
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE) {
    int32_t *x = X + i, *y = Y + i;
#pragma clang loop unroll(full)
    for (uint32_t w = 0; w < WPC; w++) y[w] = p_mac(y[w], a, x[w]);
  }
  region_end(id);
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE)
    for (uint32_t w = 0; w < WPC; w++)
      if (Y[i + w] != 5 * (int32_t)(i + w) + 1) { fail(1); break; }
  return report(id, "axpy", 2 * L);
}
