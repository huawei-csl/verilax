# COPIED from designs/mempool/pnr/ at 3adf0e1 (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool cluster's four groups (TODO #141f, D-0031, CON-FLOOR-001's cluster):
# 2x2 with config.mk's channel between the columns and the rows. Sourced by
# ORFS's macro placement (MACRO_PLACEMENT_TCL) before rtl_macro_placer, which
# then has nothing left to place; the group's size is read from its master.
#
# Group g sits at column g & 1 and row g >> 1, so the group it reaches in
# direction d (east 1, north 2, north-east 3: g ^ d, mempool_cluster.sv) is
# its neighbour that way. ../group/io.tcl puts a group's east ports on its
# right edge, its north ports on top and its AXI ports on the left, for the
# lower-left group; the other three are mirrored so the same edges face
# their partners and the AXI ports face out:
#
#   g = 2  MX    | g = 3  R180
#   -------------+-------------
#   g = 0  R0    | g = 1  MY
#
# The mirrored and rotated orientations need the abstract to allow them
# (SYMMETRY X Y in mp_group.lef); place_macro refuses one it does not.
set chan $::env(MP_CCHAN)
set edge $::env(MP_EDGE)
set dbu  [[ord::get_db_tech] getDbUnitsPerMicron]
set orient {R0 MY MX R180}

set placed 0
foreach inst [[ord::get_db_block] getInsts] {
  set master [$inst getMaster]
  if { [$master getName] ne "mp_group" } { continue }
  # g_group[<g>].i_group, however the hierarchy separator is spelled
  if { ![regexp {g_group\\?\[(\d+)\\?\]} [$inst getName] -> g] } {
    error "macro-placement: no group index in [$inst getName]"
  }
  set w   [expr { double([$master getWidth])  / $dbu }]
  set h   [expr { double([$master getHeight]) / $dbu }]
  set x   [expr { $edge + ($g & 1) * ($w + $chan) }]
  set y   [expr { $edge + ($g >> 1) * ($h + $chan) }]
  set or  [lindex $orient $g]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation $or
  puts "macro-placement: group $g ([$inst getName]) at ($x, $y) $or"
  incr placed
}
if { $placed != 4 } {
  error "macro-placement: placed $placed of 4 groups"
}
