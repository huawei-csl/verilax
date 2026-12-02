# COPIED from designs/mempool/pnr/ at 9b2cc41 (TODO #148e), paths renamed and
# nothing else changed; D-* and clause references are the mempool tree's.
#
# MemPool group — which edge each port family leaves by (CON-FLOOR-001,
# CON-FLOOR-001's cluster: four groups 2x2). The AXI master port and the DMA
# and control pins leave on the left, beside the AXI tree and the RO cache.
# The three remote directions leave towards the group that each one reaches
# in the 2x2 cluster, taking this group as the lower-left one: east (index 0)
# on the right, north (1) on top, north-east (2) split between the two
# (requests right, responses top). ../cluster/macro-placement.tcl mirrors the
# other three groups so these edges face their partners.
#
# Synthesis flattens a packed array to one bus ([2:0][T-1:0][ReqW-1:0]
# req_out_data_o is req_out_data_o[3*T*ReqW-1:0], as on the tile's netlist),
# so a direction is a third of each bus, named bit by bit; a pattern written
# [d][*] matches no port.
proc mp_slice {name k n} {
  set w [llength [get_ports "${name}\[*\]"]]
  if { $w == 0 || $w % $n } { error "io.tcl: $name has $w bits, not a multiple of $n" }
  set s [expr { $w / $n }]
  set pins {}
  for {set i [expr { $k * $s }]} {$i < ($k + 1) * $s} {incr i} { lappend pins "${name}\[$i\]" }
  return $pins
}
set req {req_out_valid_o req_out_ready_i req_out_data_o req_in_valid_i req_in_ready_o req_in_data_i}
set rsp {rsp_out_valid_o rsp_out_ready_i rsp_out_data_o rsp_in_valid_i rsp_in_ready_o rsp_in_data_i}
set right {}
set top   {}
foreach p [concat $req $rsp] { set right [concat $right [mp_slice $p 0 3]] }
foreach p [concat $req $rsp] { set top   [concat $top   [mp_slice $p 1 3]] }
foreach p $req               { set right [concat $right [mp_slice $p 2 3]] }
foreach p $rsp               { set top   [concat $top   [mp_slice $p 2 3]] }

set_io_pin_constraint -region left:*  -pin_names {axi_* dma_* roc_* wake_i[*] sleeping_o[*] illegal_o[*] group_id_i[*]}
set_io_pin_constraint -region right:* -pin_names $right
set_io_pin_constraint -region top:*   -pin_names $top
