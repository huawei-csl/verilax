// matmul, double-buffered (RT-DBUF-001, D-0028): B stays in the SPM; each of
// the four rounds brings in N/4 rows of A and sends out the same rows of C. The
// initial transfer phase loads B with round 0's rows of A, B first.
#include "dbuf.h"
#include "matmul_core.h"
#if NUM_CORES == 256
#define N 256
#elif NUM_CORES == 64
#define N 128
#elif NUM_CORES == 16
#define N 64
#else
#error "matmul_db: NUM_CORES must be 16, 64 or 256"
#endif
#define NR (N / ROUNDS)                              // rows per round
#define B_SPM ((int32_t *)DATA_BASE)
#define ABUF(b) (B_SPM + N * N + (b) * 2 * NR * N)   // buffer b: [A rows | C rows]
#define L2A ((int32_t *)L2DATA)
#define L2B (L2A + N * N)
#define L2C (L2B + N * N)
static uint32_t round_in(uint32_t r) {
  if (r == 0) dma_copy((uint32_t)B_SPM, (uint32_t)L2B, 4 * N * N);
  return dma_copy((uint32_t)ABUF(r % 2), (uint32_t)(L2A + r * NR * N), 4 * NR * N);
}
static uint32_t round_out(uint32_t r) {
  return dma_copy((uint32_t)(L2C + r * NR * N), (uint32_t)(ABUF(r % 2) + NR * N), 4 * NR * N);
}

int main(uint32_t id) {
  kernel_init(id);
  for (uint32_t i = id; i < N * N; i += NUM_CORES) { L2A[i] = a_of(i / N, i % N); L2B[i] = b_of(i / N, i % N); }
  fence();
  rounds_begin(id);
  const uint32_t tiles = (NR / 4) * (N / 4);
  for (uint32_t r = 0; r < ROUNDS; r++) {
    int32_t *a = ABUF(r % 2), *c = a + NR * N;
    for (uint32_t t = id; t < tiles; t += NUM_CORES) {
      const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
      mm_tile(a + i * N, B_SPM + j, c + i * N + j, N);
    }
    round_barrier(r);
  }
  if (id == 0) kernel_t1 = rdcycle();
  for (uint32_t t = id; t < (N / 4) * (N / 4); t += NUM_CORES) {
    const uint32_t i = (t / (N / 4)) * 4, j = (t % (N / 4)) * 4;
    for (uint32_t e = 0; e < 2; e++)
      if (L2C[(i + 3 * e) * N + j + 3 * e] != mm_ref(i + 3 * e, j + 3 * e, N)) fail(1);
  }
  return report(id, "matmul_db", 2u * N * N * N);
}
