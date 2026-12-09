# Behaviour — interrupts

## The interrupt inputs and their priority {#IRQ-MAP-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_int_controller.sv origin-status=verbatim -->

`irq_i` MUST be registered and masked with [[PRM-DER-001]]'s `IRQ_MASK`, the
result read as `mip`; an interrupt MUST be taken when its `mip` bit is set, its
`mie` bit is set and `mstatus.MIE` is set. Of several, the highest in this order
wins, and `irq_ack_o` with `irq_id_o` reports the one taken:

```text ndf:normative
irq_i[31] .. irq_i[16]   fast, highest first
irq_i[11]                machine external
irq_i[3]                 machine software
irq_i[7]                 machine timer
```

Every other bit of `irq_i` is masked out and never taken.
