# hold_eco_drt.tcl — repair hold on the ROUTED wires, then route the change (TODO #113e).
#
# Wired in as config.mk's POST_DETAIL_ROUTE_TCL. detail_route.tcl sources it after
# detailed_route and before 5_2_route.odb is written. Each pass extracts parasitics from
# the actual wires (OpenRCX, the rules 6_report uses), repairs hold against them, legalises
# only the new buffers, and routes the design again. It stops when hold is met on extracted RC, or
# after HOLD_ECO_PASSES passes.
#
# Why: global route's hold estimate does not survive detailed route on this design. The
# fourth try repaired hold to +60.03 ps after global route, and detailed route left 23
# violations, worst -15.04 ps, into lane-0 VRF SRAMs (status_cva6-ara_da40722). The fifth
# try raised the global-route target to 110 ps and ran for three days of hold repair
# without getting there (+76.7 ps after 20.6k iterations, 2026-10-05). So repair against
# the wires that exist. This is a repair target, not a constraint: hold is still checked
# against 0.
#
# Tests on the 2026-09-28 route (TT, worst hold -146 ps, TNS -22.2 ns), 2026-10-05:
#   1. keep all wiring, DPL free to move cells     DRT-0206: wiring ends at moved pins
#   2. + incremental global route                  DRT-0206: 113k breaks, unrelated nets
#   3. freeze cells, strip ALL wiring, full route  0 DRC, 2 h, 67.8 GB; hold -146 -> -50.5 ps.
#      The repair alone had reached +10.3 ps, so a full reroute moves hold by ~60 ps
#      (i_ram response registers, whose clock pins sit behind long CTS delay chains).
# Detailed route over kept wiring is not usable in this OpenROAD build once cells are
# added: on fir's route (2026-10-05), with every existing cell frozen and none moved, three
# variants (no global route, incremental, full) all broke nets the ECO never touched
# (checkConnectivity) and then segfaulted. So each pass routes the whole design again, as
# test 3 did, and absorbs the ~60 ps a reroute moves hold by with its margin, then checks
# again: another pass repairs whatever the reroute left.
#
# Test 3 also showed that extract_parasitics on a re-routed design, in the same process,
# leaves STA reading the old parasitics: the hook reported +10.33 ps where a fresh load
# read -50.54. So every measurement after a reroute goes through write_spef/read_spef,
# the way final_report.tcl does it.
#
# HOLD_ECO_MARGIN (ps, default 60) is the overfix, HOLD_ECO_PASSES (default 3) the limit.

set hold_eco_margin [expr { [info exists ::env(HOLD_ECO_MARGIN)] ? $::env(HOLD_ECO_MARGIN) : 60 }]
set hold_eco_passes [expr { [info exists ::env(HOLD_ECO_PASSES)] ? $::env(HOLD_ECO_PASSES) : 3 }]
# Global by name: ORFS sources this file from inside a proc (log_cmd's uplevel into
# source_env_var_if_exists), so a plain `set` here would be local to that frame.
set ::hold_eco_spef $::env(RESULTS_DIR)/5_2_route_hold_eco.spef

proc hold_eco_measure { } {
  log_cmd extract_parasitics -ext_model_file $::env(RCX_RULES)
  log_cmd write_spef $::hold_eco_spef
  log_cmd read_spef $::hold_eco_spef
  file delete $::hold_eco_spef
  # Worst hold slack in the liberty's time unit (ps on ASAP7); STA works in seconds.
  return [sta::time_sta_ui [sta::worst_slack_cmd min]]
}

proc hold_eco_report { what wns } {
  puts "\[#H113e\] $what: worst hold [format %.2f $wns] ps on extracted RC"
  report_tns -min
  report_worst_slack -max
  report_checks -path_delay min -format end -group_path_count 5
}

proc hold_eco_strip { nets } {
  set n 0
  foreach net $nets {
    if { [$net getSigType] in {POWER GROUND} || [$net isSpecial] } { continue }
    set wire [$net getWire]
    if { $wire != "NULL" && $wire != "" } {
      odb::dbWire_destroy $wire
      incr n
    }
  }
  return $n
}

proc hold_eco_route { } {
  # What global_route.tcl does, from here: the route stage erases GLOBAL_ROUTE_ARGS, so
  # its default is spelled out (flow/scripts/variables.yaml).
  source $::env(FASTROUTE_TCL)
  log_cmd pin_access
  log_cmd global_route -congestion_report_file $::env(REPORTS_DIR)/congestion_hold_eco.rpt \
    -congestion_iterations 30 -congestion_report_iter_step 5 -verbose
  log_cmd detailed_route {*}$::all_args
}

proc hold_eco_pass { pass margin } {
  set block [ord::get_db_block]

  # Freeze every placed instance, so legalisation moves only the hold buffers the repair
  # adds and the placement underneath them stays where it is.
  set frozen {}
  foreach inst [$block getInsts] {
    if { [$inst getPlacementStatus] == "PLACED" } {
      $inst setPlacementStatus FIRM
      lappend frozen $inst
    }
  }
  # A repair that stops early (RSZ-0060, the buffer cap) still leaves its buffers in,
  # and they still have to be placed and routed, so say so and go on.
  if { [catch { log_cmd repair_timing -hold -setup_margin 0 -hold_margin $margin \
                  -skip_pin_swap -skip_gate_cloning -verbose } msg] } {
    puts "\[#H113e\] hold ECO pass $pass: repair_timing stopped early: $msg"
  }
  log_cmd detailed_placement
  foreach inst $frozen {
    $inst setPlacementStatus PLACED
  }
  log_cmd check_placement -verbose

  set stripped [hold_eco_strip [$block getNets]]
  puts "\[#H113e\] hold ECO pass $pass: wiring stripped from $stripped nets;\
    routing the whole design again"
  hold_eco_route
  if { ![design_is_routed] } {
    error "\[#H113e\] hold ECO pass $pass left unrouted nets"
  }
}

set hold_eco_wns [hold_eco_measure]
hold_eco_report "after detailed route" $hold_eco_wns

if { $hold_eco_wns >= 0 } {
  puts "\[#H113e\] hold is met on routed wires; no ECO"
} else {
  # A snapshot, so a failed ECO costs the ECO and not the route that came before it.
  orfs_write_db $::env(RESULTS_DIR)/5_2_route_pre_eco.odb
  for { set pass 1 } { $pass <= $hold_eco_passes && $hold_eco_wns < 0 } { incr pass } {
    hold_eco_pass $pass $hold_eco_margin
    set hold_eco_wns [hold_eco_measure]
    hold_eco_report "after hold ECO pass $pass" $hold_eco_wns
  }
  if { $hold_eco_wns < 0 } {
    puts "\[#H113e\] hold is still unmet after $hold_eco_passes passes;\
      6_report will say so"
  }
}
