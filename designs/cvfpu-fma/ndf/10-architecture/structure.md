# Architecture — structure

## The wrapper and what it instantiates {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#cvfpu/variants/fp32_fma/cvfpu_fp32_fma_synth.sv origin-status=verbatim -->

`cvfpu_fp32_fma_synth` MUST instantiate one `fpnew_fma` for binary32 with no
pipeline register ([[PRM-CFG-001]]), cast its 3-bit rounding mode and 5-bit
operation inputs to `fpnew_pkg`'s enumerations, and pack `fpnew_fma`'s status
struct into the 5-bit `status_o` ([[FLAG-SET-001]]). The elaborated design MUST
consist of exactly these modules:

```text ndf:normative
cvfpu_fp32_fma_synth   the suite's wrapper
fpnew_fma              the unit
fpnew_classifier       classifies the three operands
lzc                    leading-zero count of the sum, common_cells
fpnew_rounding         the one rounding step
```

The rounding unit's stochastic-rounding generator (`lfsr_sr`) is in the file
list but MUST NOT be elaborated: `fpnew_fma` instantiates the rounding unit with
stochastic rounding disabled ([[PRM-DER-001]]).

## No state {#ARCH-COMB-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=interpretation -->

With [[PRM-DER-001]]'s zero input, middle and output register stages, every
output of the wrapper MUST be a combinational function of its inputs in the
same cycle: `clk_i`, `rst_ni` and `flush_i` reach no register and change no
output. The three pipeline generate loops of `fpnew_fma` run zero times, and the
only clocked logic in the rounding unit is the disabled generator.
