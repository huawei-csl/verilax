# COPIED from designs/mempool/pnr/ at 9b2cc41 (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool cluster's power grid over its four hardened groups (TODO #141f,
# D-0031): group/pdn.tcl one level up, the platform's flat standard-cell grid
# (platforms/asap7/openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl) WITHOUT its
# macro grids. A group's VDD/VSS are its own M6 straps under an abstract that
# obstructs the whole stack it routes on (M2-M9), so the default macro grid
# could not reach them (PDN-0006, as on the tile and on XSTop). The core grid
# stops at each group's halo and the groups' grids are NOT tied to the
# cluster's: the gap ../group/pdn.tcl records for the tiles, here for the
# groups, and #141f's to close before the cluster is signed off.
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
