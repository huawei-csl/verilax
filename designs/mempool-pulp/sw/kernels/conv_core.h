// The 3 x 3 convolution both 2dconv kernels use (D-0027 item 5): output rows
// [0, rows) of `out` from input rows [0, rows + 2) of `in` — `in` starts one row
// above the first output row — over a core's WPC columns from c0, in blocks of
// 4 columns x 3 rows. Rows are W words; columns 0 and W - 1 are not written.
#ifndef CONV_CORE_H
#define CONV_CORE_H
static const int32_t K[9] = {1, 2, 1, 2, 4, 2, 1, 2, 1};
static int32_t in_of(uint32_t r, uint32_t c) { return (int32_t)((r * 5 + c * 3) & 63) - 32; }

static void conv_rows(const int32_t *in, int32_t *out, uint32_t rows, uint32_t c0) {
  for (uint32_t r = 0; r < rows; r += 3)
    for (uint32_t cb = c0; cb < c0 + WPC; cb += 4)
#pragma clang loop unroll(full)
      for (uint32_t rr = 0; rr < 3; rr++) {
        if (r + rr >= rows) break;
#pragma clang loop unroll(full)
        for (uint32_t cc = 0; cc < 4; cc++) {
          const uint32_t y = r + rr, x = cb + cc;
          if (x == 0 || x == W - 1) continue;
          const int32_t *p = in + y * W + x - 1;
          int32_t acc = 0;
          acc = p_mac(acc, K[0], p[0]);     acc = p_mac(acc, K[1], p[1]);     acc = p_mac(acc, K[2], p[2]);
          acc = p_mac(acc, K[3], p[W]);     acc = p_mac(acc, K[4], p[W + 1]); acc = p_mac(acc, K[5], p[W + 2]);
          acc = p_mac(acc, K[6], p[2 * W]); acc = p_mac(acc, K[7], p[2 * W + 1]); acc = p_mac(acc, K[8], p[2 * W + 2]);
          out[y * W + x] = acc;
        }
      }
}
// output pixel (y, x) of the whole image, from in_of() directly
static int32_t conv_ref(uint32_t y, uint32_t x) {
  int32_t ref = 0;
  for (uint32_t k = 0; k < 9; k++) ref += K[k] * in_of(y - 1 + k / 3, x - 1 + k % 3);
  return ref;
}
#endif
