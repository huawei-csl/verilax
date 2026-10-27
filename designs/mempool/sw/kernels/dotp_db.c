// dotp, double-buffered (RT-DBUF-001, D-0028): four rounds of 192 elements per
// core, nothing written back; each core's partial sum runs across the rounds
// and is reduced as in dotp (D-0018 item 3).
#include "dbuf.h"
#define E (192 * NUM_CORES)
#define XB(b) ((int32_t *)DATA_BASE + (b) * 2 * E)
#define L2X(r) ((int32_t *)L2DATA + (r) * 2 * E)
#define CORES_PER_GROUP (CORES_PER_TILE * TILES_PER_GROUP)
L1 volatile int32_t group_sum[4];
static uint32_t round_in(uint32_t r) { return dma_copy((uint32_t)XB(r % 2), (uint32_t)L2X(r), 8 * E); }
static uint32_t round_out(uint32_t r) { (void)r; return 0; }
static int32_t x_of(uint32_t r, uint32_t i) { return (int32_t)((r * E + i) & 255); }
static int32_t y_of(uint32_t i) { return 3 - (int32_t)(i & 1); }

int main(uint32_t id) {
  kernel_init(id);
  for (uint32_t r = 0; r < ROUNDS; r++)
    for (uint32_t i = id; i < E; i += NUM_CORES) { L2X(r)[i] = x_of(r, i); L2X(r)[E + i] = y_of(i); }
  fence();
  rounds_begin(id);
  const uint32_t own = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  int32_t acc = 0;
  for (uint32_t r = 0; r < ROUNDS; r++) {
    int32_t *x = XB(r % 2), *y = x + E;
    for (uint32_t i = own; i < E; i += WORDS_PER_LINE)
#pragma clang loop unroll(full)
      for (uint32_t w = 0; w < WPC; w++) acc = p_mac(acc, x[i + w], y[i + w]);
    if (r == ROUNDS - 1) __atomic_fetch_add(&group_sum[id / CORES_PER_GROUP], acc, __ATOMIC_RELAXED);
    round_barrier(r);
  }
  if (id == 0) {
    kernel_t1 = rdcycle();
    int32_t ref = 0;
    for (uint32_t r = 0; r < ROUNDS; r++)
      for (uint32_t i = 0; i < E; i++) ref += x_of(r, i) * y_of(i);
    if (group_sum[0] + group_sum[1] + group_sum[2] + group_sum[3] != ref) fail(1);
  }
  return report(id, "dotp_db", 2 * E * ROUNDS);
}
