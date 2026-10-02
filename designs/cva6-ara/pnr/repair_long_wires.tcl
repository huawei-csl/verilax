# repair_long_wires.tcl — split every placed hop longer than 100 um (TODO #113e).
#
# Wired in as config.mk's POST_RESIZE_TCL, so it runs once, after resize.tcl's own
# repair_design and before detailed placement. The repeaters it adds are ordinary
# cells that detailed placement legalises and every later stage keeps.
#
# Why: the third try (macro_pin_ram.tcl, status_cva6-ara_f053d31) left two max-slew
# pins, place172133/A at 330.7 ps and place171275/A at 320.6 ps against the 320 ps limit.
# Both are BUFx3-driven two-pin hops of about 147 um at x ~ 519 um, next to i_ram's pin
# edge, and both are routed straight, with no detour, 99 % on M3. Global route expected
# lower-RC layers and kept them under SLEW_MARGIN's 192 ps target. Detailed route put
# them on M3 and they came out 70 % over that. A wider margin cannot reach that kind of
# misprediction. A length cap does, because it does not depend on which layer the wire
# lands on. The liberty and SDC limits are untouched.
log_cmd repair_design -max_wire_length 100 \
  -slew_margin $::env(SLEW_MARGIN) -cap_margin $::env(CAP_MARGIN) -verbose
