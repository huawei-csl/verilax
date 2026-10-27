// dct, the JPEG 2-D DCT on 8 × 8 blocks, in place (RT-KERN-001): a W × H image
// of one SPM line per row — 1024 × 192 at 256 cores. A tile's 16 columns hold
// two blocks per block row; its cores take its blocks in turn, so every access
// stays in the tile; the row pass's intermediates are on the core's stack
// (D-0018 item 2), and so are the coefficients, copied there before the region.
// Integer DCT-II, coefficients scaled by 64.
#include "kernel.h"
#define W WORDS_PER_LINE
#define H (48 * CORES_PER_TILE)
#define IMG ((int32_t *)DATA_BASE)
#include "dct_core.h"

int main(uint32_t id) {
  kernel_init(id);
  const uint32_t t = TILE_OF(id), s = SLOT_OF(id), blocks = (H / 8) * 2;
  for (uint32_t r = 0; r < H; r++)
    for (uint32_t c = t * 16 + s * WPC; c < t * 16 + (s + 1) * WPC; c++) IMG[r * W + c] = in_of(r, c);
  int32_t cs[8][8];                       // the coefficients, on the local stack
  for (uint32_t i = 0; i < 64; i++) cs[i / 8][i % 8] = CS[i / 8][i % 8];
  region_begin(id);
  for (uint32_t k = s; k < blocks; k += CORES_PER_TILE)
    dct8x8(IMG + (k / 2) * 8 * W + t * 16 + (k % 2) * 8, (const int32_t (*)[8])cs);
  region_end(id);
  // each block against the same transform computed from the input's formula
  for (uint32_t k = s; k < blocks; k += CORES_PER_TILE) {
    const uint32_t r0 = (k / 2) * 8, c0 = t * 16 + (k % 2) * 8;
    if (!dct_block_ok(IMG + r0 * W + c0, W, r0, c0)) fail(1);
  }
  return report(id, "dct", 2048u * blocks * NUM_TILES);
}
