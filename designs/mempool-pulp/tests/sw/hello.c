// Every core runs, learns its ID, adds it into a shared counter with an AMO,
// and meets the others at a sleeping barrier (ISA-SET-001, SYNC-BAR-001).
#include "runtime.h"
DEFINE_BARRIER
L1 volatile uint32_t sum;
L1 volatile uint32_t seen[(NUM_CORES + 31) / 32];

int main(uint32_t id) {
  if (id == 0) { puts_("hello from "); putu(*CTRL_NCORES); puts_(" cores\n"); }
  __atomic_fetch_add(&sum, id + 1, __ATOMIC_RELAXED);
  __atomic_fetch_or(&seen[id / 32], 1u << (id % 32), __ATOMIC_RELAXED);
  barrier();
  if (id != 0) return 0;
  int err = 0;
  if (sum != NUM_CORES * (NUM_CORES + 1) / 2) err |= 1;
  for (uint32_t i = 0; i < NUM_CORES; i++)
    if (!((seen[i / 32] >> (i % 32)) & 1)) err |= 2;
  puts_("sum "); putu(sum); puts_(err ? " FAIL\n" : " ok\n");
  return err;
}
