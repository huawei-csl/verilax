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

CVA6-Ara port (fw/coremark): bare-metal CoreMark for cva6ara_soc (CVA6+Ara),
cva6ara_soc_boom (BOOM) and XiangShan's DiffTest emu (#95.5 — not one of our
SoCs; see boards/xiangshan/). Adapted from coremark/barebones/core_portme.c. The
two things a barebones port must supply are the timer and the console byte sink:

  - Timer: the RISC-V `rdcycle` CSR (mcycle mirror). One tick == one CPU cycle.
    With CLOCKS_PER_SEC == 1e6 (see core_portme.h) CoreMark's own Iterations/Sec
    print therefore reads out directly as **CoreMark/MHz** = iterations*1e6/cycles,
    and "Total ticks" is the raw cycle count — the frequency-independent,
    like-for-like metric the CVA6-vs-BOOM comparison (TODO #30) asks for.
  - Console: the SoC UART, addressed through the generated HW/SW contract
    (sw/include/uart.h + the per-variant memory map), exactly as
    fw/hello_world/boards/<board>/io.c does.
*/
#include <stdint.h>

#include "coremark.h"
#include "core_portme.h"

#if !CVA6ARA_BOARD_XIANGSHAN
#include "uart.h" /* generated UART register offsets/bit positions */
/* Both variants place the UART at the same base (0x4000_1000); the include is
   selected by -I in the Makefile (baseline_cva6 vs baseline_boom). */
#include "memory_map.h"
#endif

#if VALIDATION_RUN
volatile ee_s32 seed1_volatile = 0x3415;
volatile ee_s32 seed2_volatile = 0x3415;
volatile ee_s32 seed3_volatile = 0x66;
#endif
#if PERFORMANCE_RUN
volatile ee_s32 seed1_volatile = 0x0;
volatile ee_s32 seed2_volatile = 0x0;
volatile ee_s32 seed3_volatile = 0x66;
#endif
#if PROFILE_RUN
volatile ee_s32 seed1_volatile = 0x8;
volatile ee_s32 seed2_volatile = 0x8;
volatile ee_s32 seed3_volatile = 0x8;
#endif
volatile ee_s32 seed4_volatile = ITERATIONS;
volatile ee_s32 seed5_volatile = 0;

/* ---------------------------------------------------------------------------
 * Console: byte sink for ee_printf.c (uart_send_char -> bench_putc).
 * ------------------------------------------------------------------------- */
#if CVA6ARA_BOARD_XIANGSHAN
/* XiangShan's DiffTest emu (#95.5). Not our SoC and not our generated map: the
 * console is the AXI4UART "UARTLite" inside XiangShan's simulation-only device
 * block — base 0x4060_0000 (`SoCParameters.UARTLiteRange`,
 * hw/vendor/xiangshan/src/main/scala/system/SoC.scala:146), instantiated by
 * src/test/scala/top/SimMMIO.scala:85. Writing a byte to offset 0x4 raises
 * `io.extra.out.valid` with that byte (device/AXI4UART.scala:41-42), which
 * SimTop exports as difftest_uart_out_{valid,ch} and the emu prints
 * (difftest/src/test/csrc/emu/simulator.h:108-112).
 *
 * There is no TX-full flag to poll: `stat` is a plain register with no wiring
 * to the output path, so the write IS the transmission. That means this putc is
 * SHORTER than the cva6ara one (no spin loop) — which is fine, and is exactly
 * why every number this port reports comes from the timed region rather than
 * from the whole run: the console code runs only outside it. */
#define XS_UARTLITE_BASE 0x40600000UL
#define XS_UARTLITE_TX   0x4

void
bench_putc(char c)
{
    *(volatile uint32_t *)(uintptr_t)(XS_UARTLITE_BASE + XS_UARTLITE_TX)
        = (uint8_t)c;
}
#else
static volatile uint32_t *const UART
    = (volatile uint32_t *)(uintptr_t)CVA6ARA_UART_BASE;

void
bench_putc(char c)
{
    while (UART[UART_STATUS_REG_OFFSET / 4] & (1u << UART_STATUS_TX_FULL_BIT))
        ; /* spin while the TX FIFO is full */
    UART[UART_TXDATA_REG_OFFSET / 4] = (uint8_t)c;
}
#endif

/* ---------------------------------------------------------------------------
 * Timer: raw CPU cycle counter via the rdcycle CSR.
 * ------------------------------------------------------------------------- */
static inline ee_u64
read_cycles(void)
{
    ee_u64 c;
    __asm__ volatile("rdcycle %0" : "=r"(c));
    return c;
}

/* Optional retired-instruction count over the same timed region (TODO #75).
 * Off by default so the headline cycle counts stay bit-identical to the #47
 * study; build with -DCVA6ARA_COUNT_INSTRET=1 to get an extra
 *   "CVA6-Ara: instret ... / cycles ... / IPC" line after CoreMark's report.
 * Splitting cycles into instructions x IPC is what lets the #75 gap analysis
 * separate a *compiler/ISA* difference (fewer or more dynamic instructions
 * than a published run) from a *microarchitecture/memory* one (same work,
 * different IPC) — see docs/benchmarks/coremark-gap-2026-08-03.md.
 */
#if CVA6ARA_COUNT_INSTRET
static inline ee_u64
read_instret(void)
{
    ee_u64 c;
    __asm__ volatile("rdinstret %0" : "=r"(c));
    return c;
}
static ee_u64 start_instret_val, stop_instret_val;
#endif

/* Optional hardware-performance-counter breakdown of the timed region (#75).
 * CVA6-ONLY: the event selectors below are CVA6's, from the event mux in
 * hw/vendor/ara/hardware/deps/cva6/core/perf_counters.sv (BOOM's HPM event
 * encoding is different and it has only nPerfCounters=2, so do not build this
 * for BOARD=boom). CVA6 has MHPMCounterNum=6 generic counters
 * (ariane_pkg.sv), which is exactly the six events wanted here.
 * Build with -DCVA6ARA_COUNT_HPM=1; requires -DCVA6ARA_COUNT_INSTRET=1.
 *
 * This is the measurement that turns "our CoreMark/MHz is 30 % below a
 * published number" into an attributable cause: with I$/D$ accesses and misses
 * over the same window, the cycles lost to the 4 KiB I$ / 8 KiB D$ of this
 * CVA6 config can be counted rather than guessed. */
#if CVA6ARA_COUNT_HPM
#define HPM_EV_ICACHE_MISS   1  /* l1_icache_miss   */
#define HPM_EV_DCACHE_MISS   2  /* l1_dcache_miss   */
#define HPM_EV_BR_MISPREDICT 10 /* resolved mispredict */
#define HPM_EV_ICACHE_ACCESS 16 /* l1_icache_access */
#define HPM_EV_DCACHE_ACCESS 17 /* l1_dcache_access */
#define HPM_EV_STALL_ISSUE   22 /* pipeline bubbles */

#define HPM_N 6
static const char *const hpm_name[HPM_N]
    = { "icache_miss", "icache_acc", "dcache_miss",
        "dcache_acc",  "mispredict", "stall_issue" };
static ee_u64 hpm_start[HPM_N], hpm_stop[HPM_N];

/* mhpmevent3..8 / mhpmcounter3..8 are only addressable as CSR literals, so the
   selector programming and the reads are unrolled rather than looped. */
static void
hpm_program(void)
{
    __asm__ volatile("csrw 0x323, %0" ::"r"((unsigned long)HPM_EV_ICACHE_MISS));
    __asm__ volatile("csrw 0x324, %0" ::"r"((unsigned long)HPM_EV_ICACHE_ACCESS));
    __asm__ volatile("csrw 0x325, %0" ::"r"((unsigned long)HPM_EV_DCACHE_MISS));
    __asm__ volatile("csrw 0x326, %0" ::"r"((unsigned long)HPM_EV_DCACHE_ACCESS));
    __asm__ volatile("csrw 0x327, %0" ::"r"((unsigned long)HPM_EV_BR_MISPREDICT));
    __asm__ volatile("csrw 0x328, %0" ::"r"((unsigned long)HPM_EV_STALL_ISSUE));
}

static void
hpm_read(ee_u64 *dst)
{
    unsigned long c3, c4, c5, c6, c7, c8;
    __asm__ volatile("csrr %0, 0xb03" : "=r"(c3));
    __asm__ volatile("csrr %0, 0xb04" : "=r"(c4));
    __asm__ volatile("csrr %0, 0xb05" : "=r"(c5));
    __asm__ volatile("csrr %0, 0xb06" : "=r"(c6));
    __asm__ volatile("csrr %0, 0xb07" : "=r"(c7));
    __asm__ volatile("csrr %0, 0xb08" : "=r"(c8));
    dst[0] = c3;
    dst[1] = c4;
    dst[2] = c5;
    dst[3] = c6;
    dst[4] = c7;
    dst[5] = c8;
}
#endif

#define GETMYTIME(_t)              (*_t = read_cycles())
#define MYTIMEDIFF(fin, ini)       ((fin) - (ini))
#define TIMER_RES_DIVIDER          1
#define SAMPLE_TIME_IMPLEMENTATION 1
#define EE_TICKS_PER_SEC           (CLOCKS_PER_SEC / TIMER_RES_DIVIDER)

static CORETIMETYPE start_time_val, stop_time_val;

void
start_time(void)
{
#if CVA6ARA_COUNT_HPM
    hpm_read(hpm_start);
#endif
#if CVA6ARA_COUNT_INSTRET
    start_instret_val = read_instret();
#endif
    GETMYTIME(&start_time_val);
}
void
stop_time(void)
{
    GETMYTIME(&stop_time_val);
#if CVA6ARA_COUNT_INSTRET
    stop_instret_val = read_instret();
#endif
#if CVA6ARA_COUNT_HPM
    hpm_read(hpm_stop);
#endif
}
CORE_TICKS
get_time(void)
{
    CORE_TICKS elapsed
        = (CORE_TICKS)(MYTIMEDIFF(stop_time_val, start_time_val));
    return elapsed;
}
secs_ret
time_in_secs(CORE_TICKS ticks)
{
    /* ticks == cycles; CLOCKS_PER_SEC == 1e6 so this returns cycles/1e6, and
       CoreMark's Iterations/Sec = iterations / (cycles/1e6) = CoreMark/MHz. */
    secs_ret retval = ((secs_ret)ticks) / (secs_ret)EE_TICKS_PER_SEC;
    return retval;
}

ee_u32 default_num_contexts = 1;

void
portable_init(core_portable *p, int *argc, char *argv[])
{
    (void)argc;
    (void)argv;
#if CVA6ARA_COUNT_HPM
    hpm_program(); /* before the timed region — selectors, then counters run */
#endif

    if (sizeof(ee_ptr_int) != sizeof(ee_u8 *))
    {
        ee_printf(
            "ERROR! Please define ee_ptr_int to a type that holds a "
            "pointer!\n");
    }
    if (sizeof(ee_u32) != 4)
    {
        ee_printf("ERROR! Please define ee_u32 to a 32b unsigned type!\n");
    }
    p->portable_id = 1;
}

void
portable_fini(core_portable *p)
{
#if CVA6ARA_COUNT_INSTRET
    /* CoreMark prints its report just before this hook, so this line lands at
       the end of the log. IPC is printed as a per-mille integer to avoid
       pulling in soft-float formatting for a diagnostic. */
    ee_u64 instret = stop_instret_val - start_instret_val;
    ee_u64 cycles  = stop_time_val - start_time_val;
    ee_printf("CVA6-Ara: instret %lu / cycles %lu / IPC %lu.%03lu (x%d iter)\n",
              (unsigned long)instret,
              (unsigned long)cycles,
              (unsigned long)(cycles ? instret / cycles : 0),
              (unsigned long)(cycles ? (instret * 1000 / cycles) % 1000 : 0),
              (int)ITERATIONS);
#endif
#if CVA6ARA_COUNT_HPM
    for (int i = 0; i < HPM_N; i++)
        ee_printf("CVA6-Ara: hpm %-12s %lu\n",
                  hpm_name[i],
                  (unsigned long)(hpm_stop[i] - hpm_start[i]));
#endif
    p->portable_id = 0;
}

/* ---------------------------------------------------------------------------
 * Freestanding libm stub. cvt.c (the %f formatter used to print Total time /
 * Iterations-per-Sec) calls modf(); we link -nostdlib, so libm is absent.
 * CoreMark only formats small magnitudes here (cycles/1e6 seconds, a handful
 * of iterations/sec), all well within the 64-bit integer range, so a
 * truncate-toward-zero split is exact for every value this port prints.
 * ------------------------------------------------------------------------- */
double
modf(double x, double *iptr)
{
    double ipart = (double)(long long)x; /* rv64: FCVT.L.D truncates toward 0 */
    *iptr        = ipart;
    return x - ipart;
}
