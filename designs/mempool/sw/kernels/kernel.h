// What the five kernels share (RT-KERN-001, D-0018): the interleaved data
// region and its geometry, the per-core column ownership the local kernels
// use, timing of the parallel region, and the self-check every kernel ends in.
//
// The shared words (.l1) live at the bottom of tile 0's sequential region,
// below core 0's stack (link.ld): at the design point the data sets fill the
// interleaved region to the byte (D-0012).
//
// Sizes are weak-scaled from the design point (DEF-WEAK-001): every core does
// the work one of the paper's 256 does, so the reduced simulation clusters run
// the paper's per-core problem and the 256-core cluster the paper's whole one.
#ifndef KERNEL_H
#define KERNEL_H
#include "runtime.h"
DEFINE_BARRIER

#define WORDS_PER_LINE (NUM_TILES * 16)             // one line of the interleaved SPM
#define DATA_BASE      (NUM_TILES * SEQ_BYTES)       // the interleaved region's first byte
#define WPC            (16 / CORES_PER_TILE)        // words of a tile's run each core owns
#define TILE_OF(id)    ((id) / CORES_PER_TILE)
#define SLOT_OF(id)    ((id) % CORES_PER_TILE)

L1 volatile uint32_t kernel_errors;
L1 volatile uint32_t kernel_t0, kernel_t1;

// SYS-BOOT-001: the runtime caches the binary and its constants in the RO
// caches — core 0 sets region 0 over them, flushes, and every core waits
extern char __ro_end[];
static inline void kernel_init(uint32_t id) {
  if (id == 0) {
    *CTRL_ROC_START(0) = 0x80000000u;
    *CTRL_ROC_END(0)   = (uint32_t)__ro_end;
    *CTRL_ROC_FLUSH = 1;
    fence();
  }
  barrier();
}

// core 0 times the parallel region from the barrier that starts it to the
// final barrier that ends it (RT-KERN-001)
static inline void region_begin(uint32_t id) {
  barrier();
  if (id == 0) kernel_t0 = rdcycle();
}
static inline void region_end(uint32_t id) {
  barrier();
  if (id == 0) kernel_t1 = rdcycle();
}
static inline void fail(uint32_t bit) { __atomic_fetch_or(&kernel_errors, bit, __ATOMIC_RELAXED); }

// core 0 reports: cycles and OP/cycle of the region, and the self-check
static inline int report(uint32_t id, const char *name, uint32_t ops) {
  barrier();
  if (id != 0) return 0;
  uint32_t cyc = kernel_t1 - kernel_t0;
  puts_(name); puts_(" cycles "); putu(cyc); puts_(" ops "); putu(ops);
  puts_(" op/cycle x100 "); putu(ops / cyc * 100 + (ops % cyc) * 100 / cyc);
  puts_(kernel_errors ? " FAIL " : " ok "); putu(kernel_errors); puts_("\n");
  return kernel_errors;
}
#endif
