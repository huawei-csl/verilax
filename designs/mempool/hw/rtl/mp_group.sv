// The group (ARCH-GROUP-001): T tiles, the local 16x16 crossbars (L) and the
// three remote ones carrying this group's requests east, north and northeast
// (ICN-TOP-001, ICN-DIR-001), and the node of the AXI tree that merges the
// tiles' ports into the group's one master port (AXI-TREE-001).
//
// A request to another group is switched here, in its own group, by target
// tile, and registered at the boundary; its response is switched in the
// target group by source tile and registered at that group's boundary. Those
// two registers are the two cycles that make 3 into 5 (ICN-LAT-001, D-0008).
// Behind the node sits the group's read-only cache (mp_roc.sv), which adds
// one ID bit upstream; after it, an outer node (mp_axi_bmux.sv) joins the
// group's DMA backends on the bypass side (D-0019 item 2), adding the index
// bits. The backends own NBE runs of TPB tiles each and drive the tiles' DMA
// ports; a group distributor hands them their parts of each line (mp_dma.sv).
//
// AxiRadix, RocEnable and RocLineBits are VER-AXI-001's design space (D-0034);
// their defaults are the design point. With AxiRadix < T the tree has two
// levels: T/AxiRadix nodes of AxiRadix tiles, each with its own RO cache, and
// a top node merging them, with one more — three caches at radix 8. RocEnable
// = 0 leaves every cache out; RocLineBits sets every cache's line, the
// capacity staying 8 KiB (PRM-ROC-001).
//
// Between each tile's AXI port and the tree sits one skid register per channel
// (mp_pipe_reg, AxiTileCut): no valid or ready crosses a tile's AXI boundary
// combinationally, so the tree's arbitration, the RO cache's crossbar and the
// group port's response routing are not on one path with the tile's own logic
// (D-0039). It adds a cycle each way between a tile and the group port.
module mp_group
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
  // DMA backends per group; 0 is the design's own count, DefNBE (PRM-DMABE-001,
  // D-0025). Any other divisor of T is VER-DMA-001's sweep (TODO #141n).
  parameter int unsigned NumDmaBackends   = 0,
  parameter int unsigned AxiRadix         = 16,        // PRM-AXIR-001
  parameter bit          RocEnable        = 1'b1,
  parameter int unsigned RocLineBits      = AxiDW,
  // A full-throughput register slice on each of every tile's five AXI
  // channels, between the tile and the tree's node (D-0039). 0 takes them out.
  parameter bit          AxiTileCut       = 1'b1,
  // Simulation only (TODO #141q, D-0041): the tile whose RTL a power run
  // replaces with the routed netlist, renamed `mp_tile_gate`; -1 is none. Read
  // only under `MP_GATE_TILE`, so synthesis never names the netlist's module.
  parameter int          GateTile         = -1,
  localparam int unsigned T     = NumTilesPerGroup,
  localparam int unsigned CW    = cl2(NumCoresPerTile),
  localparam int unsigned BW    = cl2(NumBanksPerTile),
  localparam int unsigned TW    = cl2(NumTilesPerGroup),
  localparam int unsigned GW    = cl2(NumGroups),
  localparam int unsigned RowW  = cl2(BankWords),
  localparam int unsigned TagW  = cl2(NumOutstanding),
  localparam int unsigned MetaW = GW + TW + CW + TagW,
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned RspW  = 32 + MetaW,
  localparam int unsigned TIdW  = 1 + CW + TagW,
  localparam bit          TwoLvl = AxiRadix < T,                       // D-0034
  localparam int unsigned NU    = TwoLvl ? T / AxiRadix : T,           // the top node's inputs
  localparam int unsigned UIdW  = TwoLvl ? TIdW + $clog2(AxiRadix) + 1 : TIdW,
  localparam int unsigned NIdW  = UIdW + ((NU > 1) ? $clog2(NU) : 0),  // the node's
  localparam int unsigned RIdW  = NIdW + 1,                            // + the RO cache's
  localparam int unsigned DefNBE = (T >= 4) ? 4 : T,                   // PRM-DMABE-001
  localparam int unsigned NBE   = (NumDmaBackends != 0) ? NumDmaBackends : DefNBE,
  localparam int unsigned TPB   = T / NBE,
  localparam int unsigned IdW   = RIdW + $clog2(1 + NBE),              // + the outer node's
  localparam int unsigned NT    = T * NumGroups,
  localparam int unsigned RunW  = (NT > 1) ? $clog2(NT) : 1,
  localparam int unsigned DReqW = mp_dma_pkg::dma_req_w(RowW, RunW),
  localparam int unsigned NC    = NumCoresPerTile * T
) (
  input  logic                                clk_i,
  input  logic                                rst_ni,
  input  logic [GW-1:0]                       group_id_i,
  input  logic [NC-1:0]                       wake_i,
  output logic [NC-1:0]                       sleeping_o,
  output logic [NC-1:0]                       illegal_o,
  // the RO cache's regions and flush (SYS-CTRL-001)
  input  logic [3:0][31:0]                    roc_start_i,
  input  logic [3:0][31:0]                    roc_end_i,
  input  logic                                roc_flush_i,
  // a line request from the cluster distributor, and its completion
  input  logic                                dma_req_valid_i,
  output logic                                dma_req_ready_o,
  input  logic [DReqW-1:0]                    dma_req_i,
  output logic                                dma_done_o,
  // towards the groups east, north and northeast: index d-1 for direction d
  output logic [2:0][T-1:0]                   req_out_valid_o,
  input  logic [2:0][T-1:0]                   req_out_ready_i,
  output logic [2:0][T-1:0][ReqW-1:0]         req_out_data_o,
  input  logic [2:0][T-1:0]                   req_in_valid_i,
  output logic [2:0][T-1:0]                   req_in_ready_o,
  input  logic [2:0][T-1:0][ReqW-1:0]         req_in_data_i,
  output logic [2:0][T-1:0]                   rsp_out_valid_o,
  input  logic [2:0][T-1:0]                   rsp_out_ready_i,
  output logic [2:0][T-1:0][RspW-1:0]         rsp_out_data_o,
  input  logic [2:0][T-1:0]                   rsp_in_valid_i,
  output logic [2:0][T-1:0]                   rsp_in_ready_o,
  input  logic [2:0][T-1:0][RspW-1:0]         rsp_in_data_i,
  // the group's AXI master port
  output logic [IdW-1:0]                      axi_aw_id_o,
  output logic [31:0]                         axi_aw_addr_o,
  output logic [7:0]                          axi_aw_len_o,
  output logic [2:0]                          axi_aw_size_o,
  output logic                                axi_aw_valid_o,
  input  logic                                axi_aw_ready_i,
  output logic [AxiDW-1:0]                    axi_w_data_o,
  output logic [AxiDW/8-1:0]                  axi_w_strb_o,
  output logic                                axi_w_last_o,
  output logic                                axi_w_valid_o,
  input  logic                                axi_w_ready_i,
  input  logic [IdW-1:0]                      axi_b_id_i,
  input  logic                                axi_b_valid_i,
  output logic                                axi_b_ready_o,
  output logic [IdW-1:0]                      axi_ar_id_o,
  output logic [31:0]                         axi_ar_addr_o,
  output logic [7:0]                          axi_ar_len_o,
  output logic [2:0]                          axi_ar_size_o,
  output logic                                axi_ar_valid_o,
  input  logic                                axi_ar_ready_i,
  input  logic [IdW-1:0]                      axi_r_id_i,
  input  logic [AxiDW-1:0]                    axi_r_data_i,
  input  logic                                axi_r_last_i,
  input  logic                                axi_r_valid_i,
  output logic                                axi_r_ready_o
);
  // the tiles' remote ports, [tile][direction]
  logic [T-1:0][NumDirs-1:0]           t_rqo_valid, t_rqo_ready, t_rqi_valid, t_rqi_ready;
  logic [T-1:0][NumDirs-1:0]           t_rso_valid, t_rso_ready, t_rsi_valid, t_rsi_ready;
  logic [T-1:0][NumDirs-1:0][ReqW-1:0] t_rqo_data, t_rqi_data;
  logic [T-1:0][NumDirs-1:0][RspW-1:0] t_rso_data, t_rsi_data;

  // the tiles' AXI ports
  logic [T-1:0][TIdW-1:0]    t_aw_id, t_ar_id, t_b_id, t_r_id;
  logic [T-1:0][31:0]        t_aw_addr, t_ar_addr;
  logic [T-1:0][2:0]         t_aw_size, t_ar_size;
  logic [T-1:0]              t_aw_valid, t_aw_ready, t_w_valid, t_w_ready, t_b_valid, t_b_ready;
  logic [T-1:0]              t_ar_valid, t_ar_ready, t_r_valid, t_r_ready;
  logic [T-1:0][AxiDW-1:0]   t_w_data, t_r_data;
  logic [T-1:0][AxiDW/8-1:0] t_w_strb;

  // the same ports on the tiles' side of the slices (D-0039)
  logic [T-1:0][TIdW-1:0]    a_aw_id, a_ar_id, a_b_id, a_r_id;
  logic [T-1:0][31:0]        a_aw_addr, a_ar_addr;
  logic [T-1:0][2:0]         a_aw_size, a_ar_size;
  logic [T-1:0]              a_aw_valid, a_aw_ready, a_w_valid, a_w_ready, a_b_valid, a_b_ready;
  logic [T-1:0]              a_ar_valid, a_ar_ready, a_r_valid, a_r_ready;
  logic [T-1:0][AxiDW-1:0]   a_w_data, a_r_data;
  logic [T-1:0][AxiDW/8-1:0] a_w_strb;

  // the tiles' DMA ports
  logic [T-1:0]            td_req_valid, td_req_ready, td_rsp_valid, td_rsp_ready;
  logic [T-1:0][ReqW-1:0]  td_req_data;
  logic [T-1:0][RspW-1:0]  td_rsp_data;

  for (genvar t = 0; t < T; t++) begin : g_tile
