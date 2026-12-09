# Behaviour — the memory ports

## Two ports, in two structs {#MEM-PORT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#ibex/variants/minimal/ibex_synth.sv origin-status=verbatim -->

The core's instruction and data ports MUST be the fields of the wrapper's
`inputs_i` and `outputs_o` (`pulp_benchmark_ibex_pkg`), each a request, grant
and response-valid handshake with an error response. The integrity bits
(`*_intg`) are carried but unchecked, since `MemECC` is 0 ([[PRM-CFG-001]]).
The `*_shadow_o` fields are the lockstep copy's outputs, unused with
`SecureIbex` 0.

```text ndf:normative
inputs_i    instr_gnt_i instr_rvalid_i instr_rdata_i instr_rdata_intg_i instr_err_i
            data_gnt_i data_rvalid_i data_rdata_i data_rdata_intg_i data_err_i
outputs_o   ram_cfg_icache_tag_o ram_cfg_icache_data_o
            instr_req_o instr_addr_o
            data_req_o data_we_o data_be_o data_addr_o data_wdata_o data_wdata_intg_o
            scramble_req_o crash_dump_o double_fault_seen_o
            alert_minor_o alert_major_internal_o alert_major_bus_o core_sleep_o
            lockstep_cmp_en_o
            data_req_shadow_o data_we_shadow_o data_be_shadow_o data_addr_shadow_o
            data_wdata_shadow_o data_wdata_intg_shadow_o
            instr_req_shadow_o instr_addr_shadow_o
```

## Misaligned accesses are split {#MEM-MIS-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=ISA-EXCL-001
     origin=pulp-suite#ibex/main/rtl/ibex_load_store_unit.sv origin-status=interpretation -->

A load or store that crosses a word boundary MUST be issued by the load-store
unit as two word-aligned requests, the second at the next word, and the loaded
data realigned from the two responses.

## Two instruction requests in flight {#MEM-PREF-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 refines=MEM-PORT-001
     origin=pulp-suite#ibex/main/rtl/ibex_prefetch_buffer.sv origin-status=verbatim -->

The prefetch buffer MUST have at most two instruction requests outstanding
(`NUM_REQS` 2) and MUST discard the responses to requests a branch has made
stale.
