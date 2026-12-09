# Architecture — structure

## The wrapper and what it elaborates {#ARCH-TOP-001}
<!-- ndf: kind=arch level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#ibex/variants/minimal/ibex_synth.sv origin-status=verbatim -->

`ibex_minimal_synth` MUST instantiate the suite's `ibex_synth` with the fast
multiplier, which instantiates one `ibex_top` with the configuration of
[[PRM-CFG-001]] and gathers its memory ports into two structs ([[MEM-PORT-001]]).
The elaborated design MUST consist of exactly these modules:

```text ndf:normative
ibex_minimal_synth       the suite's variant wrapper
ibex_synth               the suite's wrapper, all parameters exposed
ibex_top                 the core with its register file
ibex_core                the pipeline
ibex_if_stage            fetch
ibex_prefetch_buffer     two outstanding instruction requests
ibex_fetch_fifo
ibex_compressed_decoder  16-bit instructions, Zca, Zcb and Zcmp
ibex_id_stage            decode, issue, register read
ibex_decoder
ibex_controller
ibex_ex_block            execute
ibex_alu
ibex_multdiv_fast        RV32M, the fast configuration
ibex_load_store_unit
ibex_wb_stage            bypassed (ARCH-PIPE-001)
ibex_cs_registers        control and status registers
ibex_csr
ibex_counter             mcycle and minstret
ibex_register_file_ff    31 x 32-bit, flip-flops
prim_buf
prim_clock_gating
```

## Two pipeline stages {#ARCH-PIPE-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ARCH-TOP-001
     origin=pulp-suite#ibex/main/rtl/ibex_wb_stage.sv origin-status=interpretation -->

With `WritebackStage` 0 the core MUST have two stages: instruction fetch, and
decode-execute, which also writes the register file. `ibex_wb_stage` is
elaborated but takes its `g_bypass_wb` branch, which holds no pipeline register.
