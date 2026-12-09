# Architecture — the compiled configuration

## The configuration as compiled {#PRM-CFG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/variants/fp32_fma/cvfpu_fp32_fma_synth.sv origin-status=verbatim -->

The unit MUST be compiled with these parameters, the wrapper's overrides of
`fpnew_fma`'s and its own `TagWidth` default. `FpFormat` 0 is
`fpnew_pkg::FP32`; `PipeConfig` 0 is `BEFORE`, which with no registers places
none.

```text ndf:normative
FpFormat       0
NumPipeRegs    0
PipeConfig     0
TagWidth       1
```

`AuxType` is `logic`, one bit.

## What the configuration derives {#PRM-DER-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PRM-CFG-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=interpretation -->

`fpnew_fma` derives its widths from [[PRM-CFG-001]] by the formulas in its
source (`p` is `PRECISION_BITS`). Elaborated, they MUST be:

```text ndf:normative
WIDTH                32    fp_width(FP32)
EXP_BITS             8
MAN_BITS             23
BIAS                 127
PRECISION_BITS       24    p = MAN_BITS + 1
LOWER_SUM_WIDTH      51    2p + 3, the part of the sum the leading-zero count searches
LZC_RESULT_WIDTH     6     clog2(LOWER_SUM_WIDTH)
EXP_WIDTH            10    max(EXP_BITS + 2, LZC_RESULT_WIDTH)
SHIFT_AMOUNT_WIDTH   7     clog2(3p + 5)
NUM_INP_REGS         0
NUM_MID_REGS         0
NUM_OUT_REGS         0
AbsWidth             31    the rounding unit's operand, EXP_BITS + MAN_BITS
EnableRSR            0     stochastic rounding off
```

The values are read from Verilator's elaboration of the synthesis file list,
not computed by hand ([[VER-ELAB-001]]).
