# COPIED from designs/mempool/pnr/ at 9b2cc41 (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool cluster — which edge each port family leaves by (CON-FLOOR-001's
# cluster). Every AXI port belongs to one group and leaves on the outer edge
# beside it: the groups on the left column (0, 2) put theirs on the left,
# the mirrored right column (1, 3) on the right (macro-placement.tcl). The
# cores' wake/sleep/illegal pins follow their group the same way. The DMA's
# register port and the RO cache's configuration are cluster-wide and leave
# on the left, as on the group. Clock and reset are left to the placer.
#
# Synthesis flattens a packed array to one bus ([G-1:0][IdW-1:0] axi_aw_id_o
# is axi_aw_id_o[4*IdW-1:0]), so a group's share is a quarter of each bus,
# named bit by bit (../group/io.tcl).
proc mp_slice {name k n} {
  set w [llength [get_ports "${name}\[*\]"]]
  if { $w == 0 || $w % $n } { error "io.tcl: $name has $w bits, not a multiple of $n" }
  set s [expr { $w / $n }]
  set pins {}
  for {set i [expr { $k * $s }]} {$i < ($k + 1) * $s} {incr i} { lappend pins "${name}\[$i\]" }
  return $pins
}
set left  {}
set right {}
foreach g {0 1 2 3} {
  set pins {}
  foreach p {axi_aw_id_o axi_aw_addr_o axi_aw_len_o axi_aw_size_o axi_aw_valid_o axi_aw_ready_i
             axi_w_data_o axi_w_strb_o axi_w_last_o axi_w_valid_o axi_w_ready_i
             axi_b_id_i axi_b_valid_i axi_b_ready_o
             axi_ar_id_o axi_ar_addr_o axi_ar_len_o axi_ar_size_o axi_ar_valid_o axi_ar_ready_i
             axi_r_id_i axi_r_data_i axi_r_last_i axi_r_valid_i axi_r_ready_o
             wake_i sleeping_o illegal_o} {
    set pins [concat $pins [mp_slice $p $g 4]]
  }
  if { $g & 1 } { set right [concat $right $pins] } else { set left [concat $left $pins] }
}
set_io_pin_constraint -region left:*  -pin_names [concat $left {dma_reg_* roc_*}]
set_io_pin_constraint -region right:* -pin_names $right
