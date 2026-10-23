# XSTop's power grid over its hardened blocks (TODO #120o): the platform's flat
# standard-cell grid (platforms/asap7/openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl)
# WITHOUT its macro grids. Those grids apply to every macro by default, and on a
# block they fail: each block's VDD/VSS pins are M6 straps under an abstract that
# obstructs M1-M7 whole, so nothing at the top can reach them (PDN-0006, job
# 5707444's floorplan, 2026-10-23). The core grid stops at each block's halo,
# and the blocks' own grids are NOT tied to the top's: the gap pnr/XSTop/config.mk
# records. Tying them in needs block pins the top can reach (M8/M9, or a ring),
# which means re-finishing every block; that is a decision, not this file's.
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
