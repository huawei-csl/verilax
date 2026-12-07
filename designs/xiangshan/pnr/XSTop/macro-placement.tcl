# XSTop's eight hardened blocks (TODO #120o, #120r): fixed positions, lower-left
# corners, R0. Sourced by ORFS's macro placement (MACRO_PLACEMENT_TCL) before
# rtl_macro_placer, which then has nothing left to place.
#
# The positions are block-positions.tcl, GENERATED with the core blocks' pins by
# hw/pnr/assign-pins.py (2026-12-07): the four core blocks' pins face each other
# at the same coordinates on both sides of each channel, so the core positions
# and those blocks' io-pins.tcl change together or not at all.
#
#   MemMisc  OpenNCB_1  OpenNCB
#   Frontend | MemBlock | L2Top |  OpenLLC
#   Frontend | Backend  |       |
#
# The first arrangement (OpenLLC left, the core blocks right, 60 um channels,
# die 3640 x 2260) was routed over the `base` blocks, whose pins sat on all four
# sides: its grt overflowed 3.05 M; the same arrangement spread to 200/400 um
# channels still 2.54/2.66 M (probes 1-2 on the big-memory host); this one with the
# pins moved top-down 129 k (probe 3).
source [file join [file dirname [info script]] block-positions.tcl]
set placed 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [[$inst getMaster] getName]
  if { [dict exists $positions $master] } {
    place_macro -macro_name [$inst getName] -location [dict get $positions $master] -orientation R0
    puts "macro-placement: $master ([$inst getName]) at [dict get $positions $master]"
    incr placed
  }
}
if { $placed != [dict size $positions] } {
  error "macro-placement: placed $placed of [dict size $positions] blocks"
}
