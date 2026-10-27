# Behavior — the processing element (deltas)

Replaces one clause of the mempool tree's `20-behavior/core.md`; the rest of
that file is inherited.

## What the core must be — inherited {#CORE-PE-001}
<!-- ndf: kind=info layer=L1 status=draft since=0.1 tracks=ndf://mempool/CORE-PE-001 -->

Inherited unchanged: this tree states it as `mempool:CORE-PE-001` does. It stands
here only so that the clauses replaced under it have a parent to refine.

## The core's internals, with the Snitch paper admitted {#CORE-OPEN-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=snitch#II-A1 origin-status=interpretation refines=CORE-PE-001 tracks=ndf://mempool/CORE-OPEN-001 -->

The core MUST be `mempool:CORE-OPEN-001`'s, with one change and its
priorities confirmed by the Snitch paper ([[D-0002]]):

```text ndf:normative
issue        single stage, single issue; fetch a combinational L0 lookup
scoreboard   one bit per register in flight (x0 untracked); stall while a source or
             the destination is pending; no forwarding
LSU          8 slots, the slot index the request's tag; responses in any order;
             every request answered, stores included; fence and fence.i wait for all 8
             free; a load issues only with a slot free for its result
write ports  port 0: results that retire at issue; port 1: a memory response, else the
             IPU — Snitch's priority, single-cycle > LSU > accelerator
IPU          M and the Xpulpimg MAC; multiply and MAC 2 pipelined stages;
             divide and remainder bit-serial with operand pre-shifting and early
             exit, at most 32 cycles
CSRs         mhartid, mcycle, minstret, their high halves and user aliases;
             read-only, writes ignored
sleep        wfi, until a wake-up; a wake-up to an awake core is kept
illegal      an illegal instruction, ecall, ebreak or mret halts the core
```

The in-order load responses, fire-and-forget stores, single write port and
per-Hive multiplier of the Snitch paper are **not** taken: the MemPool paper
replaces each ([[D-0002]]).
