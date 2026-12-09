# Behaviour — interrupts and debug requests

## The interrupt inputs {#IRQ-MAP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#ibex/main/rtl/ibex_cs_registers.sv origin-status=verbatim -->

Each level-sensitive interrupt input MUST appear, combinationally, as its bit
of `mip`, and be taken in machine mode when that bit is enabled in `mie` and
interrupts are enabled, with `mcause` the interrupt bit and that bit's number.
`irq_nm_i` is the non-maskable interrupt: it has no `mip` bit, and is taken with
`mcause` 0x8000001f (`ExcCauseIrqNm`, cause 31) whatever `mie` and `mstatus`
say.

```text ndf:normative
irq_software_i   mip[3]
irq_timer_i      mip[7]
irq_external_i   mip[11]
irq_fast_i       mip[30:16]   15 fast interrupts
```

`debug_req_i` requests debug mode; this configuration has one hardware
breakpoint and no trigger module (`DbgHwBreakNum` 1, `DbgTriggerEn` 0).