`ifdef MP_GATE_TILE
    // The routed tile in place of this one's RTL (D-0041): same ports, no
    // parameters, its position still from group_id_i and tile_id_i.
    if (t == GateTile) begin : g_gate
    mp_tile_gate i_tile (
      .clk_i, .rst_ni,
      .group_id_i      (group_id_i),
      .tile_id_i       (TW'(t)),
      .wake_i          (wake_i    [t*NumCoresPerTile +: NumCoresPerTile]),
      .sleeping_o      (sleeping_o[t*NumCoresPerTile +: NumCoresPerTile]),
      .illegal_o       (illegal_o [t*NumCoresPerTile +: NumCoresPerTile]),
      .req_out_valid_o (t_rqo_valid[t]), .req_out_ready_i (t_rqo_ready[t]), .req_out_data_o (t_rqo_data[t]),
      .req_in_valid_i  (t_rqi_valid[t]), .req_in_ready_o  (t_rqi_ready[t]), .req_in_data_i  (t_rqi_data[t]),
      .rsp_out_valid_o (t_rso_valid[t]), .rsp_out_ready_i (t_rso_ready[t]), .rsp_out_data_o (t_rso_data[t]),
      .rsp_in_valid_i  (t_rsi_valid[t]), .rsp_in_ready_o  (t_rsi_ready[t]), .rsp_in_data_i  (t_rsi_data[t]),
      .dma_req_valid_i (td_req_valid[t]), .dma_req_ready_o (td_req_ready[t]),
      .dma_req_data_i  (td_req_data[t]),
      .dma_rsp_valid_o (td_rsp_valid[t]), .dma_rsp_ready_i (td_rsp_ready[t]),
      .dma_rsp_data_o  (td_rsp_data[t]),
      .axi_aw_id_o    (a_aw_id[t]),   .axi_aw_addr_o (a_aw_addr[t]), .axi_aw_size_o (a_aw_size[t]),
      .axi_aw_valid_o (a_aw_valid[t]), .axi_aw_ready_i (a_aw_ready[t]),
      .axi_w_data_o   (a_w_data[t]),  .axi_w_strb_o  (a_w_strb[t]),
      .axi_w_valid_o  (a_w_valid[t]), .axi_w_ready_i (a_w_ready[t]),
      .axi_b_id_i     (a_b_id[t]),    .axi_b_valid_i (a_b_valid[t]), .axi_b_ready_o (a_b_ready[t]),
      .axi_ar_id_o    (a_ar_id[t]),   .axi_ar_addr_o (a_ar_addr[t]), .axi_ar_size_o (a_ar_size[t]),
      .axi_ar_valid_o (a_ar_valid[t]), .axi_ar_ready_i (a_ar_ready[t]),
      .axi_r_id_i     (a_r_id[t]),    .axi_r_data_i  (a_r_data[t]),
      .axi_r_valid_i  (a_r_valid[t]), .axi_r_ready_o (a_r_ready[t])
    );
    end else begin : g_rtl
`endif
    mp_tile #(
      .NumCoresPerTile (NumCoresPerTile), .NumBanksPerTile (NumBanksPerTile),
      .NumTilesPerGroup(NumTilesPerGroup), .NumGroups      (NumGroups),
      .BankWords       (BankWords),        .SeqBits        (SeqBits),
      .NumOutstanding  (NumOutstanding),   .AxiDW          (AxiDW),
      .BootAddr        (BootAddr)
    ) i_tile (
      .clk_i, .rst_ni,
      .group_id_i      (group_id_i),
      .tile_id_i       (TW'(t)),
      .wake_i          (wake_i    [t*NumCoresPerTile +: NumCoresPerTile]),
      .sleeping_o      (sleeping_o[t*NumCoresPerTile +: NumCoresPerTile]),
      .illegal_o       (illegal_o [t*NumCoresPerTile +: NumCoresPerTile]),
      .req_out_valid_o (t_rqo_valid[t]), .req_out_ready_i (t_rqo_ready[t]), .req_out_data_o (t_rqo_data[t]),
      .req_in_valid_i  (t_rqi_valid[t]), .req_in_ready_o  (t_rqi_ready[t]), .req_in_data_i  (t_rqi_data[t]),
      .rsp_out_valid_o (t_rso_valid[t]), .rsp_out_ready_i (t_rso_ready[t]), .rsp_out_data_o (t_rso_data[t]),
      .rsp_in_valid_i  (t_rsi_valid[t]), .rsp_in_ready_o  (t_rsi_ready[t]), .rsp_in_data_i  (t_rsi_data[t]),
      .dma_req_valid_i (td_req_valid[t]), .dma_req_ready_o (td_req_ready[t]),
      .dma_req_data_i  (td_req_data[t]),
      .dma_rsp_valid_o (td_rsp_valid[t]), .dma_rsp_ready_i (td_rsp_ready[t]),
      .dma_rsp_data_o  (td_rsp_data[t]),
      .axi_aw_id_o    (a_aw_id[t]),   .axi_aw_addr_o (a_aw_addr[t]), .axi_aw_size_o (a_aw_size[t]),
      .axi_aw_valid_o (a_aw_valid[t]), .axi_aw_ready_i (a_aw_ready[t]),
      .axi_w_data_o   (a_w_data[t]),  .axi_w_strb_o  (a_w_strb[t]),
      .axi_w_valid_o  (a_w_valid[t]), .axi_w_ready_i (a_w_ready[t]),
      .axi_b_id_i     (a_b_id[t]),    .axi_b_valid_i (a_b_valid[t]), .axi_b_ready_o (a_b_ready[t]),
      .axi_ar_id_o    (a_ar_id[t]),   .axi_ar_addr_o (a_ar_addr[t]), .axi_ar_size_o (a_ar_size[t]),
      .axi_ar_valid_o (a_ar_valid[t]), .axi_ar_ready_i (a_ar_ready[t]),
      .axi_r_id_i     (a_r_id[t]),    .axi_r_data_i  (a_r_data[t]),
      .axi_r_valid_i  (a_r_valid[t]), .axi_r_ready_o (a_r_ready[t])
    );
`ifdef MP_GATE_TILE
    end
`endif

    // the tile's AXI slices (D-0039): requests toward the tree, responses back
    mp_pipe_reg #(.DW(TIdW + 32 + 3), .Bypass(!AxiTileCut)) i_aw_cut (
      .clk_i, .rst_ni,
      .in_valid_i  (a_aw_valid[t]), .in_ready_o (a_aw_ready[t]),
      .in_data_i   ({a_aw_id[t], a_aw_addr[t], a_aw_size[t]}),
      .out_valid_o (t_aw_valid[t]), .out_ready_i (t_aw_ready[t]),
      .out_data_o  ({t_aw_id[t], t_aw_addr[t], t_aw_size[t]})
    );
    mp_pipe_reg #(.DW(AxiDW + AxiDW/8), .Bypass(!AxiTileCut)) i_w_cut (
      .clk_i, .rst_ni,
      .in_valid_i  (a_w_valid[t]), .in_ready_o (a_w_ready[t]),
      .in_data_i   ({a_w_data[t], a_w_strb[t]}),
      .out_valid_o (t_w_valid[t]), .out_ready_i (t_w_ready[t]),
      .out_data_o  ({t_w_data[t], t_w_strb[t]})
    );
    mp_pipe_reg #(.DW(TIdW + 32 + 3), .Bypass(!AxiTileCut)) i_ar_cut (
      .clk_i, .rst_ni,
      .in_valid_i  (a_ar_valid[t]), .in_ready_o (a_ar_ready[t]),
      .in_data_i   ({a_ar_id[t], a_ar_addr[t], a_ar_size[t]}),
      .out_valid_o (t_ar_valid[t]), .out_ready_i (t_ar_ready[t]),
      .out_data_o  ({t_ar_id[t], t_ar_addr[t], t_ar_size[t]})
    );
    mp_pipe_reg #(.DW(TIdW), .Bypass(!AxiTileCut)) i_b_cut (
      .clk_i, .rst_ni,
      .in_valid_i  (t_b_valid[t]), .in_ready_o (t_b_ready[t]), .in_data_i (t_b_id[t]),
      .out_valid_o (a_b_valid[t]), .out_ready_i (a_b_ready[t]), .out_data_o (a_b_id[t])
    );
    mp_pipe_reg #(.DW(TIdW + AxiDW), .Bypass(!AxiTileCut)) i_r_cut (
      .clk_i, .rst_ni,
      .in_valid_i  (t_r_valid[t]), .in_ready_o (t_r_ready[t]),
      .in_data_i   ({t_r_id[t], t_r_data[t]}),
      .out_valid_o (a_r_valid[t]), .out_ready_i (a_r_ready[t]),
      .out_data_o  ({a_r_id[t], a_r_data[t]})
    );
  end

  // ------------------------------------------------------ the four crossbars
  for (genvar d = 0; d < NumDirs; d++) begin : g_dir
    // requests leaving the tiles in direction d, switched by target tile
    logic [T-1:0]           q_valid, q_ready, x_valid, x_ready;
    logic [T-1:0][TW-1:0]   q_tgt;
    logic [T-1:0][ReqW-1:0] q_data, x_data;
    // responses leaving the tiles in direction d, switched by source tile
    logic [T-1:0]           p_valid, p_ready, y_valid, y_ready;
    logic [T-1:0][TW-1:0]   p_tgt;
    logic [T-1:0][RspW-1:0] p_data, y_data;
    for (genvar t = 0; t < T; t++) begin : g_t
      assign q_valid[t]        = t_rqo_valid[t][d];
      assign t_rqo_ready[t][d] = q_ready[t];
      assign q_data[t]         = t_rqo_data[t][d];
      assign q_tgt[t]          = t_rqo_data[t][d][ReqW-1 -: TW];
      assign p_valid[t]        = t_rso_valid[t][d];
      assign t_rso_ready[t][d] = p_ready[t];
      assign p_data[t]         = t_rso_data[t][d];
      assign p_tgt[t]          = t_rso_data[t][d][TagW + CW +: TW];   // src_tile
    end
    mp_xbar #(.NI(T), .NO(T), .DW(ReqW)) i_req_xbar (
      .clk_i, .rst_ni,
      .in_valid_i (q_valid), .in_ready_o (q_ready), .in_tgt_i (q_tgt), .in_data_i (q_data),
      .out_valid_o (x_valid), .out_ready_i (x_ready), .out_data_o (x_data), .out_src_o ()
    );
    mp_xbar #(.NI(T), .NO(T), .DW(RspW)) i_rsp_xbar (
      .clk_i, .rst_ni,
      .in_valid_i (p_valid), .in_ready_o (p_ready), .in_tgt_i (p_tgt), .in_data_i (p_data),
      .out_valid_o (y_valid), .out_ready_i (y_ready), .out_data_o (y_data), .out_src_o ()
    );

    if (d == DirL) begin : g_local
      // the local crossbars close the loop inside the group, unregistered
      for (genvar t = 0; t < T; t++) begin : g_t
        assign t_rqi_valid[t][d] = x_valid[t];
        assign x_ready[t]        = t_rqi_ready[t][d];
        assign t_rqi_data[t][d]  = x_data[t];
        assign t_rsi_valid[t][d] = y_valid[t];
        assign y_ready[t]        = t_rsi_ready[t][d];
        assign t_rsi_data[t][d]  = y_data[t];
      end
    end else begin : g_remote
      // the boundary registers, then out of the group; in from the group in
      // direction d straight to the tiles' incoming ports
      for (genvar t = 0; t < T; t++) begin : g_t
        mp_pipe_reg #(.DW(ReqW)) i_req_reg (
          .clk_i, .rst_ni,
          .in_valid_i  (x_valid[t]), .in_ready_o (x_ready[t]), .in_data_i (x_data[t]),
          .out_valid_o (req_out_valid_o[d-1][t]), .out_ready_i (req_out_ready_i[d-1][t]),
          .out_data_o  (req_out_data_o[d-1][t])
        );
        mp_pipe_reg #(.DW(RspW)) i_rsp_reg (
          .clk_i, .rst_ni,
          .in_valid_i  (y_valid[t]), .in_ready_o (y_ready[t]), .in_data_i (y_data[t]),
          .out_valid_o (rsp_out_valid_o[d-1][t]), .out_ready_i (rsp_out_ready_i[d-1][t]),
          .out_data_o  (rsp_out_data_o[d-1][t])
        );
        assign t_rqi_valid[t][d]       = req_in_valid_i[d-1][t];
        assign req_in_ready_o[d-1][t]  = t_rqi_ready[t][d];
        assign t_rqi_data[t][d]        = req_in_data_i[d-1][t];
        assign t_rsi_valid[t][d]       = rsp_in_valid_i[d-1][t];
        assign rsp_in_ready_o[d-1][t]  = t_rsi_ready[t][d];
        assign t_rsi_data[t][d]        = rsp_in_data_i[d-1][t];
      end
    end
  end

  // ------------------------------- the AXI tree's lower level (D-0034)
  // the top node's inputs: the tiles, or the lower nodes behind their caches
  logic [NU-1:0][UIdW-1:0]    u_aw_id, u_ar_id, u_b_id, u_r_id;
  logic [NU-1:0][31:0]        u_aw_addr, u_ar_addr;
  logic [NU-1:0][2:0]         u_aw_size, u_ar_size;
  logic [NU-1:0]              u_aw_valid, u_aw_ready, u_w_valid, u_w_ready, u_b_valid, u_b_ready;
  logic [NU-1:0]              u_ar_valid, u_ar_ready, u_r_valid, u_r_ready;
  logic [NU-1:0][AxiDW-1:0]   u_w_data, u_r_data;
  logic [NU-1:0][AxiDW/8-1:0] u_w_strb;
  localparam int unsigned RocSets = 8192 * 8 / (2 * RocLineBits);   // 8 KiB, 2-way
  if (!TwoLvl) begin : g_one_level
    assign u_aw_id = t_aw_id; assign u_aw_addr = t_aw_addr; assign u_aw_size = t_aw_size;
    assign u_aw_valid = t_aw_valid; assign t_aw_ready = u_aw_ready;
    assign u_w_data = t_w_data; assign u_w_strb = t_w_strb; assign u_w_valid = t_w_valid;
    assign t_w_ready = u_w_ready;
    assign t_b_id = u_b_id; assign t_b_valid = u_b_valid; assign u_b_ready = t_b_ready;
    assign u_ar_id = t_ar_id; assign u_ar_addr = t_ar_addr; assign u_ar_size = t_ar_size;
    assign u_ar_valid = t_ar_valid; assign t_ar_ready = u_ar_ready;
    assign t_r_id = u_r_id; assign t_r_data = u_r_data; assign t_r_valid = u_r_valid;
    assign u_r_ready = t_r_ready;
  end else begin : g_two_level
    localparam int unsigned R = AxiRadix;
    localparam int unsigned VIdW = TIdW + $clog2(R);
    if (RocEnable && RocLineBits > AxiDW)
      $error("mp_group: a lower-level RO cache cannot refill a line wider than the bus");
    for (genvar l = 0; l < NU; l++) begin : g_node
      logic [VIdW-1:0]    v_aw_id, v_ar_id, v_b_id, v_r_id;
      logic [31:0]        v_aw_addr, v_ar_addr;
      logic [2:0]         v_aw_size, v_ar_size;
      logic               v_aw_valid, v_aw_ready, v_w_valid, v_w_ready, v_b_valid, v_b_ready;
      logic               v_ar_valid, v_ar_ready, v_r_valid, v_r_ready;
      logic [AxiDW-1:0]   v_w_data, v_r_data;
      logic [AxiDW/8-1:0] v_w_strb;
      mp_axi_mux #(.NumIn(R), .InIdW(TIdW), .AxiDW(AxiDW)) i_axi_mux (
        .clk_i, .rst_ni,
        .s_aw_id_i (t_aw_id[l*R +: R]), .s_aw_addr_i (t_aw_addr[l*R +: R]),
        .s_aw_size_i (t_aw_size[l*R +: R]), .s_aw_valid_i (t_aw_valid[l*R +: R]),
        .s_aw_ready_o (t_aw_ready[l*R +: R]),
        .s_w_data_i (t_w_data[l*R +: R]), .s_w_strb_i (t_w_strb[l*R +: R]),
        .s_w_valid_i (t_w_valid[l*R +: R]), .s_w_ready_o (t_w_ready[l*R +: R]),
        .s_b_id_o (t_b_id[l*R +: R]), .s_b_valid_o (t_b_valid[l*R +: R]),
        .s_b_ready_i (t_b_ready[l*R +: R]),
        .s_ar_id_i (t_ar_id[l*R +: R]), .s_ar_addr_i (t_ar_addr[l*R +: R]),
        .s_ar_size_i (t_ar_size[l*R +: R]), .s_ar_valid_i (t_ar_valid[l*R +: R]),
        .s_ar_ready_o (t_ar_ready[l*R +: R]),
        .s_r_id_o (t_r_id[l*R +: R]), .s_r_data_o (t_r_data[l*R +: R]),
        .s_r_valid_o (t_r_valid[l*R +: R]), .s_r_ready_i (t_r_ready[l*R +: R]),
        .m_aw_id_o (v_aw_id), .m_aw_addr_o (v_aw_addr), .m_aw_size_o (v_aw_size),
        .m_aw_valid_o (v_aw_valid), .m_aw_ready_i (v_aw_ready),
        .m_w_data_o (v_w_data), .m_w_strb_o (v_w_strb), .m_w_valid_o (v_w_valid),
        .m_w_ready_i (v_w_ready),
        .m_b_id_i (v_b_id), .m_b_valid_i (v_b_valid), .m_b_ready_o (v_b_ready),
        .m_ar_id_o (v_ar_id), .m_ar_addr_o (v_ar_addr), .m_ar_size_o (v_ar_size),
        .m_ar_valid_o (v_ar_valid), .m_ar_ready_i (v_ar_ready),
        .m_r_id_i (v_r_id), .m_r_data_i (v_r_data), .m_r_valid_i (v_r_valid),
        .m_r_ready_o (v_r_ready)
      );
      mp_roc_slot #(.Enable(RocEnable), .SIdW(VIdW), .AxiDW(AxiDW), .NumSets(RocSets),
                    .LineBits(RocLineBits)) i_roc (
        .clk_i, .rst_ni,
        .region_start_i (roc_start_i), .region_end_i (roc_end_i), .flush_i (roc_flush_i),
        .s_aw_id_i (v_aw_id), .s_aw_addr_i (v_aw_addr), .s_aw_size_i (v_aw_size),
        .s_aw_valid_i (v_aw_valid), .s_aw_ready_o (v_aw_ready),
        .s_w_data_i (v_w_data), .s_w_strb_i (v_w_strb), .s_w_valid_i (v_w_valid),
        .s_w_ready_o (v_w_ready),
        .s_b_id_o (v_b_id), .s_b_valid_o (v_b_valid), .s_b_ready_i (v_b_ready),
        .s_ar_id_i (v_ar_id), .s_ar_addr_i (v_ar_addr), .s_ar_size_i (v_ar_size),
        .s_ar_valid_i (v_ar_valid), .s_ar_ready_o (v_ar_ready),
        .s_r_id_o (v_r_id), .s_r_data_o (v_r_data), .s_r_valid_o (v_r_valid),
        .s_r_ready_i (v_r_ready),
        .m_aw_id_o (u_aw_id[l]), .m_aw_addr_o (u_aw_addr[l]), .m_aw_size_o (u_aw_size[l]),
        .m_aw_valid_o (u_aw_valid[l]), .m_aw_ready_i (u_aw_ready[l]),
        .m_w_data_o (u_w_data[l]), .m_w_strb_o (u_w_strb[l]), .m_w_valid_o (u_w_valid[l]),
        .m_w_ready_i (u_w_ready[l]),
        .m_b_id_i (u_b_id[l]), .m_b_valid_i (u_b_valid[l]), .m_b_ready_o (u_b_ready[l]),
        .m_ar_id_o (u_ar_id[l]), .m_ar_addr_o (u_ar_addr[l]), .m_ar_size_o (u_ar_size[l]),
        .m_ar_len_o (), .m_ar_valid_o (u_ar_valid[l]), .m_ar_ready_i (u_ar_ready[l]),
        .m_r_id_i (u_r_id[l]), .m_r_data_i (u_r_data[l]), .m_r_last_i (1'b1),
        .m_r_valid_i (u_r_valid[l]), .m_r_ready_o (u_r_ready[l])
      );
    end
  end

  // -------------------------------------------- the AXI tree's group node
  logic [NIdW-1:0]   n_aw_id, n_ar_id, n_b_id, n_r_id;
  logic [31:0]       n_aw_addr, n_ar_addr;
  logic [2:0]        n_aw_size, n_ar_size;
  logic              n_aw_valid, n_aw_ready, n_w_valid, n_w_ready, n_b_valid, n_b_ready;
  logic              n_ar_valid, n_ar_ready, n_r_valid, n_r_ready;
  logic [AxiDW-1:0]  n_w_data, n_r_data;
  logic [AxiDW/8-1:0] n_w_strb;

  mp_axi_mux #(.NumIn(NU), .InIdW(UIdW), .AxiDW(AxiDW)) i_axi_mux (
    .clk_i, .rst_ni,
    .s_aw_id_i (u_aw_id), .s_aw_addr_i (u_aw_addr), .s_aw_size_i (u_aw_size),
    .s_aw_valid_i (u_aw_valid), .s_aw_ready_o (u_aw_ready),
    .s_w_data_i (u_w_data), .s_w_strb_i (u_w_strb), .s_w_valid_i (u_w_valid), .s_w_ready_o (u_w_ready),
    .s_b_id_o (u_b_id), .s_b_valid_o (u_b_valid), .s_b_ready_i (u_b_ready),
    .s_ar_id_i (u_ar_id), .s_ar_addr_i (u_ar_addr), .s_ar_size_i (u_ar_size),
    .s_ar_valid_i (u_ar_valid), .s_ar_ready_o (u_ar_ready),
    .s_r_id_o (u_r_id), .s_r_data_o (u_r_data), .s_r_valid_o (u_r_valid), .s_r_ready_i (u_r_ready),
    .m_aw_id_o (n_aw_id), .m_aw_addr_o (n_aw_addr), .m_aw_size_o (n_aw_size),
    .m_aw_valid_o (n_aw_valid), .m_aw_ready_i (n_aw_ready),
    .m_w_data_o (n_w_data), .m_w_strb_o (n_w_strb), .m_w_valid_o (n_w_valid),
    .m_w_ready_i (n_w_ready),
    .m_b_id_i (n_b_id), .m_b_valid_i (n_b_valid), .m_b_ready_o (n_b_ready),
    .m_ar_id_o (n_ar_id), .m_ar_addr_o (n_ar_addr), .m_ar_size_o (n_ar_size),
    .m_ar_valid_o (n_ar_valid), .m_ar_ready_i (n_ar_ready),
    .m_r_id_i (n_r_id), .m_r_data_i (n_r_data), .m_r_valid_i (n_r_valid),
    .m_r_ready_o (n_r_ready)
  );

  // the outer node's inputs: 0 the RO cache, 1.. the DMA backends
  localparam int unsigned NO = 1 + NBE;          // the outer node's inputs: RO cache, backends
  logic [NO-1:0][RIdW-1:0]    o_aw_id, o_ar_id, o_b_id, o_r_id;
  logic [NO-1:0][31:0]        o_aw_addr, o_ar_addr;
  logic [NO-1:0][7:0]         o_aw_len, o_ar_len;
  logic [NO-1:0][2:0]         o_aw_size, o_ar_size;
  logic [NO-1:0]              o_aw_valid, o_aw_ready, o_w_valid, o_w_ready, o_w_last;
  logic [NO-1:0]              o_b_valid, o_b_ready, o_ar_valid, o_ar_ready;
  logic [NO-1:0]              o_r_valid, o_r_ready, o_r_last;
  logic [NO-1:0][AxiDW-1:0]   o_w_data, o_r_data;
  logic [NO-1:0][AxiDW/8-1:0] o_w_strb;


  if (NBE == 0 || T % NBE != 0) begin : g_bad_nbe
    $error("mp_group: NumDmaBackends %0d does not divide %0d tiles", NumDmaBackends, T);
  end

  // ------------------------------------------- the read-only cache (ROC-CACHE-001)
  mp_roc_slot #(.Enable(RocEnable), .SIdW(NIdW), .AxiDW(AxiDW), .NumSets(RocSets),
                .LineBits(RocLineBits)) i_roc (
    .clk_i, .rst_ni,
    .region_start_i (roc_start_i), .region_end_i (roc_end_i), .flush_i (roc_flush_i),
    .s_aw_id_i (n_aw_id), .s_aw_addr_i (n_aw_addr), .s_aw_size_i (n_aw_size),
    .s_aw_valid_i (n_aw_valid), .s_aw_ready_o (n_aw_ready),
    .s_w_data_i (n_w_data), .s_w_strb_i (n_w_strb), .s_w_valid_i (n_w_valid), .s_w_ready_o (n_w_ready),
    .s_b_id_o (n_b_id), .s_b_valid_o (n_b_valid), .s_b_ready_i (n_b_ready),
    .s_ar_id_i (n_ar_id), .s_ar_addr_i (n_ar_addr), .s_ar_size_i (n_ar_size),
    .s_ar_valid_i (n_ar_valid), .s_ar_ready_o (n_ar_ready),
    .s_r_id_o (n_r_id), .s_r_data_o (n_r_data), .s_r_valid_o (n_r_valid), .s_r_ready_i (n_r_ready),
    .m_aw_id_o (o_aw_id[0]), .m_aw_addr_o (o_aw_addr[0]), .m_aw_size_o (o_aw_size[0]),
    .m_aw_valid_o (o_aw_valid[0]), .m_aw_ready_i (o_aw_ready[0]),
    .m_w_data_o (o_w_data[0]), .m_w_strb_o (o_w_strb[0]), .m_w_valid_o (o_w_valid[0]),
    .m_w_ready_i (o_w_ready[0]),
    .m_b_id_i (o_b_id[0]), .m_b_valid_i (o_b_valid[0]), .m_b_ready_o (o_b_ready[0]),
    .m_ar_id_o (o_ar_id[0]), .m_ar_addr_o (o_ar_addr[0]), .m_ar_size_o (o_ar_size[0]),
    .m_ar_len_o (o_ar_len[0]), .m_ar_valid_o (o_ar_valid[0]), .m_ar_ready_i (o_ar_ready[0]),
    .m_r_id_i (o_r_id[0]), .m_r_data_i (o_r_data[0]), .m_r_last_i (o_r_last[0]),
    .m_r_valid_i (o_r_valid[0]), .m_r_ready_o (o_r_ready[0])
  );
  assign o_aw_len[0] = '0;  assign o_w_last[0] = 1'b1;

  // --------------------------------------------- the DMA: distributor, backends
  logic [NBE-1:0]             be_valid, be_ready, be_done;
  logic [NBE-1:0][DReqW-1:0]  be_req;
  mp_dma_dist #(.NumChild(NBE), .RPC(TPB), .RowW(RowW), .RunW(RunW)) i_dist (
    .clk_i, .rst_ni,
    .base_i      ((RunW+1)'(group_id_i) * (RunW+1)'(T)),
    .req_valid_i (dma_req_valid_i), .req_ready_o (dma_req_ready_o), .req_i (dma_req_i),
    .done_o      (dma_done_o),
    .c_valid_o   (be_valid), .c_ready_i (be_ready), .c_req_o (be_req), .c_done_i (be_done)
  );
  for (genvar b = 0; b < NBE; b++) begin : g_be
    localparam int unsigned O = 1 + b;
    mp_dma_be #(.TPB(TPB), .NumBanks(NumBanksPerTile), .RowW(RowW), .RunW(RunW), .TW(TW),
                .BW(BW), .MetaW(MetaW), .AxiDW(AxiDW)) i_be (
      .clk_i, .rst_ni,
      .base_i        ((RunW+1)'(group_id_i) * (RunW+1)'(T) + (RunW+1)'(b * TPB)),
      .req_valid_i   (be_valid[b]), .req_ready_o (be_ready[b]), .req_i (be_req[b]),
      .done_o        (be_done[b]),
      .t_req_valid_o (td_req_valid[b*TPB +: TPB]), .t_req_ready_i (td_req_ready[b*TPB +: TPB]),
      .t_req_data_o  (td_req_data [b*TPB +: TPB]),
      .t_rsp_valid_i (td_rsp_valid[b*TPB +: TPB]), .t_rsp_ready_o (td_rsp_ready[b*TPB +: TPB]),
      .t_rsp_data_i  (td_rsp_data [b*TPB +: TPB]),
      .aw_addr_o (o_aw_addr[O]), .aw_len_o (o_aw_len[O]), .aw_valid_o (o_aw_valid[O]),
      .aw_ready_i (o_aw_ready[O]),
      .w_data_o (o_w_data[O]), .w_last_o (o_w_last[O]), .w_valid_o (o_w_valid[O]),
      .w_ready_i (o_w_ready[O]),
      .b_valid_i (o_b_valid[O]), .b_ready_o (o_b_ready[O]),
      .ar_addr_o (o_ar_addr[O]), .ar_len_o (o_ar_len[O]), .ar_valid_o (o_ar_valid[O]),
      .ar_ready_i (o_ar_ready[O]),
      .r_data_i (o_r_data[O]), .r_valid_i (o_r_valid[O]), .r_ready_o (o_r_ready[O])
    );
    assign o_aw_id[O] = '0; assign o_ar_id[O] = '0;
    assign o_aw_size[O] = 3'($clog2(AxiDW / 8)); assign o_ar_size[O] = 3'($clog2(AxiDW / 8));
    assign o_w_strb[O] = '1;
  end

  // ------------------------------------------ the outer node: the group's port
  mp_axi_bmux #(.NumIn(NO), .InIdW(RIdW), .AxiDW(AxiDW)) i_axi_outer (
    .clk_i, .rst_ni,
    .s_aw_id_i (o_aw_id), .s_aw_addr_i (o_aw_addr), .s_aw_len_i (o_aw_len), .s_aw_size_i (o_aw_size),
    .s_aw_valid_i (o_aw_valid), .s_aw_ready_o (o_aw_ready),
    .s_w_data_i (o_w_data), .s_w_strb_i (o_w_strb), .s_w_last_i (o_w_last),
    .s_w_valid_i (o_w_valid), .s_w_ready_o (o_w_ready),
    .s_b_id_o (o_b_id), .s_b_valid_o (o_b_valid), .s_b_ready_i (o_b_ready),
    .s_ar_id_i (o_ar_id), .s_ar_addr_i (o_ar_addr), .s_ar_len_i (o_ar_len), .s_ar_size_i (o_ar_size),
    .s_ar_valid_i (o_ar_valid), .s_ar_ready_o (o_ar_ready),
    .s_r_id_o (o_r_id), .s_r_data_o (o_r_data), .s_r_last_o (o_r_last),
    .s_r_valid_o (o_r_valid), .s_r_ready_i (o_r_ready),
    .m_aw_id_o (axi_aw_id_o), .m_aw_addr_o (axi_aw_addr_o), .m_aw_len_o (axi_aw_len_o),
    .m_aw_size_o (axi_aw_size_o), .m_aw_valid_o (axi_aw_valid_o), .m_aw_ready_i (axi_aw_ready_i),
    .m_w_data_o (axi_w_data_o), .m_w_strb_o (axi_w_strb_o), .m_w_last_o (axi_w_last_o),
    .m_w_valid_o (axi_w_valid_o), .m_w_ready_i (axi_w_ready_i),
    .m_b_id_i (axi_b_id_i), .m_b_valid_i (axi_b_valid_i), .m_b_ready_o (axi_b_ready_o),
    .m_ar_id_o (axi_ar_id_o), .m_ar_addr_o (axi_ar_addr_o), .m_ar_len_o (axi_ar_len_o),
    .m_ar_size_o (axi_ar_size_o), .m_ar_valid_o (axi_ar_valid_o), .m_ar_ready_i (axi_ar_ready_i),
    .m_r_id_i (axi_r_id_i), .m_r_data_i (axi_r_data_i), .m_r_last_i (axi_r_last_i),
    .m_r_valid_i (axi_r_valid_i), .m_r_ready_o (axi_r_ready_o)
  );
