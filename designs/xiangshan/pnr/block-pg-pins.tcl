# A block's power pins on M7, where XSTop can reach them (TODO #120s, D-0011).
#
# Every block was hardened with the flat standard-cell grid (M1/M2 rails, M5/M6
# straps; pins on M6), and its abstract obstructs M1-M7 over the whole block, so
# the top could tie none of them to its own grid: XSTop's IR analysis failed
# PSM-0069, each block PSM-0039 (#120o's first assembly). This adds M7 straps over
# the block's existing grid, vias them to the M6 straps, and makes them the block's
# VDD/VSS pins in place of the M6 ones. The top then drops M8 straps across each
# block and vias them down onto these (pnr/XSTop/pdn.tcl), the convention of ORFS's
# own hierarchical flow (platforms/asap7/openRoad/pdn/BLOCK_grid_strategy.tcl puts
# a block's pins on its top grid layer, the top grid one layer above). Signals in
# a block route to M7 (the platform's MAX_ROUTING_LAYER); M8/M9 stay the top's.
#
# Sourced at the start of global route (ORFS's PRE_GLOBAL_ROUTE_TCL, on 4_cts.odb),
# not in the floorplan's PDN_TCL, so that a block already placed and clocked keeps
# its placement and CTS and only routes again. Placement does not see M7 straps.
#
# The straps: a VDD/VSS pair every 21.6 um (4x the M6 pitch), 0.288 um wide (an M7
# width the platform's LEF58_WIDTHTABLE allows), 0.096 um apart, which takes ~3 %
# of the block's M7 tracks.

# The grid is ripped up and built again whole: pdngen adds no strap to an existing
# grid (PDN-0188). What is rebuilt is the platform's grid, the one every block was
# floorplanned with (platforms/asap7/openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl,
# the platform's PDN_TCL, which no block config overrides), command for command;
# only the pins move from M6 to M7 and the M7 straps are new.
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
pdngen -ripup
pdngen -reset
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDD$} -power
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDPE$}
add_global_connection -net {VDD} -inst_pattern {.*} -pin_pattern {^VDDCE$}
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSS$} -ground
add_global_connection -net {VSS} -inst_pattern {.*} -pin_pattern {^VSSE$}
global_connect
set_voltage_domain -name {CORE} -power {VDD} -ground {VSS}
define_pdn_grid -name {top} -voltage_domains {CORE} -pins {M7}
add_pdn_stripe -grid {top} -layer {M1} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M2} -width {0.018} -pitch {0.54} -offset {0} -followpins
add_pdn_stripe -grid {top} -layer {M5} -width {0.12} -spacing {0.072} -pitch {5.4} -offset {0.300}
add_pdn_stripe -grid {top} -layer {M6} -width {0.288} -spacing {0.096} -pitch {5.4} -offset {0.513}
add_pdn_stripe -grid {top} -layer {M7} -width {0.288} -spacing {0.096} -pitch {21.6} -offset {2.7}
add_pdn_connect -grid {top} -layers {M1 M2}
add_pdn_connect -grid {top} -layers {M2 M5}
add_pdn_connect -grid {top} -layers {M5 M6}
add_pdn_connect -grid {top} -layers {M6 M7}
define_pdn_grid -name {CORE_macro_grid_1} -voltage_domains {CORE} -macro \
  -orient {R0 R180 MX MY} -halo {2.0 2.0 2.0 2.0} -default
add_pdn_connect -grid {CORE_macro_grid_1} -layers {M4 M5}
define_pdn_grid -name {CORE_macro_grid_2} -voltage_domains {CORE} -macro \
  -orient {R90 R270 MXR90 MYR90} -halo {2.0 2.0 2.0 2.0} -default
add_pdn_connect -grid {CORE_macro_grid_2} -layers {M4 M5}
pdngen

# The pins: every M7 shape of VDD's and VSS's special wiring, nothing else.
set block [ord::get_db_block]
set m7 [[ord::get_db_tech] findLayer M7]
foreach name {VDD VSS} {
  set net [$block findNet $name]
  set bterm [$block findBTerm $name]
  if { $bterm eq "NULL" } {
    error "block-pg-pins: no $name port on [$block getName]"
  }
  foreach bpin [$bterm getBPins] {
    odb::dbBPin_destroy $bpin
  }
  set n 0
  foreach swire [$net getSWires] {
    foreach box [$swire getWires] {
      if { [$box isVia] || [$box getTechLayer] ne $m7 } {
        continue
      }
      set bpin [odb::dbBPin_create $bterm]
      odb::dbBox_create $bpin $m7 [$box xMin] [$box yMin] [$box xMax] [$box yMax]
      $bpin setPlacementStatus FIRM
      incr n
    }
  }
  if { $n == 0 } {
    error "block-pg-pins: no M7 strap on $name"
  }
  puts "block-pg-pins: $name has $n M7 pins"
}
