# Interfaces — the top module's ports

## Ports of `serial_link_synth` {#IO-PORT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#serial_link/variants/default/serial_link_synth.sv origin-status=verbatim -->

The top module MUST have exactly these ports:

```text ndf:normative
clk_i  rst_ni  clk_sl_i  rst_sl_ni  clk_reg_i  rst_reg_ni     in    1 each, ARCH-CLK-001
testmode_i                                                     in    1
axi_in_req_i    axi_req_t      in      axi_in_rsp_o    axi_rsp_t  out     AXI4 subordinate port
axi_out_req_o   axi_req_t      out     axi_out_rsp_i   axi_rsp_t  in      AXI4 manager port
apb_req_i       apb_req_t      in      apb_rsp_o       apb_rsp_t  out     APB, REG-MAP-001
slink_rcv_clk_i [NumChannels]  in      slink_rcv_clk_o [NumChannels]  out
slink_i  [NumChannels][NumLanes]  in   slink_o  [NumChannels][NumLanes]  out
isolated_i [2]  in             isolate_o [2]  out
clk_ena_o       out            reset_no       out
```

The bus structs are the `axi/typedef.svh` and `apb/typedef.svh` macros over the
widths of [[PRM-CFG-001]].

## AXI4 on both ports {#IO-AXI-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=PROT-XFER-001 -->

Both AXI ports MUST follow the AXI4 handshake rules: a beat is transferred on a
cycle where its valid and ready are both high, and valid, once raised, stays
high with its payload stable until the transfer ([[VER-TB-001]]).
