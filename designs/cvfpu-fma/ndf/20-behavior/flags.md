# Behaviour — the exception flags

## The flags and when they are raised {#FLAG-SET-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/variants/fp32_fma/cvfpu_fp32_fma_synth.sv origin-status=verbatim -->

`status_o` MUST carry the five IEEE 754 flags of the operation, packed:

```text ndf:normative
bit 4   NV   invalid operation
bit 3   DZ   divide by zero — never raised
bit 2   OF   overflow
bit 1   UF   underflow
bit 0   NX   inexact
```

NV MUST be raised exactly in the cases [[SPC-NAN-001]] and [[SPC-INF-001]]
give. OF MUST be raised when the result, rounded as if the exponent range were
unbounded, exceeds the largest finite value; NX MUST be raised when the
delivered result differs from the exact one, overflow included. A NaN or
infinity result raises neither. UF is [[FLAG-UF-001]]'s.

## Underflow is detected on the delivered result {#FLAG-UF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=FLAG-SET-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=interpretation
     conflicts-with=CHR-INTENT-001 -->

UF MUST be raised exactly when NX is and the delivered result is subnormal or
zero (its exponent field is 0).

This is not IEEE 754's tininess after rounding, which RISC-V requires: that
rounds the exact result to 24 bits with an unbounded exponent and calls it tiny
when that is below 2⁻¹²⁶. The two differ in one class only, which MUST be the
only difference:

```text ndf:normative
exact result   0 < |x| < 2^-126, inexact
rounded        to |x| = 2^-126 at the subnormal precision (the result is 0x00800000 or 0x80800000)
24-bit         below 2^-126 with an unbounded exponent
IEEE flags     UF NX
this unit      NX
```

Whether the unit or the contract it was taken to meet is to give way is open
([[Q-001]]). The suite's own regression skips this class of vector
([[VER-TB-001]]).
