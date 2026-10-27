# OpenLLC's 24 macros, fixed (TODO #120n, P-0001). Sourced by ORFS's macro
# placement (MACRO_PLACEMENT_TCL) before rtl_macro_placer, which then has
# nothing left to place.
#
# The positions are rtl_macro_placer's own from 2026-10-16 (job 5523481's
# 2_2_floorplan_macro.tcl), with one change: slices_0's dataStorage bank
# (fakeram7_16384x512, 530.86 x 532 um) is MY, not R0. The fakeram's 1553
# signal pins all lie on its x = 0 edge. At (14.05, 659.424) R0 that edge is
# x = 14.09 um, facing the die's left edge across the 10 um halo, so every
# wire to the bank had to reach a pin wall with the die edge in front of it.
# Measured on job 5705525's 4_1_cts.odb (2026-10-27): 60 % of
# slices_0/refillUnit's 101 675 cells sat in the 100 um column against that
# edge, at y 1300-1900, and all 5173 global-route overflow entries lay in the
# strip x 0-64, y 1400-1700, on refillUnit's nets. Standard-cell density there
# was 0.30-0.39, no higher than elsewhere, so the demand was wire, not cells.
# The other three banks' pin edges face the core. MY keeps the same bounding
# box and puts the pins at x = 544.9 um, facing open core.
set positions {
  {slices_0/dataStorage.array.array_ext/mem} {14.05 659.424} MY
  {slices_0/directory.clientDir.metaArray.array_ext.mem} {154.32 87.672} R180
  {slices_0/directory.clientDir.tagArray.array_ext/mem} {154.32 228.456} R180
  {slices_0/directory.selfDir.metaArray.array_ext/mem} {184.77 87.672} R180
  {slices_0/directory.selfDir.replacer_sram_opt.array_ext.mem} {212.42 14.088} R180
  {slices_0/directory.selfDir.tagArray.array_ext/mem} {154.32 315.68} R180
  {slices_1/dataStorage.array.array_ext/mem} {1335.046 14.064} R0
  {slices_1/directory.clientDir.metaArray.array_ext.mem} {14.05 14.088} R180
  {slices_1/directory.clientDir.tagArray.array_ext/mem} {254.69 87.696} MY
  {slices_1/directory.selfDir.metaArray.array_ext/mem} {142.64 14.088} R180
  {slices_1/directory.selfDir.replacer_sram_opt.array_ext.mem} {93.57 14.088} R180
  {slices_1/directory.selfDir.tagArray.array_ext/mem} {355.06 14.096} R180
  {slices_2/dataStorage.array.array_ext/mem} {564.91 14.072} MX
  {slices_2/directory.clientDir.metaArray.array_ext.mem} {14.05 50.856} R180
  {slices_2/directory.clientDir.tagArray.array_ext/mem} {154.32 141.288} R180
  {slices_2/directory.selfDir.metaArray.array_ext/mem} {14.05 87.672} R180
  {slices_2/directory.selfDir.replacer_sram_opt.array_ext.mem} {44.5 14.088} R180
  {slices_2/directory.selfDir.tagArray.array_ext/mem} {14.05 141.296} R180
  {slices_3/dataStorage.array.array_ext/mem} {1335.046 566.064} R0
  {slices_3/directory.clientDir.metaArray.array_ext.mem} {44.5 50.856} R180
  {slices_3/directory.clientDir.tagArray.array_ext/mem} {254.69 174.888} R180
  {slices_3/directory.selfDir.metaArray.array_ext/mem} {254.69 262.056} R180
  {slices_3/directory.selfDir.replacer_sram_opt.array_ext.mem} {74.95 50.856} R180
  {slices_3/directory.selfDir.tagArray.array_ext/mem} {14.05 294.288} MY
}
foreach {name location orient} $positions {
  place_macro -macro_name $name -location $location -orientation $orient
}
puts "macro-placement: [expr {[llength $positions] / 3}] macros fixed, slices_0's dataStorage MY"
