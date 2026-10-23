// Core 0 checks the instruction set against the RISC-V semantics
// (ISA-CONF-001): M's corner cases, the A extension at the banks
// (BANK-AMO-001, BANK-LRSC-001) and the Xpulpimg MAC and post-increment
// accesses (ISA-XPULP-001). Every other core waits at the barrier.
#include "runtime.h"
DEFINE_BARRIER
L1 volatile int32_t amo_word;
L1 volatile int32_t lrsc_word;
L1 int32_t vec[8];

static int fails;
static void check(int n, uint32_t got, uint32_t want) {
  if (got != want) { fails++; puts_("isa FAIL #"); putu(n); puts_(" got "); puth(got);
                     puts_(" want "); puth(want); putc_('\n'); }
}
#define OP(insn, a, b) ({ uint32_t r_, a_ = (a), b_ = (b); \
  asm volatile(insn " %0, %1, %2" : "=r"(r_) : "r"(a_), "r"(b_)); r_; })

int main(uint32_t id) {
  if (id != 0) { barrier(); return 0; }
  // M
  check(1,  OP("mul",    7, 6), 42);
  check(2,  OP("mul",    0xffffffff, 0xffffffff), 1);
  check(3,  OP("mulh",   0x80000000, 0x80000000), 0x40000000);
  check(4,  OP("mulhu",  0xffffffff, 0xffffffff), 0xfffffffe);
  check(5,  OP("mulhsu", 0xffffffff, 0xffffffff), 0xffffffff);
  check(6,  OP("mulh",   0xfffffffe, 3), 0xffffffff);
  check(7,  OP("div",    (uint32_t)-20, 3), (uint32_t)-6);
  check(8,  OP("rem",    (uint32_t)-20, 3), (uint32_t)-2);
  check(9,  OP("divu",   20, 3), 6);
  check(10, OP("remu",   20, 3), 2);
  check(11, OP("div",    5, 0), 0xffffffff);
  check(12, OP("rem",    5, 0), 5);
  check(13, OP("divu",   5, 0), 0xffffffff);
  check(14, OP("div",    0x80000000, (uint32_t)-1), 0x80000000);
  check(15, OP("rem",    0x80000000, (uint32_t)-1), 0);
  check(16, OP("div",    7, (uint32_t)-2), (uint32_t)-3);
  check(17, OP("rem",    (uint32_t)-7, (uint32_t)-2), (uint32_t)-1);
  // AMOs, executed in the bank
  amo_word = 10;
  check(20, __atomic_fetch_add(&amo_word, 5, __ATOMIC_RELAXED), 10);
  check(21, __atomic_exchange_n(&amo_word, -3, __ATOMIC_RELAXED), 15);
  check(22, __atomic_fetch_and(&amo_word, 0xff, __ATOMIC_RELAXED), (uint32_t)-3);
  check(23, __atomic_fetch_or(&amo_word, 0x100, __ATOMIC_RELAXED), 0xfd);
  check(24, __atomic_fetch_xor(&amo_word, 0x1ff, __ATOMIC_RELAXED), 0x1fd);
  check(25, amo_word, 0x2);
  { uint32_t r; int32_t v = -5;
    asm volatile("amomin.w %0, %2, (%1)"  : "=r"(r) : "r"(&amo_word), "r"(v) : "memory"); check(26, r, 2);
    asm volatile("amomax.w %0, %2, (%1)"  : "=r"(r) : "r"(&amo_word), "r"(7) : "memory"); check(27, r, (uint32_t)-5);
    asm volatile("amominu.w %0, %2, (%1)" : "=r"(r) : "r"(&amo_word), "r"(9) : "memory"); check(28, r, 7);
    asm volatile("amomaxu.w %0, %2, (%1)" : "=r"(r) : "r"(&amo_word), "r"(-1) : "memory"); check(29, r, 7);
    check(30, amo_word, 0xffffffff); }
  // LR/SC: success, then failure without a reservation, then failure after a store
  { uint32_t v, sc;
    lrsc_word = 100;
    asm volatile("lr.w %0, (%1)" : "=r"(v) : "r"(&lrsc_word) : "memory");
    asm volatile("sc.w %0, %2, (%1)" : "=r"(sc) : "r"(&lrsc_word), "r"(v + 1) : "memory");
    check(31, sc, 0); check(32, lrsc_word, 101);
    asm volatile("sc.w %0, %2, (%1)" : "=r"(sc) : "r"(&lrsc_word), "r"(7) : "memory");
    check(33, sc != 0, 1); check(34, lrsc_word, 101);
    asm volatile("lr.w %0, (%1)" : "=r"(v) : "r"(&lrsc_word) : "memory");
    lrsc_word = 55;
    asm volatile("sc.w %0, %2, (%1)" : "=r"(sc) : "r"(&lrsc_word), "r"(9) : "memory");
    check(35, sc != 0, 1); check(36, lrsc_word, 55); }
  // Xpulpimg
  check(40, p_mac(10, 6, 7), 52);
  check(41, p_mac(-1, -3, 5), (uint32_t)-16);
  check(42, p_msu(100, 6, 7), 58);
  { int32_t *p = vec, v0, v1;
    for (int i = 0; i < 8; i++) vec[i] = i * 11;
    P_LW_INC(v0, p); P_LW_INC(v1, p);
    check(43, v0, 0); check(44, v1, 11); check(45, (uint32_t)(p - vec), 2);
    int32_t *q = vec + 4;
    P_SW_INC(123, q); P_SW_INC(456, q);
    check(46, vec[4], 123); check(47, vec[5], 456); check(48, (uint32_t)(q - vec), 6); }
  // sub-word loads, sign and zero extension
  { volatile uint32_t *w = (volatile uint32_t *)&vec[7];
    *w = 0x80ff7f01;
    check(50, *(volatile int8_t *)((char *)w + 2), 0xffffffff);
    check(51, *(volatile uint8_t *)((char *)w + 3), 0x80);
    check(52, *(volatile int16_t *)((char *)w + 2), 0xffff80ff);
    check(53, *(volatile uint16_t *)((char *)w + 0), 0x7f01); }
  puts_(fails ? "isa FAIL\n" : "isa ok\n");
  barrier();
  return fails;
}
