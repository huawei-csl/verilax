// VER-LAT-001 in full: every core to every tile at zero load, and every core
// to every bank. latency.c is core 0 to three tiles; this is the whole clause.
//
// Reach (ICN-REACH-001): core 0 writes each bank a word naming that bank, then
// every core reads all of them back, all at once. Contention costs cycles
// here, not correctness, and it keeps 256 x 1024 loads affordable.
//
// Latency (ICN-LAT-001): with one request in the system, so one core at a time.
// A waiting core must not touch the SPM, or its own traffic would be a second
// request; so the turns are time slots read off mcycle, which every core counts
// from the same reset, and a core waits in a CSR loop that only fetches from its
// L0. A core that overruns its slot fails the run, since the next core's loads
// would no longer be alone. The bank moves with the core and the tile, so the
// sweep is not always measuring one row of one bank's crossbar port.
#include "runtime.h"
DEFINE_BARRIER

#ifndef SLOT
#define SLOT (1000u + 70u * NUM_TILES)    // cycles per core; see the "used" line
#endif
#define LEAD 20000u                       // from core 0's stamp to the first slot: the
                                          // barrier takes thousands to release 256 cores
#define NUM_BANKS (1u << BANK_BITS)
#define ROW 255u                          // the top row: no program data lives there

enum { LOCAL, GROUP, REMOTE, CLASSES };
static const char *const class_name[CLASSES] = {"local", "group", "remote-group"};
static const uint32_t want[CLASSES] = {1, 3, 5};

typedef struct { uint32_t n[CLASSES], min[CLASSES], max[CLASSES], at[CLASSES], wrong, used, late; } result_t;
L1 result_t result[NUM_CORES];
L1 volatile uint32_t reach_wrong[NUM_CORES];
L1 volatile uint32_t t0;

static inline volatile uint32_t *word_of(uint32_t tile, uint32_t bank) {
  return (volatile uint32_t *)((ROW << (2 + BANK_BITS + TILE_BITS)) | (tile << (2 + BANK_BITS)) | (bank << 2));
}
static inline uint32_t signature(uint32_t tile, uint32_t bank) {
  return 0xa5000000u | (tile << 8) | bank;
}

// As latency.c: a load and an instruction using it cost latency + 3 between the
// two reads (D-0007); the second pass runs from the L0.
static uint32_t timed_load(volatile uint32_t *a, uint32_t *value) {
  uint32_t c0, c1, v, u;
  for (int k = 0; k < 2; k++)
    asm volatile(".balign 32\n\t"
                 "csrr %0, mcycle\n\t"
                 "lw   %2, 0(%4)\n\t"
                 "add  %3, %2, zero\n\t"
                 "csrr %1, mcycle\n\t"
                 : "=&r"(c0), "=&r"(c1), "=&r"(v), "=&r"(u) : "r"(a) : "memory");
  *value = v;
  return c1 - c0 - 3;
}

static inline void wait_until(uint32_t t) {
  while ((int32_t)(rdcycle() - t) < 0) ;
}

static void my_turn(uint32_t id, uint32_t start) {
  result_t r = {0};
  const uint32_t tile = id / CORES_PER_TILE, group = tile / TILES_PER_GROUP;
  for (int c = 0; c < CLASSES; c++) r.min[c] = ~0u;
  wait_until(start);
  r.late = rdcycle() - start;
  for (uint32_t t = 0; t < NUM_TILES; t++) {
    const uint32_t bank = (id + t) & (NUM_BANKS - 1);
    uint32_t v, l = timed_load(word_of(t, bank), &v);
    const int c = t == tile ? LOCAL : t / TILES_PER_GROUP == group ? GROUP : REMOTE;
    r.n[c]++;
    if (l < r.min[c]) r.min[c] = l;
    if (l > r.max[c]) { r.max[c] = l; r.at[c] = t; }
    if (v != signature(t, bank)) r.wrong++;
  }
  r.used = rdcycle() - start;
  result[id] = r;          // still inside the slot: nobody else is timing yet
}

int main(uint32_t id) {
  if (id == 0) {
    for (uint32_t t = 0; t < NUM_TILES; t++)
      for (uint32_t b = 0; b < NUM_BANKS; b++) *word_of(t, b) = signature(t, b);
    fence();
  }
  barrier();

  uint32_t wrong = 0;
  for (uint32_t t = 0; t < NUM_TILES; t++)
    for (uint32_t b = 0; b < NUM_BANKS; b++)
      if (*word_of(t, b) != signature(t, b)) wrong++;
  reach_wrong[id] = wrong;
  fence();
  barrier();

  if (id == 0) { t0 = rdcycle() + LEAD; fence(); }
  barrier();
  const uint32_t base = t0;
  my_turn(id, base + id * SLOT);
  wait_until(base + NUM_CORES * SLOT);
  barrier();
  if (id != 0) return 0;

  uint32_t err = 0, reach_err = 0, cores_wrong = 0, used = 0, late = 0, used_by = 0;
  uint32_t n[CLASSES] = {0}, lo[CLASSES], hi[CLASSES] = {0}, hi_core[CLASSES] = {0}, hi_tile[CLASSES] = {0};
  for (int c = 0; c < CLASSES; c++) lo[c] = ~0u;
  for (uint32_t i = 0; i < NUM_CORES; i++) {
    reach_err += reach_wrong[i];
    const result_t *r = &result[i];
    if (r->wrong) cores_wrong++;
    if (r->used > used) { used = r->used; used_by = i; }
    if (r->late > late) late = r->late;
    for (int c = 0; c < CLASSES; c++) {
      n[c] += r->n[c];
      if (r->min[c] < lo[c]) lo[c] = r->min[c];
      if (r->max[c] > hi[c]) { hi[c] = r->max[c]; hi_core[c] = i; hi_tile[c] = r->at[c]; }
    }
  }
  const uint32_t expect[CLASSES] = {NUM_CORES, NUM_CORES * (TILES_PER_GROUP - 1),
                                    NUM_CORES * (NUM_TILES - TILES_PER_GROUP)};
  for (int c = 0; c < CLASSES; c++) {
    puts_("all-pairs "); puts_(class_name[c]); putc_(' '); putu(n[c]); puts_(" loads min ");
    putu(n[c] ? lo[c] : 0); puts_(" max "); putu(hi[c]);
    puts_(" at core "); putu(hi_core[c]); puts_(" tile "); putu(hi_tile[c]); putc_('\n');
    if (n[c] != expect[c]) err++;
    if (n[c] && (lo[c] != want[c] || hi[c] != want[c])) err++;
  }
  puts_("all-pairs wrong-data cores "); putu(cores_wrong); putc_('\n');
  puts_("all-pairs slot used "); putu(used); puts_(" of "); putu(SLOT);
  puts_(" by core "); putu(used_by); puts_(", latest start "); putu(late); putc_('\n');
  puts_("reach "); putu(NUM_CORES); puts_(" cores x "); putu(NUM_TILES * NUM_BANKS);
  puts_(" banks, wrong "); putu(reach_err); putc_('\n');
  if (cores_wrong || reach_err || used >= SLOT) err++;
  return err;
}
