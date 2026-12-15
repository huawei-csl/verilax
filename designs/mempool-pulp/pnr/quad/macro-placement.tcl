# mempool-pulp's quad (D-0013): its four tiles, 2x2, all R0. Tile k of the
# quad sits at column k % 2 and row k / 2, MQ_OUT from the left and bottom
# edges, MQ_CHAN apart. The offsets are config.mk's, passed through the
# environment, and the tile's size is read from its master.
set out  $::env(MQ_OUT)
set chan $::env(MQ_CHAN)
set dbu  [[ord::get_db_tech] getDbUnitsPerMicron]

set placed 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "mp_tile" } { continue }
  if { ![regexp {g_tile\\?\[(\d+)\\?\]} [$inst getName] -> k] } {
    error "macro-placement: no tile index in [$inst getName]"
  }
  set w [expr { double([$master getWidth])  / $dbu }]
  set h [expr { double([$master getHeight]) / $dbu }]
  set x [expr { $out + ($k % 2) * ($w + $chan) }]
  set y [expr { $out + ($k / 2) * ($h + $chan) }]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation R0
  puts "macro-placement: tile $k ([$inst getName]) at ($x, $y) R0"
  incr placed
}
if { $placed != 4 } {
  error "macro-placement: placed $placed of 4 tiles"
}
