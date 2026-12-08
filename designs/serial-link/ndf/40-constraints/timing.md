# Constraints — timing

## The suite's ASAP7 constraints {#CON-CLK-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#serial_link/variants/default/asap7/default.sdc origin-status=verbatim -->

On ASAP7 the design MUST meet the suite's constraint file, which the suite's own
synthesis flow does not read:

```text ndf:normative
clk_i, clk_sl_i, clk_reg_i       500 ps each
slink_rcv_clk_i                  8000 ps
slink_rcv_clk_o                  generated from clk_sl_i, divided by 8
asynchronous groups              {clk, clk_sl, slink_tx_clk}  {clk_reg}  {slink_rcv_clk}
input and output delay           100 ps, each port against the clock of its domain
driving cell / load              INVx1_ASAP7_75t_R / 1.0
case analysis                    testmode_i = 0
false paths                      from rst_ni, rst_sl_ni, rst_reg_ni
```

The forwarded-clock period of 8 × 500 ps is the period [[PHY-TX-001]] produces at
its reset `clk_div`; the 8000 ps on the receive clock is looser than that by
two, and nothing in the sources says why ([[Q-002]]).
