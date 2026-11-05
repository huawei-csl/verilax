# MemPool group's sixteen tiles (TODO #141f, D-0031, CON-FLOOR-001): a 4x4
# grid right of the left strip, the lower two rows R0 and the upper two MX
# (flipped about the x axis), so every tile's top edge faces the central
# channel between the halves. Sourced by ORFS's macro placement
# (MACRO_PLACEMENT_TCL) before rtl_macro_placer, which then has nothing left
# to place (the RO cache's SRAM is placed below too). The offsets are config.mk's, passed through the environment, and
# the tile's size is read from its master, so the two cannot disagree.
#
# Which tile goes where follows the tile index: tile t sits in row t / 4 and
# column t % 4, so neighbours in the index are neighbours on the die.
set left   $::env(MP_LEFT)
set chan   $::env(MP_CHAN)
set center $::env(MP_CENTER)
set edge   $::env(MP_EDGE)
set dbu    [[ord::get_db_tech] getDbUnitsPerMicron]

set placed 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "mp_tile" } { continue }
  # g_tile[<t>].i_tile, however the hierarchy separator is spelled
  if { ![regexp {g_tile\\?\[(\d+)\\?\]} [$inst getName] -> t] } {
    error "macro-placement: no tile index in [$inst getName]"
  }
  set w   [expr { double([$master getWidth])  / $dbu }]
  set h   [expr { double([$master getHeight]) / $dbu }]
  set row [expr { $t / 4 }]
  set col [expr { $t % 4 }]
  set x   [expr { $left + $col * ($w + $chan) }]
  if { $row < 2 } {
    set y  [expr { $edge + $row * ($h + $chan) }]
    set or R0
  } else {
    set y  [expr { $edge + 2 * $h + $chan + $center + ($row - 2) * ($h + $chan) }]
    set or MX
  }
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation $or
  puts "macro-placement: tile $t ([$inst getName]) at ($x, $y) $or"
  incr placed
}
if { $placed != 16 } {
  error "macro-placement: placed $placed of 16 tiles"
}

# The RO cache's data array (fakeram7_128x512m, D-0036) in the left strip
# with the AXI tree it serves, at the height of the central channel, where
# the tree's root is. Its pins are on its left edge, which faces the group's
# AXI port.
set roc 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "fakeram7_128x512m" } { continue }
  set w  [expr { double([$master getWidth])  / $dbu }]
  set h  [expr { double([$master getHeight]) / $dbu }]
  set th [expr { double([[[ord::get_db] findMaster mp_tile] getHeight]) / $dbu }]
  if { $w + 8 > $left } {
    error "macro-placement: the RO cache's array ($w um) does not fit MP_LEFT ($left um)"
  }
  set x [expr { ($left - $w) / 2.0 }]
  set y [expr { $edge + 2 * $th + $chan + ($center - $h) / 2.0 }]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation R0
  puts "macro-placement: RO cache array ([$inst getName]) at ($x, $y) R0"
  incr roc
}
if { $roc != 1 } {
  error "macro-placement: placed $roc RO cache arrays, not 1"
}
