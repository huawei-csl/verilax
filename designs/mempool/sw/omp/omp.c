// The OpenMP runtime: the __kmpc_* entry points Clang emits (omp.h, D-0029).
//
// Every store a woken core will look at is fenced before the wake-up store:
// the two travel different paths, and a wake-up that arrives first is spent.
//
// Fork: the master stores the outlined function and its arguments, bumps the
// job generation and wakes every core; each runs the function as its thread,
// then all meet at the join barrier. Every wait loops on a generation word,
// because a wake-up that finds a core awake is kept (D-0010 item 7) and
// returns a later wfi early. Loops: static schedules are divided by
// arithmetic; dynamic ones take chunks from one shared counter with amoadd.w.
// Critical sections and reductions share one spin lock.
#include "runtime.h"
#include "omp.h"
#include <stdarg.h>

typedef void (*micro_t)(int32_t *, int32_t *, ...);
#define MAX_ARGS 10

L1 volatile micro_t  omp_fn;
L1 volatile int32_t  omp_argc;
L1 void *volatile    omp_args[MAX_ARGS];
L1 volatile uint32_t omp_gen;                    // one more per fork
L1 volatile uint32_t ob_count, ob_gen;           // the team barrier
L1 volatile uint32_t omp_lock;
L1 volatile int32_t  dyn_next, dyn_ub, dyn_st, dyn_chunk;
L1 volatile uint32_t dyn_arrive, dyn_ready;      // arrivals at dynamic loops; the loop set up
L1 volatile uint32_t single_arrive;
L1 uint32_t          my_dyn[NUM_CORES];

// With -DOMP_STATS, where each core's cycles and instructions go inside a
// parallel region (D-0037, VER-APP-001's losses). Each core keeps its counts at
// the low end of its own stack share, so counting sends nothing over the
// interconnect; the guard is what a stack grown that far would overwrite first.
#ifdef OMP_STATS
L1 volatile uint32_t omp_fork_stamp;
#define STAT_GUARD 0x57a7c0deu
#define IN(c, i) const uint32_t c = rdcycle(), i = rdinstret()
#define OUT(c, i, field) do { omp_stats_t *st_ = stats(); st_->field += rdcycle() - (c); \
                              st_->ins_runtime += rdinstret() - (i); } while (0)
typedef struct { uint32_t barrier, sched, wake, region, ins_region, ins_runtime, guard; } omp_stats_t;
static inline omp_stats_t *stats_of(uint32_t id) {
  const uint32_t share = SEQ_BYTES / CORES_PER_TILE;
  // + 16: tile 0's last core would otherwise be at address 0, a null pointer to the compiler
  return (omp_stats_t *)((id / CORES_PER_TILE + 1) * SEQ_BYTES - (id % CORES_PER_TILE + 1) * share + 16);
}
static inline omp_stats_t *stats(void) { return stats_of(hartid()); }
#else
#define IN(c, i)
#define OUT(c, i, field)
#endif

int omp_get_thread_num(void) { return (int)hartid(); }
int omp_get_num_threads(void) { return NUM_CORES; }

static void team_barrier(void) {
  IN(c_, i_);
  uint32_t g = ob_gen;
  if (__atomic_fetch_add(&ob_count, 1, __ATOMIC_ACQ_REL) == NUM_CORES - 1) {
    ob_count = 0;
    ob_gen = g + 1;
    fence();                                   // the new generation before the wake-up
    *CTRL_WAKE = 0xffffffffu;
  } else {
    while (ob_gen == g) asm volatile("wfi" ::: "memory");
  }
  OUT(c_, i_, barrier);
}

static void run_job(uint32_t id) {
  int32_t gtid = (int32_t)id, btid = (int32_t)id;
  void *const *a = (void *const *)omp_args;
  micro_t f = omp_fn;
  switch (omp_argc) {
    case 0: f(&gtid, &btid); break;
    case 1: f(&gtid, &btid, a[0]); break;
    case 2: f(&gtid, &btid, a[0], a[1]); break;
    case 3: f(&gtid, &btid, a[0], a[1], a[2]); break;
    case 4: f(&gtid, &btid, a[0], a[1], a[2], a[3]); break;
    case 5: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4]); break;
    case 6: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4], a[5]); break;
    case 7: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4], a[5], a[6]); break;
    case 8: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]); break;
    case 9: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8]); break;
    default: f(&gtid, &btid, a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7], a[8], a[9]); break;
  }
}

