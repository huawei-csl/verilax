// Histogram equalization in Halide (RT-APP-001, RT-HAL-001, D-0029): a
// seeded 8-bit image with a skewed histogram — 256 pixels per core, 256 × 256
// at 256 cores — equalized by the pipeline of ../halide/histeq_gen.cpp, its
// parallel steps forked over every core, then again on core 0 alone; both
// against a plain C equalization.
#include "app.h"
#include "halide_rt.h"
#include "histeq_pipeline.h"
#define SIDE (NUM_CORES == 256 ? 256 : NUM_CORES == 64 ? 128 : 64)
#define STRIP 4                                     // the output's rows per parallel task
#define HSTRIP (SIDE / 8)                           // eight partial histograms, 1 KiB each
L1 uint8_t img[SIDE * SIDE], outp[SIDE * SIDE], outs[SIDE * SIDE], ref[SIDE * SIDE];
L1 uint32_t hist[256], cdf[256];   // not on a stack: a core's is 1 KiB

static void make(void) {
  uint32_t s = 2024u;
  for (int i = 0; i < SIDE * SIDE; i++) {
    s = s * 1664525u + 1013904223u;
    const uint32_t v = (s >> 24) & 255u;
    img[i] = (uint8_t)((v * v) >> 9);               // skewed towards dark
  }
}
static void run(uint8_t *dst) {
  halide_buffer_t bi, bo;
  halide_dimension_t di[2], dd[2];
  halide_buffer_2d_u8(&bi, di, img, SIDE, SIDE);
  halide_buffer_2d_u8(&bo, dd, dst, SIDE, SIDE);
  halide_pool_reset();
  if (histeq(&bi, STRIP, HSTRIP, &bo) != 0) { puts_("histeq failed\n"); *CTRL_EOC = (78u << 1) | 1u; }
}
static void par(void) { halide_serial = 0; run(outp); }
static void ser(void) { halide_serial = 1; run(outs); }
static int check(void) {
  for (int i = 0; i < 256; i++) hist[i] = 0;
  for (int i = 0; i < SIDE * SIDE; i++) hist[img[i]]++;
  uint32_t c = 0;
  for (int i = 0; i < 256; i++) { c += hist[i]; cdf[i] = c; }
  const int32_t total = SIDE * SIDE, lo = (int32_t)cdf[0];
  for (int i = 0; i < SIDE * SIDE; i++) {
    int32_t v = ((int32_t)cdf[img[i]] - lo) * 255 / (total - lo > 1 ? total - lo : 1);
    ref[i] = (uint8_t)(v < 0 ? 0 : v > 255 ? 255 : v);
  }
  for (int i = 0; i < SIDE * SIDE; i++) {
    if (outp[i] != ref[i]) return 1;
    if (outs[i] != ref[i]) return 2;
  }
  return 0;
}
APP_MAIN("histeq", make, par, ser, check)
