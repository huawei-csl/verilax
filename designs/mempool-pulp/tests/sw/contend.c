// Contention (ICN-ARB-001, BANK-AMO-001): every core hammers one counter with
// AMOs and one bank with stores and loads, so every crossbar output
// arbitrates every cycle and banks hold responses the network cannot take.
// The counter must come out exact and no core may starve.
#include "runtime.h"
DEFINE_BARRIER
#define ROUNDS 64
L1 volatile uint32_t counter;
L1 volatile uint32_t done_mask;
// NUM_TILES * 16 words apart = the same bank of the same tile
L1 volatile uint32_t slab[NUM_CORES * NUM_TILES * 16 + 1];
L1 volatile uint32_t errors;

int main(uint32_t id) {
  volatile uint32_t *mine = &slab[id * NUM_TILES * 16];
  uint32_t err = 0;
  for (uint32_t r = 0; r < ROUNDS; r++) {
    __atomic_fetch_add(&counter, 1, __ATOMIC_RELAXED);
    *mine = r * 1000 + id;
    if (*mine != r * 1000 + id) err++;
  }
  __atomic_fetch_or(&done_mask, 1u << (id % 32), __ATOMIC_RELAXED);
  if (err) __atomic_fetch_add(&errors, err, __ATOMIC_RELAXED);
  barrier();
  if (id != 0) return 0;
  uint32_t want = NUM_CORES * ROUNDS;
  puts_("contend counter "); putu(counter); puts_(" of "); putu(want);
  puts_(", errors "); putu(errors); putc_('\n');
  return counter != want || errors != 0;
}
