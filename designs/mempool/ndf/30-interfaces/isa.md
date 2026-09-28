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
stated ([[Q-001]]).

## Xpulpimg {#ISA-XPULP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 origin=tc23#II-A origin-status=paraphrase refines=ISA-SET-001 depends-on=Q-002 -->

The cores MUST implement Xpulpimg ([[DEF-XPULPIMG-001]]) on the IPU
([[CORE-IPU-001]]). The paper names, and its results depend on, at least:

```text ndf:normative
multiply-accumulate   rd += rs1 × rs2, 32-bit, one instruction   reads 3 registers
load post-increment   load, then rs1 += offset, one instruction  writes 2 registers
```

A MAC counts as two operations ([[DEF-OP-001]]). The full list, the
encodings, and whether the SIMD and bit-manipulation instructions of the PULP
family are included are [[Q-002]]'s.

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
   ownership follow from the bank controller ([[Q-009]]).
4. **No virtual memory**; every address is physical.

What an illegal instruction does is not stated ([[Q-001]]).

## Functional conformance {#ISA-CONF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001 depends-on=ISA-SET-001,ISA-DEV-001 -->

Each core MUST execute every instruction of [[ISA-SET-001]] with the semantics
the RISC-V specifications give it, except where [[ISA-DEV-001]] declares
otherwise; and a program of many cores MUST observe only the outcomes RVWMO
allows ([[SYNC-MM-001]]). [[VER-ISA-001]] and [[VER-MM-001]] check both.
