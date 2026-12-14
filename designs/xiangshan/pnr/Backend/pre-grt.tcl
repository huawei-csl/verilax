# Backend's PRE_GLOBAL_ROUTE_TCL (TODO #120s): its M7 power pins, then the
# -allow_congestion wrappers its global route has needed since `facing` (config.mk).
set here [file dirname [info script]]
source [file join $here .. block-pg-pins.tcl]
source [file join $here .. grt-allow-congestion.tcl]
