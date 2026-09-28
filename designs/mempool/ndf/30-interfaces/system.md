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
how many outstanding transactions the L2 accepts, are not stated ([[Q-004]]).

## Control registers {#SYS-CTRL-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=paraphrase refines=SYS-EVAL-001 -->

A block of memory-mapped control registers MUST let software:

- send a wake-up pulse to one core by index, and to all cores
  ([[SYNC-WAKE-001]]);
- read system parameters, at least the core count;
- configure each group's RO cache — the cached regions, and a flush
  ([[ROC-CACHE-001]]).

The paper says these registers "could be integrated into the SoC or be merged
into the MemPool cluster"; which, and their addresses, are [[Q-004]]'s.

## Boot {#SYS-BOOT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#V-D origin-status=interpretation refines=SYS-EVAL-001 -->

Every core MUST start from the boot ROM after reset. The boot code MUST bring
each core to the runtime's entry, where the runtime sets up the core's stack in
its tile's sequential region ([[RT-BM-001]]) and caches the binary in the RO
caches ([[ROC-CACHE-001]]). The reset address, and whether cores other than
one start asleep, are not stated ([[Q-004]]).
