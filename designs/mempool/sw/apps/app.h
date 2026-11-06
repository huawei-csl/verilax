// What the applications share (RT-APP-001, D-0029): the OpenMP runtime, and a
// run of the same work once on all cores and once serially on core 0, so the
// speed-up against a single-core run (VER-APP-001) comes out of one program.
#ifndef APP_H
#define APP_H
#include "runtime.h"
#include "omp.h"
DEFINE_BARRIER
// setup_fn runs first, untimed, on core 0 (the input, e.g. BFS's graph)
#define APP_MAIN(name, setup_fn, parallel_fn, serial_fn, check_fn)             \
  int main(uint32_t id) {                                                     \
    if (id != 0) omp_worker(id);                                              \
    barrier();                                 /* the workers are listening */\
    setup_fn();                                                               \
    uint32_t t0 = rdcycle(); parallel_fn(); uint32_t t1 = rdcycle();          \
    serial_fn(); uint32_t t2 = rdcycle();                                     \
    int err = check_fn();                                                     \
    puts_(name); puts_(" parallel "); putu(t1 - t0); puts_(" serial ");       \
    putu(t2 - t1); puts_(" speedup x100 "); putu((t2 - t1) / (t1 - t0) * 100 \
      + ((t2 - t1) % (t1 - t0)) * 100 / (t1 - t0));                           \
    puts_(" of "); putu(NUM_CORES); puts_(err ? " FAIL\n" : " ok\n");         \
    return err;                                                               \
  }
// -DOMP_STATS (D-0037): the same run, reporting where the parallel region's
// cycles went and the instructions of both runs. -DAPP_PAR_ONLY leaves out the
// serial run and the check, for a 256-core model on which the serial reference
// would take hours and a record of it already exists.
#ifdef OMP_STATS
#undef APP_MAIN
#ifdef APP_PAR_ONLY
#define APP_SERIAL(serial_fn) (void)serial_fn
#define APP_CHECK(check_fn) (void)check_fn
#else
#define APP_SERIAL(serial_fn) serial_fn()
#define APP_CHECK(check_fn) err = check_fn()
#endif
#define APP_MAIN(name, setup_fn, parallel_fn, serial_fn, check_fn)             \
  int main(uint32_t id) {                                                     \
    if (id != 0) omp_worker(id);                                              \
    barrier();                                                                \
    setup_fn();                                                               \
    omp_stats_init();                                                         \
    int err = 0;                                                              \
    uint32_t i0 = rdinstret(), t0 = rdcycle(); parallel_fn();                 \
    uint32_t t1 = rdcycle(), i1 = rdinstret();                                \
    APP_SERIAL(serial_fn);                                                    \
    uint32_t t2 = rdcycle(), i2 = rdinstret();                                \
    APP_CHECK(check_fn);                                                      \
    err |= omp_stats_print();                                                 \
    puts_(name); puts_(" par "); putu(t1 - t0); puts_(" par_ins0 ");          \
    putu(i1 - i0); puts_(" ser "); putu(t2 - t1); puts_(" ser_ins ");         \
    putu(i2 - i1); puts_(" of "); putu(NUM_CORES);                            \
    puts_(err ? " FAIL\n" : " ok\n");                                         \
    return err;                                                               \
  }
#endif
static inline void no_setup(void) {}
#endif
