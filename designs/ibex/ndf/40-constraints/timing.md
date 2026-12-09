# Constraints — the suite's timing constraints

## One clock at 1 GHz {#CON-CLK-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/variants/minimal/asap7/default.sdc origin-status=verbatim -->

Implemented in ASAP7, the core MUST meet the suite's constraints:

```text ndf:normative
clk on clk_i         1000 ps
input delay          100 ps    inputs_i, the interrupt inputs, debug_req_i, fetch_enable_i
output delay         100 ps    every output
input driving cell   INVx1_ASAP7_75t_R
output load          1.0
case analysis        test_en_i = 0
false path           from rst_ni, the cache and scramble inputs, hart_id_i,
                     boot_addr_i, mcounteren_writable_i, scan_rst_ni
```

The suite gives no other technology a timing constraint.
