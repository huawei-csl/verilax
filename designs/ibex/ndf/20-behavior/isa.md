# Behaviour — the instruction set

## The ISA {#ISA-BASE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/main/rtl/ibex_cs_registers.sv origin-status=interpretation -->

The core MUST execute RV32I with the M extension and the compressed extensions
Zca, Zcb and Zcmp, Zicsr and Zifencei, in machine mode and user mode, as the
RISC-V specifications define them, except where [[ISA-EXCL-001]] says
otherwise. `misa` MUST read [[PRM-DER-001]]'s `MISA_VALUE`:

```text ndf:normative
misa   0x40101104   MXL = 1 (32-bit), extensions C, I, M, U
```

No floating point, no atomics, no supervisor mode, no bit manipulation
(`RV32B` none, [[PRM-CFG-001]]).

## Where the core departs from the architectural tests {#ISA-EXCL-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ISA-BASE-001
     origin=pulp-suite#ibex/data/ibex_riscv_compliance_tb/README.md origin-status=paraphrase -->

Four programs of the RISC-V compliance suite at the revision the suite pins are
known not to pass on Ibex and are excluded from [[VER-COMP-001]]:

```text ndf:normative
rv32i_I-EBREAK-01          reads stvec, which Ibex does not implement
rv32i_I-ECALL-01           reads stvec
rv32i_I-MISALIGN_JMP-01    expects a trap Ibex's compressed instructions rule out
rv32i_I-MISALIGN_LDST-01   expects a trap; Ibex performs a misaligned load or store
```

A misaligned load or store MUST complete as two aligned accesses rather than
trap ([[MEM-MIS-001]]).
