// Ray tracing, integer-only, OpenMP dynamic scheduling, one task per pixel
// (RT-APP-001, D-0029): 16 pixels per core — 64 × 64 at 256 cores — of a
// fixed scene of 16 spheres and one light. A pixel's cost is uneven: a ray
// that hits a matte sphere casts one shadow ray to the light, one that hits a
// soft one eight, each against every sphere.
#include "app.h"
#define SIDE (NUM_CORES == 256 ? 64 : NUM_CORES == 64 ? 32 : 16)
#define F 64                                        // focal length, in pixel units
typedef struct { int32_t x, y, z, r, soft, color; } sphere_t;
static const sphere_t S[16] = {
  {-150, -90, 420, 60, 0, 0x10}, {-40, -100, 380, 45, 1, 0x20}, {70, -80, 450, 70, 0, 0x30},
  {170, -110, 520, 55, 1, 0x40}, {-180, 20, 500, 65, 1, 0x50}, {-70, 10, 340, 35, 0, 0x60},
  {30, 30, 400, 50, 1, 0x70}, {140, 0, 380, 40, 0, 0x80}, {-130, 120, 460, 70, 0, 0x90},
  {-20, 110, 520, 80, 1, 0xa0}, {100, 100, 430, 45, 0, 0xb0}, {200, 130, 600, 90, 1, 0xc0},
  {0, -20, 700, 120, 0, 0xd0}, {-220, -150, 650, 70, 1, 0xe0}, {230, -40, 330, 30, 0, 0xf0},
  {60, 180, 560, 60, 1, 0xff}};
static const int32_t LX = -400, LY = -500, LZ = 0;   // the light
L1 int32_t img[SIDE * SIDE], ref[SIDE * SIDE];

static uint32_t isqrt64(uint64_t v) {
  uint64_t r = 0, b = 1ull << 62;
  while (b > v) b >>= 2;
  while (b) { if (v >= r + b) { v -= r + b; r = (r >> 1) + b; } else r >>= 1; b >>= 2; }
  return (uint32_t)r;
}
// nearest hit along o + t·d, t > 0; returns the sphere and t·256/|d|² scaled
static int hit(int32_t ox, int32_t oy, int32_t oz, int32_t dx, int32_t dy, int32_t dz,
               int skip, int32_t *num) {
  int best = -1; int32_t bn = 0x7fffffff;
  const int64_t a = (int64_t)dx * dx + (int64_t)dy * dy + (int64_t)dz * dz;
  for (int k = 0; k < 16; k++) {
    if (k == skip) continue;
    const int32_t cx = S[k].x - ox, cy = S[k].y - oy, cz = S[k].z - oz;
    const int64_t b = (int64_t)dx * cx + (int64_t)dy * cy + (int64_t)dz * cz;
    const int64_t c = (int64_t)cx * cx + (int64_t)cy * cy + (int64_t)cz * cz - (int64_t)S[k].r * S[k].r;
    const int64_t disc = b * b - a * c;
    if (disc < 0 || b <= 0) continue;
    const int64_t n = b - (int64_t)isqrt64((uint64_t)disc);   // t = n / a
    if (n > 0 && n < bn) { bn = (int32_t)n; best = k; }
  }
  *num = bn;
  return best;
}
static int32_t shade(int px, int py) {
  const int32_t dx = px - SIDE / 2, dy = py - SIDE / 2, dz = F;
  int32_t n;
  const int k = hit(0, 0, 0, dx, dy, dz, -1, &n);
  if (k < 0) return 0;
  const int32_t a = dx * dx + dy * dy + dz * dz;
  const int32_t hx = dx * n / a, hy = dy * n / a, hz = dz * n / a;   // the hit point
  const int samples = S[k].soft ? 8 : 1;
  int lit = 0;
  for (int s = 0; s < samples; s++) {
    const int32_t jx = (s & 1) * 40 - 20, jy = ((s >> 1) & 1) * 40 - 20, jz = (s >> 2) * 40 - 20;
    int32_t m;
    if (hit(hx, hy, hz, LX + jx - hx, LY + jy - hy, LZ + jz - hz, k, &m) < 0) lit++;
  }
  return S[k].color * 16 + lit * 32 / samples;
}
static void par(void) {
#pragma omp parallel for schedule(dynamic, 1)
  for (int p = 0; p < SIDE * SIDE; p++) img[p] = shade(p % SIDE, p / SIDE);
}
static void ser(void) { for (int p = 0; p < SIDE * SIDE; p++) ref[p] = shade(p % SIDE, p / SIDE); }
static int check(void) {
  for (int p = 0; p < SIDE * SIDE; p++) if (img[p] != ref[p]) return 1;
  int lit = 0;
  for (int p = 0; p < SIDE * SIDE; p++) lit += ref[p] != 0;
  return lit < SIDE * SIDE / 8 ? 2 : 0;          // the scene is actually in view
}
APP_MAIN("raytrace", no_setup, par, ser, check)
