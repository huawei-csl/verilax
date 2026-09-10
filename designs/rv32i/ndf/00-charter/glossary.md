# Glossary — Minimal RV32I Core

Terms of art, with the spelling the rest of the tree uses. Where a term is the
RISC-V ISA's, the definition here restates the ISA's and does not extend it;
where a term is this design's own, the definition here is its only source.

## Hart {#DEF-HART-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=rv32i-v2.1#intro:harts origin-status=paraphrase -->

A **hart** is one hardware thread of execution: one program counter, one set of
architectural registers, and one instruction stream. This core has exactly
**one** hart. "Core", "hart" and "processor" therefore denote the same thing
throughout this tree, and no clause distinguishes them.

Because there is one hart and no other agent on the memory ports, there is no
concurrency to specify: no coherence, no synchronisation primitive, and no
memory-ordering question that is not already answered by program order
([[MEM-MODEL-001]]).

## RV32I — the RISC-V base integer ISA {#DEF-RV32I-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=rv32i-v2.1#1.1 origin-status=paraphrase -->

**RV32I** is the 32-bit base integer instruction set, version 2.1: 40
instructions, integer registers of **XLEN** = 32 bits, and no floating point, no
multiply or divide, no atomics, and no compressed encodings. It is a complete
instruction set on its own — a base, not a subset of something larger — which is
what makes it a legitimate target for a core that implements nothing else.

Version 2.1 is the ratified version and is the one this tree cites. Where a
clause quotes a section number it is a section of that document.

## GPR {#DEF-GPR-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=rv32i-v2.1#1.1.1 origin-status=paraphrase -->

A **GPR (general-purpose register)** is one of the 32 architectural integer
registers `x0`–`x31`, each 32 bits wide. `x0` is hardwired to zero: it reads as
zero and a write to it has no effect ([[CORE-RF-001]]). The remaining 31 are
ordinary read/write state and hold no defined value until software writes them
([[CORE-RF-003]]).

The register file ([[CORE-RF-002]]) is the physical structure that holds the 31
writable registers; the GPRs are the architectural names it presents.

## ALU {#DEF-ALU-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

The **ALU (arithmetic/logic unit)** is the combinational block that computes the
result of every register-writing instruction other than a load: add, subtract,
signed and unsigned compare, bitwise `AND` / `OR` / `XOR`, and the three shifts. It is
one of the six segments of the critical path ([[CON-FMAX-001]]) and its
operation list is [[CORE-ALU-001]].

Address arithmetic — `PC + immediate`, `rs1 + immediate` — is not part of this
definition; whether it reuses the same adder is an implementation choice
([[CORE-ALU-001]]).

## CPI {#DEF-CPI-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

**CPI (cycles per instruction)** is clock cycles elapsed divided by instructions
**retired** over the same interval. An instruction **retires** in the cycle in
which its complete architectural effect — register write, memory effect, and
program-counter update — becomes visible; in this core that is the same cycle in
which it was fetched ([[EXEC-CPI-001]]).

CPI here is exactly 1, not approximately 1: there is no cycle in which the core
is running and does not retire, and no cycle in which it retires more than once
([[CON-CPI-001]]). A halted core retires nothing and CPI is undefined for that
interval.

## Halt {#DEF-HALT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 -->

**Halt** is this core's terminal state, and it is this design's own term, not
the ISA's. A halted core asserts `halt_o`, retires no further instruction,
issues no memory access, and changes no architectural state. It leaves the halt
state only through reset ([[EXEC-HALT-002]]).

Halt is what stands in for a trap in a core with no trap mechanism
([[EXEC-HALT-001]]). It is strictly weaker: a trap suspends a program and
returns to it, halt ends it. Nothing resumes.

## Privileged architecture {#DEF-PRIV-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 origin=riscv-priv-1.12#ch1 origin-status=paraphrase -->

The **privileged architecture** is the separate RISC-V specification defining
the machinery an operating system and a trap handler need. The pieces this tree
names in order to exclude them are:

- a **CSR (control and status register)** — the 4096-entry address space read
  and written by the `Zicsr` instructions, and the place every counter,
  trap-handler address and mode bit lives;
- a **trap** — the transfer of control that suspends the running program,
  records its cause and resumption address, and enters a handler;
- an **MMU (memory management unit)** — address translation between virtual and
  physical addresses;
- a **PMP (physical memory protection unit)** — per-region access permissions
  checked on every access.

None of these exists here ([[CHR-SCOPE-002]]). The terms appear only in negative
statements and in the deviations they force ([[ISA-DEV-001]]).
