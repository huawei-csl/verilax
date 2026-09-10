# Charter — Minimal RV32I Core

Scope, goals, and non-goals. This tree is the design; there is no source
document behind it. The external authority for everything programmer-visible is
the RISC-V Unprivileged ISA, RV32I base, version 2.1.

## Core intent {#CHR-000}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=rv32i-v2.1#1.1 origin-status=paraphrase -->

The design is **one hart** ([[DEF-HART-001]]) executing the RV32I base integer
instruction set ([[DEF-RV32I-001]]) and nothing else. It MUST retire exactly one
instruction per clock cycle ([[EXEC-CPI-001]]), MUST fetch instructions and
access data through two independent memory ports ([[MEM-ORG-001]]), and MUST
expose exactly 32 general-purpose registers and one program counter as
programmer-visible state ([[ARCH-STATE-001]]).

The design point is the floor of a *useful* processor: enough to run compiled
RV32I code, and nothing above that. Every structure a larger core would add —
pipeline registers, forwarding, prediction, caches, a bus, a trap mechanism — is
absent by decision, not by omission, and each absence is a clause.

## In scope: the RV32I base, at version 2.1 {#CHR-SCOPE-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=rv32i-v2.1#1.1 origin-status=paraphrase -->

The instruction set MUST be the RV32I base integer instruction set, version 2.1,
in full: 40 instructions, 32 × 32-bit general-purpose registers with `x0`
hardwired to zero, and a 32-bit program counter ([[ISA-SET-001]]).

No standard extension is implemented. `M`, `A`, `F`, `D`, `Q`, `C`, `Zicsr` and
`Zifencei` are all out of scope, and an encoding belonging to any of them MUST
be treated as an illegal instruction ([[EXEC-ILL-001]]). A `C`-extension
encoding is not merely unimplemented: because it is absent, every instruction is
4 bytes and every branch or jump target MUST be 4-byte aligned
([[EXEC-BR-001]]).

## Out of scope: the privileged architecture, in its entirety {#CHR-SCOPE-002}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 origin=rv32i-v2.1#intro:exceptions origin-status=interpretation -->

The core MUST implement no part of the RISC-V privileged architecture
([[DEF-PRIV-001]]). Specifically, it MUST NOT implement:

- a **CSR** address space, and therefore no `CSRRW` / `CSRRS` / `CSRRC` and no
  immediate forms of them — those are `Zicsr`, not the base;
- any counter. `rdcycle`, `rdtime` and `rdinstret` do not exist
  ([[ISA-DEV-002]]);
- any trap mechanism: no `mtvec`, no `mepc`, no `mcause`, no `mstatus`, and no
  return-from-trap instruction;
- any interrupt: no interrupt input, no interrupt enable, no pending state;
- any privilege mode. The core executes at one undifferentiated level; there is
  no machine / supervisor / user distinction to observe or to change;
- any physical-memory protection unit and any address-translation unit.
  Addressing MUST be physical throughout ([[MEM-ORG-001]]).

This is the defining choice of the design ([[D-0002]]) and it is not free. With
no trap mechanism there is nowhere for an exception to go, so the four
conditions a privileged implementation would turn into traps — `ECALL`,
`EBREAK`, a misaligned data access, and a misaligned jump target — MUST instead
halt the core ([[EXEC-HALT-001]]), and that substitution MUST be declared as a
deviation rather than presented as a simplification ([[ISA-DEV-001]]).

## Goals {#CHR-GOAL-001}
<!-- ndf: kind=arch level=should layer=L0 status=draft since=0.1 -->

The design SHOULD achieve:

1. Correct execution of any RV32I program that stays inside the execution
   environment this core offers ([[ISA-EEI-001]]).
2. One instruction per clock, unconditionally — no configuration, no
   instruction, and no memory response may lower it ([[CON-CPI-001]]).
3. A specification small enough to read end to end before writing the first line
   of an implementation, and complete enough that the implementation needs no
   further decisions about programmer-visible behavior.
4. A design-space surface that is explicit rather than implicit: the four
   parameters worth revisiting are named as options with defaults and ranges
   ([[PRM-PIPE-001]], [[PRM-SHIFT-001]], [[PRM-RF-001]], [[PRM-RESET-001]]).

## Non-goals (design boundaries) {#CHR-NG-001}
<!-- ndf: kind=arch level=must layer=L0 status=draft since=0.1 -->

The core MUST NOT rely on:

1. An operating system, a runtime, or any agent that could service an
   environment call — `ECALL` has no return path here ([[ISA-EEI-001]]).
2. An interrupt controller, a timer, or any other external event source. The
   core has no input by which such an agent could reach it ([[CHR-SCOPE-002]]).
3. A bus protocol, an arbiter, a cache, a write buffer, or any transaction that
   outlives the cycle that issued it ([[MEM-TIME-001]]).
4. Speculation of any kind. Nothing is ever in flight, so nothing is ever
   squashed ([[EXEC-CPI-002]]).
5. Any register holding a defined value at reset other than the program counter
   ([[CORE-RF-003]]).
