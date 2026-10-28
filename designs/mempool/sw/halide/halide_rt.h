// The part of Halide's runtime interface a program on the cluster needs: the
// buffer descriptor, laid out as Halide 18's HalideRuntime.h lays it out (the
// generated pipeline reads it), and the pool the runtime allocates from.
#ifndef HALIDE_RT_H
#define HALIDE_RT_H
#include <stdint.h>
struct halide_type_t { uint8_t code; uint8_t bits; uint16_t lanes; };
typedef struct halide_dimension_t { int32_t min, extent, stride; uint32_t flags; } halide_dimension_t;
typedef struct halide_buffer_t {
  uint64_t device;
  const struct halide_device_interface_t *device_interface;
  uint8_t *host;
  uint64_t flags;
  struct halide_type_t type;
  int32_t dimensions;
  halide_dimension_t *dim;
  void *padding;
} halide_buffer_t;
// a 2-D buffer of bytes, w x h, row-major
void halide_buffer_2d_u8(halide_buffer_t *b, halide_dimension_t d[2], uint8_t *host, int w, int h);
// 1: halide_do_par_for runs its tasks on core 0 alone (the serial reference)
extern int halide_serial;
// the temporaries' pool is emptied before each run
void halide_pool_reset(void);
#endif
