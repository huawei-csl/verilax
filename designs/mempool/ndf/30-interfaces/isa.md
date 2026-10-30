# Interfaces — the instruction set

What software may use, and where the design departs from what the RISC-V
specifications would lead a reader to expect.

## RV32IMAXpulpimg {#ISA-SET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=verbatim refines=CHR-SCOPE-001 -->

Every core MUST implement, for one hart each:

```text ndf:normative
RV32I      base integer instruction set, 32 registers, 32-bit addresses
M          integer multiply and divide
A          atomics: LR/SC and the word AMOs, executed in the banks   BANK-AMO-001
Xpulpimg   the custom integer DSP extension                          ISA-XPULP-001
fence      the RVWMO ordering instructions                           SYNC-MM-001
```

No floating-point extension and no compressed-instruction extension are
implemented. Whether `Zicsr` and `Zifencei` are, and which CSRs exist, is not
stated. This tree implements `Zicsr`'s instructions on a read-only set —
`mhartid`, `mcycle`, `minstret` and their aliases, and in simulation the six
cycle-class counters of [[D-0035]] with their `mcountinhibit` — and `fence.i` as a `fence`
([[CORE-OPEN-001]], [[D-0010]]).

## Xpulpimg {#ISA-XPULP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=ISA-SET-001 -->

The cores MUST implement Xpulpimg ([[DEF-XPULPIMG-001]]) on the IPU
([[CORE-IPU-001]]). The paper names, and its results depend on, at least:

```text ndf:normative
multiply-accumulate   rd += rs1 × rs2, 32-bit, one instruction   reads 3 registers
load post-increment   load, then rs1 += offset, one instruction  writes 2 registers
```

A MAC counts as two operations ([[DEF-OP-001]]). The paper gives no more,
and this tree's Xpulpimg is exactly these and their subtracting and storing
twins, encoded here in the custom opcode space ([[D-0011]], closing
[[Q-002]]):

```text ndf:normative
p.mac  rd, rs1, rs2     custom-2 (0x5B) R-type f3=0 f7=0    rd += rs1*rs2
p.msu  rd, rs1, rs2     custom-2 (0x5B) R-type f3=0 f7=1    rd -= rs1*rs2
p.lX   rd, imm(rs1!)    custom-0 (0x0B) I-type, f3 as LOAD   rd = M[rs1]; rs1 += imm
p.sX   rs2, imm(rs1!)   custom-1 (0x2B) S-type, f3 as STORE  M[rs1] = rs2; rs1 += imm
```

No SIMD, `min`/`max`/`abs` or bit-manipulation instruction of the PULP family
is part of it.

## Declared deviations {#ISA-DEV-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=ISA-SET-001 -->

The implementation MUST document these as departures from a conventional
RISC-V hart, not present them as simplifications:

1. **No precise exceptions on loads.** Loads retire out of order
   ([[CORE-OOO-001]]); nothing can fault after issue, so nothing is lost, but
   no exception architecture could be added without a reorder buffer.
2. **No interrupts and no privilege modes** beyond what `wfi`-style sleep needs
   ([[CHR-SCOPE-002]]).
3. **Atomics execute at the memory**, not in the core ([[BANK-AMO-001]]). The
   ISA permits this; it is declared because LR/SC's reservation granularity and
   ownership follow from the bank controller ([[BANK-LRSC-001]]).
4. **No virtual memory**; every address is physical.
5. **No LR/SC forward-progress guarantee under contention.** A bank holds one
   reservation, and a second core's `lr.w` replaces it ([[D-0016]]); two cores
   alternating on one bank can each fail the other's `sc.w` indefinitely.
6. **No traps.** An illegal instruction, `ecall`, `ebreak` or `mret` halts the
   core and raises its `illegal` output ([[CORE-OPEN-001]], [[D-0010]]); the
   paper does not say what one does.

## Functional conformance {#ISA-CONF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=ISA-SET-001,ISA-DEV-001 -->

Each core MUST execute every instruction of [[ISA-SET-001]] with the semantics
the RISC-V specifications give it, except where [[ISA-DEV-001]] declares
otherwise; and a program of many cores MUST observe only the outcomes RVWMO
allows ([[SYNC-MM-001]]). [[VER-ISA-001]] and [[VER-MM-001]] check both.
