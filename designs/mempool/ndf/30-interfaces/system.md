# Interfaces — the evaluation system

The paper measures MemPool inside a small system. The system is not the design,
but every result that moves data from outside the SPM depends on it, so its
parameters are stated here.

## What the system holds {#SYS-EVAL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=verbatim refines=ARCH-SYS-001 -->

The evaluation system MUST contain, behind an AXI crossbar reached by the four
group ports:

```text ndf:normative
L2 memory          instructions and data, 256 B/cycle total      SYS-L2-001
control registers  wake-up, system parameters, RO cache config   SYS-CTRL-001
boot ROM           the first instructions every core executes    SYS-BOOT-001
```

## L2 memory {#SYS-L2-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=verbatim refines=SYS-EVAL-001 -->

The L2 MUST sustain 256 B/cycle — each of the four 512-bit group ports at full
rate — and each group's AXI bus to the system MUST have an access latency of
**12 cycles**. Its capacity is not stated; it MUST hold the largest benchmark's
program and data set ([[RT-KERN-001]]) with room for the double-buffered
variants' output ([[RT-DBUF-001]]).

Whether the 12 cycles are measured from the group port or from the tile, and
how many outstanding transactions the L2 accepts, are not stated. This tree
counts them **at the group port** — from the cycle an `AR`, or an `AW` with its
`W`, is accepted there to the cycle the first `R` beat or the `B` is offered
back — gives the L2 **16 MiB** at `0x8000_0000`, and lets it accept one new
transaction per port per cycle with no limit but the AXI IDs ([[D-0013]],
closing [[Q-004]]).

## Control registers {#SYS-CTRL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=paraphrase refines=SYS-EVAL-001 -->

A block of memory-mapped control registers MUST let software:

- send a wake-up pulse to one core by index, and to all cores
  ([[SYNC-WAKE-001]]);
- read system parameters, at least the core count;
- configure each group's RO cache — the cached regions, and a flush
  ([[ROC-CACHE-001]]).

The paper says these registers "could be integrated into the SoC or be merged
into the MemPool cluster". This tree puts them in the system, at
`0x4000_0000` ([[D-0013]], closing [[Q-004]]):

```text ndf:normative
0x000  EOC         W   (code << 1) | 1 ends the run with exit code `code`
0x004  WAKE        W   a core index wakes that core; 0xFFFF_FFFF wakes every core
0x008  PUTCHAR     W   one character to the run's log
0x00C  NCORES      R   the core count
0x010  ROC_FLUSH   W   any value invalidates every group's RO cache
0x020  ROC_START0  RW  cacheable region 0 is [START0, END0); END <= START is off
0x024  ROC_END0    RW
0x028  ROC_START1  RW  regions 1 to 3 likewise; all four off at reset
...    ...
0x03C  ROC_END3    RW
```

## Boot {#SYS-BOOT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=interpretation refines=SYS-EVAL-001 -->

Every core MUST start from the boot ROM after reset. The boot code MUST bring
each core to the runtime's entry, where the runtime sets up the core's stack in
its tile's sequential region ([[RT-BM-001]]) and caches the binary in the RO
caches ([[ROC-CACHE-001]]). The reset address, and whether cores other than
one start asleep, are not stated. In this tree every core leaves reset awake
at `0x4001_0000`, the boot ROM, whose two instructions (`lui t0, 0x80000`;
`jr t0`) jump to the program's entry at `0x8000_0000` in L2 ([[D-0013]],
closing [[Q-004]]; [[D-0022]]):

```text ndf:normative
0x0000_0000 – 0x000F_FFFF   SPM, 1 MiB
0x4000_0000 – 0x4000_0FFF   control registers        SYS-CTRL-001
0x4000_1000 – 0x4000_1FFF   DMA frontend             DMA-SW-001
0x4001_0000 – 0x4001_0FFF   boot ROM; reset address 0x4001_0000
0x8000_0000 – 0x80FF_FFFF   L2, 16 MiB               SYS-L2-001
```
