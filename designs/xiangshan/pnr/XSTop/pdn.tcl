# XSTop's power grid over its hardened blocks, tied into each block's (TODO #120s).
#
# The top's standard cells in the channels get the platform's flat grid
# (platforms/asap7/openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl: M1/M2 rails, M5/M6
# straps). Above it, M7 straps (vertical) and M8 straps (horizontal) carry the
# power across the die. Each block obstructs M1-M7 over its whole area, so the
# top's M1-M7 stop at its halo, and its VDD/VSS pins are M7 straps
# (pnr/block-pg-pins.tcl, added before each block's global route); the top's M8
# runs over the blocks, and the `blocks` grid below vias it down onto those pins.
# That is the convention of ORFS's own hierarchical flow
# (platforms/asap7/openRoad/pdn/BLOCKS_grid_strategy.tcl: block pins on the
# block's top grid layer, the top's grid one layer above).
#
# Until 2026-12-14 the blocks' pins were M6 straps under that obstruction, and
# this grid had nothing to connect to: the blocks were not tied to the top's
# power at all, and 6_report's IR analysis failed PSM-0069 (#120o's first
# assembly).
#
# M7/M8 at the same pitch as the blocks' M7 (21.6 um, a VDD/VSS pair), M8 0.48 um
# wide: one pair takes ~5 % of the top's M8 tracks, which over the blocks is the
# top's only horizontal routing layer.

# global connections
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDD$} -power
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDPE$}
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDCE$}
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSS$} -ground
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSSE$}
global_connect
# voltage domains
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
# standard cell grid, and the M7/M8 over it
define_pdn_grid -name {top} -voltage_domains {CORE} -pins {M8}
add_pdn_stripe -grid {top} -layer {M1} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M2} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M5} -width {0.12} -spacing {0.072} -pitch {5.4} -offset {0.300}
add_pdn_stripe -grid {top} -layer {M6} -width {0.288} -spacing {0.096} -pitch {5.4} -offset {0.513}
add_pdn_stripe -grid {top} -layer {M7} -width {0.288} -spacing {0.096} -pitch {21.6} -offset {2.7}
add_pdn_stripe -grid {top} -layer {M8} -width {0.48} -spacing {0.4} -pitch {21.6} -offset {2.7}
add_pdn_connect -grid {top} -layers {M1 M2}
add_pdn_connect -grid {top} -layers {M2 M5}
add_pdn_connect -grid {top} -layers {M5 M6}
add_pdn_connect -grid {top} -layers {M6 M7}
add_pdn_connect -grid {top} -layers {M7 M8}
# the hardened blocks: the top's M8 onto each block's M7 pins
# (by name, from the positions file: a fakeram is a CLASS BLOCK master too)
source [file join [file dirname [info script]] block-positions.tcl]
set block_masters [dict keys $positions]
define_pdn_grid -name {blocks} -voltage_domains {CORE} -macro -cells $block_masters \
  -halo {2.0 2.0 2.0 2.0}
add_pdn_connect -grid {blocks} -layers {M7 M8}
