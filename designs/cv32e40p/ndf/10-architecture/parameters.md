# Architecture — the compiled configuration

## The configuration as compiled {#PRM-CFG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_core.sv origin-status=verbatim -->

`cv32e40p_core` MUST be compiled with its default parameters, which the suite
does not override:

```text ndf:normative
COREV_PULP         0
COREV_CLUSTER      0
FPU                0
FPU_ADDMUL_LAT     0
FPU_OTHERS_LAT     0
ZFINX              0
NUM_MHPMCOUNTERS   1
```

## What the configuration derives {#PRM-DER-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PRM-CFG-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_cs_registers.sv origin-status=interpretation -->

Elaborated, these values MUST follow from [[PRM-CFG-001]]:

```text ndf:normative
MISA_VALUE    1073746180   0x40001104: MXL 32, I, M, C; no U
PULP_SECURE   0            machine mode only, no user mode
USE_PMP       0
A_EXTENSION   0
APU           0
IRQ_MASK      4294903944   0xffff0888: irq_i bits 3, 7, 11 and 16 to 31
```

The values are read from Verilator's elaboration of the synthesis file list
([[VER-ELAB-001]]).
