// MemPool test runtime: the control registers of the test system (Q-004
// reading 1, D-0008), the SPM's shared section, a sleeping barrier
// (SYNC-BAR-001) and enough printing to report a number.
#pragma once
#include <stdint.h>

#define CTRL_EOC     ((volatile uint32_t *)0x40000000u)
#define CTRL_WAKE    ((volatile uint32_t *)0x40000004u)
#define CTRL_PUTCHAR ((volatile uint32_t *)0x40000008u)
#define CTRL_NCORES  ((volatile uint32_t *)0x4000000Cu)
#define CTRL_ROC_FLUSH ((volatile uint32_t *)0x40000010u)
#define CTRL_ROC_START(i) ((volatile uint32_t *)(0x40000020u + 8u * (i)))
#define CTRL_ROC_END(i)   ((volatile uint32_t *)(0x40000024u + 8u * (i)))
#define BOOT_ROM     ((volatile uint32_t *)0x40010000u)

#define L1 __attribute__((section(".l1")))

static inline uint32_t hartid(void) {
  uint32_t r; asm volatile("csrr %0, mhartid" : "=r"(r)); return r;
}
static inline uint32_t rdcycle(void) {
  uint32_t r; asm volatile("csrr %0, mcycle" : "=r"(r)); return r;
}
static inline uint32_t rdinstret(void) {
  uint32_t r; asm volatile("csrr %0, minstret" : "=r"(r)); return r;
}
// The cycle classes of VER-CNT-001 (D-0035), mhpmcounter3..8 in this order;
// simulation only, a synthesized core reads them as zero.
enum { CNT_COMPUTE, CNT_CONTROL, CNT_SYNC, CNT_ICACHE, CNT_LSU, CNT_RAW, CNT_N };
static inline void rdcounters(uint32_t c[CNT_N]) {
  asm volatile("csrr %0, mhpmcounter3" : "=r"(c[0]));
  asm volatile("csrr %0, mhpmcounter4" : "=r"(c[1]));
  asm volatile("csrr %0, mhpmcounter5" : "=r"(c[2]));
  asm volatile("csrr %0, mhpmcounter6" : "=r"(c[3]));
  asm volatile("csrr %0, mhpmcounter7" : "=r"(c[4]));
  asm volatile("csrr %0, mhpmcounter8" : "=r"(c[5]));
}
// mcountinhibit's bits for the six: set, the classes stop counting
#define CNT_ALL (0x3fu << 3)
static inline void cnt_inhibit(uint32_t m) { asm volatile("csrw mcountinhibit, %0" :: "r"(m)); }
static inline void fence(void) { asm volatile("fence rw, rw" ::: "memory"); }

static void putc_(char c) { *CTRL_PUTCHAR = (uint32_t)c; }
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void putu(uint32_t v) {
  char b[11]; int n = 0;
  do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
  while (n) putc_(b[--n]);
}
static void puth(uint32_t v) {
  puts_("0x");
  for (int i = 7; i >= 0; i--) putc_("0123456789abcdef"[(v >> (4 * i)) & 0xf]);
}

// The barrier the runtime is required to provide (SYNC-BAR-001): an AMO on a
// shared counter, the last arrival resets it and wakes the cluster, everyone
// sleeps. The waker's own wake-up is kept pending (SYNC-WAKE-001), so its wfi
// returns at once.
extern volatile uint32_t barrier_count;
static void barrier(void) {
  uint32_t n = __atomic_fetch_add(&barrier_count, 1, __ATOMIC_ACQ_REL);
  if (n == NUM_CORES - 1) {
    barrier_count = 0;
    fence();
    *CTRL_WAKE = 0xffffffffu;
  }
  asm volatile("wfi" ::: "memory");
}

#define DEFINE_BARRIER L1 volatile uint32_t barrier_count;

// Xpulpimg, in the custom opcode space (Q-002 reading 1, D-0007)
static inline int32_t p_mac(int32_t acc, int32_t a, int32_t b) {
  asm volatile(".insn r 0x5b, 0, 0, %0, %1, %2" : "+r"(acc) : "r"(a), "r"(b));
  return acc;
}
static inline int32_t p_msu(int32_t acc, int32_t a, int32_t b) {
  asm volatile(".insn r 0x5b, 0, 1, %0, %1, %2" : "+r"(acc) : "r"(a), "r"(b));
  return acc;
}
// lw rd, 0(rs1); rs1 += 4
#define P_LW_INC(rd, ptr) \
  asm volatile(".insn i 0x0b, 2, %0, 4(%1)" : "=r"(rd), "+r"(ptr) :: "memory")
// sw rs2, 0(rs1); rs1 += 4
#define P_SW_INC(val, ptr) \
  asm volatile(".insn s 0x2b, 2, %1, 4(%0)" : "+r"(ptr) : "r"(val) : "memory")