// a worker reads the job generation before the start barrier, and the master
// forks only after it, so no fork can pass a worker that has not yet looked
void omp_worker(uint32_t id) {
  uint32_t g = omp_gen;
  barrier();
  for (;;) {
    while (omp_gen == g) asm volatile("wfi" ::: "memory");
    g = omp_gen;
#ifdef OMP_STATS
    const uint32_t c_ = rdcycle(), i_ = rdinstret();
    stats()->wake += c_ - omp_fork_stamp;
#endif
    run_job(id);
    team_barrier();
#ifdef OMP_STATS
    stats()->region += rdcycle() - c_;
    stats()->ins_region += rdinstret() - i_;
#endif
  }
}

void __kmpc_fork_call(void *loc, int32_t argc, micro_t fn, ...) {
  (void)loc;
  va_list ap;
  va_start(ap, fn);
  for (int32_t i = 0; i < argc && i < MAX_ARGS; i++) omp_args[i] = va_arg(ap, void *);
  va_end(ap);
  if (argc > MAX_ARGS) { puts_("omp: too many shared variables\n"); *CTRL_EOC = (99u << 1) | 1u; }
#ifdef OMP_STATS
  const uint32_t c_ = rdcycle(), i_ = rdinstret();
  omp_fork_stamp = c_;
#endif
  omp_fn = fn;
  omp_argc = argc;
  fence();
  omp_gen = omp_gen + 1;
  fence();                                     // a woken worker must see the new generation
  *CTRL_WAKE = 0xffffffffu;
  run_job(0);
  team_barrier();
#ifdef OMP_STATS
  stats()->region += rdcycle() - c_;
  stats()->ins_region += rdinstret() - i_;
#endif
}

#ifdef OMP_STATS
void omp_stats_init(void) {
  for (uint32_t id = 0; id < NUM_CORES; id++) {
    omp_stats_t *st = stats_of(id);
    st->barrier = st->sched = st->wake = st->region = st->ins_region = st->ins_runtime = 0;
    st->guard = STAT_GUARD;
  }
  fence();
}
int omp_stats_print(void) {
  uint32_t barrier = 0, sched = 0, wake = 0, region = 0, ins_region = 0, ins_runtime = 0, smashed = 0;
  for (uint32_t id = 0; id < NUM_CORES; id++) {
    const omp_stats_t *st = stats_of(id);
    barrier += st->barrier; sched += st->sched; wake += st->wake; region += st->region;
    ins_region += st->ins_region; ins_runtime += st->ins_runtime; smashed += st->guard != STAT_GUARD;
  }
  puts_("omp-stats barrier "); putu(barrier); puts_(" sched "); putu(sched); puts_(" wake "); putu(wake);
  puts_(" region "); putu(region); puts_(" ins_region "); putu(ins_region);
  puts_(" ins_runtime "); putu(ins_runtime); puts_(" region0 "); putu(stats_of(0)->region);
  puts_(" ins_region0 "); putu(stats_of(0)->ins_region); puts_(" smashed "); putu(smashed); putc_('\n');
  return smashed != 0;
}
#endif

void __kmpc_barrier(void *loc, int32_t gtid) { (void)loc; (void)gtid; team_barrier(); }
int32_t __kmpc_global_thread_num(void *loc) { (void)loc; return (int32_t)hartid(); }
void __kmpc_push_num_threads(void *loc, int32_t gtid, int32_t n) { (void)loc; (void)gtid; (void)n; }

// static schedules: 34 unchunked (one contiguous block each), 33 chunked
void __kmpc_for_static_init_4(void *loc, int32_t gtid, int32_t sched, int32_t *plast,
                              int32_t *plower, int32_t *pupper, int32_t *pstride,
                              int32_t incr, int32_t chunk) {
  (void)loc;
  const int32_t lo = *plower, up = *pupper;
  const uint32_t n = NUM_CORES;
  const uint32_t trip = (uint32_t)((incr > 0 ? up - lo : lo - up) / (incr > 0 ? incr : -incr)) + 1;
  if ((incr > 0 && up < lo) || (incr < 0 && up > lo)) { *plast = 0; return; }
  if (sched == 33 && chunk > 0) {
    *plower = lo + gtid * chunk * incr;
    *pupper = *plower + (chunk - 1) * incr;
    *pstride = (int32_t)n * chunk * incr;
    const uint32_t last_chunk = (trip - 1) / (uint32_t)chunk;
    *plast = (int32_t)(last_chunk % n) == gtid;
    return;
  }
  const uint32_t per = trip / n, extra = trip % n, g = (uint32_t)gtid;
  const uint32_t start = g * per + (g < extra ? g : extra);
  const uint32_t count = per + (g < extra ? 1 : 0);
  *plower = lo + (int32_t)start * incr;
  *pupper = *plower + ((int32_t)count - 1) * incr;
  *pstride = (int32_t)trip * incr;
  *plast = count > 0 && start + count == trip;
}
void __kmpc_for_static_fini(void *loc, int32_t gtid) { (void)loc; (void)gtid; }

