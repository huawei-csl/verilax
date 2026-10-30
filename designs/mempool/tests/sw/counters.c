// The cycle classification of VER-CNT-001 (D-0035): six counters, one per
// class, whose sum is mcycle; a burst of register-register arithmetic lands
// in compute, a core waiting at the barrier for a late core 0 in sync, and
// mcountinhibit stops them all.
#include "runtime.h"
DEFINE_BARRIER
L1 volatile uint32_t err_mask;

#define SKEW 16   // cycles between the first and the last of seven CSR reads

static uint32_t sum6(const uint32_t c[CNT_N]) {
  uint32_t s = 0;
  for (int i = 0; i < CNT_N; i++) s += c[i];
  return s;
}

int main(uint32_t id) {
  uint32_t a[CNT_N], b[CNT_N], m, err = 0;

  // every cycle since reset is in exactly one class
  m = rdcycle();
  rdcounters(a);
  if (sum6(a) < m || sum6(a) > m + SKEW) err |= 1;

  // 64 adds and 64 multiplies, all compute
  uint32_t x = id + 3, y = id + 5;
  rdcounters(a);
  asm volatile(".rept 64\n\tadd %0, %0, %1\n\tmul %1, %1, %0\n\t.endr" : "+r"(x), "+r"(y));
  rdcounters(b);
  if (b[CNT_COMPUTE] - a[CNT_COMPUTE] < 128) err |= 2;

  // core 0 arrives late: everyone else sleeps through it
  if (id == 0) for (volatile int i = 0; i < 100; i++) ;
  rdcounters(a);
  barrier();
  rdcounters(b);
  if (id != 0 && b[CNT_SYNC] - a[CNT_SYNC] < 100) err |= 4;

  // inhibited, nothing counts; released, everything does again
  cnt_inhibit(CNT_ALL);
  rdcounters(a);
  for (volatile int i = 0; i < 20; i++) ;
  rdcounters(b);
  cnt_inhibit(0);
  if (sum6(b) != sum6(a)) err |= 8;
  rdcounters(b);
  if (sum6(b) <= sum6(a)) err |= 16;

  __atomic_fetch_or(&err_mask, err, __ATOMIC_RELAXED);
  barrier();
  if (id != 0) return 0;
  puts_("counters x"); putu(x + y);
  puts_(" err "); putu(err_mask); puts_(err_mask ? " FAIL\n" : " ok\n");
  return err_mask;
}
