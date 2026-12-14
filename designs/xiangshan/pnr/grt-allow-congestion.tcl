# global_route and repair_antennas with -allow_congestion on every call (TODO #120o,
# 2026-12-09; tracked 2026-12-14, #120s). For a block whose global route may end with
# a few overflowed gcells, beside GLOBAL_ROUTE_ARGS ending in -allow_congestion,
# which reaches only ORFS's first global_route call. Sourced from a block's
# PRE_GLOBAL_ROUTE_TCL (Backend/pre-grt.tcl).
#
# Why the flag alone is not enough (Backend `facing`, 2026-12-08/09): OpenROAD's
# global_route proc calls grt::set_allow_congestion on every call, so ORFS's
# `global_route -end_incremental` after recover_power (scripts/global_route.tcl)
# resets the -allow_congestion the first call had, and raised GRT-0116 on the 27
# gcells the main route left over by one track. repair_antennas does the same
# from its own -allow_congestion flag, which ORFS does not pass: grt::have_routes
# went false and the estimate_parasitics after it raised EST-0005. Those two procs
# are the only Tcl setters in OpenROAD's grt, so both are wrapped.
if { [info commands ::__grt_global_route_orig] eq "" } {
  rename ::global_route ::__grt_global_route_orig
  proc ::global_route { args } {
    if { [lsearch -exact $args -end_incremental] >= 0 &&
         [lsearch -exact $args -allow_congestion] < 0 } {
      lappend args -allow_congestion
    }
    puts "grt-allow-congestion.tcl: global_route $args"
    uplevel 1 [list ::__grt_global_route_orig {*}$args]
  }
}
if { [info commands ::__grt_repair_antennas_orig] eq "" } {
  rename ::repair_antennas ::__grt_repair_antennas_orig
  proc ::repair_antennas { args } {
    if { [lsearch -exact $args -allow_congestion] < 0 } {
      set args [linsert $args 0 -allow_congestion]
    }
    puts "grt-allow-congestion.tcl: repair_antennas $args"
    uplevel 1 [list ::__grt_repair_antennas_orig {*}$args]
  }
}
