// 2dconv, double-buffered (RT-DBUF-001, D-0028): four rounds of HR output rows;
// a round's buffer takes its HR + 2 input rows — the halo row above and below
// come in again with the next round — and its HR output rows go out. HR is
// half 2dconv's rows less one, so both buffers fit where 2dconv's image and
// output did.
#include "kernel.h"
#define W WORDS_PER_LINE
#include "conv_core.h"
#include "dbuf.h"
#define H  (96 * 4 / WPC)
#define HR (H / 2 - 1)
#define BIN(b)  ((int32_t *)DATA_BASE + (b) * (2 * HR + 2) * W)
#define BOUT(b) (BIN(b) + (HR + 2) * W)
#define L2IN    ((int32_t *)L2DATA)                          // ROUNDS * HR + 2 rows
#define L2OUT   (L2IN + (ROUNDS * HR + 2) * W)               // output row y at y - 1
static uint32_t round_in(uint32_t r) {
  return dma_copy((uint32_t)BIN(r % 2), (uint32_t)(L2IN + r * HR * W), 4 * (HR + 2) * W);
}
static uint32_t round_out(uint32_t r) {
  return dma_copy((uint32_t)(L2OUT + r * HR * W), (uint32_t)BOUT(r % 2), 4 * HR * W);
}

int main(uint32_t id) {
  kernel_init(id);
  for (uint32_t i = id; i < (ROUNDS * HR + 2) * W; i += NUM_CORES) L2IN[i] = in_of(i / W, i % W);
  fence();
  rounds_begin(id);
  const uint32_t c0 = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  for (uint32_t r = 0; r < ROUNDS; r++) {
    conv_rows(BIN(r % 2), BOUT(r % 2), HR, c0);
    round_barrier(r);
  }
  if (id == 0) kernel_t1 = rdcycle();
  for (uint32_t y = 1; y <= ROUNDS * HR; y++)
    for (uint32_t x = c0; x < c0 + WPC; x++) {
      if (x == 0 || x == W - 1) continue;
      if (L2OUT[(y - 1) * W + x] != conv_ref(y, x)) { fail(1); break; }
    }
  return report(id, "2dconv_db", 18u * ROUNDS * HR * (W - 2));
}
