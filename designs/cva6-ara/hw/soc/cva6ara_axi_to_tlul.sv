// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// AXI (wide) -> TL-UL (32-bit) bridge for the OpenTitan-style register blocks.
//
// Least-invention composition of known-good IPs, no new protocol logic:
//   axi_dw_converter (wide -> 32 b) -> axi_to_mem -> tlul_adapter_host
// tlul_adapter_host generates valid command/data integrity, satisfying the
// tlul_cmd_intg_chk inside the generated {csr,uart}_reg_top.
//
// Bring-up simplification (docs/architecture/cva6ara-soc-top.md §4, risk §10.2):
// err_o / intg_err_o of the TL host are dropped — a bad MMIO offset returns
// garbage instead of a bus error.

module cva6ara_axi_to_tlul #(
  parameter int unsigned AxiAddrWidth        = 64,
  parameter int unsigned AxiSlvPortDataWidth = 64,
  parameter int unsigned AxiIdWidth          = 5,
  parameter int unsigned AxiUserWidth        = 1,
  parameter type         axi_req_t           = logic,
  parameter type         axi_resp_t          = logic,
  parameter type         axi_ar_chan_t       = logic,
  parameter type         axi_r_chan_t        = logic,
  parameter type         axi_aw_chan_t       = logic,
  parameter type         axi_w_chan_t        = logic,
  parameter type         axi_b_chan_t        = logic
) (
  input  logic              clk_i,
  input  logic              rst_ni,
  // AXI slave port (from the crossbar)
  input  axi_req_t          axi_req_i,
  output axi_resp_t         axi_resp_o,
  // TL-UL host port (to the reg block device)
  output tlul_pkg::tl_h2d_t tl_o,
  input  tlul_pkg::tl_d2h_t tl_i
);

  `include "axi/typedef.svh"

  // TL-UL bus geometry (32-bit data) from the OpenTitan top package.
  localparam int unsigned TlDataWidth = top_pkg::TL_DW;
  localparam int unsigned TlAddrWidth = top_pkg::TL_AW;

  typedef logic [AxiAddrWidth-1:0]    axi_addr_t;
  typedef logic [AxiIdWidth-1:0]      axi_id_t;
  typedef logic [AxiUserWidth-1:0]    axi_user_t;
  typedef logic [TlDataWidth-1:0]     axi_tl_data_t;
  typedef logic [TlDataWidth/8-1:0]   axi_tl_strb_t;

  `AXI_TYPEDEF_ALL(axi_tl, axi_addr_t, axi_id_t, axi_tl_data_t, axi_tl_strb_t, axi_user_t)

  axi_tl_req_t  axi_tl_req;
  axi_tl_resp_t axi_tl_resp;

  // Wide -> 32-bit data width conversion. AxiMaxReads = 1 sidesteps known
  // axi_dw_converter response-reordering corner cases (same as ara_soc's
  // 32-bit UART path).
  axi_dw_converter #(
    .AxiSlvPortDataWidth(AxiSlvPortDataWidth),
    .AxiMstPortDataWidth(TlDataWidth        ),
    .AxiAddrWidth       (AxiAddrWidth       ),
    .AxiIdWidth         (AxiIdWidth         ),
    .AxiMaxReads        (1                  ),
    .ar_chan_t          (axi_ar_chan_t      ),
    .mst_r_chan_t       (axi_tl_r_chan_t    ),
    .slv_r_chan_t       (axi_r_chan_t       ),
    .aw_chan_t          (axi_aw_chan_t      ),
    .b_chan_t           (axi_b_chan_t       ),
    .mst_w_chan_t       (axi_tl_w_chan_t    ),
    .slv_w_chan_t       (axi_w_chan_t       ),
    .axi_mst_req_t      (axi_tl_req_t       ),
    .axi_mst_resp_t     (axi_tl_resp_t      ),
    .axi_slv_req_t      (axi_req_t          ),
    .axi_slv_resp_t     (axi_resp_t         )
  ) i_axi_dw_converter (
    .clk_i     (clk_i      ),
    .rst_ni    (rst_ni     ),
    .slv_req_i (axi_req_i  ),
    .slv_resp_o(axi_resp_o ),
    .mst_req_o (axi_tl_req ),
    .mst_resp_i(axi_tl_resp)
  );

  // AXI -> simple req/gnt/rvalid memory protocol.
  logic                    mem_req;
  logic                    mem_gnt;
  logic                    mem_we;
  logic [AxiAddrWidth-1:0] mem_addr;
  logic [TlDataWidth/8-1:0] mem_be;
  logic [TlDataWidth-1:0]  mem_wdata;
  logic [TlDataWidth-1:0]  mem_rdata;
  logic                    mem_rvalid;
  logic [5:0]              mem_atop;
  logic                    mem_busy;

  axi_to_mem #(
    .AddrWidth (AxiAddrWidth ),
    .DataWidth (TlDataWidth  ),
    .IdWidth   (AxiIdWidth   ),
    .NumBanks  (1            ),
    .axi_req_t (axi_tl_req_t ),
    .axi_resp_t(axi_tl_resp_t)
  ) i_axi_to_mem (
    .clk_i       (clk_i      ),
    .rst_ni      (rst_ni     ),
    .axi_req_i   (axi_tl_req ),
    .axi_resp_o  (axi_tl_resp),
    .mem_req_o   (mem_req    ),
    .mem_gnt_i   (mem_gnt    ),
    .mem_we_o    (mem_we     ),
    .mem_addr_o  (mem_addr   ),
    .mem_strb_o  (mem_be     ),
    .mem_wdata_o (mem_wdata  ),
    .mem_rdata_i (mem_rdata  ),
    .mem_rvalid_i(mem_rvalid ),
    .mem_atop_o  (mem_atop   ),
    .busy_o      (mem_busy   )
  );

  // Memory protocol -> TL-UL host. The TL d-channel responds on writes too,
  // so valid_o serves as rvalid for both directions, as axi_to_mem expects.
  // The reg device (tlul_adapter_reg) holds a_ready low while a response is
  // outstanding, so MAX_REQS = 1 is never violated.
  logic tl_err, tl_intg_err;
  logic [tlul_pkg::DataIntgWidth-1:0] tl_rdata_intg;

  tlul_adapter_host #(
    .MAX_REQS              (1),
    .EnableDataIntgGen     (1),
    .EnableRspDataIntgCheck(0)
  ) i_tlul_adapter_host (
    .clk_i       (clk_i                     ),
    .rst_ni      (rst_ni                    ),
    .req_i       (mem_req                   ),
    .gnt_o       (mem_gnt                   ),
    .addr_i      (mem_addr[TlAddrWidth-1:0] ),
    .we_i        (mem_we                    ),
    .wdata_i     (mem_wdata                 ),
    .wdata_intg_i('0                        ),
    .be_i        (mem_be                    ),
    .instr_type_i(prim_mubi_pkg::MuBi4False ),
    .user_rsvd_i ('0                        ),
    .valid_o     (mem_rvalid                ),
    .rdata_o     (mem_rdata                 ),
    .rdata_intg_o(tl_rdata_intg             ),
    .err_o       (tl_err                    ),
    .intg_err_o  (tl_intg_err               ),
    .tl_o        (tl_o                      ),
    .tl_i        (tl_i                      )
  );

  // Tie off / consume unused signals (errors dropped for bring-up; upper
  // address bits decoded away by the crossbar; atomics filtered upstream).
  logic unused_signals;
  assign unused_signals = &{1'b1, mem_busy, mem_atop, tl_err, tl_intg_err,
                            tl_rdata_intg, mem_addr[AxiAddrWidth-1:TlAddrWidth]};

endmodule : cva6ara_axi_to_tlul
