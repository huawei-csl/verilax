# Behaviour — reset and boot

## The first fetch and the trap vector {#BOOT-ADDR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/main/rtl/ibex_if_stage.sv origin-status=verbatim -->

After reset, with fetch enabled ([[BOOT-FETCH-001]]), the core MUST fetch its
first instruction from `boot_addr_i[31:8]` followed by `0x80`, and `mtvec` MUST
hold `boot_addr_i[31:8]` followed by `0x01`, vectored mode:

```text ndf:normative
first fetch   { boot_addr_i[31:8], 8'h80 }
mtvec         { boot_addr_i[31:8], 6'b0, 2'b01 }
```

## Fetch enable {#BOOT-FETCH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/main/rtl/ibex_core.sv origin-status=verbatim -->

With `SecureIbex` 0 ([[PRM-CFG-001]]) only bit 0 of the 4-bit `fetch_enable_i`
MUST count: while it is 0 the core MUST issue no instruction request and execute
nothing. Bits 3 to 1 are ignored. `IbexMuBiOn` (`4'b0101`) and `IbexMuBiOff`
(`4'b1010`) are the encodings to drive, because they give the same reading with
`SecureIbex` 1.