// dynamic schedules: every thread reaches a loop once, and the first to
// arrive — by amoadd.w on an arrival count, never LR/SC, which livelocks under
// contention with one reservation per bank (Q-013) — sets the shared counter
// up; the others wait for it. A loop with nowait followed by another dynamic
// loop is not supported: the second would reset the first's counter.
void __kmpc_dispatch_init_4(void *loc, int32_t gtid, int32_t sched, int32_t lb, int32_t ub,
                            int32_t st, int32_t chunk) {
  (void)loc; (void)sched;
  IN(c_, i_);
  const uint32_t mine = ++my_dyn[gtid];
  if (__atomic_fetch_add(&dyn_arrive, 1, __ATOMIC_ACQ_REL) % NUM_CORES == 0) {
    dyn_next = lb; dyn_ub = ub; dyn_st = st; dyn_chunk = chunk > 0 ? chunk : 1;
    fence();
    dyn_ready = mine;
  } else {
    while (dyn_ready != mine) ;
  }
  OUT(c_, i_, sched);
}
int32_t __kmpc_dispatch_next_4(void *loc, int32_t gtid, int32_t *plast, int32_t *plower,
                               int32_t *pupper, int32_t *pstride) {
  (void)loc; (void)gtid;
  IN(c_, i_);
  const int32_t st = dyn_st, ub = dyn_ub, step = dyn_chunk * st;
  const int32_t i = __atomic_fetch_add(&dyn_next, step, __ATOMIC_RELAXED);
  if (st > 0 ? i > ub : i < ub) { OUT(c_, i_, sched); return 0; }
  int32_t hi = i + step - st;
  if (st > 0 ? hi > ub : hi < ub) hi = ub;
  *plower = i; *pupper = hi; *pstride = st;
  if (plast) *plast = hi == ub;
  OUT(c_, i_, sched);
  return 1;
}

static void lock(void) { while (__atomic_exchange_n(&omp_lock, 1, __ATOMIC_ACQUIRE)) ; }
static void unlock(void) { __atomic_store_n(&omp_lock, 0, __ATOMIC_RELEASE); }
void __kmpc_critical(void *loc, int32_t gtid, void *name) { (void)loc; (void)gtid; (void)name; lock(); }
void __kmpc_end_critical(void *loc, int32_t gtid, void *name) { (void)loc; (void)gtid; (void)name; unlock(); }
// 1: combine the private copies under the lock, then __kmpc_end_reduce_nowait
int32_t __kmpc_reduce_nowait(void *loc, int32_t gtid, int32_t n, uint32_t size, void *data,
                             void (*f)(void *, void *), void *lck) {
  (void)loc; (void)gtid; (void)n; (void)size; (void)data; (void)f; (void)lck;
  lock();
  return 1;
}
void __kmpc_end_reduce_nowait(void *loc, int32_t gtid, void *lck) { (void)loc; (void)gtid; (void)lck; unlock(); }
int32_t __kmpc_master(void *loc, int32_t gtid) { (void)loc; return gtid == 0; }
void __kmpc_end_master(void *loc, int32_t gtid) { (void)loc; (void)gtid; }
// the first of the team to arrive runs the single block (every thread arrives)
int32_t __kmpc_single(void *loc, int32_t gtid) {
  (void)loc; (void)gtid;
  return __atomic_fetch_add(&single_arrive, 1, __ATOMIC_ACQ_REL) % NUM_CORES == 0;
}
void __kmpc_end_single(void *loc, int32_t gtid) { (void)loc; (void)gtid; }

// the unsigned variants Clang picks for some loops: the cluster's loop bounds
// stay below 2^31, so they forward to the signed ones
void __kmpc_for_static_init_4u(void *loc, int32_t gtid, int32_t sched, int32_t *plast,
                               uint32_t *plower, uint32_t *pupper, int32_t *pstride,
                               int32_t incr, int32_t chunk) {
  __kmpc_for_static_init_4(loc, gtid, sched, plast, (int32_t *)plower, (int32_t *)pupper, pstride,
                           incr, chunk);
}
void __kmpc_dispatch_init_4u(void *loc, int32_t gtid, int32_t sched, uint32_t lb, uint32_t ub,
                             int32_t st, int32_t chunk) {
  __kmpc_dispatch_init_4(loc, gtid, sched, (int32_t)lb, (int32_t)ub, st, chunk);
}
int32_t __kmpc_dispatch_next_4u(void *loc, int32_t gtid, int32_t *plast, uint32_t *plower,
                                uint32_t *pupper, int32_t *pstride) {
  return __kmpc_dispatch_next_4(loc, gtid, plast, (int32_t *)plower, (int32_t *)pupper, pstride);
}
