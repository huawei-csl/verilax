// dct, double-buffered (RT-DBUF-001, D-0028): four rounds of half dct's image
// each, in place — a round's rows come in, are transformed and go back out to
// the same L2 rows. Blocks as in dct: a tile's two block columns, its cores in
// turn, everything within the tile.
#include "kernel.h"
#define W WORDS_PER_LINE
#include "dct_core.h"
#include "dbuf.h"
#define HR (24 * CORES_PER_TILE)                    // rows per round
#define BUF(b) ((int32_t *)DATA_BASE + (b) * HR * W)
#define L2R(r) ((int32_t *)L2DATA + (r) * HR * W)
static uint32_t round_in(uint32_t r) { return dma_copy((uint32_t)BUF(r % 2), (uint32_t)L2R(r), 4 * HR * W); }
static uint32_t round_out(uint32_t r) { return dma_copy((uint32_t)L2R(r), (uint32_t)BUF(r % 2), 4 * HR * W); }

int main(uint32_t id) {
  kernel_init(id);
  const uint32_t t = TILE_OF(id), s = SLOT_OF(id), blocks = (HR / 8) * 2;
  for (uint32_t i = id; i < ROUNDS * HR * W; i += NUM_CORES) L2R(0)[i] = in_of(i / W, i % W);
  int32_t cs[8][8];
  for (uint32_t i = 0; i < 64; i++) cs[i / 8][i % 8] = CS[i / 8][i % 8];
  fence();
  rounds_begin(id);
  for (uint32_t r = 0; r < ROUNDS; r++) {
    for (uint32_t k = s; k < blocks; k += CORES_PER_TILE)
      dct8x8(BUF(r % 2) + (k / 2) * 8 * W + t * 16 + (k % 2) * 8, (const int32_t (*)[8])cs);
    round_barrier(r);
  }
  if (id == 0) kernel_t1 = rdcycle();
  for (uint32_t r = 0; r < ROUNDS; r++)
    for (uint32_t k = s; k < blocks; k += CORES_PER_TILE) {
      const uint32_t r0 = r * HR + (k / 2) * 8, c0 = t * 16 + (k % 2) * 8;
      if (!dct_block_ok(L2R(0) + r0 * W + c0, W, r0, c0)) fail(1);
    }
  return report(id, "dct_db", 2048u * blocks * NUM_TILES * ROUNDS);
}
