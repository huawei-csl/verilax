// matmul, C = A·B (RT-KERN-001): N × N with N = 256 at 256 cores, weak-scaled
// to the same 16 output tiles of 4 × 4 per core; the matrices interleaved
// row-major (D-0018 item 2). The inner loop loads four of A's column and four
// of B's row — 8 loads per 16 MACs.
#include "kernel.h"
#if NUM_CORES == 256
#define N 256
#elif NUM_CORES == 64
#define N 128
#elif NUM_CORES == 16
#define N 64
#else
#error "matmul: NUM_CORES must be 16, 64 or 256"
#endif
#define A ((int32_t *)DATA_BASE)
#define B (A + N * N)
#define C (B + N * N)
#define TILES ((N / 4) * (N / 4))

static int32_t a_of(uint32_t i, uint32_t k) { return (int32_t)((i + 2 * k) & 15) - 7; }
static int32_t b_of(uint32_t k, uint32_t j) { return (int32_t)((3 * k + j) & 15) - 8; }

int main(uint32_t id) {
  kernel_init(id);
  for (uint32_t r = id; r < N; r += NUM_CORES)
    for (uint32_t c = 0; c < N; c++) { A[r * N + c] = a_of(r, c); B[r * N + c] = b_of(r, c); }
  region_begin(id);
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    int32_t c[4][4] = {{0}};
    for (uint32_t k = 0; k < N; k++) {
      int32_t a0 = A[(i + 0) * N + k], a1 = A[(i + 1) * N + k];
      int32_t a2 = A[(i + 2) * N + k], a3 = A[(i + 3) * N + k];
      int32_t b0 = B[k * N + j + 0], b1 = B[k * N + j + 1];
      int32_t b2 = B[k * N + j + 2], b3 = B[k * N + j + 3];
      c[0][0] = p_mac(c[0][0], a0, b0); c[0][1] = p_mac(c[0][1], a0, b1);
      c[0][2] = p_mac(c[0][2], a0, b2); c[0][3] = p_mac(c[0][3], a0, b3);
      c[1][0] = p_mac(c[1][0], a1, b0); c[1][1] = p_mac(c[1][1], a1, b1);
      c[1][2] = p_mac(c[1][2], a1, b2); c[1][3] = p_mac(c[1][3], a1, b3);
      c[2][0] = p_mac(c[2][0], a2, b0); c[2][1] = p_mac(c[2][1], a2, b1);
      c[2][2] = p_mac(c[2][2], a2, b2); c[2][3] = p_mac(c[2][3], a2, b3);
      c[3][0] = p_mac(c[3][0], a3, b0); c[3][1] = p_mac(c[3][1], a3, b1);
      c[3][2] = p_mac(c[3][2], a3, b2); c[3][3] = p_mac(c[3][3], a3, b3);
    }
    for (uint32_t r = 0; r < 4; r++)
      for (uint32_t q = 0; q < 4; q++) C[(i + r) * N + j + q] = c[r][q];
  }
  region_end(id);
  // two entries of each own tile, against a scalar dot product
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    for (uint32_t e = 0; e < 2; e++) {
      uint32_t r = i + 3 * e, q = j + 3 * e;
      int32_t ref = 0;
      for (uint32_t k = 0; k < N; k++) ref += a_of(r, k) * b_of(k, q);
      if (C[r * N + q] != ref) fail(1);
    }
  }
  return report(id, "matmul", 2u * N * N * N);
}
