// Core 0 checks the instruction set against the RISC-V semantics
// (ISA-CONF-001): M's corner cases, the A extension at the banks
// (BANK-AMO-001, BANK-LRSC-001) and Xpulpimg (ISA-XPULP-001): every form of
// the memory group, the MACs and the ALU group, at their corners and on a
// pseudo-random sweep against the manual's formulas computed in base RV32IM.
// Every other core waits at the barrier.
#include "runtime.h"
DEFINE_BARRIER
L1 volatile int32_t amo_word;
L1 volatile int32_t lrsc_word;
L1 int32_t vec[8];
L1 uint8_t bytes[16];

static int fails;
static void check(int n, uint32_t got, uint32_t want) {
  if (got != want) { fails++; puts_("isa FAIL #"); putu(n); puts_(" got "); puth(got);
                     puts_(" want "); puth(want); putc_('\n'); }
}
#define OP(insn, a, b) ({ uint32_t r_, a_ = (a), b_ = (b); \
  asm volatile(insn " %0, %1, %2" : "=r"(r_) : "r"(a_), "r"(b_)); r_; })

// the manual's 16 x 16 formulas, exactly: the halves extended, rD and
// 2^(Is3-1) added, the sum shifted (D-0006)
static uint32_t ref16(int hh, int sgn, int rnd, int acc, uint32_t c, uint32_t a, uint32_t b, int n) {
  uint32_t ah = hh ? a >> 16 : a & 0xffff, bh = hh ? b >> 16 : b & 0xffff;
  int64_t x = sgn ? (int64_t)(int16_t)ah * (int16_t)bh : (int64_t)(ah * bh);
  if (acc) x += sgn ? (int64_t)(int32_t)c : (int64_t)c;
  if (rnd && n) x += (int64_t)1 << (n - 1);
  return (uint32_t)(sgn ? x >> n : (int64_t)((uint64_t)x >> n));
}
static int32_t refclip(int32_t x, int32_t lo, int32_t hi) { return x <= lo ? lo : x >= hi ? hi : x; }
static uint32_t lcg(uint32_t *s) { *s = *s * 1664525u + 1013904223u; return *s; }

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
  check(39, p_mac(0x7fffffff, 1, 1), 0x80000000);
  // the memory group: post-increment by Imm and by rs2/rs3, indexed, all widths
  { int32_t *p = vec, v0, v1;
    for (int i = 0; i < 8; i++) vec[i] = i * 11;
    P_LW_INC(v0, p); P_LW_INC(v1, p);
    check(43, v0, 0); check(44, v1, 11); check(45, (uint32_t)(p - vec), 2);
    int32_t *q = vec + 4;
    P_SW_INC(123, q); P_SW_INC(456, q);
    check(46, vec[4], 123); check(47, vec[5], 456); check(48, (uint32_t)(q - vec), 6); }
  { for (int i = 0; i < 16; i++) bytes[i] = (uint8_t)(0x81 + 0x11 * i);   // 81 92 a3 b4 c5 ...
    uint8_t *p = bytes; uint32_t v, inc = 3;
    CV_LOAD_PI("cv.lb", v, p, 1);   check(60, v, 0xffffff81); check(61, (uint32_t)(p - bytes), 1);
    CV_LOAD_PI("cv.lbu", v, p, -1); check(62, v, 0x92);       check(63, (uint32_t)(p - bytes), 0);
    CV_LOAD_PI("cv.lh", v, p, 2);   check(64, v, 0xffff9281);
    CV_LOAD_PI("cv.lhu", v, p, 2);  check(65, v, 0xb4a3);
    CV_LOAD_PR("cv.lw", v, p, inc); check(66, v, 0xf8e7d6c5); check(67, (uint32_t)(p - bytes), 7);
    CV_LOAD_PR("cv.lbu", v, p, inc); check(68, v, 0xf8);     check(69, (uint32_t)(p - bytes), 10);
    p = bytes + 2; inc = (uint32_t)-2;
    CV_LOAD_PR("cv.lh", v, p, inc); check(70, v, 0xffffb4a3); check(71, (uint32_t)(p - bytes), 0);
    p = bytes + 14;
    CV_LOAD_PR("cv.lhu", v, p, inc); check(72, v, 0x806f);    check(73, (uint32_t)(p - bytes), 12);
    CV_LOAD_PR("cv.lb", v, p, inc);  check(98, v, 0x4d);      check(99, (uint32_t)(p - bytes), 10);
    p = bytes;
    CV_LOAD_IX("cv.lw", v, p, 4);   check(74, v, 0xf8e7d6c5);
    CV_LOAD_IX("cv.lh", v, p, 6);   check(75, v, 0xfffff8e7);
    CV_LOAD_IX("cv.lhu", v, p, 2);  check(76, v, 0xb4a3);
    CV_LOAD_IX("cv.lb", v, p, 3);   check(77, v, 0xffffffb4);
    CV_LOAD_IX("cv.lbu", v, p, 3);  check(78, v, 0xb4);
    check(79, (uint32_t)(p - bytes), 0);
    // stores: Imm and register post-increment, indexed
    p = bytes;
    CV_STORE_PI("cv.sb", 0x11, p, 1); CV_STORE_PI("cv.sb", 0x22, p, 1);
    CV_STORE_PI("cv.sh", 0x4433, p, 2);
    check(80, *(volatile uint32_t *)bytes, 0x44332211); check(81, (uint32_t)(p - bytes), 4);
    inc = 4;
    CV_STORE_PR("cv.sw", 0xdeadbeef, p, inc); check(82, (uint32_t)(p - bytes), 8);
    CV_STORE_PR("cv.sh", 0x5566, p, inc);     check(83, (uint32_t)(p - bytes), 12);
    CV_STORE_PR("cv.sb", 0x77, p, inc);       check(84, (uint32_t)(p - bytes), 16);
    check(85, *(volatile uint32_t *)(bytes + 4), 0xdeadbeef);
    check(86, *(volatile uint16_t *)(bytes + 8), 0x5566); check(87, bytes[12], 0x77);
    p = bytes;
    CV_STORE_IX("cv.sw", 0x01020304, p, 12); CV_STORE_IX("cv.sh", 0xa0b0, p, 6);
    CV_STORE_IX("cv.sb", 0xcc, p, 1);
    check(88, *(volatile uint32_t *)(bytes + 12), 0x01020304);
    check(89, *(volatile uint32_t *)(bytes + 4), 0xa0b0beef); check(90, bytes[1], 0xcc);
    // rD == rs1: the loaded value wins over the incremented address (the manual)
    vec[0] = 0x1234;
    { uint32_t r = (uint32_t)vec;
      asm volatile(CV_MEM("cv.lw %0, (%0), 4") : "+r"(r) :: "memory"); check(91, r, 0x1234); } }
  // the ALU group
  check(100, CV_ALU1("cv.abs", -7), 7);
  check(101, CV_ALU1("cv.abs", 0x80000000), 0x80000000);
  check(102, CV_ALU2("cv.sle", -1, 0), 1);   check(103, CV_ALU2("cv.sleu", -1, 0), 0);
  check(104, CV_ALU2("cv.sle", 5, 5), 1);    check(105, CV_ALU2("cv.sleu", 6, 5), 0);
  check(106, CV_ALU2("cv.min", -1, 2), (uint32_t)-1); check(107, CV_ALU2("cv.minu", -1, 2), 2);
  check(108, CV_ALU2("cv.max", -1, 2), 2);   check(109, CV_ALU2("cv.maxu", -1, 2), (uint32_t)-1);
  check(110, CV_ALU1("cv.exths", 0x12348765), 0xffff8765);
  check(111, CV_ALU1("cv.exthz", 0x12348765), 0x8765);
  check(112, CV_ALU1("cv.extbs", 0x12348785), 0xffffff85);
  check(113, CV_ALU1("cv.extbz", 0x12348785), 0x85);
  check(114, CV_CLIP("cv.clip", 300, 8), 127); check(115, CV_CLIP("cv.clip", -300, 8), (uint32_t)-128);
  check(116, CV_CLIP("cv.clip", -5, 8), (uint32_t)-5);
  check(117, CV_CLIP("cv.clip", 5, 0), 0);    check(118, CV_CLIP("cv.clip", -5, 0), (uint32_t)-1);
  check(119, CV_CLIP("cv.clipu", -5, 8), 0);  check(120, CV_CLIP("cv.clipu", 300, 8), 127);
  check(121, CV_CLIP("cv.clipu", 5, 0), 0);   check(122, CV_CLIP("cv.clip", 0x7fffffff, 31), 0x3fffffff);
  check(123, CV_ALU2("cv.clipr", 300, 100), 100); check(124, CV_ALU2("cv.clipr", -300, 100), (uint32_t)-101);
  check(125, CV_ALU2("cv.clipr", 7, 0x80000064), 7);   // rs2's sign bit is cleared: bound 100
  check(126, CV_ALU2("cv.clipur", -3, 100), 0);  check(127, CV_ALU2("cv.clipur", 101, 100), 100);
  // the 16 x 16 multiplies and MACs, corners
  check(130, CV_MUL16("cv.mulsn", 0xffff8000, 0x00018000, 0), 0x40000000);
  check(131, CV_MUL16("cv.mulun", 0xffff, 0xffff, 0), 0xfffe0001);
  check(132, CV_MUL16("cv.mulhhsn", 0xfffe0000, 0x00030000, 1), (uint32_t)-3);
  check(133, CV_MUL16("cv.mulsrn", 3, 1, 1), 2);       // (3 + 1) >> 1
  check(134, CV_MUL16("cv.mulsrn", -3, 1, 1), (uint32_t)-1);
  check(135, CV_MAC16("cv.macun", 0xffffffff, 0xffff, 0xffff, 1), 0xffff0000);  // 34-bit sum
  check(136, CV_MAC16("cv.macsn", 0x7fffffff, 0x7fff, 0x7fff, 1), 0x5fff8000);
  check(137, CV_MAC16("cv.machhsrn", -10, 0x00050000, 0x00020000, 2), 0);
  // a sweep against the formulas
  { uint32_t s = 0x2a;
    for (int i = 0; i < 24; i++) {
      uint32_t a = lcg(&s), b = lcg(&s), c = lcg(&s), n = lcg(&s) >> 27;
      int f = 140 + 10 * (i % 6);
      check(f + 0, CV_MUL16("cv.mulsn", a, b, 7), ref16(0, 1, 0, 0, 0, a, b, 7));
      check(f + 1, CV_MUL16("cv.mulhhurn", a, b, 13), ref16(1, 0, 1, 0, 0, a, b, 13));
      check(f + 2, CV_MAC16("cv.macsrn", c, a, b, 31), ref16(0, 1, 1, 1, c, a, b, 31));
      check(f + 3, CV_MAC16("cv.machhun", c, a, b, 3), ref16(1, 0, 0, 1, c, a, b, 3));
      check(f + 4, CV_MAC16("cv.machhsrn", c, a, b, 16), ref16(1, 1, 1, 1, c, a, b, 16));
      check(f + 5, p_mac(c, a, b), c + a * b);
      check(f + 6, p_msu(c, a, b), c - a * b);
      check(f + 7, CV_ALU2("cv.clipr", a, n << 8), refclip(a, -(int32_t)(n << 8) - 1, n << 8));
      check(f + 8, CV_ALU2("cv.min", a, b), (int32_t)a < (int32_t)b ? a : b);
      check(f + 9, CV_ALU2("cv.maxu", a, b), a < b ? b : a);
    } }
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
