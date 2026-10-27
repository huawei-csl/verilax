// matmul, C = A·B (RT-KERN-001): N × N with N = 256 at 256 cores, weak-scaled
// to the same 16 output tiles of 4 × 4 per core; the matrices interleaved
// row-major (D-0018 item 2); each tile by mm_tile() (matmul_core.h).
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

#include "matmul_core.h"

int main(uint32_t id) {
  kernel_init(id);
  for (uint32_t r = id; r < N; r += NUM_CORES)
    for (uint32_t c = 0; c < N; c++) { A[r * N + c] = a_of(r, c); B[r * N + c] = b_of(r, c); }
  region_begin(id);
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    mm_tile(A + i * N, B + j, C + i * N + j, N);
  }
  region_end(id);
  // two entries of each own tile, against a scalar dot product
  for (uint32_t t = id; t < TILES; t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    for (uint32_t e = 0; e < 2; e++) {
      uint32_t r = i + 3 * e, q = j + 3 * e;
      if (C[r * N + q] != mm_ref(r, q, N)) fail(1);
    }
  }
  return report(id, "matmul", 2u * N * N * N);
}
