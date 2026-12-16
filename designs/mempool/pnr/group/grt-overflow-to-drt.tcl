# The group's global route hands a small residual overflow to detailed
# routing instead of stopping (D-0048). Sourced by ORFS's global_route.tcl as
# PRE_GLOBAL_ROUTE_TCL, before pin access and the first route.
#
# OpenROAD's `global_route` and `repair_antennas` procs each set the router's
# allow-congestion state from their own -allow_congestion flag on every call.
# ORFS calls global_route four more times after the main route (-start and
# -end_incremental around repair_design, repair_timing and recover_power) and
# repair_antennas once, none with the flag, so a flag in GLOBAL_ROUTE_ARGS
# alone is reset by the next call, which then raises GRT-0116 or leaves the
# design with no routes for estimate_parasitics. Both commands are wrapped to
# pass the flag on every call. Detailed routing still sees every overflowed
# gcell; its DRC count, not this hook, is what the layout is judged by.

foreach mp_cmd {global_route repair_antennas} {
    if { [llength [info commands ::mp_orig_$mp_cmd]] } { continue }
    rename ::$mp_cmd ::mp_orig_$mp_cmd
    proc ::$mp_cmd { args } [string map [list @CMD@ $mp_cmd] {
        if { "-allow_congestion" ni $args } { lappend args -allow_congestion }
        puts "\[D-0048\] @CMD@ $args"
        return [uplevel 1 [list ::mp_orig_@CMD@ {*}$args]]
    }]
}
unset mp_cmd
