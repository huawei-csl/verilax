// The shared view (ICN-REACH-001, ADDR-VIEW-001): every core writes words,
// halfwords and bytes spread over every bank of every tile, and after a
// barrier every core checks what a different core wrote. Then each core
// walks its own sequential region (ADDR-HYB-001).
#include "runtime.h"
DEFINE_BARRIER
#define WORDS (NUM_CORES * 48)
L1 volatile uint32_t words[WORDS];
L1 volatile uint16_t halves[NUM_CORES * 16];
L1 volatile uint8_t  bytes[NUM_CORES * 16];
L1 volatile uint32_t errors;

static uint32_t pat(uint32_t i) { return i * 2654435761u ^ 0x5a5a1234u; }

int main(uint32_t id) {
  for (uint32_t i = id; i < WORDS; i += NUM_CORES) words[i] = pat(i);
  for (uint32_t i = id; i < NUM_CORES * 16; i += NUM_CORES) {
    halves[i] = (uint16_t)(pat(i) >> 7);
    bytes[i]  = (uint8_t)(pat(i) >> 3);
  }
  barrier();
  uint32_t other = (id + 1) % NUM_CORES, err = 0;
  for (uint32_t i = other; i < WORDS; i += NUM_CORES) if (words[i] != pat(i)) err++;
  for (uint32_t i = other; i < NUM_CORES * 16; i += NUM_CORES) {
    if (halves[i] != (uint16_t)(pat(i) >> 7)) err++;
    if (bytes[i]  != (uint8_t)(pat(i) >> 3)) err++;
    if ((int8_t)bytes[i] != (int8_t)(uint8_t)(pat(i) >> 3)) err++;
  }
  // this core's slice of its tile's sequential region, below its stack
  volatile uint32_t *seq = (volatile uint32_t *)
      ((id / CORES_PER_TILE) * SEQ_BYTES + (id % CORES_PER_TILE) * (SEQ_BYTES / CORES_PER_TILE));
  for (uint32_t i = 0; i < 16; i++) seq[i] = pat(i + 1000 * id);
  for (uint32_t i = 0; i < 16; i++) if (seq[i] != pat(i + 1000 * id)) err++;
  if (err) __atomic_fetch_add(&errors, err, __ATOMIC_RELAXED);
  barrier();
  if (id == 0) { puts_("spm errors "); putu(errors); putc_('\n'); return errors != 0; }
  return 0;
}
