/*
Copyright 2018 Embedded Microprocessor Benchmark Consortium (EEMBC)

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Original Author: Shay Gal-on

CVA6-Ara port (fw/coremark): bare-metal RISC-V, no OS, no libc timer. Adapted
from coremark/barebones/core_portme.h. Deltas from the stock barebones config:

  - HAS_TIME_H / USE_CLOCK = 0: there is no time.h. The timer is the RISC-V
    `rdcycle` CSR, read in core_portme.c's barebones_clock().
  - CLOCKS_PER_SEC = 1000000: with barebones_clock() returning raw CPU cycles,
    this makes CoreMark's own "Iterations/Sec" print equal to **CoreMark/MHz**
    (iterations * 1e6 / cycles) with zero frequency assumptions — the exact,
    frequency-independent, like-for-like number the CVA6-vs-BOOM comparison
    (TODO #30) needs. "Total ticks" is then the raw cycle count.
  - MEM_METHOD = MEM_STACK: no malloc on this target.
*/
#ifndef CORE_PORTME_H
#define CORE_PORTME_H

/************************/
/* Data types and settings */
/************************/
#ifndef HAS_FLOAT
#define HAS_FLOAT 1
#endif
/* No time.h / clock() on bare metal — we read the cycle CSR directly. */
#ifndef HAS_TIME_H
#define HAS_TIME_H 0
#endif
#ifndef USE_CLOCK
#define USE_CLOCK 0
#endif
#ifndef HAS_STDIO
#define HAS_STDIO 0
#endif
#ifndef HAS_PRINTF
#define HAS_PRINTF 0
#endif

/* barebones_clock() returns raw CPU cycles (rdcycle). Reporting ticks as
   micro-seconds-equivalent (1 tick == 1 cycle, CLOCKS_PER_SEC == 1e6) makes
   CoreMark's printed Iterations/Sec numerically equal to CoreMark/MHz. */
#ifndef CLOCKS_PER_SEC
#define CLOCKS_PER_SEC 1000000
#endif

#ifndef COMPILER_VERSION
#ifdef __GNUC__
#define COMPILER_VERSION "GCC" __VERSION__
#else
#define COMPILER_VERSION "Please put compiler version here (e.g. gcc 4.1)"
#endif
#endif
#ifndef COMPILER_FLAGS
#define COMPILER_FLAGS FLAGS_STR /* set by the Makefile */
#endif
#ifndef MEM_LOCATION
#define MEM_LOCATION "STACK"
#endif

/* Data Types — must match the target ABI (rv64, lp64d): pointers are 64-bit,
   so ee_ptr_int must be a 64-bit integer. */
typedef signed short   ee_s16;
typedef unsigned short ee_u16;
typedef signed int     ee_s32;
typedef double         ee_f32;
typedef unsigned char  ee_u8;
typedef unsigned int   ee_u32;
typedef unsigned long  ee_ptr_int; /* 64-bit on lp64d — holds a pointer */
typedef unsigned long  ee_size_t;
#define NULL ((void *)0)
/* align an offset to a 32b value (used by the matrix algorithm). */
#define align_mem(x) (void *)(4 + (((ee_ptr_int)(x)-1) & ~3))

/* CoreMark's timer type. rdcycle is 64-bit on rv64; a full CoreMark run in
   RTL sim is far under 2^32 cycles, but keep 64-bit ticks to be safe. */
#define CORETIMETYPE ee_u64
typedef unsigned long ee_u64;
typedef ee_u64        CORE_TICKS;

/* Seeds cannot be computed at compile time — take them from volatiles. */
#ifndef SEED_METHOD
#define SEED_METHOD SEED_VOLATILE
#endif

/* No malloc on this target. */
#ifndef MEM_METHOD
#define MEM_METHOD MEM_STACK
#endif

/* Single context. */
#ifndef MULTITHREAD
#define MULTITHREAD 1
#define USE_PTHREAD 0
#define USE_FORK    0
#define USE_SOCKET  0
#endif

#ifndef MAIN_HAS_NOARGC
#define MAIN_HAS_NOARGC 1 /* our crt0 calls main() with no usable argv */
#endif

#ifndef MAIN_HAS_NORETURN
#define MAIN_HAS_NORETURN 0 /* main returns int; crt0 forwards it to EXIT CSR */
#endif

extern ee_u32 default_num_contexts;

typedef struct CORE_PORTABLE_S
{
    ee_u8 portable_id;
} core_portable;

void portable_init(core_portable *p, int *argc, char *argv[]);
void portable_fini(core_portable *p);

#if !defined(PROFILE_RUN) && !defined(PERFORMANCE_RUN) \
    && !defined(VALIDATION_RUN)
#if (TOTAL_DATA_SIZE == 1200)
#define PROFILE_RUN 1
#elif (TOTAL_DATA_SIZE == 2000)
#define PERFORMANCE_RUN 1
#else
#define VALIDATION_RUN 1
#endif
#endif

int ee_printf(const char *fmt, ...);

#endif /* CORE_PORTME_H */
