# Setup and hold per corner on a finished ORFS layout.
#
# `6_finish.rpt` prints ONE worst setup slack and ONE TNS, each the worst over
# every corner `CORNERS` defines. With a slow corner beside the typical one that
# number is the slow corner's, and the typical figure a reader still wants beside
# it is nowhere on disk. So pnr.sh runs this after `finish`, through ORFS's own
# `make ... RUN_SCRIPT=<this> RUN_LOG_NAME_STEM=corners run`, with the run's own
# variables: the libraries, the RC, the SDC and the parasitics are the ones the
# layout was routed and reported with, not a second guess at them.
#
# One line per corner, every figure in the liberty's time unit (ps on ASAP7):
#
#   corner_sta <corner> <setup worst slack> <setup tns> <hold worst slack> <hold tns>
#
# `sta::worst_slack` / `sta::total_negative_slack` with `-corner` are the
# OpenSTA spelling that holds on both sides of its corner -> scene rename
# (2025-05-29: the new API still accepts `-corner`), so this script runs on the
# cluster's older OpenROAD as well as this host's.
source $::env(SCRIPTS_DIR)/util.tcl
source $::env(SCRIPTS_DIR)/read_liberty.tcl
read_db $::env(RESULTS_DIR)/6_final.odb
read_sdc $::env(RESULTS_DIR)/6_final.sdc
if { [file exists $::env(PLATFORM_DIR)/derate.tcl] } {
  source $::env(PLATFORM_DIR)/derate.tcl
}
if { [env_var_exists_and_non_empty LAYER_PARASITICS_FILE] } {
  source $::env(LAYER_PARASITICS_FILE)
} else {
  source $::env(PLATFORM_DIR)/setRC.tcl
}
set_propagated_clock [all_clocks]
if { [file exists $::env(RESULTS_DIR)/6_final.spef] } {
  read_spef $::env(RESULTS_DIR)/6_final.spef
} else {
  estimate_parasitics -global_routing
}

proc corner_figure { cmd corner mm } {
  if { [catch { set v [sta::$cmd -corner $corner -$mm] } err] } {
    return "?"
  }
  # An unconstrained check has no worst slack: OpenSTA returns a huge number.
  if { [string is double -strict $v] && abs($v) > 1e20 } {
    return "inf"
  }
  return [format "%.2f" $v]
}

set corners {}
if { [env_var_exists_and_non_empty CORNERS] } {
  set corners $::env(CORNERS)
}
foreach corner $corners {
  puts [join [list corner_sta $corner \
    [corner_figure worst_slack $corner max] \
    [corner_figure total_negative_slack $corner max] \
    [corner_figure worst_slack $corner min] \
    [corner_figure total_negative_slack $corner min]] "\t"]
}
puts "corner_sta_done"
