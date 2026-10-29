# MemPool tile — which edge each port family leaves by.
#
# Left to itself, pin placement put the 512-bit AXI read and write data
# beside the instruction cache's macro in one corner, and global routing
# overflowed there (the first complete run: 775 GCells, 543 of them in one
# 30 x 30 um window holding axi_r_data_i). Each wide family gets an edge of
# its own: the AXI write side on top, the AXI read side at the bottom, the
# remote request ports on the left, the remote response ports, the DMA port
# and the control pins on the right. In a group the tile's neighbours lie in
# every direction, so no edge is more natural than another for the remote
# ports; the split only has to be even.
set_io_pin_constraint -region top:*    -pin_names {axi_w_data_o[*] axi_w_strb_o[*] axi_w_valid_o axi_w_ready_i axi_aw_*}
set_io_pin_constraint -region bottom:* -pin_names {axi_r_data_i[*] axi_r_id_i[*] axi_r_valid_i axi_r_ready_o axi_ar_* axi_b_*}
set_io_pin_constraint -region left:*   -pin_names {req_out_* req_in_*}
set_io_pin_constraint -region right:*  -pin_names {rsp_out_* rsp_in_* dma_* wake_i[*] sleeping_o[*] illegal_o[*] group_id_i[*] tile_id_i[*]}
