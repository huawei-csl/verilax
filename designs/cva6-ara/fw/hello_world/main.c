// CVA6-Ara — hello_world
//
// The smallest program that exercises the SoC end-to-end:
//   - the scalar core: boot, talk to I/O, run the control flow and check;
//   - the vector unit:  a strip-mined int32 vector-vector add over RVV 1.0,
//     *when the target has one* (CVA6+Ara). On the BOOM variant (rv64gc, no V
//     — see TODO #28/#31) the same kernel runs scalar instead.
//
// It greets, adds two vectors, runs an FP divide/square-root kernel (which
// exercises the FPU's div/sqrt unit — see TODO #17), verifies both on the scalar
// core, and reports PASS/FAIL. main() returns the total error count, which the
// board turns into the program's exit status.
//
// I/O (io_puts/io_putd) and boot/exit are board-specific — see boards/<name>/.

#include <stddef.h>
#include <stdint.h>

#if defined(__riscv_vector)
#include <riscv_vector.h>  // RVV 1.0 C intrinsics (Ara)
#endif

#include "io.h"

// ---------------------------------------------------------------------------
// The kernel: c[i] = a[i] + b[i]. With a vector unit (CVA6+Ara) it is strip-
// mined with vsetvl into RVV instructions CVA6 offloads to Ara — the whole
// point of that demo. Without one (BOOM, rv64gc) it is a plain scalar loop;
// the result and the downstream check are identical.
// ---------------------------------------------------------------------------

#if defined(__riscv_vector)
static void vadd_i32(const int32_t *a, const int32_t *b, int32_t *c, size_t n) {
  for (size_t vl; n > 0; n -= vl, a += vl, b += vl, c += vl) {
    vl = __riscv_vsetvl_e32m1(n);
    vint32m1_t va = __riscv_vle32_v_i32m1(a, vl);
    vint32m1_t vb = __riscv_vle32_v_i32m1(b, vl);
    vint32m1_t vc = __riscv_vadd_vv_i32m1(va, vb, vl);
    __riscv_vse32_v_i32m1(c, vc, vl);
  }
}
#else
static void vadd_i32(const int32_t *a, const int32_t *b, int32_t *c, size_t n) {
  for (size_t i = 0; i < n; ++i) c[i] = a[i] + b[i];
}
#endif

// ---------------------------------------------------------------------------
// A second kernel that exercises the FPU's iterative divide / square-root unit
// (`quot = num/den`, `root = sqrt(num)`). This is the part the int32 add above
// never touches — and the reason it matters here: the div/sqrt unit was swapped
// from fpnew's loopy PULP/Lei unit to the loop-free T-Head C910 ("THMULTI", see
// TODO #17), in both Ara's vector FPU and CVA6's scalar FPU. With a vector unit
// the kernel emits `vfdiv`/`vfsqrt` (→ Ara's div/sqrt); without one (BOOM) it is
// scalar `fdiv.s`/`fsqrt.s`. The scalar reference check below always runs on the
// host core, so on CVA6+Ara it drives *both* div/sqrt units.
// ---------------------------------------------------------------------------

#if defined(__riscv_vector)
static void vfdivsqrt_f32(const float *num, const float *den,
                          float *quot, float *root, size_t n) {
  for (size_t vl; n > 0; n -= vl, num += vl, den += vl, quot += vl, root += vl) {
    vl = __riscv_vsetvl_e32m1(n);
    vfloat32m1_t vnum = __riscv_vle32_v_f32m1(num, vl);
    vfloat32m1_t vden = __riscv_vle32_v_f32m1(den, vl);
    __riscv_vse32_v_f32m1(quot, __riscv_vfdiv_vv_f32m1(vnum, vden, vl), vl);
    __riscv_vse32_v_f32m1(root, __riscv_vfsqrt_v_f32m1(vnum, vl), vl);
  }
}
#else
static void vfdivsqrt_f32(const float *num, const float *den,
                          float *quot, float *root, size_t n) {
  for (size_t i = 0; i < n; ++i) {
    quot[i] = num[i] / den[i];
    root[i] = __builtin_sqrtf(num[i]);
  }
}
#endif

