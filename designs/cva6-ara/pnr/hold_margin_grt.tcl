# hold_margin_grt.tcl — overfix hold harder at global route than at CTS (TODO #113e).
#
# Wired in as config.mk's PRE_GLOBAL_ROUTE_TCL. global_route.tcl sources it before
# its repair_timing_helper, which reads HOLD_SLACK_MARGIN from the environment at call
# time, so this changes the post-global-route hold target and nothing else. CTS's own
# hold repair keeps config.mk's 60 ps.
#
# Why: the fourth try (HOLD_SLACK_MARGIN = 60, status_cva6-ara_da40722) repaired hold
# to +60.03 ps on global-route parasitics, 68 endpoints and 80 buffers. Detailed route
# then left 23 violations, worst -15.04 ps, into a lane-0 VRF SRAM (gen_banks[6]
# data_sram, fakeram7_64x64), whose clock pin CTS reaches through ~1.1 ns of delay
# buffers. So detailed route moved those paths by up to ~75 ps against global route's
# estimate. 110 ps leaves ~35 ps headroom beyond that. Setup closed at +0.267 ns in the
# same run. This is a repair target, not a constraint: hold is still checked against 0.
set ::env(HOLD_SLACK_MARGIN) 110
puts "\[#H113e\] post-global-route hold repair aims at +$::env(HOLD_SLACK_MARGIN) ps"
