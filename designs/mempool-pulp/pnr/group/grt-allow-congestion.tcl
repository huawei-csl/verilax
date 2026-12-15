# PRE_GLOBAL_ROUTE_TCL for mempool-pulp's group: let the global route end with overflow and
# leave the residual to detailed route.
#
# 1. OpenROAD's global_route resets the allow-congestion flag on every call, so ORFS's later
#    `global_route -end_incremental` and `repair_antennas` (which ORFS calls without
#    -allow_congestion) would raise GRT-0116 / EST-0005 after the main route. Pass the flag
#    to both.
# 2. Clear the non-default rules CTS put on the clock nets. While any congested net still has
#    one, FastRoute ends each 30-iteration pass by relaxing one such net (GRT-0273) and starts
#    the pass over, so the route never ends: the flat group spent 7 days (~24 h a pass) in it.
#    The clock nets keep their layers (MIN_CLK_ROUTING_LAYER) and lose the wider width/spacing.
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
set __grt_ndr 0
foreach __net [[ord::get_db_block] getNets] {
  if { [$__net getNonDefaultRule] ne "NULL" } {
    $__net setNonDefaultRule NULL
    incr __grt_ndr
  }
}
puts "grt-allow-congestion.tcl: cleared the non-default rule of $__grt_ndr nets"
