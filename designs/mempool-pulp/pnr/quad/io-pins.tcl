# mempool-pulp's quad (D-0013): every pin placed by name, top-down from the
# group's floorplan (../groupq/). Read by ORFS as IO_CONSTRAINTS, so
# place_pins finds nothing left to place.
#
# The group places its four quads R0, MY, MX and R180, so a quad's right edge
# faces its neighbour j = 1 (the quad beside it, whose right edge faces back)
# and its top edge its neighbour j = 2 (across the central channel), and the
# two edges meet at the group's centre, where neighbour j = 3 (diagonally
# opposite) is. Every pin is on one of those two edges; the left and bottom
# edges face the die's edges or the AXI strip and carry none.
#
# A net between two quads leaves one at the pin of an output family and enters
# the other at the pin of the matching input family. Both quads are this one
# abstract, mirrored, so the two pins are put on consecutive slots of the same
# edge: quad A's xq_out_data_o bit i at slot s, its xq_in_data_i bit i at
# s + 1; quad B, mirrored about the channel between them, has the same pair at
# the same slots, so A's output meets B's input one slot along, straight
# across the channel. Neighbour j = 3's pairs are split between the two edges
# at the corner; the mirror in both axes maps the slot nearest A's corner to
# the slot nearest B's, so its nets nest around the centre without crossing.
#
#   right edge (M4), bottom to top: neighbour 1 | the group boundary | half of neighbour 3
#   top edge   (M5), left to right: control, AXI, DMA | neighbour 2 | half of neighbour 3
#
# Synthesis flattens a packed port to one bus: [NumDirs][3][K][W] is
# name[NumDirs*3*K*W-1:0] with bit ((d*3 + j-1)*K + k)*W + b, as the flat
# group's io.tcl reads its buses. Within an edge the slots are spread evenly
# over the edge less CORNER at each end, on the layer's own tracks (asap7's
# make_tracks: M4 y and M5 x at 0.012 + 0.048 n).
set CORNER 12.0
set PITCH  0.048
set OFFSET 0.012

set block [ord::get_db_block]
set dbu   [[ord::get_db_tech] getDbUnitsPerMicron]
set die   [$block getDieArea]
set W     [expr { double([$die xMax]) / $dbu }]
set H     [expr { double([$die yMax]) / $dbu }]

# the bits of a port, in index order; a scalar port is itself. get_ports of a
# bus's name returns its bits (a pattern "name[*]" on a scalar port throws)
proc qp_bits { name } {
  set ports [get_ports -quiet $name]
  if { [llength $ports] == 0 } { error "io-pins.tcl: no port $name" }
  set bits {}
  foreach p $ports {
    set n [get_full_name $p]
    if { $n eq $name } { return [list $name] }
    if { ![regexp {\[(\d+)\]$} $n -> i] } { error "io-pins.tcl: $n is not a bit of $name" }
    lappend bits [list $i $n]
  }
  set out {}
  foreach b [lsort -integer -index 0 $bits] { lappend out [lindex $b 1] }
  return $out
}

# a neighbour's part of a [NumDirs][3][K][W] bus: neighbour j, every direction
proc qp_slice { name j } {
  set bits [qp_bits $name]
  set n [llength $bits]
  if { $n % 12 } { error "io-pins.tcl: $name has $n bits, not NumDirs x 3 x K x W" }
  set per [expr { $n / 12 }]        ;# K * W bits per direction and neighbour
  set out {}
  for {set d 0} {$d < 4} {incr d} {
    set lo [expr { ($d * 3 + $j - 1) * $per }]
    set out [concat $out [lrange $bits $lo [expr { $lo + $per - 1 }]]]
  }
  return $out
}

# output and input families of one neighbour, interleaved bit for bit
proc qp_pairs { j } {
  set slots {}
  foreach {o i} {xq_out_valid_o xq_in_valid_i  xq_out_data_o xq_in_data_i
                 xp_out_valid_o xp_in_valid_i  xp_out_data_o xp_in_data_i
                 xq_in_gnt_o xq_out_gnt_i      xp_in_gnt_o xp_out_gnt_i} {
    set ob [qp_slice $o $j]
    set ib [qp_slice $i $j]
    if { [llength $ob] != [llength $ib] } { error "io-pins.tcl: $o and $i differ in width" }
    foreach a $ob b $ib { lappend slots $a $b }
  }
  return $slots
}

