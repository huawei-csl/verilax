# Behaviour — the operations and the rounding

`a`, `b` and `c` are `operands_i[0]`, `operands_i[1]` and `operands_i[2]`, each
an IEEE 754 binary32 encoding.

## The four operations {#ARITH-OP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=verbatim -->

`op_i` and `op_mod_i` MUST select the exact result that [[ARITH-RND-001]]
rounds, as below. `op_mod_i` negates the addend in every row. For `ADD` the
multiplicand `a` is replaced by +1.0 and is ignored, operand and boxing bit
alike; for `MUL` the addend `c` is replaced by a zero, -0 except under `RDN`,
where it is +0, so that a zero product keeps its sign.

```text ndf:normative
op_i  name     op_mod_i=0          op_mod_i=1
0     FMADD     (a * b) + c         (a * b) - c
1     FNMSUB   -(a * b) + c        -(a * b) - c
2     ADD             b + c               b - c
3     MUL      (a * b) + (∓0)      not an operation
```

Any other `op_i`, and `MUL` with `op_mod_i` = 1, MAY produce any result and
any flags; a source of operations MUST NOT issue them.

## One rounding of the exact result {#ARITH-RND-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/main/src/fpnew_rounding.sv origin-status=interpretation -->

For finite operands the result MUST be the exact value [[ARITH-OP-001]] selects,
rounded once to binary32 under the mode `rnd_mode_i` names, with subnormal
results and overflow to infinity or to the largest finite value as IEEE 754-2019
§4.3 and §7.4 give them:

```text ndf:normative
rnd_mode_i  mode  rounds
0           RNE   to nearest, ties to even
1           RTZ   toward zero
2           RDN   toward -infinity
3           RUP   toward +infinity
4           RMM   to nearest, ties away from zero
5           ROD   to odd: an inexact result takes the odd neighbour
```

`ROD` is not a RISC-V mode. Codes 6 (`RSR`, stochastic rounding, compiled out
by [[PRM-DER-001]]) and 7 (`DYN`) MAY produce any result; a source of operations
MUST resolve `DYN` before issuing.

## The sign of an exact zero {#ARITH-ZERO-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=ARITH-RND-001
     origin=pulp-suite#cvfpu/main/src/fpnew_rounding.sv origin-status=interpretation -->

When the exact result is zero the result MUST be a zero signed by IEEE 754-2019
§6.3: the common sign when the product and the addend are both zeros of one
sign; otherwise -0 under `RDN` and +0 under every other mode. A nonzero exact
result that rounds to zero keeps its own sign.

## The datapath {#ARITH-DP-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARITH-RND-001
     origin=pulp-suite#cvfpu/main/src/fpnew_fma.sv origin-status=interpretation -->

The unit MUST compute [[ARITH-RND-001]]'s result with one rounding, by this
mechanism (widths for p = 24, [[PRM-DER-001]]):

```text ndf:normative
product      48 bits    the 24 x 24 significand product, placed 2 bits up in a 76-bit field
addend       76 bits    c's significand shifted right by the exponent difference; bits
                        shifted out below the field fold into one sticky bit
sum          77 bits    product + addend, the addend inverted with a carry-in on an
                        effective subtraction; a negative sum is negated
normalise    51 bits    leading zeros counted over the low 2p + 3 bits of the sum when
                        the product anchors or the operation cancels; one further
                        1-bit shift either way
round        31 bits    exponent and mantissa rounded as one unsigned integer with a
                        round and a sticky bit, so a carry out of the mantissa
                        increments the exponent and reaches infinity on its own
```

The addend shift saturates at 3p + 4 = 76 when the addend lies wholly below the
product, and is zero when the product lies wholly below the addend.
