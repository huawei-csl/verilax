// A parallel integer matrix multiplication on the shared L1 with the
// Xpulpimg MAC and post-increment loads (RT-KERN-001's matmul, much smaller):
// core c computes rows c, c + P, ... of C = A x B. Core 0 checks every entry
// and reports cycles and OP/cycle (a MAC counts as two operations, DEF-OP-001).
#include "runtime.h"
DEFINE_BARRIER
#ifndef MM_N
#define MM_N 16
#endif
L1 int32_t A[MM_N * MM_N];
L1 int32_t Bt[MM_N * MM_N];     // B, transposed, so both operands stream
L1 int32_t C[MM_N * MM_N];
L1 volatile uint32_t t_start, t_end;

int main(uint32_t id) {
  for (uint32_t i = id; i < MM_N * MM_N; i += NUM_CORES) {
    A[i]  = (int32_t)(i % 13) - 6;
    Bt[i] = (int32_t)(i % 7) - 3;
  }
  barrier();
  if (id == 0) t_start = rdcycle();
  for (uint32_t i = id; i < MM_N; i += NUM_CORES) {
    for (uint32_t j = 0; j < MM_N; j++) {
      int32_t *a = &A[i * MM_N], *b = &Bt[j * MM_N];
      int32_t acc = 0, x0, y0, x1, y1;
      for (uint32_t k = 0; k < MM_N; k += 2) {
        P_LW_INC(x0, a); P_LW_INC(y0, b);
        P_LW_INC(x1, a); P_LW_INC(y1, b);
        acc = p_mac(acc, x0, y0);
        acc = p_mac(acc, x1, y1);
      }
      C[i * MM_N + j] = acc;
    }
  }
  barrier();
  if (id != 0) return 0;
  t_end = rdcycle();
  uint32_t err = 0;
  for (uint32_t i = 0; i < MM_N; i++)
    for (uint32_t j = 0; j < MM_N; j++) {
      int32_t s = 0;
      for (uint32_t k = 0; k < MM_N; k++) s += A[i * MM_N + k] * Bt[j * MM_N + k];
      if (s != C[i * MM_N + j]) err++;
    }
  uint32_t cyc = t_end - t_start;
  puts_("matmul "); putu(MM_N); puts_("x"); putu(MM_N); puts_(" on "); putu(NUM_CORES);
  puts_(" cores: "); putu(cyc); puts_(" cycles, "); putu(2u * MM_N * MM_N * MM_N * 100u / cyc);
  puts_("/100 OP/cycle, errors "); putu(err); putc_('\n');
  return err != 0;
}
