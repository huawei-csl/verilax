# Behaviour — special operands

## NaN results are canonical {#SPC-NAN-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=verbatim -->

When any operand that the operation reads ([[ARITH-OP-001]]) is a NaN, the result
MUST be the canonical quiet NaN, whatever the NaN's sign and payload. NV is
raised when one of them is signalling and not otherwise ([[FLAG-SET-001]]).

```text ndf:normative
canonical NaN   0x7fc00000
```

## Infinities {#SPC-INF-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=verbatim -->

In this order of precedence, the result MUST be:

1. the canonical NaN with NV, when one factor is an infinity and the other a
   zero — whatever the addend is, a quiet NaN included (the RISC-V rule);
2. the canonical NaN, per [[SPC-NAN-001]], when no such product exists and an
   operand is a NaN;
3. the canonical NaN with NV, when the product is an infinity and the addend an
   infinity of the opposite sign;
4. an infinity signed as the product, when the product is an infinity;
5. an infinity signed as the addend, when only the addend is one.

No flag is raised in cases 4 and 5.

## An operand that is not NaN-boxed is a quiet NaN {#SPC-BOX-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=SPC-NAN-001
     origin=pulp-suite#cvfpu/main/src/fpnew_classifier.sv origin-status=verbatim -->

An operand whose `is_boxed_i` bit is 0 MUST be read as a quiet NaN, whatever its
32 bits are. Bit *i* of `is_boxed_i` qualifies `operands_i[i]`; the bits of the
operands an operation replaces ([[ARITH-OP-001]]) are ignored.
