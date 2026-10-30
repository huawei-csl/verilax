# Behavior — the processing element

The core is "Snitch", a published design the paper cites and then modifies.
The paper states the properties MemPool needs from it and the modifications it
makes; it does not describe Snitch's internals. This file states the first two,
and the internals this tree designed from them ([[D-0010]]) — from the paper
alone, so they are not Snitch's.

## What the core must be {#CORE-PE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CHR-SCOPE-001 -->

Each core MUST be:

- a **32-bit RISC-V core** executing RV32IMAXpulpimg ([[ISA-SET-001]]);
- **single-stage**, with no pipelined instruction fetch, so that the
  instruction-cache lookup sits in series with the core's own path
  ([[IC-L0-001]]);
- **single-issue** — at most one instruction issued per cycle;
- equipped with a **scoreboard** that tracks destination registers of
  instructions still in flight, so that issue continues past an outstanding load
  or offloaded instruction and stalls only on a read-after-write dependency on
  one ([[CORE-SB-001]]);
- equipped with an **accelerator port** through which it offloads instructions
  to pipelined functional units and continues issuing ([[CORE-IPU-001]]).

Its area MUST be small enough that four of them with their IPUs fit a tile's
share of the area budget ([[CON-AREA-002]]).

## Outstanding transactions {#CORE-SB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CORE-PE-001 depends-on=PRM-OUTST-001 -->

The core's load-store unit MUST allow **eight outstanding memory
transactions** ([[PRM-OUTST-001]]). That issue MUST NOT stall while fewer than
eight are outstanding, except on a read-after-write hazard on a register one of
them will write, is this tree's reading of the scoreboard's purpose.

The paper's reason: eight hides the L1's five-cycle worst-case zero-load
latency ([[ICN-LAT-001]]) with headroom for load-induced latency, provided the
compiler schedules loads early enough ([[RT-TOOL-001]]).

## Out-of-order load retirement {#CORE-OOO-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CORE-PE-001 depends-on=ICN-ORD-001 -->

The L1 interconnect does not return responses in request order
([[ICN-ORD-001]]). The core MUST therefore accept load responses in any order
and MUST write each to the register its load named, retiring loads out of
order.

This is legal only because nothing in the design can fault after issue: the
interconnect never returns an error, there is no virtual memory and there are no
external interrupts ([[CHR-SCOPE-002]]). The paper notes that a reorder buffer
in the load-store unit could restore in-order retirement; its design point has
none, and neither does this one ([[ISA-DEV-001]]).

## Register file ports {#CORE-RF-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CORE-PE-001 -->

The integer register file MUST have **three read ports** — so a MAC can read
its two operands and its accumulator in one cycle — and **two write ports**, "to
reduce contention when retiring instructions with different latencies".

Which writer wins when more than two results are ready in one cycle, and how the
losers wait, is not stated; this tree's answer is [[CORE-OPEN-001]]'s
(a memory response always wins the second port, and the IPU's last stage
waits — [[D-0010]]).

## Integer processing unit {#CORE-IPU-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=CORE-PE-001 depends-on=ISA-XPULP-001 -->

Each core MUST have one **pipelined** integer processing unit on its
accelerator port that executes the Xpulpimg instructions ([[ISA-XPULP-001]]),
including multiply-accumulate. It MUST accept one instruction per cycle — the
paper's energy figures assume "all instructions, including multi-cycle ones,
are fully pipelined" and one instruction per cycle per core ([[VER-EPI-001]]).

Its pipeline depth, and whether it or the core executes the `M` extension's
multiply and divide, are not stated. This tree runs `M` in the IPU, multiply
and MAC in two pipelined stages, divide iterative ([[CORE-OPEN-001]],
[[D-0010]]). The paper's deepest logic path — 35 gates — is in the IPU
([[CON-TIME-003]]).

## Area of the processing element {#CORE-AREA-001}
<!-- ndf: kind=constraint level=should layer=L2 status=draft since=0.1 origin=tc23#fig12 origin-status=verbatim refines=CORE-PE-001 -->

In the paper's implementation one core with its IPU occupies **54 kGE**:
Snitch 26 kGE (48 %), IPU 25 kGE (46 %), the rest 3 kGE (6 %). A reproduction
SHOULD land in the same proportions ([[VER-AREA-001]]).

## The core's internals, designed here {#CORE-OPEN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=CORE-PE-001 -->

Snitch's decoder, its scoreboard organization, its load-store unit, the
accelerator-port protocol, its control-and-status registers and its sleep
instruction are not described in the paper. This tree designs them from the
properties above alone ([[D-0010]], closing [[Q-001]]). The core MUST:

```text ndf:normative
issue        single stage, single issue; fetch a combinational L0 lookup
scoreboard   one bit per register in flight; stall while a source or the
             destination is pending; no forwarding
LSU          8 slots, the slot index the request's tag; every request is
             answered, stores included; fence and fence.i wait for all 8 free
write ports  port 0: results that retire at issue; port 1: a memory response,
             else the IPU — a response always wins, the IPU's last stage waits
IPU          M and the Xpulpimg MAC; multiply and MAC 2 pipelined stages;
             divide and remainder iterative, 32 cycles
CSRs         mhartid, mcycle, minstret, their high halves and user aliases;
             read-only, writes ignored; in simulation only, mhpmcounter3..8
             (the six cycle classes of VER-CNT-001) and a writable
             mcountinhibit that pauses them (D-0035)
sleep        wfi, until a wake-up; a wake-up to an awake core is kept
illegal      an illegal instruction, ecall, ebreak or mret halts the core
```
