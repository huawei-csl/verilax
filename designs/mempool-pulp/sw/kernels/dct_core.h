// The 8 x 8 integer DCT-II both dct kernels use (D-0027 item 5).
#ifndef DCT_CORE_H
#define DCT_CORE_H
static const int32_t CS[8][8] = {
  {23, 23, 23, 23, 23, 23, 23, 23}, {32, 27, 18, 6, -6, -18, -27, -32},
  {30, 12, -12, -30, -30, -12, 12, 30}, {27, -6, -32, -18, 18, 32, 6, -27},
  {23, -23, -23, 23, 23, -23, -23, 23}, {18, -32, 6, 27, -27, -6, 32, -18},
  {12, -30, 30, -12, -12, 30, -30, 12}, {6, -18, 27, -32, 32, -27, 18, -6}};
static int32_t in_of(uint32_t r, uint32_t c) { return (int32_t)((r * 7 + c * 3) & 255) - 128; }

// one block in place: the row pass into t[] on the stack, the column pass back
static void dct8x8(int32_t *b, const int32_t (*cs)[8]) {
  int32_t t[8][8];
  for (uint32_t r = 0; r < 8; r++)
    for (uint32_t u = 0; u < 8; u++) {
      int32_t acc = 0;
#pragma clang loop unroll(full)
      for (uint32_t x = 0; x < 8; x++) acc = p_mac(acc, cs[u][x], b[r * W + x]);
      t[r][u] = acc >> 6;
    }
  for (uint32_t u = 0; u < 8; u++)
    for (uint32_t v = 0; v < 8; v++) {
      int32_t acc = 0;
#pragma clang loop unroll(full)
      for (uint32_t y = 0; y < 8; y++) acc = p_mac(acc, cs[v][y], t[y][u]);
      b[v * W + u] = acc >> 6;
    }
}

// a block in the image at (r0, c0), against the transform computed from
// in_of() directly; stride is the image row in words
static int dct_block_ok(const int32_t *b, uint32_t stride, uint32_t r0, uint32_t c0) {
  int32_t tt[8][8];
  for (uint32_t r = 0; r < 8; r++)
    for (uint32_t u = 0; u < 8; u++) {
      int32_t acc = 0;
      for (uint32_t x = 0; x < 8; x++) acc += CS[u][x] * in_of(r0 + r, c0 + x);
      tt[r][u] = acc >> 6;
    }
  for (uint32_t u = 0; u < 8; u++)
    for (uint32_t v = 0; v < 8; v++) {
      int32_t acc = 0;
      for (uint32_t y = 0; y < 8; y++) acc += CS[v][y] * tt[y][u];
      if (b[v * stride + u] != acc >> 6) return 0;
    }
  return 1;
}
#endif
