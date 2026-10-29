// Halide's runtime on the cluster (RT-HAL-001, D-0029): what the pipeline's C
// calls. halide_do_par_for forks over every core through the OpenMP runtime,
// dynamically scheduled; the temporaries come from a bump pool in the SPM;
// an error prints and ends the run.
#include "runtime.h"
#include "omp.h"
#include "halide_rt.h"

typedef int (*halide_task_t)(void *user_context, int task_number, uint8_t *closure);
int halide_serial;

int halide_do_par_for(void *uc, halide_task_t f, int min, int size, uint8_t *closure) {
  if (halide_serial) {
    for (int i = min; i < min + size; i++) f(uc, i, closure);
    return 0;
  }
#pragma omp parallel for schedule(dynamic, 1)
  for (int i = min; i < min + size; i++) f(uc, i, closure);
  return 0;
}

#define POOL_BYTES 16384
L1 static uint8_t pool[POOL_BYTES] __attribute__((aligned(64)));
static uint32_t pool_top;
void halide_pool_reset(void) { pool_top = 0; }
void *halide_malloc(void *uc, uint32_t n) {
  (void)uc;
  uint32_t at = (pool_top + 63u) & ~63u;      // Halide wants its temporaries aligned
  if (at + n > POOL_BYTES) return 0;          // the pipeline reports out-of-memory
  pool_top = at + n;
  return pool + at;
}
void halide_free(void *uc, void *p) { (void)uc; (void)p; }   // reclaimed by halide_pool_reset

static int fail(const char *what) {
  puts_("halide: "); puts_(what); puts_("\n");
  *CTRL_EOC = (77u << 1) | 1u;
  for (;;) ;
}
int halide_error(void *uc, const char *msg) { (void)uc; return fail(msg); }
#define HALIDE_ERR(name) int name(void *uc) { (void)uc; return fail(#name); }
HALIDE_ERR(halide_error_access_out_of_bounds)
HALIDE_ERR(halide_error_bad_dimensions)
HALIDE_ERR(halide_error_bad_type)
HALIDE_ERR(halide_error_buffer_allocation_too_large)
HALIDE_ERR(halide_error_buffer_argument_is_null)
HALIDE_ERR(halide_error_buffer_extents_negative)
HALIDE_ERR(halide_error_buffer_extents_too_large)
HALIDE_ERR(halide_error_constraint_violated)
HALIDE_ERR(halide_error_device_dirty_with_no_device_support)
HALIDE_ERR(halide_error_host_is_null)
HALIDE_ERR(halide_error_out_of_memory)
HALIDE_ERR(halide_error_split_factor_not_positive)

// the C backend's function-local statics: one core runs the pipeline's body
int __cxa_guard_acquire(uint64_t *g) { return *(volatile uint8_t *)g == 0; }
void __cxa_guard_release(uint64_t *g) { *(volatile uint8_t *)g = 1; }
void *memset(void *d, int c, uint32_t n) {
  uint8_t *p = d;
  while (n--) *p++ = (uint8_t)c;
  return d;
}

void halide_buffer_2d_u8(halide_buffer_t *b, halide_dimension_t d[2], uint8_t *host, int w, int h) {
  d[0].min = 0; d[0].extent = w; d[0].stride = 1; d[0].flags = 0;
  d[1].min = 0; d[1].extent = h; d[1].stride = w; d[1].flags = 0;
  b->device = 0; b->device_interface = 0; b->host = host; b->flags = 0;
  b->type.code = 1; b->type.bits = 8; b->type.lanes = 1;      // halide_type_uint
  b->dimensions = 2; b->dim = d; b->padding = 0;
}
