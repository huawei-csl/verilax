// The group's read-only cache (ROC-CACHE-001, ROC-PIPE-001): an L2 array read
// with the cache off, then cached — a cold pass that misses and a warm pass
// that hits, faster than the bypass; a write to L2 the cache does not see
// until a flush; and every core reading the same lines at once, so misses to
// a line in flight are joined (D-0017 item 3, SYS-CTRL-001). A flush is a
// store to the system; a load after it sees the flush only once it is fenced.
#include "runtime.h"
DEFINE_BARRIER
#define LINES 32                       // one word read per 64-byte line
volatile uint32_t arr[LINES * 16] __attribute__((aligned(64)));   // in L2
L1 volatile uint32_t errors;

static uint32_t pass(uint32_t *sum) {
  uint32_t t0 = rdcycle(), s = 0;
  for (uint32_t i = 0; i < LINES; i++) s += arr[16 * i + (i & 15)];
  *sum = s;
  return rdcycle() - t0;
}

int main(uint32_t id) {
  uint32_t expect = 0, s;
  if (id == 0) {
    for (uint32_t i = 0; i < LINES * 16; i++) arr[i] = 3 * i + 1;
    fence();
    for (uint32_t i = 0; i < LINES; i++) expect += 3 * (16 * i + (i & 15)) + 1;
    int err = 0;
    uint32_t off = pass(&s);  if (s != expect) err |= 1;
    *CTRL_ROC_START(0) = (uint32_t)arr;
    *CTRL_ROC_END(0)   = (uint32_t)arr + sizeof(arr);
    *CTRL_ROC_FLUSH = 1; fence();   // the flush is a store: fence it
    uint32_t cold = pass(&s); if (s != expect) err |= 2;
    uint32_t warm = pass(&s); if (s != expect) err |= 4;
    if (!(warm < off && warm < cold)) err |= 8;
    arr[0] = 0xdead;                   // through the bypass to L2
    fence();
    if (arr[0] != 1) err |= 16;        // the cache still holds the old line
    *CTRL_ROC_FLUSH = 1; fence();   // the flush is a store: fence it
    if (arr[0] != 0xdead) err |= 32;   // the flush made it miss
    arr[0] = 1;
    *CTRL_ROC_FLUSH = 1; fence();   // the flush is a store: fence it
    puts_("roc off "); putu(off); puts_(" cold "); putu(cold); puts_(" warm "); putu(warm);
    puts_(err ? " FAIL\n" : " ok\n");
    errors = err;
  }
  barrier();
  // every core at once: the lines are cold after the last flush
  expect = 0;
  for (uint32_t i = 0; i < LINES; i++) expect += 3 * (16 * i + (i & 15)) + 1;
  pass(&s);
  if (s != expect) __atomic_fetch_or(&errors, 64, __ATOMIC_RELAXED);
  barrier();
  return id == 0 ? errors : 0;
}
