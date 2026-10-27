// 2dconv, a 3×3 convolution (RT-KERN-001): a W × H image of one SPM line per
// row — 1024 × 96 at 256 cores — each core computing the output pixels in its
// own banks' columns, in blocks of 4 columns × 3 rows; only the columns at a
// tile's edge read another tile (D-0018 item 2). Borders are left unwritten.
#include "kernel.h"
#define W WORDS_PER_LINE
#define H (96 * 4 / WPC)
#define IN  ((int32_t *)DATA_BASE)
#define OUT (IN + W * H)
static const int32_t K[9] = {1, 2, 1, 2, 4, 2, 1, 2, 1};
static int32_t in_of(uint32_t r, uint32_t c) { return (int32_t)((r * 5 + c * 3) & 63) - 32; }

int main(uint32_t id) {
  kernel_init(id);
  const uint32_t c0 = TILE_OF(id) * 16 + SLOT_OF(id) * WPC;
  for (uint32_t r = 0; r < H; r++)
    for (uint32_t c = c0; c < c0 + WPC; c++) IN[r * W + c] = in_of(r, c);
  region_begin(id);
  for (uint32_t r = 1; r < H - 1; r += 3)
    for (uint32_t cb = c0; cb < c0 + WPC; cb += 4)
#pragma clang loop unroll(full)
      for (uint32_t rr = 0; rr < 3; rr++) {
        if (r + rr >= H - 1) break;
#pragma clang loop unroll(full)
        for (uint32_t cc = 0; cc < 4; cc++) {
          const uint32_t y = r + rr, x = cb + cc;
          if (x == 0 || x == W - 1) continue;
          const int32_t *p = IN + (y - 1) * W + x - 1;
          int32_t acc = 0;
          acc = p_mac(acc, K[0], p[0]);     acc = p_mac(acc, K[1], p[1]);     acc = p_mac(acc, K[2], p[2]);
          acc = p_mac(acc, K[3], p[W]);     acc = p_mac(acc, K[4], p[W + 1]); acc = p_mac(acc, K[5], p[W + 2]);
          acc = p_mac(acc, K[6], p[2 * W]); acc = p_mac(acc, K[7], p[2 * W + 1]); acc = p_mac(acc, K[8], p[2 * W + 2]);
          OUT[y * W + x] = acc;
        }
      }
  region_end(id);
  for (uint32_t y = 1; y < H - 1; y++)
    for (uint32_t x = c0; x < c0 + WPC; x++) {
      if (x == 0 || x == W - 1) continue;
      int32_t ref = 0;
      for (uint32_t k = 0; k < 9; k++) ref += K[k] * in_of(y - 1 + k / 3, x - 1 + k % 3);
      if (OUT[y * W + x] != ref) { fail(1); break; }
    }
  return report(id, "2dconv", 18u * (H - 2) * (W - 2));
}
