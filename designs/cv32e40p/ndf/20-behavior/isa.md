# Behaviour — the instruction set

## The ISA {#ISA-BASE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_cs_registers.sv origin-status=interpretation -->

The core MUST execute RV32I with the M and C extensions, Zicsr and Zifencei, in
machine mode only, as the RISC-V specifications define them. `misa` MUST read
[[PRM-DER-001]]'s `MISA_VALUE`:

```text ndf:normative
misa   0x40001104   MXL = 1 (32-bit), extensions C, I, M
```

No user mode, no floating point, no atomics, and none of the PULP custom
instructions or hardware loops ([[PRM-CFG-001]]).
