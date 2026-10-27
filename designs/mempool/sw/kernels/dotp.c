// dotp, Σ x·y (RT-KERN-001): 384 elements per core, the paper's 98 304 at
// 256 cores, local accesses only; each core's partial sum is amoadd.w'ed into
// its group's word, then core 0 adds the groups' words after the final
// barrier (D-0018 item 3).
#include "kernel.h"
#define L (384 * NUM_CORES)
#define X ((int32_t *)DATA_BASE)
#define Y (X + L)
#define CORES_PER_GROUP (CORES_PER_TILE * TILES_PER_GROUP)
L1 volatile int32_t group_sum[4];         // consecutive words: four banks of tile 0

int main(uint32_t id) {
  kernel_init(id);
  const uint32_t own = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE)
    for (uint32_t w = 0; w < WPC; w++) { X[i + w] = (int32_t)((i + w) & 255); Y[i + w] = 3 - (int32_t)(w & 1); }
  region_begin(id);
  int32_t acc = 0;
  for (uint32_t i = own; i < L; i += WORDS_PER_LINE) {
    int32_t *x = X + i, *y = Y + i;
#pragma clang loop unroll(full)
    for (uint32_t w = 0; w < WPC; w++) acc = p_mac(acc, x[w], y[w]);
  }
  __atomic_fetch_add(&group_sum[id / CORES_PER_GROUP], acc, __ATOMIC_RELAXED);
  region_end(id);
  if (id == 0) {
    int32_t sum = group_sum[0] + group_sum[1] + group_sum[2] + group_sum[3], ref = 0;
    for (uint32_t i = 0; i < L; i++) ref += (int32_t)(i & 255) * (3 - (int32_t)(i & 1));
    if (sum != ref) fail(1);
  }
  return report(id, "dotp", 2 * L);
}