# ORFS sources this file inside a proc: what the procs below share is global
foreach v {CORNER PITCH OFFSET W H} { set ::$v [set $v] }
set ::placed [dict create]
# place the pins of `slots` along an edge, evenly, in order from `from` to `to` (um)
proc qp_edge { edge slots from to } {
  global W H CORNER PITCH OFFSET placed
  set n [llength $slots]
  if { $n == 0 } { return }
  set t0 [expr { int(ceil(($from - $OFFSET) / $PITCH)) }]
  set t1 [expr { int(floor(($to - $OFFSET) / $PITCH)) }]
  set tracks [expr { $t1 - $t0 + 1 }]
  if { $tracks < $n } { error "io-pins.tcl: $n pins on $tracks tracks of the $edge edge ($from-$to um)" }
  # pin i on track t0 + floor(i * tracks / n): spread over the whole span
  set i 0
  foreach p $slots {
    set t [expr { $t0 + ($i * $tracks) / $n }]
    incr i
    if { [dict exists $placed $p] } { error "io-pins.tcl: $p placed twice" }
    dict set placed $p 1
    set c [expr { $OFFSET + $t * $PITCH }]
    if { $edge eq "right" } {
      place_pin -pin_name $p -layer M4 -location [list $W $c] -pin_size {0.084 0.024}
    } else {
      place_pin -pin_name $p -layer M5 -location [list $c $H] -pin_size {0.024 0.084}
    }
  }
  puts [format "io-pins.tcl: %d pins on the %s edge, %.1f-%.1f um, every %.2f tracks" $n $edge $from $to [expr { double($tracks) / $n }]]
}

# neighbour 3's pairs, split between the edges: the half nearest the corner on each
set p3 [qp_pairs 3]
set half [expr { ([llength $p3] / 4) * 2 }]          ;# whole pairs
set p3_right [lrange $p3 0 [expr { $half - 1 }]]
set p3_top   [lrange $p3 $half end]

# the group boundary, the remote directions east, north and northeast
set boundary {}
foreach p {req_out_valid_o req_out_ready_i req_out_data_o req_in_valid_i req_in_ready_o req_in_data_i
           rsp_out_valid_o rsp_out_ready_i rsp_out_data_o rsp_in_valid_i rsp_in_ready_o rsp_in_data_i} {
  set boundary [concat $boundary [qp_bits $p]]
}
# control, the AXI node's ports and the DMA backend's: to the group's left strip
set glue {}
foreach p {clk_i rst_ni group_id_i quad_id_i wake_i sleeping_o illegal_o
           aw_valid_o aw_ready_i aw_sel_i aw_id_o aw_addr_o aw_size_o
           w_valid_o w_ready_i w_data_o w_strb_o b_valid_i b_id_i b_ready_o
           ar_valid_o ar_ready_i ar_sel_i ar_id_o ar_addr_o ar_size_o
           r_valid_i r_id_i r_data_i r_ready_o
           be_valid_i be_ready_o be_req_i be_done_o
           be_aw_addr_o be_aw_len_o be_aw_valid_o be_aw_ready_i
           be_w_data_o be_w_strb_o be_w_last_o be_w_valid_o be_w_ready_i
           be_b_valid_i be_b_ready_o be_ar_addr_o be_ar_len_o be_ar_valid_o be_ar_ready_i
           be_r_data_i be_r_valid_i be_r_ready_o} {
  set glue [concat $glue [qp_bits $p]]
}

# Each edge is shared out in proportion to its families' pin counts, in order.
proc qp_share { edge families lo hi } {
  set total 0
  foreach f $families { incr total [llength $f] }
  set at $lo
  foreach f $families {
    set len [expr { ($hi - $lo) * [llength $f] / double($total) }]
    qp_edge $edge $f $at [expr { $at + $len }]
    set at [expr { $at + $len }]
  }
}
# Neighbour 3's halves end at the corner. The quad diagonally opposite is this
# one turned R180, so its copy of each half also ends at the corner the two
# share, and the slot nearest one quad's corner meets the slot nearest the
# other's: the nets nest around the centre.
qp_share right [list [qp_pairs 1] $boundary $p3_right] $CORNER [expr { $H - $CORNER }]
qp_share top   [list $glue [qp_pairs 2] $p3_top]       $CORNER [expr { $W - $CORNER }]

# every port placed, none twice
set ports 0
foreach p [get_ports *] { incr ports }
if { [dict size $::placed] != $ports } {
  set missing {}
  foreach p [get_ports *] {
    set n [get_full_name $p]
    if { ![dict exists $::placed $n] } { lappend missing $n }
  }
  error "io-pins.tcl: [dict size $::placed] of $ports ports placed; not: [lrange $missing 0 20]"
}
