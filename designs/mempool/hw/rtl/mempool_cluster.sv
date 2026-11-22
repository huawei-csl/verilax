// The cluster (ARCH-CLUSTER-001): G groups, the point-to-point crossbars
// between every ordered pair of them, and the groups' AXI master ports
// forwarded to the system (AXI-TREE-001).
//
// With the paper's parameters this is the 256-core design point
// (ARCH-HIER-001). NumGroups may be 1, 2 or 4: TopH's three remote directions
// presuppose four groups (PRM-GROUPS-001), and the smaller counts keep only
// the directions that exist — east between two, none for one. They are test
// vehicles, not the design (D-0002, D-0006).
module mempool_cluster
  import mempool_pkg::*;
#(
  parameter int unsigned NumCoresPerTile  = 4,
  parameter int unsigned NumBanksPerTile  = 16,
  parameter int unsigned NumTilesPerGroup = 16,
  parameter int unsigned NumGroups        = 4,
  parameter int unsigned BankWords        = 256,
  parameter int unsigned SeqBits          = 6,
  parameter int unsigned NumOutstanding   = 8,
  parameter int unsigned AxiDW            = 512,
  parameter logic [31:0] BootAddr         = 32'h4001_0000,
  parameter int unsigned NumDmaBackends   = 0,      // per group; 0: mp_group's own count
  parameter int unsigned AxiRadix         = 16,        // VER-AXI-001's space (D-0034)
  parameter bit          RocEnable        = 1'b1,
  parameter int unsigned RocLineBits      = AxiDW,
  localparam int unsigned T     = NumTilesPerGroup,
  localparam int unsigned G     = NumGroups,
  localparam int unsigned CW    = cl2(NumCoresPerTile),
  localparam int unsigned BW    = cl2(NumBanksPerTile),
  localparam int unsigned TW    = cl2(NumTilesPerGroup),
  localparam int unsigned GW    = cl2(NumGroups),
  localparam int unsigned RowW  = cl2(BankWords),
  localparam int unsigned TagW  = cl2(NumOutstanding),
  localparam int unsigned MetaW = GW + TW + CW + TagW,
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned RspW  = 32 + MetaW,
  localparam int unsigned NBE   = (NumDmaBackends != 0) ? NumDmaBackends : (T >= 4) ? 4 : T,
  localparam int unsigned IdW   = 1 + CW + TagW + ((T > 1) ? $clog2(T) : 0) + 1   // + the RO cache's bit
                                  + $clog2(1 + NBE)                            // + the outer node's
                                  + ((AxiRadix < T) ? 1 : 0),                  // + a lower level's cache
  localparam int unsigned NT    = T * NumGroups,
  localparam int unsigned RunW  = (NT > 1) ? $clog2(NT) : 1,
  localparam int unsigned DReqW = mp_dma_pkg::dma_req_w(RowW, RunW),
  localparam int unsigned NCG   = NumCoresPerTile * T,
  localparam int unsigned NC    = NCG * G
) (
  input  logic                         clk_i,
  input  logic                         rst_ni,
  input  logic [NC-1:0]                wake_i,
  output logic [NC-1:0]                sleeping_o,
  output logic [NC-1:0]                illegal_o,
  // the RO caches' regions and flush, from the system (SYS-CTRL-001)
  input  logic [3:0][31:0]             roc_start_i,
  input  logic [3:0][31:0]             roc_end_i,
  input  logic                         roc_flush_i,
  // the DMA frontend's register window (0x4000_1000, D-0015), driven by the system
  input  logic                         dma_reg_valid_i,
  output logic                         dma_reg_ready_o,
  input  logic                         dma_reg_write_i,
  input  logic [11:0]                  dma_reg_addr_i,
  input  logic [31:0]                  dma_reg_wdata_i,
  output logic                         dma_reg_rsp_valid_o,
  output logic [31:0]                  dma_reg_rsp_rdata_o,
  // one AXI master port per group
  output logic [G-1:0][IdW-1:0]        axi_aw_id_o,
  output logic [G-1:0][31:0]           axi_aw_addr_o,
  output logic [G-1:0][7:0]           axi_aw_len_o,
  output logic [G-1:0][2:0]            axi_aw_size_o,
  output logic [G-1:0]                 axi_aw_valid_o,
  input  logic [G-1:0]                 axi_aw_ready_i,
  output logic [G-1:0][AxiDW-1:0]      axi_w_data_o,
  output logic [G-1:0][AxiDW/8-1:0]    axi_w_strb_o,
  output logic [G-1:0]                 axi_w_last_o,
  output logic [G-1:0]                 axi_w_valid_o,
  input  logic [G-1:0]                 axi_w_ready_i,
  input  logic [G-1:0][IdW-1:0]        axi_b_id_i,
  input  logic [G-1:0]                 axi_b_valid_i,
  output logic [G-1:0]                 axi_b_ready_o,
  output logic [G-1:0][IdW-1:0]        axi_ar_id_o,
  output logic [G-1:0][31:0]           axi_ar_addr_o,
  output logic [G-1:0][7:0]           axi_ar_len_o,
  output logic [G-1:0][2:0]            axi_ar_size_o,
  output logic [G-1:0]                 axi_ar_valid_o,
  input  logic [G-1:0]                 axi_ar_ready_i,
  input  logic [G-1:0][IdW-1:0]        axi_r_id_i,
  input  logic [G-1:0][AxiDW-1:0]      axi_r_data_i,
  input  logic [G-1:0]                 axi_r_last_i,
  input  logic [G-1:0]                 axi_r_valid_i,
  output logic [G-1:0]                 axi_r_ready_o
);
  if (!(G == 1 || G == 2 || G == 4)) begin : g_bad_groups
    $error("mempool_cluster: NumGroups must be 1, 2 or 4 (PRM-GROUPS-001)");
  end

  logic [G-1:0][2:0][T-1:0]           rqo_valid, rqo_ready, rqi_valid, rqi_ready;
  logic [G-1:0][2:0][T-1:0]           rso_valid, rso_ready, rsi_valid, rsi_ready;
  logic [G-1:0][2:0][T-1:0][ReqW-1:0] rqo_data, rqi_data;
  logic [G-1:0][2:0][T-1:0][RspW-1:0] rso_data, rsi_data;

  // ------------------------------------------- the DMA: frontend, distributor
  logic                    fd_valid, fd_ready, fd_done;
  logic [DReqW-1:0]        fd_req;
  logic [G-1:0]            gd_valid, gd_ready, gd_done;
  logic [G-1:0][DReqW-1:0] gd_req;
  mp_dma_front #(.NumTiles(NT), .RowW(RowW), .SpmBytes(NT * NumBanksPerTile * BankWords * 4)) i_dma_front (
    .clk_i, .rst_ni,
    .reg_valid_i (dma_reg_valid_i), .reg_ready_o (dma_reg_ready_o), .reg_write_i (dma_reg_write_i),
    .reg_addr_i (dma_reg_addr_i), .reg_wdata_i (dma_reg_wdata_i),
    .reg_rsp_valid_o (dma_reg_rsp_valid_o), .reg_rsp_rdata_o (dma_reg_rsp_rdata_o),
    .req_valid_o (fd_valid), .req_ready_i (fd_ready), .req_o (fd_req), .done_i (fd_done)
  );
  mp_dma_dist #(.NumChild(G), .RPC(T), .RowW(RowW), .RunW(RunW)) i_dma_dist (
    .clk_i, .rst_ni, .base_i ('0),
    .req_valid_i (fd_valid), .req_ready_o (fd_ready), .req_i (fd_req), .done_o (fd_done),
    .c_valid_o (gd_valid), .c_ready_i (gd_ready), .c_req_o (gd_req), .c_done_i (gd_done)
  );

  for (genvar g = 0; g < G; g++) begin : g_group
    mp_group #(
      .NumCoresPerTile (NumCoresPerTile), .NumBanksPerTile (NumBanksPerTile),
      .NumTilesPerGroup(NumTilesPerGroup), .NumGroups      (NumGroups),
      .BankWords       (BankWords),        .SeqBits        (SeqBits),
      .NumOutstanding  (NumOutstanding),   .AxiDW          (AxiDW),
      .BootAddr        (BootAddr),         .NumDmaBackends (NumDmaBackends),
      .AxiRadix        (AxiRadix),         .RocEnable      (RocEnable),
      .RocLineBits     (RocLineBits)
