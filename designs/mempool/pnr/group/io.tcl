# MemPool group — which edge each port family leaves by (CON-FLOOR-001,
# CON-FLOOR-001's cluster: four groups 2x2). The AXI master port and the DMA
# and control pins leave on the left, beside the AXI tree and the RO cache.
# The three remote directions leave towards the group that each one reaches
# in the 2x2 cluster, taking this group as the lower-left one: east (index 0)
# on the right, north (1) on top, north-east (2) split between the two.
set_io_pin_constraint -region left:*   -pin_names {axi_* dma_* roc_* wake_i[*] sleeping_o[*] illegal_o[*] group_id_i[*]}
set_io_pin_constraint -region right:*  -pin_names {req_out_valid_o[0][*] req_out_ready_i[0][*] req_out_data_o[0][*]
                                                   req_in_valid_i[0][*] req_in_ready_o[0][*] req_in_data_i[0][*]
                                                   rsp_out_valid_o[0][*] rsp_out_ready_i[0][*] rsp_out_data_o[0][*]
                                                   rsp_in_valid_i[0][*] rsp_in_ready_o[0][*] rsp_in_data_i[0][*]
                                                   req_out_*[2][*] req_in_*[2][*]}
set_io_pin_constraint -region top:*    -pin_names {req_out_valid_o[1][*] req_out_ready_i[1][*] req_out_data_o[1][*]
                                                   req_in_valid_i[1][*] req_in_ready_o[1][*] req_in_data_i[1][*]
                                                   rsp_out_valid_o[1][*] rsp_out_ready_i[1][*] rsp_out_data_o[1][*]
                                                   rsp_in_valid_i[1][*] rsp_in_ready_o[1][*] rsp_in_data_i[1][*]
                                                   rsp_out_*[2][*] rsp_in_*[2][*]}
