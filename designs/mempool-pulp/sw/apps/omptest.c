// The OpenMP runtime's directives, each checked (RT-OMP-001): a static and a
// dynamic loop, a reduction, critical, master, single, atomic and barrier, and
// two parallel regions in a row.
#include "app.h"
#define N (8 * NUM_CORES + 3)
L1 int32_t a[N];
L1 volatile int32_t hits[NUM_CORES];
L1 int32_t sum, crit, mast, sing, atom, after;     // in L1: an AMO to L2 is not atomic (D-0019)

static void par(void) {
#pragma omp parallel for schedule(static)
  for (int i = 0; i < N; i++) a[i] = i;
#pragma omp parallel for schedule(dynamic, 3) reduction(+ : sum)
  for (int i = 0; i < N; i++) { a[i] += 1; sum += a[i]; hits[omp_get_thread_num()]++; }
#pragma omp parallel
  {
#pragma omp critical
    crit++;
#pragma omp master
    mast++;
#pragma omp single
    sing++;
#pragma omp atomic
    atom += 2;
#pragma omp barrier
#pragma omp master
    after = atom;
  }
}
static void ser(void) {}
static int check(void) {
  int err = 0;
  for (int i = 0; i < N; i++) if (a[i] != i + 1) { err |= 1; break; }
  if (sum != N * (N + 1) / 2) err |= 2;
  if (crit != NUM_CORES || mast != 1 || sing != 1) err |= 4;
  if (atom != 2 * NUM_CORES || after != 2 * NUM_CORES) err |= 8;
  int busy = 0;
  for (int i = 0; i < NUM_CORES; i++) busy += hits[i] > 0;
  if (busy < 2) err |= 16;                      // the dynamic loop was shared
  return err;
}
APP_MAIN("omptest", no_setup, par, ser, check)
