# Behaviour — the handshake and the side-band fields

## Zero latency, everything passes through {#HS-PASS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=interpretation -->

With no register stage ([[ARCH-COMB-001]]) the unit MUST deliver an operation
in the cycle it is offered, and its handshake and side-band outputs MUST be its
inputs:

```text ndf:normative
out_valid_o       in_valid_i
in_ready_o        out_ready_i
busy_o            in_valid_i
tag_o             tag_i
mask_o            mask_i
aux_o             aux_i
extension_bit_o   1
```

`extension_bit_o` is 1 because a binary32 result is always NaN-boxed into a
wider register by its consumer. `flush_i` has no effect.
