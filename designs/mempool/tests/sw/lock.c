// A spin lock under contention (BANK-AMO-001): every core takes the lock with
// amoswap.w.aq and releases it with a fenced store, fifty times, around a
// plain increment of a shared counter; the count is exact and nobody hangs.
#include "runtime.h"
DEFINE_BARRIER
L1 volatile uint32_t lk, count;

int main(uint32_t id) {
  barrier();
  for (int i = 0; i < 50; i++) {
    while (__atomic_exchange_n(&lk, 1, __ATOMIC_ACQUIRE)) ;
    count = count + 1;
    __atomic_store_n(&lk, 0, __ATOMIC_RELEASE);
  }
  barrier();
  if (id != 0) return 0;
  puts_("lock count "); putu(count); puts_(count == 50 * NUM_CORES ? " ok\n" : " FAIL\n");
  return count != 50 * NUM_CORES;
}
