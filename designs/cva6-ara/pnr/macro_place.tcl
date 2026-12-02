# macro_place.tcl — automatic SRAM-macro placement for cva6ara_soc (#H17).
#
# Pointed to by config.mk's MACRO_PLACEMENT_TCL, so ORFS' macro_place_util.tcl
# sources THIS instead of taking its rtl_macro_placer / macro_placement branch.
#
# Why a custom script (2026-06-18, #H17):
#   The pinned cva6ara-phys OpenROAD (litex-hub 2024-02, v2.0-12381) does NOT
#   compile in HierRTLMP, so `rtl_macro_placer` (mpl2) is missing — only the
#   older simulated-annealing `macro_placement` (mpl / TritonMacroPlace) exists.
#   But `macro_placement` errors MPL-0099 ("macro ... is unplaced, use
#   global_placement to get an initial placement") when invoked straight after
#   tdms placement, because ORFS' fallback branch never runs a global placement
#   first. We seed one global_placement pass here to give every instance (incl.
#   the 34 fakeram macros) initial coordinates, run mpl to legalize the macros,
#   then FIRM-fix them (mirroring read_macro_placement.tcl) so PDN (2_6) and the
#   real stage-3 std-cell global+detailed placement leave the macros put.
#
# The std-cell positions from this seed pass are throwaway — stage 3 re-runs
# global+detailed placement properly around the now-fixed macros.

# Seed placement convergence (2026-06-22, #H17):
#   The first attempt diverged here with [ERROR GPL-0307] "RePlAce divergence
#   detected. Re-run with a smaller max_phi_cof value." — RePlAce's Nesterov
#   density penalty blew up (HPWL exploded to ~24e9 around iter 410) on this
#   760k-cell + 34-macro design. This seed pass only needs to give the macros
#   rough connectivity-driven coordinates for TritonMacroPlace; the std-cell
#   positions are thrown away by stage 3 anyway. So we (a) lower max_phi_coef
#   1.05->1.03 to slow the penalty growth (the documented GPL-0307 remedy) and
#   (b) drop the seed density 0.65->0.55 to relieve the congestion that drove
#   the blow-up. Routability/timing-driven are intentionally off for the seed.
puts "\[#H17\] seed global_placement (mpl needs an initial placement) ..."
global_placement -density 0.55 \
  -max_phi_coef 1.03 \
  -pad_left $::env(CELL_PAD_IN_SITES_GLOBAL_PLACEMENT) \
  -pad_right $::env(CELL_PAD_IN_SITES_GLOBAL_PLACEMENT)

puts "\[#H17\] macro_placement (TritonMacroPlace) halo=$::env(MACRO_PLACE_HALO) channel=$::env(MACRO_PLACE_CHANNEL) ..."
macro_placement -halo $::env(MACRO_PLACE_HALO) -channel $::env(MACRO_PLACE_CHANNEL)

# Fix macros so PDN strap insertion and stage-3 placement don't disturb them.
set block [ord::get_db_block]
set n 0
foreach inst [$block getInsts] {
  if {[string match [[$inst getMaster] getType] "BLOCK"]} {
    $inst setPlacementStatus FIRM
    incr n
  }
}
puts "\[#H17\] fixed $n macros (FIRM)."
