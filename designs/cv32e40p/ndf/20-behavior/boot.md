# Behaviour — reset and boot

## The first fetch and the trap vector {#BOOT-ADDR-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_if_stage.sv origin-status=verbatim -->

After reset and fetch enable ([[BOOT-FETCH-001]]) the core MUST fetch its first
instruction from `boot_addr_i` with its two low bits cleared, and `mtvec` MUST
be loaded from `mtvec_addr_i[31:8]` in vectored mode:

```text ndf:normative
first fetch   { boot_addr_i[31:2], 2'b0 }
mtvec         { mtvec_addr_i[31:8], 6'b0, 2'b01 }
```

Unlike a core that derives its trap vector from the boot address, this one takes
the two from separate inputs.

## Fetch enable is sticky {#BOOT-FETCH-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_sleep_unit.sv origin-status=verbatim -->

The core MUST NOT fetch before `fetch_enable_i` has been high for a cycle, and
once it has, MUST keep fetching whatever `fetch_enable_i` does afterwards: the
sleep unit holds a sticky copy, and only reset clears it. Stopping the core
afterwards is `wfi`'s job, or the debug module's.
