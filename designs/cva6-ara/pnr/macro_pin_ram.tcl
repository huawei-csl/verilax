# macro_pin_ram.tcl — pin the system RAM macro in the die's top-right corner (TODO #113e).
#
# Wired in as config.mk's MACRO_PLACEMENT_TCL. ORFS' macro_place_util.tcl sources it
# just BEFORE `rtl_macro_placer`, so this places one macro and HierRTLMP still places
# the other 33. `place_macro` leaves the instance LOCKED, and HierRTLMP treats a
# fixed macro as an obstacle it places around (mpl HardMacro::fixed_), not a macro
# it may move.
#
# Why: left to itself HierRTLMP put `i_ram` (fakeram7_32768x64, 265.43 x 266 um) at
# x 166.86..432.29, y 532.66..798.66. That is between the left macro column (ROM,
# I$ data) and the logic. The TC route with SLEW_MARGIN 40 / CAP_MARGIN 30
# (status_cva6-ara_66cec4c) left three max-slew pins, and each one is a ~270 um
# repeater hop straight across it. A repeater cannot sit on a macro, so no repair
# margin reaches those nets. In the corner, the macro only borders logic on two
# sides, and nothing has to cross it.
#
# The location: flush with the core's top-right corner minus MACRO_PLACE_HALO (10 um).
# Core is (4.05, 4.05)..(808.812, 808.65). y is HierRTLMP's own choice for this
# macro, which already sat one halo below the top edge. R0 puts the macro's pins
# (all on its x = 0 edge in the LEF) on the left, facing the core.
set ram_x [expr {808.812 - 10.0 - 265.43}]
set ram_y 532.656
puts "\[#H113e\] pinning i_ram at ($ram_x, $ram_y) R0 before rtl_macro_placer"
place_macro -macro_name {i_ram.i_tc_sram.g_ram.i_macro} \
  -location [list $ram_x $ram_y] -orientation R0
