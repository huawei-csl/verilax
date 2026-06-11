// CVA6-Ara — hello_world
//
// The smallest program that exercises *both* halves of the SoC:
//   - the CVA6 scalar core: boot, talk to I/O, run the control flow and check;
//   - the Ara vector unit:  a strip-mined int32 vector-vector add over RVV 1.0.
//
// It greets, adds two vectors on Ara, verifies the result on CVA6, and reports
// PASS/FAIL. main() returns the error count, which the board turns into the
// program's exit status.
//
// I/O (io_puts/io_putd) and boot/exit are board-specific — see boards/<name>/.

#include <stddef.h>
#include <stdint.h>

#include <riscv_vector.h>  // RVV 1.0 C intrinsics (Ara)

#include "io.h"

// ---------------------------------------------------------------------------
// The Ara kernel: c[i] = a[i] + b[i], strip-mined with vsetvl. These intrinsics
// emit RVV instructions that CVA6 offloads to Ara — the whole point of the demo.
// ---------------------------------------------------------------------------

static void vadd_i32(const int32_t *a, const int32_t *b, int32_t *c, size_t n) {
  for (size_t vl; n > 0; n -= vl, a += vl, b += vl, c += vl) {
    vl = __riscv_vsetvl_e32m1(n);
    vint32m1_t va = __riscv_vle32_v_i32m1(a, vl);
    vint32m1_t vb = __riscv_vle32_v_i32m1(b, vl);
    vint32m1_t vc = __riscv_vadd_vv_i32m1(va, vb, vl);
    __riscv_vse32_v_i32m1(c, vc, vl);
  }
}

// ---------------------------------------------------------------------------

#define N 64

static int32_t a[N];
static int32_t b[N];
static int32_t c[N];

int main(void) {
  io_puts("Hello from CVA6-Ara: CVA6 + Ara are alive.\n");

  // CVA6 fills the inputs.
  for (int i = 0; i < N; ++i) {
    a[i] = i;
    b[i] = 2 * i + 1;
  }

  // Ara does the work.
  vadd_i32(a, b, c, N);

  // CVA6 checks against the scalar reference.
  int errors = 0;
  for (int i = 0; i < N; ++i) {
    if (c[i] != a[i] + b[i]) ++errors;
  }

  io_puts("c[0]=");   io_putd(c[0]);
  io_puts(" c[N-1]="); io_putd(c[N - 1]);
  io_puts("\n");

  if (errors == 0) {
    io_puts("vector-vector add: PASS\n");
  } else {
    io_puts("vector-vector add: FAIL, errors=");
    io_putd(errors);
    io_puts("\n");
  }

  return errors;  // 0 == success; the board maps this to the exit status
}
