# ac_rings_VRing's pins: each station's node interface on the edge that faces
# its neighbour in the mesh (D-0009). Read by ORFS as IO_CONSTRAINTS, after the
# floorplan, so the intervals come from the die this run made.
#
#   station 0  north   the bridge to horizontal ring 0
#   station 3  south   the bridge to horizontal ring 1
#   stations 1, 2      west, upper and lower half   requesters
#   stations 4, 5      east, lower and upper half   requesters
#
# A station's node interface is `n<i>` in and `result_<i>` out, 526 bits each.
# Clock, reset, `ring` and the three pyCircuit status ports are left to
# place_pins.
proc ringnoc_ni_pins {i} {
    set pins {}
    for {set b 0} {$b < 526} {incr b} {
        lappend pins "n${i}\[$b\]" "result_${i}\[$b\]"
    }
    return $pins
}
set ringnoc_die [[ord::get_db_block] getDieArea]
set ringnoc_dbu [[[ord::get_db] getTech] getDbUnitsPerMicron]
set x0 [expr {double([$ringnoc_die xMin]) / $ringnoc_dbu}]
set y0 [expr {double([$ringnoc_die yMin]) / $ringnoc_dbu}]
set x1 [expr {double([$ringnoc_die xMax]) / $ringnoc_dbu}]
set y1 [expr {double([$ringnoc_die yMax]) / $ringnoc_dbu}]
set ym [expr {($y0 + $y1) / 2.0}]
set_io_pin_constraint -pin_names [ringnoc_ni_pins 0] -region top:*
set_io_pin_constraint -pin_names [ringnoc_ni_pins 3] -region bottom:*
set_io_pin_constraint -pin_names [ringnoc_ni_pins 1] -region left:$ym-$y1
set_io_pin_constraint -pin_names [ringnoc_ni_pins 2] -region left:$y0-$ym
set_io_pin_constraint -pin_names [ringnoc_ni_pins 4] -region right:$y0-$ym
set_io_pin_constraint -pin_names [ringnoc_ni_pins 5] -region right:$ym-$y1
