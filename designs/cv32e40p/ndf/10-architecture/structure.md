# Architecture — structure

## What the core elaborates {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#cv32e40p/variants/default/filelist.f origin-status=verbatim -->

`cv32e40p_core`, elaborated from the variant's synthesis file list with the
configuration of [[PRM-CFG-001]], MUST consist of exactly these modules:

```text ndf:normative
cv32e40p_core
cv32e40p_sleep_unit            the sticky fetch enable and the clock gate's enable
cv32e40p_clock_gate            ARCH-CG-001
cv32e40p_if_stage
cv32e40p_prefetch_buffer
cv32e40p_prefetch_controller
cv32e40p_fifo
cv32e40p_obi_interface
cv32e40p_aligner
cv32e40p_compressed_decoder
cv32e40p_id_stage
cv32e40p_decoder
cv32e40p_controller
cv32e40p_int_controller        IRQ-MAP-001
cv32e40p_register_file         flip-flops
cv32e40p_ex_stage
cv32e40p_alu
cv32e40p_alu_div
cv32e40p_popcnt
cv32e40p_ff_one
cv32e40p_mult
cv32e40p_load_store_unit
cv32e40p_cs_registers
```

The hardware-loop registers and the APU dispatcher are in the file list and not
elaborated.

## The clock gate is a behavioural model {#ARCH-CG-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001
     origin=pulp-suite#cv32e40p/main/bhv/cv32e40p_sim_clock_gate.sv origin-status=verbatim -->

The core's one clock gate MUST be the module the file list takes from
`main/bhv/cv32e40p_sim_clock_gate.sv`: a latch, transparent while `clk_i` is
low, holding `en_i | scan_cg_en_i`, ANDed with `clk_i`. It is upstream's
simulation model, not a library cell, so synthesis builds the gate from a latch
and an AND gate.
