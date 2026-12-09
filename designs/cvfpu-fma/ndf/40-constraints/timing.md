# Constraints — the suite's timing constraints

## One combinational path budget {#CON-CLK-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cvfpu/variants/fp32_fma/asap7/default.sdc origin-status=verbatim -->

Implemented in ASAP7, the unit MUST meet the suite's constraints: a virtual
clock, since the unit has no register ([[ARCH-COMB-001]]), with every data input
and every output delayed against it.

```text ndf:normative
virtual_clk          1500 ps
input delay          100 ps    every data input
output delay         100 ps    every output
input driving cell   INVx1_ASAP7_75t_R
output load          1.0
false path           from clk_i and rst_ni
```

So every input-to-output path MUST fit in 1300 ps. The suite gives no other
technology a timing constraint.
