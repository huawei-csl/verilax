# Interfaces — the wrapper's ports

## The ports {#IO-PORT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#cvfpu/variants/fp32_fma/cvfpu_fp32_fma_synth.sv origin-status=verbatim -->

`cvfpu_fp32_fma_synth` MUST have exactly these ports. The direction follows from
the suffix: `_i` and `_ni` in, `_o` out.

```text ndf:normative
clk_i            1
rst_ni           1
operands_i       96    three binary32 operands, operand 0 in the low bits
is_boxed_i       3
rnd_mode_i       3     ARITH-RND-001
op_i             5     ARITH-OP-001
op_mod_i         1
tag_i            1
mask_i           1
aux_i            1
in_valid_i       1
in_ready_o       1
flush_i          1
result_o         32
status_o         5     FLAG-SET-001
extension_bit_o  1
tag_o            1
mask_o           1
aux_o            1
out_valid_o      1
out_ready_i      1
busy_o           1
```