`ifdef MP_GATE_TILE
      // the one routed tile of a power run (D-0041): global tile `MP_GATE_TILE
      , .GateTile ((g == `MP_GATE_TILE / T) ? `MP_GATE_TILE % T : -1)
`endif
    ) i_group (
      .clk_i, .rst_ni,
      .group_id_i      (GW'(g)),
      .wake_i          (wake_i    [g*NCG +: NCG]),
      .sleeping_o      (sleeping_o[g*NCG +: NCG]),
      .illegal_o       (illegal_o [g*NCG +: NCG]),
      .roc_start_i     (roc_start_i), .roc_end_i (roc_end_i), .roc_flush_i (roc_flush_i),
      .req_out_valid_o (rqo_valid[g]), .req_out_ready_i (rqo_ready[g]), .req_out_data_o (rqo_data[g]),
      .req_in_valid_i  (rqi_valid[g]), .req_in_ready_o  (rqi_ready[g]), .req_in_data_i  (rqi_data[g]),
      .rsp_out_valid_o (rso_valid[g]), .rsp_out_ready_i (rso_ready[g]), .rsp_out_data_o (rso_data[g]),
      .rsp_in_valid_i  (rsi_valid[g]), .rsp_in_ready_o  (rsi_ready[g]), .rsp_in_data_i  (rsi_data[g]),
      .axi_aw_id_o    (axi_aw_id_o[g]),    .axi_aw_addr_o (axi_aw_addr_o[g]),
      .axi_aw_size_o  (axi_aw_size_o[g]),  .axi_aw_valid_o (axi_aw_valid_o[g]),
      .axi_aw_len_o   (axi_aw_len_o[g]),   .axi_w_last_o  (axi_w_last_o[g]),
      .axi_ar_len_o   (axi_ar_len_o[g]),   .axi_r_last_i  (axi_r_last_i[g]),
      .dma_req_valid_i (gd_valid[g]), .dma_req_ready_o (gd_ready[g]), .dma_req_i (gd_req[g]),
      .dma_done_o      (gd_done[g]),
      .axi_aw_ready_i (axi_aw_ready_i[g]),
      .axi_w_data_o   (axi_w_data_o[g]),   .axi_w_strb_o  (axi_w_strb_o[g]),
      .axi_w_valid_o  (axi_w_valid_o[g]),  .axi_w_ready_i (axi_w_ready_i[g]),
      .axi_b_id_i     (axi_b_id_i[g]),     .axi_b_valid_i (axi_b_valid_i[g]),
      .axi_b_ready_o  (axi_b_ready_o[g]),
      .axi_ar_id_o    (axi_ar_id_o[g]),    .axi_ar_addr_o (axi_ar_addr_o[g]),
      .axi_ar_size_o  (axi_ar_size_o[g]),  .axi_ar_valid_o (axi_ar_valid_o[g]),
      .axi_ar_ready_i (axi_ar_ready_i[g]),
      .axi_r_id_i     (axi_r_id_i[g]),     .axi_r_data_i  (axi_r_data_i[g]),
      .axi_r_valid_i  (axi_r_valid_i[g]),  .axi_r_ready_o (axi_r_ready_o[g])
    );

    // group g's direction d (1 east, 2 north, 3 northeast) reaches group g^d,
    // which receives on its own port d (ICN-DIR-001)
    for (genvar d = 1; d < NumDirs; d++) begin : g_dir
      if ((g ^ d) < G) begin : g_link
        assign rqi_valid[g][d-1]            = rqo_valid[g ^ d][d-1];
        assign rqi_data [g][d-1]            = rqo_data [g ^ d][d-1];
        assign rqo_ready[g ^ d][d-1]        = rqi_ready[g][d-1];
        assign rsi_valid[g][d-1]            = rso_valid[g ^ d][d-1];
        assign rsi_data [g][d-1]            = rso_data [g ^ d][d-1];
        assign rso_ready[g ^ d][d-1]        = rsi_ready[g][d-1];
      end else begin : g_none
        assign rqi_valid[g][d-1] = '0;
        assign rqi_data [g][d-1] = '0;
        assign rqo_ready[g][d-1] = '1;
        assign rsi_valid[g][d-1] = '0;
        assign rsi_data [g][d-1] = '0;
        assign rso_ready[g][d-1] = '1;
      end
    end
  end
endmodule
