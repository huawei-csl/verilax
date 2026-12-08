# Behaviour — the physical layer

`slink_phys_layer`, one per channel: a transmitter on `clk_sl_i` and a receiver
on the forwarded clock.

## The forwarded clock {#PHY-TX-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink_phys_layer.sv origin-status=paraphrase -->

While a flit is valid the transmitter MUST count `clk_sl_i` cycles modulo
`clk_div` and:

```text ndf:normative
slow clock     toggles at count 0 and count clk_div/2: one period per clk_div cycles
data launch    the low 8 bits and the high 8 bits of the flit, registered on the slow clock
lanes          the high half while the slow clock is low, the low half while it is high (tc_clk_mux2)
forwarded clk  toggles at count clk_shift_start and count clk_shift_end
idle           forwarded clock held high, slow clock held low, while no flit is valid
handshake      the flit is accepted on the last count, clk_div - 1
```

At reset `clk_div` = 8, `clk_shift_start` = 2 and `clk_shift_end` = 6
([[REG-MAP-001]]), so the forwarded clock's edges fall a quarter period after
the data changes.

## Capture on both edges of the received clock {#PHY-RX-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink_phys_layer.sv origin-status=paraphrase -->

The receiver MUST register the lanes on the falling edge of `slink_rcv_clk_i`
(through `tc_clk_inverter`) and form the 16-bit flit `{lanes now, lanes
registered}` on the rising edge, which writes it into a gray-code CDC FIFO of
`2 ** ($clog2(RawModeFifoDepth) + 2)` = 32 entries towards `clk_sl_i`. The
write side MUST push on every rising edge; its ready is not connected
([[Q-002]]).
