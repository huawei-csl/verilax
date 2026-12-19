# ac_rings_HRing's pins: each station's node interface on the edge that faces
# its neighbour in the mesh (D-0009). Read by ORFS as IO_CONSTRAINTS, after the
# floorplan, so the intervals come from the die this run made.
#
# The block is drawn as horizontal ring 0, a strip along the top of the die,
# with the vertical rings below it. Ring 1 is the same block mirrored about the
# x axis, which swaps the two edges and keeps the order along x.
#
#   stations 0, 2, 4, 6   south   the bridges to vertical rings 0-3, station 2k
#                                 in the k-th quarter of the edge, above its column
#   stations 1, 3, 5, 7   north   responders, station 2k+1 in the k-th quarter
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
set q [expr {($x1 - $x0) / 4.0}]
for {set k 0} {$k < 4} {incr k} {
    set a [expr {$x0 + $k * $q}]
    set b [expr {$x0 + ($k + 1) * $q}]
    set_io_pin_constraint -pin_names [ringnoc_ni_pins [expr {2 * $k}]]     -region bottom:$a-$b
    set_io_pin_constraint -pin_names [ringnoc_ni_pins [expr {2 * $k + 1}]] -region top:$a-$b
}
