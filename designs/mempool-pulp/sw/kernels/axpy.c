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
  // x and y point at the last of the core's WPC words in a line, whose access
  // post-increments them a line on (ISA-XPULP-001); the loop ends on x
  const uint32_t step = 4 * WORDS_PER_LINE;
  const int32_t *x = X + own + WPC - 1, *const end = x + L;
  int32_t *y = Y + own + WPC - 1;
  while (x != end) {
#pragma clang loop unroll(full)
    for (int32_t w = 1 - WPC; w < 0; w++) y[w] = p_mac(y[w], a, x[w]);
    int32_t xl;
    CV_LOAD_PR("cv.lw", xl, x, step);
    CV_STORE_PR("cv.sw", p_mac(*y, a, xl), y, step);
  }
  region_end(id);
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE)
    for (uint32_t w = 0; w < WPC; w++)
      if (Y[i + w] != 5 * (int32_t)(i + w) + 1) { fail(1); break; }
  return report(id, "axpy", 2 * L);
}
