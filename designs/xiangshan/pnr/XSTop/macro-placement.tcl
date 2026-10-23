# XSTop's five hardened blocks (TODO #120o): fixed positions, in um, lower-left
# corners, R0. Sourced by ORFS's macro placement (MACRO_PLACEMENT_TCL) before
# rtl_macro_placer, which then has nothing left to place.
#
#   OpenLLC  1879.914 sq   (40, 40)     the four LLC banks
#   Backend   975.444 sq   (1980, 40)
#   MemBlock  735.593 sq   (1980, 1076)  above Backend, the pair with ~10 k shared pins
#   Frontend  567.744 sq   (3016, 40)    right of Backend
#   L2Top     550.139 sq   (2776, 1076)  right of MemBlock, above Frontend
set positions {
  OpenLLC  {40 40}
  Backend  {1980 40}
  MemBlock {1980 1076}
  Frontend {3016 40}
  L2Top    {2776 1076}
}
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
