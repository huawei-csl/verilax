// One 4 x 4 output tile of C = A·B, both matmul kernels (RT-KERN-001): `a` at
// the tile's first row of A, `b` at its first column of B, `c` at its corner
// of C, every matrix `n` words a row. 8 loads per 16 MACs.
#ifndef MATMUL_CORE_H
#define MATMUL_CORE_H
static void mm_tile(const int32_t *a, const int32_t *b, int32_t *c, uint32_t n) {
  int32_t r[4][4] = {{0}};
  for (uint32_t k = 0; k < n; k++) {
    int32_t a0 = a[k], a1 = a[n + k], a2 = a[2 * n + k], a3 = a[3 * n + k];
    int32_t b0 = b[k * n], b1 = b[k * n + 1], b2 = b[k * n + 2], b3 = b[k * n + 3];
    r[0][0] = p_mac(r[0][0], a0, b0); r[0][1] = p_mac(r[0][1], a0, b1);
    r[0][2] = p_mac(r[0][2], a0, b2); r[0][3] = p_mac(r[0][3], a0, b3);
    r[1][0] = p_mac(r[1][0], a1, b0); r[1][1] = p_mac(r[1][1], a1, b1);
    r[1][2] = p_mac(r[1][2], a1, b2); r[1][3] = p_mac(r[1][3], a1, b3);
    r[2][0] = p_mac(r[2][0], a2, b0); r[2][1] = p_mac(r[2][1], a2, b1);
    r[2][2] = p_mac(r[2][2], a2, b2); r[2][3] = p_mac(r[2][3], a2, b3);
    r[3][0] = p_mac(r[3][0], a3, b0); r[3][1] = p_mac(r[3][1], a3, b1);
    r[3][2] = p_mac(r[3][2], a3, b2); r[3][3] = p_mac(r[3][3], a3, b3);
  }
  for (uint32_t i = 0; i < 4; i++)
    for (uint32_t j = 0; j < 4; j++) c[i * n + j] = r[i][j];
}
static int32_t a_of(uint32_t i, uint32_t k) { return (int32_t)((i + 2 * k) & 15) - 7; }
static int32_t b_of(uint32_t k, uint32_t j) { return (int32_t)((3 * k + j) & 15) - 8; }
static int32_t mm_ref(uint32_t i, uint32_t j, uint32_t n) {
  int32_t ref = 0;
  for (uint32_t k = 0; k < n; k++) ref += a_of(i, k) * b_of(k, j);
  return ref;
}
#endif
