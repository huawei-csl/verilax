// The OpenMP runtime (RT-OMP-001, D-0029): Clang's -fopenmp lowers the
// directives to calls of the LLVM OpenMP ABI (__kmpc_*); omp.c answers them
// on the bare-metal runtime. Core 0 is the master and runs main(); every other
// core calls omp_worker() and sleeps until a parallel region forks; the
// master calls barrier() once before its first fork (APP_MAIN does). The team
// is always every core.
#ifndef OMP_H
#define OMP_H
#include <stdint.h>
void omp_worker(uint32_t id) __attribute__((noreturn));
int omp_get_thread_num(void);
int omp_get_num_threads(void);
#ifdef OMP_STATS
void omp_stats_init(void);
int omp_stats_print(void);   // nonzero: a stack reached the counts
#endif
#endif
