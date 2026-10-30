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

// Xpulpimg: the CORE-V memory, MAC and ALU groups under the CV32E40P manual's
// mnemonics (ISA-XPULP-001, D-0003), which the build's -march admits. The
// compilers assemble them but generate none, so the kernels call these.
static inline int32_t p_mac(int32_t acc, int32_t a, int32_t b) {     // acc + a*b
  asm volatile("cv.mac %0, %1, %2" : "+r"(acc) : "r"(a), "r"(b));
  return acc;
}
static inline int32_t p_msu(int32_t acc, int32_t a, int32_t b) {     // acc - a*b
  asm volatile("cv.msu %0, %1, %2" : "+r"(acc) : "r"(a), "r"(b));
  return acc;
}
// the 16 x 16 forms, Is3 a constant 0..31: CV_MUL16("cv.mulsrn", a, b, 4)
#define CV_MUL16(mn, a, b, is3) ({ uint32_t r_; \
  asm volatile(mn " %0, %1, %2, %3" : "=r"(r_) : "r"(a), "r"(b), "i"(is3)); r_; })
#define CV_MAC16(mn, acc, a, b, is3) ({ uint32_t r_ = (acc); \
  asm volatile(mn " %0, %1, %2, %3" : "+r"(r_) : "r"(a), "r"(b), "i"(is3)); r_; })
// the ALU group: CV_ALU1("cv.abs", x), CV_ALU2("cv.max", x, y), CV_CLIP("cv.clip", x, 8)
#define CV_ALU1(mn, a) ({ uint32_t r_; asm volatile(mn " %0, %1" : "=r"(r_) : "r"(a)); r_; })
#define CV_ALU2(mn, a, b) ({ uint32_t r_; \
  asm volatile(mn " %0, %1, %2" : "=r"(r_) : "r"(a), "r"(b)); r_; })
#define CV_CLIP(mn, a, is2) ({ uint32_t r_; \
  asm volatile(mn " %0, %1, %2" : "=r"(r_) : "r"(a), "i"(is2)); r_; })
static inline int32_t cv_max(int32_t a, int32_t b) { return (int32_t)CV_ALU2("cv.max", a, b); }
static inline int32_t cv_min(int32_t a, int32_t b) { return (int32_t)CV_ALU2("cv.min", a, b); }
// post-increment loads and stores: rd = *ptr; ptr += inc (a constant, or a
// register for the _R forms), in bytes. GCC's driver does not take xcvmem in
// -march, though its assembler knows the group, so each one enables it.
#define CV_MEM(insn) ".option push\n.option arch, +xcvmem\n" insn "\n.option pop"
#define CV_LOAD_PI(mn, rd, ptr, inc) \
  asm volatile(CV_MEM(mn " %0, (%1), %2") : "=r"(rd), "+r"(ptr) : "i"(inc) : "memory")
#define CV_LOAD_PR(mn, rd, ptr, inc) \
  asm volatile(CV_MEM(mn " %0, (%1), %2") : "=&r"(rd), "+r"(ptr) : "r"(inc) : "memory")
#define CV_LOAD_IX(mn, rd, base, idx) \
  asm volatile(CV_MEM(mn " %0, %2(%1)") : "=r"(rd) : "r"(base), "r"(idx) : "memory")
#define CV_STORE_PI(mn, val, ptr, inc) \
  asm volatile(CV_MEM(mn " %1, (%0), %2") : "+r"(ptr) : "r"(val), "i"(inc) : "memory")
#define CV_STORE_PR(mn, val, ptr, inc) \
  asm volatile(CV_MEM(mn " %1, (%0), %2") : "+r"(ptr) : "r"(val), "r"(inc) : "memory")
#define CV_STORE_IX(mn, val, base, idx) \
  asm volatile(CV_MEM(mn " %0, %2(%1)") :: "r"(val), "r"(base), "r"(idx) : "memory")
// lw rd, 0(rs1); rs1 += 4 -- and sw
#define P_LW_INC(rd, ptr)  CV_LOAD_PI("cv.lw", rd, ptr, 4)
#define P_SW_INC(val, ptr) CV_STORE_PI("cv.sw", val, ptr, 4)
