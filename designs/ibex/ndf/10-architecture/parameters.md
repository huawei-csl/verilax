# Architecture — the compiled configuration

## The configuration as compiled {#PRM-CFG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/variants/minimal/ibex_synth.sv origin-status=verbatim -->

`ibex_top` MUST be compiled with these parameters — `ibex_synth`'s defaults with
the variant's `RV32M` override, and `RegFile` and `RV32E` as `ibex_synth` fixes
them. The enumerations are `ibex_pkg`'s: `RV32M` 2 is `RV32MFast`, `RV32B` 0
`RV32BNone`, `RV32ZC` 3 `RV32ZcaZcbZcmp`, `RegFile` 0 `RegFileFF`.

```text ndf:normative
RV32E             0
RV32M             2
RV32B             0
RV32ZC            3
RegFile           0
BranchTargetALU   0
WritebackStage    0
ICache            0
ICacheECC         0
BranchPredictor   0
PMPEnable         0
PMPNumRegions     4
MHPMCounterNum    0
MHPMCounterWidth  40
DbgTriggerEn      0
DbgHwBreakNum     1
SecureIbex        0
MemECC            0
```

## What the configuration derives {#PRM-DER-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PRM-CFG-001
     origin=pulp-suite#ibex/main/rtl/ibex_cs_registers.sv origin-status=interpretation -->

Elaborated, these values MUST follow from [[PRM-CFG-001]]:

```text ndf:normative
MISA_VALUE         1074794756   0x40101104: MXL 32, I, M, C, U
RV32MEnabled       1
RegFileECC         0
DummyInstructions  0
ResetAll           0
```

The values are read from Verilator's elaboration of the synthesis file list
([[VER-ELAB-001]], [[D-0003]]).

## The debug module's addresses {#PRM-DBG-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#ibex/main/rtl/ibex_top.sv origin-status=verbatim -->

The wrapper MUST leave `ibex_top`'s debug-module address parameters at their
defaults. They are the only parameters of `ibex_top` on which the suite's
testbench tops differ from the wrapper ([[VER-BENCH-001]]), each setting its own:

```text ndf:normative
DmBaseAddr        0
DmAddrMask        4095
DmHaltAddr        2048
DmExceptionAddr   3840
```

Both testbench tops tie `debug_req_i` low. The difference still means the
suite's benches simulate a core that synthesis never builds, in this one
respect.
