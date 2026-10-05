# hold_eco_drt.tcl — repair hold on the ROUTED wires, then route the change (TODO #113e).
#
# Wired in as config.mk's POST_DETAIL_ROUTE_TCL. detail_route.tcl sources it after
# detailed_route and before 5_2_route.odb is written. It extracts parasitics from the
# actual wires (OpenRCX, the same rules 6_report uses), repairs hold against those, legalises
# only the new buffers, and routes the design again (global, then detailed).
#
# Why: global route's hold estimate does not survive detailed route on this design. The
# fourth try repaired hold to +60.03 ps after global route and detailed route left 23
# violations, worst -15.04 ps, into lane-0 VRF SRAMs (status_cva6-ara_da40722). The fifth
# try raised the global-route target to 110 ps and ran for three days of hold repair
# without getting there (+76.7 ps after 20.6k iterations, 2026-10-05). The real fix is to
# repair against the wires that exist. This is a repair target, not a constraint: hold is
# still checked against 0.
#
# HOLD_ECO_MARGIN (ps, default 10) is the overfix. 6_report re-extracts, so the margin only
# covers the ECO's own buffers and reroutes.

set hold_eco_margin [expr { [info exists ::env(HOLD_ECO_MARGIN)] ? $::env(HOLD_ECO_MARGIN) : 10 }]

proc hold_eco_extract { } {
  log_cmd extract_parasitics -ext_model_file $::env(RCX_RULES)
}

# Worst hold slack in the liberty's time unit (ps on ASAP7); STA itself works in seconds.
proc hold_eco_wns { } {
  return [sta::time_sta_ui [sta::worst_slack_cmd min]]
}

hold_eco_extract
set hold_eco_wns [hold_eco_wns]
puts "\[#H113e\] post-route hold on extracted RC: worst [format %.2f $hold_eco_wns] ps,\
  ECO target +$hold_eco_margin ps"
report_tns -min
report_worst_slack -max

if { $hold_eco_wns >= $hold_eco_margin } {
  puts "\[#H113e\] hold meets the ECO target on routed wires; no ECO"
} else {
  # A snapshot, so a failed ECO costs the ECO and not the route that came before it.
  orfs_write_db $::env(RESULTS_DIR)/5_2_route_pre_eco.odb

  # Freeze every placed instance, so legalisation moves only the hold buffers the ECO
  # adds and the routed design underneath them stays where it is.
  set hold_eco_block [ord::get_db_block]
  set hold_eco_frozen {}
  foreach inst [$hold_eco_block getInsts] {
    if { [$inst getPlacementStatus] == "PLACED" } {
      $inst setPlacementStatus FIRM
      lappend hold_eco_frozen $inst
    }
  }

  log_cmd repair_timing -hold -setup_margin 0 -hold_margin $hold_eco_margin \
    -skip_pin_swap -skip_gate_cloning -verbose
  log_cmd detailed_placement
  foreach inst $hold_eco_frozen {
    $inst setPlacementStatus PLACED
  }
  log_cmd check_placement -verbose

  # Route the whole design again, from scratch. An incremental route of just the nets
  # the ECO touched does not work from here: the first two tests of this script on the
  # 2026-09-28 route (stale wiring kept, then incremental global route after a reload)
  # both ended in DRT-0206, the second with 113k connectivity breaks and "pin not
  # visited" on nets the ECO never touched. A full route of a placement that differs
  # by a few hundred buffers is the supported path, and its parasitics stay close to
  # the ones the repair just read.
  set hold_eco_stripped 0
  foreach net [$hold_eco_block getNets] {
    if { [$net getSigType] in {POWER GROUND} || [$net isSpecial] } { continue }
    set wire [$net getWire]
    if { $wire != "NULL" && $wire != "" } {
      odb::dbWire_destroy $wire
      incr hold_eco_stripped
    }
  }
  puts "\[#H113e\] hold ECO: wiring stripped from $hold_eco_stripped nets; routing again"
  # What global_route.tcl does, from here: the route stage erases GLOBAL_ROUTE_ARGS, so
  # its default is spelled out (flow/scripts/variables.yaml).
  source $::env(FASTROUTE_TCL)
  log_cmd pin_access
  log_cmd global_route -congestion_report_file $::env(REPORTS_DIR)/congestion_hold_eco.rpt \
    -congestion_iterations 30 -congestion_report_iter_step 5 -verbose

  # Same arguments as the first pass.
  log_cmd detailed_route {*}$::all_args

  if { ![design_is_routed] } {
    error "\[#H113e\] hold ECO left unrouted nets"
  }
  hold_eco_extract
  puts "\[#H113e\] after the hold ECO: worst hold\
    [format %.2f [hold_eco_wns]] ps on extracted RC"
  report_tns -min
  report_worst_slack -max
}
