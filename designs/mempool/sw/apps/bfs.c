// Breadth-first search, OpenMP (RT-APP-001, D-0029): a random graph of 32
// vertices per core — 8 192 at 256 cores — each with 16 out-edges, seeded.
// All cores search the current level in parallel, claiming a vertex with
// amoswap.w on its claimed flag — not LR/SC, which livelocks under contention
// (Q-013) — and appending it to the next level's queue with amoadd.w; a
// barrier between levels.
#include "app.h"
#define V (32 * NUM_CORES)
#define DEG 16
L1 int32_t adj[V * DEG];
L1 volatile int32_t level[V], claimed[V];
L1 int32_t q0[V], q1[V], ref[V];
L1 volatile int32_t qn;
L1 int32_t nf, depth;

static void build(void) {
  uint32_t s = 12345u;
  for (int i = 0; i < V * DEG; i++) { s = s * 1664525u + 1013904223u; adj[i] = (int32_t)((s >> 8) % V); }
}
static void par(void) {
  for (int i = 0; i < V; i++) { level[i] = -1; claimed[i] = 0; }
  level[0] = 0; claimed[0] = 1; q0[0] = 0; nf = 1; depth = 0;
#pragma omp parallel
  {
    while (nf > 0) {
      int32_t *cur = (depth & 1) ? q1 : q0, *nxt = (depth & 1) ? q0 : q1;
#pragma omp for schedule(dynamic, 4)
      for (int i = 0; i < nf; i++) {
        const int32_t u = cur[i];
        for (int e = 0; e < DEG; e++) {
          const int32_t v = adj[u * DEG + e];
          if (level[v] == -1 && __atomic_exchange_n(&claimed[v], 1, __ATOMIC_RELAXED) == 0) {
            level[v] = depth + 1;
            nxt[__atomic_fetch_add(&qn, 1, __ATOMIC_RELAXED)] = v;
          }
        }
      }
#pragma omp single
      { nf = qn; qn = 0; depth++; }
    }
  }
}
static void ser(void) {
  for (int i = 0; i < V; i++) ref[i] = -1;
  int32_t *cur = q0, *nxt = q1, n = 1, d = 0;
  ref[0] = 0; cur[0] = 0;
  while (n > 0) {
    int32_t m = 0;
    for (int i = 0; i < n; i++)
      for (int e = 0; e < DEG; e++) {
        const int32_t v = adj[cur[i] * DEG + e];
        if (ref[v] == -1) { ref[v] = d + 1; nxt[m++] = v; }
      }
    int32_t *t = cur; cur = nxt; nxt = t; n = m; d++;
  }
}
static int check(void) {
  int reached = 0;
  for (int i = 0; i < V; i++) { if (level[i] != ref[i]) return 1; reached += ref[i] >= 0; }
  return reached < V / 2 ? 2 : 0;
}
APP_MAIN("bfs", build, par, ser, check)
