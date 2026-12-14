# OpenLLC's global-route capacity: 11 % reserved per layer, not the platform's 25 %.
# And, first, its M7 power pins (TODO #120s, ../block-pg-pins.tcl): ORFS sources one
# PRE_GLOBAL_ROUTE_TCL, so this one sources the shared hook.
# (TODO #120n, D-0011.) ORFS's PRE_GLOBAL_ROUTE_TCL hook, sourced in 5_1_grt
# after the CTS database is loaded and before pin_access / global_route.
#
# Measured, 2026-10-19 (job 5565764): global route failed (GRT-0116) with a
# total overflow of 697 at 13.7 % average usage. Every overflowing gcell but one
# lies within 30 um of the block's top edge, between x = 1000 and 1150 um,
# where pin placement put 1111 of the block's 2393 pins into 236 um of edge;
# no gcell at the four LLC fakeram banks overflows. The worst gcell is over by
# 4 tracks, and GRT itself (GRT-0704) named 11 % as the adjustment that
# clears it. The platform sets 25 % in its fastroute.tcl at floorplan and the
# value is carried in the database, so a resumed chain changes it here rather
# than in FASTROUTE_TCL, which only the floorplan step reads.
source [file join [file dirname [info script]] .. block-pg-pins.tcl]
set_global_routing_layer_adjustment $::env(MIN_ROUTING_LAYER)-$::env(MAX_ROUTING_LAYER) 0.11
