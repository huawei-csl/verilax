# MemPool group's power grid over its sixteen hardened tiles (TODO #141f): the
# platform's flat standard-cell grid (platforms/asap7/openRoad/pdn/
# grid_strategy-M1-M2-M5-M6.tcl) WITHOUT its macro grids, as
# designs/xiangshan/pnr/XSTop/pdn.tcl does for the same reason. Those grids apply
# to every macro by default, and on a hardened block they fail: the tile's
# VDD/VSS pins are M6 straps under an abstract that obstructs M1-M7 whole, so
# nothing at the group can reach them (PDN-0006 on XSTop). The core grid stops at
# each tile's halo, and the tiles' own grids are NOT tied to the group's: the gap
# config.mk records. Tying them needs tile pins the group can reach (M8/M9, or a
# ring), which means re-finishing the tile.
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
