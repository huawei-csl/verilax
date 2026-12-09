# Constraints — the suite's timing constraints

## One clock at 1 GHz {#CON-CLK-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/variants/default/asap7/default.sdc origin-status=verbatim -->

Implemented in ASAP7, the core MUST meet the suite's constraints:

```text ndf:normative
clk on clk_i         1000 ps
input delay          100 ps    the memory, APU, interrupt, debug and fetch-enable inputs
output delay         100 ps    every output
input driving cell   INVx1_ASAP7_75t_R
output load          1.0
case analysis        pulp_clock_en_i = 0, scan_cg_en_i = 0
false path           from rst_ni, boot_addr_i, mtvec_addr_i, dm_halt_addr_i,
                     hart_id_i, dm_exception_addr_i
```

The suite gives no other technology a timing constraint.
