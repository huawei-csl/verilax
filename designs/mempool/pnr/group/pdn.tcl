# MemPool group's power grid over its sixteen hardened tiles (TODO #141f): the
# platform's flat standard-cell grid (platforms/asap7/openRoad/pdn/
# grid_strategy-M1-M2-M5-M6.tcl) WITHOUT its default macro grids, which apply
# to every macro and would treat a hardened tile like an SRAM. D-0046: the
# tile stops at M5 (its abstract obstructs M1-M5, its VDD/VSS pins are its M5
# stripes, pnr/pdn.tcl), so this grid's M6 straps run over the tiles, and the
# `tile` grid below ties each tile's M5 pins to them. Before D-0046 the tile's
# pins were M6 straps under an M1-M7 obstruction nothing here could reach, and
# the tiles' grids were not tied to the group's.
# global connections
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDD$} -power
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDPE$}
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDCE$}
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSS$} -ground
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSSE$}
global_connect
# voltage domains
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
# standard cell grid
define_pdn_grid -name {top} -voltage_domains {CORE} -pins {M6}
add_pdn_stripe -grid {top} -layer {M1} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M2} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M5} -width {0.12} -spacing {0.072} -pitch {5.4} -offset {0.300}
add_pdn_stripe -grid {top} -layer {M6} -width {0.288} -spacing {0.096} -pitch {5.4} -offset {0.513}
add_pdn_connect -grid {top} -layers {M1 M2}
add_pdn_connect -grid {top} -layers {M2 M5}
add_pdn_connect -grid {top} -layers {M5 M6}
# The group's own SRAM, the RO cache's data array (D-0036): its VDD/VSS are
# M4 pins the core grid's M5 straps can reach, as the platform's macro grid
# does for the tile's SRAMs. Only that cell, so the tiles stay outside it.
define_pdn_grid -name {roc} -voltage_domains {CORE} -macro -cells {fakeram7_128x512m} \
  -halo {2.0 2.0 2.0 2.0}
add_pdn_connect -grid {roc} -layers {M4 M5}
# The sixteen tiles (D-0046): their M5 pins under this grid's M6 straps.
define_pdn_grid -name {tile} -voltage_domains {CORE} -macro -cells {mp_tile} \
  -halo {2.0 2.0 2.0 2.0}
add_pdn_connect -grid {tile} -layers {M5 M6}
