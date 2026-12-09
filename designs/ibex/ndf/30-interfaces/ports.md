# Interfaces — the wrapper's ports

## The ports {#IO-PORT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#ibex/variants/minimal/ibex_minimal_synth.sv origin-status=verbatim -->

`ibex_minimal_synth` MUST have exactly these ports, of these widths; the
direction follows from the suffix, `_i` and `_ni` in, `_o` out.

```text ndf:normative
clk_i                   1
rst_ni                  1
test_en_i               1
ram_cfg_icache_tag_i    24    unused: no instruction cache
ram_cfg_icache_data_i   24    unused
hart_id_i               32
boot_addr_i             32    BOOT-ADDR-001
irq_software_i          1     IRQ-MAP-001
irq_timer_i             1
irq_external_i          1
irq_fast_i              15
irq_nm_i                1
scramble_key_valid_i    1     unused: no scrambled cache
scramble_key_i          128   unused
scramble_nonce_i        64    unused
debug_req_i             1
fetch_enable_i          4     BOOT-FETCH-001
mcounteren_writable_i   4
scan_rst_ni             1
inputs_i                84    MEM-PORT-001
outputs_o               394   MEM-PORT-001
```