endmodule

// An N:1 AXI multiplexer for single-beat transactions: round-robin on AR and
// on AW, W locked to the AW winner until it passes, the master index prepended
// to the ID so responses route back. One node of the AXI tree (AXI-TREE-001).
module mp_axi_mux #(
  parameter int unsigned NumIn = 16,
  parameter int unsigned InIdW = 6,
  parameter int unsigned AxiDW = 512,
  localparam int unsigned SW   = (NumIn > 1) ? $clog2(NumIn) : 0,
  localparam int unsigned SIW  = (NumIn > 1) ? $clog2(NumIn) : 1,
  localparam int unsigned OutIdW = InIdW + SW
) (
  input  logic                           clk_i,
  input  logic                           rst_ni,
  input  logic [NumIn-1:0][InIdW-1:0]    s_aw_id_i,
  input  logic [NumIn-1:0][31:0]         s_aw_addr_i,
  input  logic [NumIn-1:0][2:0]          s_aw_size_i,
  input  logic [NumIn-1:0]               s_aw_valid_i,
  output logic [NumIn-1:0]               s_aw_ready_o,
  input  logic [NumIn-1:0][AxiDW-1:0]    s_w_data_i,
  input  logic [NumIn-1:0][AxiDW/8-1:0]  s_w_strb_i,
  input  logic [NumIn-1:0]               s_w_valid_i,
  output logic [NumIn-1:0]               s_w_ready_o,
  output logic [NumIn-1:0][InIdW-1:0]    s_b_id_o,
  output logic [NumIn-1:0]               s_b_valid_o,
  input  logic [NumIn-1:0]               s_b_ready_i,
  input  logic [NumIn-1:0][InIdW-1:0]    s_ar_id_i,
  input  logic [NumIn-1:0][31:0]         s_ar_addr_i,
  input  logic [NumIn-1:0][2:0]          s_ar_size_i,
  input  logic [NumIn-1:0]               s_ar_valid_i,
  output logic [NumIn-1:0]               s_ar_ready_o,
  output logic [NumIn-1:0][InIdW-1:0]    s_r_id_o,
  output logic [NumIn-1:0][AxiDW-1:0]    s_r_data_o,
  output logic [NumIn-1:0]               s_r_valid_o,
  input  logic [NumIn-1:0]               s_r_ready_i,
  output logic [OutIdW-1:0]              m_aw_id_o,
  output logic [31:0]                    m_aw_addr_o,
  output logic [2:0]                     m_aw_size_o,
  output logic                           m_aw_valid_o,
  input  logic                           m_aw_ready_i,
  output logic [AxiDW-1:0]               m_w_data_o,
  output logic [AxiDW/8-1:0]             m_w_strb_o,
  output logic                           m_w_valid_o,
  input  logic                           m_w_ready_i,
  input  logic [OutIdW-1:0]              m_b_id_i,
  input  logic                           m_b_valid_i,
  output logic                           m_b_ready_o,
  output logic [OutIdW-1:0]              m_ar_id_o,
  output logic [31:0]                    m_ar_addr_o,
  output logic [2:0]                     m_ar_size_o,
  output logic                           m_ar_valid_o,
  input  logic                           m_ar_ready_i,
  input  logic [OutIdW-1:0]              m_r_id_i,
  input  logic [AxiDW-1:0]               m_r_data_i,
  input  logic                           m_r_valid_i,
  output logic                           m_r_ready_o
);
  if (NumIn == 1) begin : g_pass
    assign m_aw_id_o = s_aw_id_i[0];  assign m_aw_addr_o = s_aw_addr_i[0];
    assign m_aw_size_o = s_aw_size_i[0]; assign m_aw_valid_o = s_aw_valid_i[0];
    assign s_aw_ready_o[0] = m_aw_ready_i;
    assign m_w_data_o = s_w_data_i[0]; assign m_w_strb_o = s_w_strb_i[0];
    assign m_w_valid_o = s_w_valid_i[0]; assign s_w_ready_o[0] = m_w_ready_i;
    assign s_b_id_o[0] = m_b_id_i; assign s_b_valid_o[0] = m_b_valid_i; assign m_b_ready_o = s_b_ready_i[0];
    assign m_ar_id_o = s_ar_id_i[0]; assign m_ar_addr_o = s_ar_addr_i[0];
    assign m_ar_size_o = s_ar_size_i[0]; assign m_ar_valid_o = s_ar_valid_i[0];
    assign s_ar_ready_o[0] = m_ar_ready_i;
    assign s_r_id_o[0] = m_r_id_i; assign s_r_data_o[0] = m_r_data_i;
    assign s_r_valid_o[0] = m_r_valid_i; assign m_r_ready_o = s_r_ready_i[0];
  end else begin : g_mux
    // AR
    logic [NumIn-1:0] ar_gnt;
    logic [SIW-1:0]   ar_idx;
    logic             ar_any;
    mp_rr_arb #(.N(NumIn)) i_ar_arb (
      .clk_i, .rst_ni, .req_i (s_ar_valid_i), .advance_i (m_ar_ready_i),
      .gnt_o (ar_gnt), .idx_o (ar_idx), .valid_o (ar_any)
    );
    assign m_ar_valid_o = ar_any;
    assign m_ar_id_o    = {ar_idx, s_ar_id_i[ar_idx]};
    assign m_ar_addr_o  = s_ar_addr_i[ar_idx];
    assign m_ar_size_o  = s_ar_size_i[ar_idx];
    assign s_ar_ready_o = m_ar_ready_i ? ar_gnt : '0;

    // AW and W: one master's pair at a time. Whichever half passes first,
    // the other is owed by the same master, and nothing else is forwarded
    // until it passes.
    logic             lock_q, lock_aw_q;     // lock_aw_q: the AW is owed, else the W
    logic [SIW-1:0]   lock_idx_q;
    logic [NumIn-1:0] aw_gnt;
    logic [SIW-1:0]   aw_idx, w_idx;
    logic             aw_any, aw_fire, w_fire;
    mp_rr_arb #(.N(NumIn)) i_aw_arb (
      .clk_i, .rst_ni, .req_i (lock_q ? '0 : s_aw_valid_i),
      .advance_i (aw_fire), .gnt_o (aw_gnt), .idx_o (aw_idx), .valid_o (aw_any)
    );
    assign w_idx        = lock_q ? lock_idx_q : aw_idx;
    assign m_aw_valid_o = lock_q ? (lock_aw_q && s_aw_valid_i[lock_idx_q]) : aw_any;
    assign m_aw_id_o    = {w_idx, s_aw_id_i[w_idx]};
    assign m_aw_addr_o  = s_aw_addr_i[w_idx];
    assign m_aw_size_o  = s_aw_size_i[w_idx];
    assign m_w_valid_o  = lock_q ? (!lock_aw_q && s_w_valid_i[lock_idx_q])
                                 : (aw_any && s_w_valid_i[aw_idx]);
    assign m_w_data_o   = s_w_data_i[w_idx];
    assign m_w_strb_o   = s_w_strb_i[w_idx];
    assign aw_fire      = m_aw_valid_o && m_aw_ready_i;
    assign w_fire       = m_w_valid_o && m_w_ready_i;
    always_comb begin
      s_aw_ready_o = '0;
      s_w_ready_o  = '0;
      if (m_aw_valid_o) s_aw_ready_o[w_idx] = m_aw_ready_i;
      if (m_w_valid_o)  s_w_ready_o[w_idx]  = m_w_ready_i;
    end
    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni) begin
        lock_q     <= 1'b0;
        lock_aw_q  <= 1'b0;
        lock_idx_q <= '0;
      end else if (lock_q) begin
        if (lock_aw_q ? aw_fire : w_fire) lock_q <= 1'b0;
      end else if (aw_fire != w_fire) begin
        lock_q     <= 1'b1;
        lock_aw_q  <= w_fire;            // the W went first: its AW is owed
        lock_idx_q <= aw_idx;
      end
    end

    // responses by the ID's top bits
    logic [SIW-1:0] b_idx, r_idx;
    assign b_idx = m_b_id_i[OutIdW-1 -: SW];
    assign r_idx = m_r_id_i[OutIdW-1 -: SW];
    for (genvar i = 0; i < NumIn; i++) begin : g_rsp
      assign s_b_id_o[i]    = m_b_id_i[InIdW-1:0];
      assign s_b_valid_o[i] = m_b_valid_i && b_idx == SIW'(i);
      assign s_r_id_o[i]    = m_r_id_i[InIdW-1:0];
      assign s_r_data_o[i]  = m_r_data_i;
      assign s_r_valid_o[i] = m_r_valid_i && r_idx == SIW'(i);
    end
    assign m_b_ready_o = s_b_ready_i[b_idx];
    assign m_r_ready_o = s_r_ready_i[r_idx];
  end
endmodule
