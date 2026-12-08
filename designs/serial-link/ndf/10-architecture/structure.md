# Architecture — structure and clock domains

## The top level {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#serial_link/variants/default/serial_link_synth.sv origin-status=paraphrase -->

The top module MUST be `serial_link_synth`, which instantiates one `slink` and
fixes its type parameters to the bus types of [[PRM-CFG-001]]. It renames
`slink`'s `ddr_rcv_clk_i/o` and `ddr_i/o` to `slink_rcv_clk_i/o` and
`slink_i/o`, and otherwise passes every port through unchanged.

## Four layers and a register file {#ARCH-LAYER-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#serial_link/main/src/slink.sv origin-status=paraphrase -->

`slink` MUST be composed of, in the order a transmitted beat passes them:

```text ndf:normative
protocol layer      slink_prot_layer     AXI4 channels <-> one packet per stream word   PROT-*
data link layer     slink_link_layer     stream word <-> flits of NumBitsPerCycle bits  LINK-*
channel allocator   slink_ch_alloc       absent: EnChAlloc = 0, a feed-through
physical layer      slink_phys_layer     one per channel; flits <-> DDR lanes           PHY-*
register file       slink_reg            APB, PeakRDL-generated                         REG-*
```

With one channel ([[PRM-CFG-001]]) the allocator is not instantiated: the data
link layer connects to the single physical layer directly (`gen_no_channel_alloc`).

## Clock and reset domains {#ARCH-CLK-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#serial_link/main/src/slink.sv origin-status=paraphrase -->

The design MUST keep these domains, each with its own active-low asynchronous
reset:

```text ndf:normative
clk_i     / rst_ni       always-on SoC clock: the register file only
clk_sl_i  / rst_sl_ni    the link clock, gateable: protocol, data link and physical layers
clk_reg_i / rst_reg_ni   the APB clock: the source side of an APB clock-domain crossing
slink_rcv_clk_i          the clock forwarded by the far end: the receive capture registers
```

The APB crossing (`apb_cdc`, `LogDepth=1`) is present because `NoRegCdc = 0`.
The register file's `clk_ena` and `reset_n` outputs are upstream's means for the
SoC to gate `clk_sl_i` and to drive `rst_sl_ni` ([[REG-CTRL-001]]); the wrapper
exports them and connects nothing to them.