// ---------------------------------------------------------------------------
// Performance counters (TODO #63): cycles + retired instructions over main(),
// read from the rdcycle/rdinstret CSRs on both cores (same idiom as
// fw/coremark's port). Their ratio is the firmware-measured IPC — the
// per-clock metric the BOOM-vs-CVA6 comparison uses instead of raw cycle
// counts (models/boom_vs_cva6/). The `fence` serializes the sample point.
// ---------------------------------------------------------------------------

static inline uint64_t rd_cycle(void) {
  uint64_t v;
  __asm__ volatile("fence; rdcycle %0" : "=r"(v));
  return v;
}

static inline uint64_t rd_instret(void) {
  uint64_t v;
  __asm__ volatile("fence; rdinstret %0" : "=r"(v));
  return v;
}

#define N 64

static int32_t a[N];
static int32_t b[N];
static int32_t c[N];

// FP div/sqrt buffers. Inputs are chosen so the float results are exact: for
// x = i+1, num = x*x gives num/den == x and sqrt(num) == x exactly (every value
// is an integer < 2^24, and IEEE div/sqrt are correctly rounded), so the result
// check can use == rather than a tolerance.
static float fnum[N];
static float fden[N];
static float fq[N];
static float fs[N];

int main(void) {
  uint64_t c0 = rd_cycle();
  uint64_t i0 = rd_instret();

#if defined(__riscv_vector)
  io_puts("Hello from CVA6-Ara: CVA6 + Ara are alive.\n");
#else
  io_puts("Hello from CVA6-Ara: BOOM (OoO scalar) is alive.\n");
#endif

  // The scalar core fills the inputs.
  for (int i = 0; i < N; ++i) {
    a[i] = i;
    b[i] = 2 * i + 1;
  }

  // Ara (vector) or the scalar core does the work.
  vadd_i32(a, b, c, N);

  // The scalar core checks against the reference.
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

  // FP divide + square root. For x = i+1: num = x*x, den = x, so the device
  // should produce quot == x and root == x.
  for (int i = 0; i < N; ++i) {
    float x = (float)(i + 1);
    fnum[i] = x * x;
    fden[i] = x;
  }
  vfdivsqrt_f32(fnum, fden, fq, fs, N);  // Ara (vector) or the scalar core

  // The scalar core checks against the reference. The reference div/sqrt run on
  // the host FPU, so on CVA6+Ara the vector unit (fq/fs) and the scalar unit
  // (rq/rs) are cross-checked against each other and the exact expected value.
  int fp_errors = 0;
  for (int i = 0; i < N; ++i) {
    float x  = (float)(i + 1);
    float rq = fnum[i] / fden[i];
    float rs = __builtin_sqrtf(fnum[i]);
    if (fq[i] != x || fs[i] != x || rq != x || rs != x) ++fp_errors;
  }
  errors += fp_errors;

  io_puts("fp sqrt(N*N)="); io_putd((int)fs[N - 1]);
  io_puts(" (N*N)/N=");     io_putd((int)fq[N - 1]);
  io_puts("\n");

  if (fp_errors == 0) {
    io_puts("fp div/sqrt: PASS\n");
  } else {
    io_puts("fp div/sqrt: FAIL, errors=");
    io_putd(fp_errors);
    io_puts("\n");
  }

  // Perf readout (printed after sampling, so the print itself isn't measured).
  // Counts cover all of main() — both kernels, the fills, checks, and prints.
  uint64_t cycles  = rd_cycle() - c0;
  uint64_t instret = rd_instret() - i0;
  io_puts("perf: cycles=");   io_putd((int32_t)cycles);
  io_puts(" instret=");       io_putd((int32_t)instret);
  io_puts(" ipc_x1000=");     io_putd((int32_t)((instret * 1000) / cycles));
  io_puts("\n");

  return errors;  // 0 == success; the board maps this to the exit status
}
