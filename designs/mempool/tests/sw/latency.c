// Zero-load round-trip latency (ICN-LAT-001, VER-LAT-001): core 0 times a
// load followed by an instruction that uses it, to a bank in its own tile, in
// another tile of its group, and in a tile of another group. With no
// forwarding (D-0007) the pair costs latency + 3 cycles between the two
// cycle-counter reads; the program reports the latency and checks 1/3/5.
#include "runtime.h"
DEFINE_BARRIER

#define TILE_BITS_ (TILE_BITS)
static uint32_t addr_of(uint32_t tile, uint32_t bank, uint32_t row) {
  return (row << (2 + BANK_BITS + TILE_BITS_)) | (tile << (2 + BANK_BITS)) | (bank << 2);
}

static uint32_t timed_load(uint32_t a) {
  uint32_t c0, c1, v, u;
  for (int k = 0; k < 2; k++)      // the second pass runs from the L0
    asm volatile(".balign 32\n\t"
                 "csrr %0, mcycle\n\t"
                 "lw   %2, 0(%4)\n\t"
                 "add  %3, %2, zero\n\t"
                 "csrr %1, mcycle\n\t"
                 : "=&r"(c0), "=&r"(c1), "=&r"(v), "=&r"(u) : "r"(a) : "memory");
  return c1 - c0 - 3;
}

int main(uint32_t id) {
  if (id != 0) { barrier(); return 0; }
  const uint32_t row = (1u << SEQ_BITS) + 1;     // the interleaved region
  uint32_t want[3] = {1, 3, 5}, tiles[3], err = 0;
  tiles[0] = 0;                                  // this tile
  tiles[1] = (TILES_PER_GROUP > 1) ? 1 : 0;      // another tile of group 0
  tiles[2] = (NUM_TILES > TILES_PER_GROUP) ? TILES_PER_GROUP : 0;  // group 1
  const char *name[3] = {"local", "group", "remote-group"};
  for (int k = 0; k < 3; k++) {
    if (k > 0 && tiles[k] == 0) continue;
    uint32_t l = timed_load(addr_of(tiles[k], 5, row));
    puts_("latency "); puts_(name[k]); putc_(' '); putu(l); puts_(" cycles\n");
    if (l != want[k]) err++;
  }
  barrier();
  return err;
}
