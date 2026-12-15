# One global route with no congestion iterations over a probe's detailed
# placement, and the overflow it leaves, per gcell and uncapped (TODO #141f).
#
# Run by density-probe.sh through ORFS's `make run`, so the platform and the
# group's config.mk are in the environment exactly as for the flow's own
# 5_1_grt. What differs from that stage is what the user's probe asks for
# (2026-12-15): no resize before it, no CTS, and `-congestion_iterations 0`, so
# the overflow is the placement's and not the repair rounds'.
#
# Writes, under REPORTS_DIR:
#   probe-grt-congestion.rpt   GRT's own marker report (capped at 10 000 per
#                              direction, so a sample, not the whole)
#   probe-grt-gcells.tsv       the overflow summed over bins of PROBE_BIN um,
#                              horizontal and vertical layers apart, from the
#                              gcell grid GRT leaves in the database (uncapped:
#                              its per-layer sums equal GRT-0096's table)
#   probe-grt-macros.tsv       every block's bounding box, to say over what the
#                              overflow lies
source $::env(SCRIPTS_DIR)/load.tcl
load_design 3_5_place_dp.odb 2_floorplan.sdc

# The platform's layer adjustment and routing layers, as floorplan.tcl set
# them (they are in the database already; sourcing again changes nothing if so).
source_env_var_if_exists FASTROUTE_TCL

set additional_args ""
append_env_var additional_args dbProcessNode -db_process_node 1
append_env_var additional_args VIA_IN_PIN_MIN_LAYER -via_in_pin_bottom_layer 1
append_env_var additional_args VIA_IN_PIN_MAX_LAYER -via_in_pin_top_layer 1
log_cmd pin_access {*}$additional_args

log_cmd global_route -congestion_iterations 0 -allow_congestion -verbose \
  -congestion_report_file $::env(REPORTS_DIR)/probe-grt-congestion.rpt

# --- the uncapped map ---------------------------------------------------------
set block [ord::get_db_block]
set tech [ord::get_db_tech]
set dbu [$tech getDbUnitsPerMicron]
set grid [$block getGCellGrid]
set gx [$grid getGridX]
set gy [$grid getGridY]
set nx [llength $gx]
set ny [llength $gy]
set bin [expr { [info exists ::env(PROBE_BIN)] ? $::env(PROBE_BIN) : 20.0 }]
set bin_dbu [expr { $bin * $dbu }]
puts "probe: gcell grid $nx x $ny, binned at $bin um"

# Bin index of each gcell column and row, from its lower edge.
set bx {}
foreach x $gx { lappend bx [expr { int($x / $bin_dbu) }] }
set by {}
foreach y $gy { lappend by [expr { int($y / $bin_dbu) }] }

array set acc {}
set t0 [clock seconds]
foreach layer [$tech getLayers] {
  if { [$layer getType] ne "ROUTING" } { continue }
  set dir [expr { [$layer getDirection] eq "HORIZONTAL" ? "h" : "v" }]
  set name [$layer getName]
  set lov 0.0
  for { set i 0 } { $i < $nx } { incr i } {
    set bi [lindex $bx $i]
    for { set j 0 } { $j < $ny } { incr j } {
      set c [$grid getCapacity $layer $i $j]
      set u [$grid getUsage $layer $i $j]
      if { $c == 0 && $u == 0 } { continue }
      set k "$bi,[lindex $by $j],$dir"
      if { ![info exists acc($k)] } { set acc($k) {0.0 0.0 0.0} }
      lassign $acc($k) sc su so
      set o [expr { $u > $c ? $u - $c : 0.0 }]
      set acc($k) [list [expr { $sc + $c }] [expr { $su + $u }] [expr { $so + $o }]]
      set lov [expr { $lov + $o }]
    }
  }
  puts "probe: layer $name ($dir) overflow [format %.0f $lov]"
}
puts "probe: gcell map read in [expr { [clock seconds] - $t0 }] s"

set f [open $::env(REPORTS_DIR)/probe-grt-gcells.tsv w]
puts $f "x0_um\ty0_um\tbin_um\tdir\tcapacity\tusage\toverflow"
foreach k [lsort -dictionary [array names acc]] {
  lassign [split $k ,] bi bj dir
  lassign $acc($k) sc su so
  puts $f [format "%.1f\t%.1f\t%.1f\t%s\t%.0f\t%.0f\t%.0f" \
    [expr { $bi * $bin }] [expr { $bj * $bin }] $bin $dir $sc $su $so]
}
close $f

set f [open $::env(REPORTS_DIR)/probe-grt-macros.tsv w]
puts $f "inst\tmaster\tx0_um\ty0_um\tx1_um\ty1_um"
set d [$block getDieArea]
puts $f [format "DIE\t-\t%.3f\t%.3f\t%.3f\t%.3f" \
  [expr { [$d xMin] / double($dbu) }] [expr { [$d yMin] / double($dbu) }] \
  [expr { [$d xMax] / double($dbu) }] [expr { [$d yMax] / double($dbu) }]]
foreach inst [$block getInsts] {
  set m [$inst getMaster]
  if { ![$m isBlock] } { continue }
  set b [$inst getBBox]
  puts $f [format "%s\t%s\t%.3f\t%.3f\t%.3f\t%.3f" [$inst getName] [$m getName] \
    [expr { [$b xMin] / double($dbu) }] [expr { [$b yMin] / double($dbu) }] \
    [expr { [$b xMax] / double($dbu) }] [expr { [$b yMax] / double($dbu) }]]
}
close $f
puts "probe: done"
