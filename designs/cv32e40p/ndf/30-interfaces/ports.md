# Interfaces — the core's ports

## The ports {#IO-PORT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_core.sv origin-status=verbatim -->

`cv32e40p_core` MUST have exactly these ports, of these widths; the direction
follows from the suffix, `_i` and `_ni` in, `_o` out. The APU ports are the
floating-point interface, idle with `FPU` 0 ([[PRM-CFG-001]]).

```text ndf:normative
clk_i                 1
rst_ni                1
pulp_clock_en_i       1     cluster clock enable, unused with COREV_CLUSTER 0
scan_cg_en_i          1     ARCH-CG-001
boot_addr_i           32    BOOT-ADDR-001
mtvec_addr_i          32
dm_halt_addr_i        32
hart_id_i             32
dm_exception_addr_i   32
instr_req_o           1     MEM-PORT-001
instr_gnt_i           1
instr_rvalid_i        1
instr_addr_o          32
instr_rdata_i         32
data_req_o            1
data_gnt_i            1
data_rvalid_i         1
data_we_o             1
data_be_o             4
data_addr_o           32
data_wdata_o          32
data_rdata_i          32
apu_busy_o            1
apu_req_o             1
apu_gnt_i             1
apu_operands_o        96
apu_op_o              6
apu_flags_o           15
apu_rvalid_i          1
apu_result_i          32
apu_flags_i           5
irq_i                 32    IRQ-MAP-001
irq_ack_o             1
irq_id_o              5
debug_req_i           1
debug_havereset_o     1
debug_running_o       1
debug_halted_o        1
fetch_enable_i        1     BOOT-FETCH-001
core_sleep_o          1
```
