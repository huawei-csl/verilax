# The Simulation SoC

The SoC the measurement of record ran on, and what it does and does not provide.
This is context rather than design ([[CHR-SCOPE-001]]): it is projected because
every number in `40-constraints/` was produced on it.

## The simulation top {#SOC-SIM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARCH-TOP-001
     origin=xiangshan:Makefile#L37,xiangshan:Makefile#L40
     origin-status=verbatim -->

A number attributed to this design MUST name which top produced it:

```text ndf:normative
SIM_TOP   SimTop              Makefile:37   the simulation top
SIMTOP    top.XiangShanSim    Makefile:40   the generator main that emits it
FPGATOP   top.TopMain         Makefile:39   the tapeout-side main
```

Every measurement this tree carries came from `SimTop` ([[CHR-EVID-001]]).
`SimTop` wraps the SoC in the co-simulation and console plumbing a Verilator run
needs ([[VER-DIFF-001]], [[SOC-UART-001]]); the tapeout-side top has neither. The
two elaborate the same tile ([[ARCH-TILE-001]]), so a *microarchitectural* clause
holds for both, and a *measurement* clause holds only for the first.

## The console {#SOC-UART-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=SOC-SIM-001
     origin=xiangshan:src/main/scala/system/SoC.scala#L146
     origin-status=interpretation -->

The simulation SoC MUST provide a memory-mapped console, and a program's own
output is what the measurement of record was read from:

```text ndf:normative
UARTLite base    0x4060_0000    SoC.scala:146
decode range     0x3f or 0xf bytes, depending on the device-tree option
write            a byte written at offset 0x4 is transmitted
flow control     none — there is no transmit-full flag to poll
```

This clause exists because its absence was once concluded from the sources and
acted on. `SimTop` ties DiffTest's own UART field off, from which a reader may
conclude that a bare-metal program on this design has no standard output and that
a windowed measurement therefore needs some other channel. That conclusion is
wrong: the generated top wires the console through to the simulated SoC, which
instantiates this device, and the simulator prints what it receives.

The consequence is [[CON-WINDOW-001]]: because the program can print, the
measurement window can be the program's own, and no correction for boot time is
needed.

## The memory the simulator models {#SOC-MEM-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=SOC-SIM-001
     origin=soc-workspace:models/xiangshan/RESULTS.md#L243
     origin-status=paraphrase -->

A number attributed to this design MUST state which memory model produced it. At
the configuration of record the simulator's default was used:

```text ndf:normative
memory model     the harness's flat memory, not a DRAM timing model
DRAM timing      DRAMsim3 co-simulation is opt-in and was OFF
consequence      main-memory latency is the model's, not a device's
```

Behind a 4 MiB last-level cache ([[MEM-LLC-001]]), a flat memory model is a
smaller distortion than it would be behind a small one — but it is not none, and
a clause comparing this design against another MUST state that the two memory
models were not the same thing unless they were ([[CON-SAME-001]]).

## What the SoC does not provide {#SOC-ABSENT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=SOC-SIM-001
     origin=xiangshan:Makefile#L51,xiangshan:src/main/scala/xiangshan/XSTile.scala#L48
     origin-status=interpretation -->

A clause in this tree MUST NOT rest on any of the following, and a comparison
involving this design MUST NOT assume one. Each is absent from the elaboration
the measurement ran on:

1. **A second hart.** One core, one tile ([[ARCH-HART-001]]). No inter-hart
   interrupt and no hart-to-hart ordering ([[CHR-NG-001]]).
2. **A physical implementation of any of it.** No netlist, no floorplan, no
   layout, no clock ([[CON-NOSIGNOFF-001]], [[Q-004]]).
3. **An operating system, or any privileged software that exercises the
   hypervisor or supervisor path.** The measured workload is a bare-metal image
   ([[ISA-CONF-002]]).
4. **Any peripheral beyond the console and the interrupt controllers.** The tile
   binds CLINT, PLIC, debug and NMI interrupt sinks ([[ARCH-TILE-001]]); the SoC
   provides the console ([[SOC-UART-001]]); nothing else was exercised.
