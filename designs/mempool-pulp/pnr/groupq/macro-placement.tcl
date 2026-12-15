# mempool-pulp's group of quads (D-0013): the four quads 2x2 right of the left
# strip, each turned so that its pin edges (right and top, ../quad/io-pins.tcl)
# face the group's centre, and the RO cache's SRAM in the left strip, as the
# flat group places it (../group/macro-placement.tcl). The offsets are
# config.mk's, passed through the environment, and the quad's size is read
# from its master.
#
#   quad 2  MX    | quad 3  R180
#   ------------- + -------------   the central channel
#   quad 0  R0    | quad 1  MY
#
# A quad mirrored about an axis is moved half an M4/M5 pitch along it: its
# pins count from its far edge, which must land on the same tracks as the
# near edge of an unmirrored quad (config.mk).
set left   $::env(MG_LEFT)
set col    $::env(MG_COL)
set center $::env(MG_CENTER)
set edge   $::env(MG_EDGE)
set half   0.024
set dbu    [[ord::get_db_tech] getDbUnitsPerMicron]

set placed 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "mp_quad" } { continue }
  if { ![regexp {g_quad\\?\[(\d+)\\?\]} [$inst getName] -> q] } {
    error "macro-placement: no quad index in [$inst getName]"
  }
  set w [expr { double([$master getWidth])  / $dbu }]
  set h [expr { double([$master getHeight]) / $dbu }]
  set right [expr { $q % 2 }]
  set upper [expr { $q / 2 }]
  set x [expr { $left + $right * ($w + $col + $half) }]
  set y [expr { $edge + $upper * ($h + $center + $half) }]
  set or [lindex {R0 MY MX R180} $q]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation $or
  puts "macro-placement: quad $q ([$inst getName]) at ($x, $y) $or"
  incr placed
}
if { $placed != 4 } {
  error "macro-placement: placed $placed of 4 quads"
}

set rams 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "fakeram7_128x512m" } { continue }
  set w [expr { double([$master getWidth])  / $dbu }]
  set h [expr { double([$master getHeight]) / $dbu }]
  if { $w > $left - 2 * $edge } {
    error "macro-placement: the RO cache SRAM ($w um) does not fit MG_LEFT ($left um)"
  }
  set qh [expr { double([[[ord::get_db] findMaster mp_quad] getHeight]) / $dbu }]
  set x  [expr { ($left - $w) / 2.0 }]
  set y  [expr { $edge + $qh + ($center - $h) / 2.0 }]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation MY
  puts "macro-placement: RO cache SRAM ([$inst getName]) at ($x, $y) MY"
  incr rams
}
if { $rams != 1 } {
  error "macro-placement: placed $rams of 1 RO cache SRAM"
}
