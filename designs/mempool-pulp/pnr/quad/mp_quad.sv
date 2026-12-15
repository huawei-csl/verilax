// A quad: four of the group's tiles and their share of its interconnect, the
// physical level D-0013 adds between the tile and the group. It is not a level
// of the architecture: mp_group_q.sv assembles four of these into a group that
// behaves cycle for cycle as mp_group (hw/rtl/mp_group.sv), and
// tests/test_quad_equiv.py holds the two together.
//
// Quad q holds tiles 4q .. 4q+3 (tile k of the quad is the group's tile 4q+k)
// and, in each of the group's eight crossbars (four directions, request and
// response), the outputs that belong to those tiles: their round-robin
// arbiters over all sixteen sources, their 16:1 multiplexers and, in the three
// remote directions, their boundary registers. The arbiters see the sixteen
// sources in the group's own order, so they are mp_xbar's arbiters (ICN-ARB-001)
// over the same requests. Each quad grants a source only towards its own
// targets; a source's ready is the OR of its own quad's and the three other
// quads' grants, as mp_xbar's is the OR over all sixteen outputs.
//
// The other quads are named by distance, not by index: neighbour j (1..3) is
// quad q ^ j, so j = 1 is the quad beside it, 2 the quad across the central
// channel, 3 the one diagonally opposite. With the four quads placed R0, MY, MX
// and R180 (pnr/group), every quad sees its neighbours on the same edges of
// its own frame, and one abstract serves all four. quad_id_i and group_id_i
// are ports for the same reason as the tile's tile_id_i.
//
// The quad's DMA backend is the group's backend q: the design point's four
// backends of four contiguous tiles (PRM-DMABE-001) are exactly the quads.
module mp_quad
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
  localparam int unsigned K     = 4,                      // tiles in a quad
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
  localparam int unsigned NT    = T * NumGroups,
  localparam int unsigned RunW  = (NT > 1) ? $clog2(NT) : 1,
  localparam int unsigned DReqW = mp_dma_pkg::dma_req_w(RowW, RunW),
  localparam int unsigned NC    = NumCoresPerTile * K
) (
  input  logic                                    clk_i,
  input  logic                                    rst_ni,
  input  logic [GW-1:0]                           group_id_i,
  input  logic [1:0]                              quad_id_i,
  input  logic [NC-1:0]                           wake_i,
  output logic [NC-1:0]                           sleeping_o,
  output logic [NC-1:0]                           illegal_o,
  // the crossbars between the quads, [direction][neighbour j-1][tile k]:
  // this quad's tiles' requests and responses towards quad q^j ...
  output logic [NumDirs-1:0][2:0][K-1:0]           xq_out_valid_o,
  output logic [NumDirs-1:0][2:0][K-1:0][ReqW-1:0] xq_out_data_o,
  input  logic [NumDirs-1:0][2:0][K-1:0]           xq_out_gnt_i,    // quad q^j took it
  output logic [NumDirs-1:0][2:0][K-1:0]           xp_out_valid_o,
  output logic [NumDirs-1:0][2:0][K-1:0][RspW-1:0] xp_out_data_o,
  input  logic [NumDirs-1:0][2:0][K-1:0]           xp_out_gnt_i,
  // ... and quad q^j's tiles' requests and responses, granted here
  input  logic [NumDirs-1:0][2:0][K-1:0]           xq_in_valid_i,
  input  logic [NumDirs-1:0][2:0][K-1:0][ReqW-1:0] xq_in_data_i,
  output logic [NumDirs-1:0][2:0][K-1:0]           xq_in_gnt_o,
  input  logic [NumDirs-1:0][2:0][K-1:0]           xp_in_valid_i,
  input  logic [NumDirs-1:0][2:0][K-1:0][RspW-1:0] xp_in_data_i,
  output logic [NumDirs-1:0][2:0][K-1:0]           xp_in_gnt_o,
  // the group's boundary towards the groups east, north and northeast, for
  // this quad's tiles: index d-1 for direction d, as mp_group's ports
  output logic [2:0][K-1:0]                       req_out_valid_o,
  input  logic [2:0][K-1:0]                       req_out_ready_i,
  output logic [2:0][K-1:0][ReqW-1:0]             req_out_data_o,
  input  logic [2:0][K-1:0]                       req_in_valid_i,
  output logic [2:0][K-1:0]                       req_in_ready_o,
  input  logic [2:0][K-1:0][ReqW-1:0]             req_in_data_i,
  output logic [2:0][K-1:0]                       rsp_out_valid_o,
  input  logic [2:0][K-1:0]                       rsp_out_ready_i,
  output logic [2:0][K-1:0][RspW-1:0]             rsp_out_data_o,
  input  logic [2:0][K-1:0]                       rsp_in_valid_i,
  output logic [2:0][K-1:0]                       rsp_in_ready_o,
  input  logic [2:0][K-1:0][RspW-1:0]             rsp_in_data_i,
  // the tiles' AXI ports, to the group's AXI node (mp_axi_mux), split as
  // mp_axi_mux_core says: the valids go out and the readies come in per tile;
  // the request payload goes out as one bus, the tile the node's arbiters
  // chose (aw_sel_i, ar_sel_i) if it is in this quad and zero if not, and the
  // response payload comes in once for the four tiles, as the node broadcasts it
  output logic [K-1:0]                            aw_valid_o,
  input  logic [K-1:0]                            aw_ready_i,
  input  logic [TW-1:0]                           aw_sel_i,
  output logic [TIdW-1:0]                         aw_id_o,
  output logic [31:0]                             aw_addr_o,
  output logic [2:0]                              aw_size_o,
  output logic [K-1:0]                            w_valid_o,
  input  logic [K-1:0]                            w_ready_i,
  output logic [AxiDW-1:0]                        w_data_o,
  output logic [AxiDW/8-1:0]                      w_strb_o,
  input  logic [K-1:0]                            b_valid_i,
  input  logic [TIdW-1:0]                         b_id_i,
  output logic [K-1:0]                            b_ready_o,
  output logic [K-1:0]                            ar_valid_o,
  input  logic [K-1:0]                            ar_ready_i,
  input  logic [TW-1:0]                           ar_sel_i,
  output logic [TIdW-1:0]                         ar_id_o,
  output logic [31:0]                             ar_addr_o,
  output logic [2:0]                              ar_size_o,
  input  logic [K-1:0]                            r_valid_i,
  input  logic [TIdW-1:0]                         r_id_i,
  input  logic [AxiDW-1:0]                        r_data_i,
  output logic [K-1:0]                            r_ready_o,
  // the DMA backend: its part of each line from the group's distributor ...
  input  logic                                    be_valid_i,
  output logic                                    be_ready_o,
  input  logic [DReqW-1:0]                        be_req_i,
  output logic                                    be_done_o,
  // ... and its AXI master, to the group's outer node
  output logic [31:0]                             be_aw_addr_o,
  output logic [7:0]                              be_aw_len_o,
  output logic                                    be_aw_valid_o,
  input  logic                                    be_aw_ready_i,
  output logic [AxiDW-1:0]                        be_w_data_o,
  output logic [AxiDW/8-1:0]                      be_w_strb_o,
  output logic                                    be_w_last_o,
  output logic                                    be_w_valid_o,
  input  logic                                    be_w_ready_i,
  input  logic                                    be_b_valid_i,
  output logic                                    be_b_ready_o,
  output logic [31:0]                             be_ar_addr_o,
  output logic [7:0]                              be_ar_len_o,
  output logic                                    be_ar_valid_o,
  input  logic                                    be_ar_ready_i,
  input  logic [AxiDW-1:0]                        be_r_data_i,
  input  logic                                    be_r_valid_i,
  output logic                                    be_r_ready_o
);
  if (T != 4 * K) begin : g_bad_t
    $error("mp_quad: a group of %0d tiles is not four quads of %0d", T, K);
  end

  // the tiles' remote ports, [tile][direction], as in mp_group
  logic [K-1:0][NumDirs-1:0]           t_rqo_valid, t_rqo_ready, t_rqi_valid, t_rqi_ready;
  logic [K-1:0][NumDirs-1:0]           t_rso_valid, t_rso_ready, t_rsi_valid, t_rsi_ready;
  logic [K-1:0][NumDirs-1:0][ReqW-1:0] t_rqo_data, t_rqi_data;
  logic [K-1:0][NumDirs-1:0][RspW-1:0] t_rso_data, t_rsi_data;

  logic [K-1:0]            td_req_valid, td_req_ready, td_rsp_valid, td_rsp_ready;
  logic [K-1:0][ReqW-1:0]  td_req_data;
  logic [K-1:0][RspW-1:0]  td_rsp_data;

  // the tiles' AXI request payloads, and the one the node chose, if it is here
  logic [K-1:0][TIdW-1:0]    t_aw_id, t_ar_id;
  logic [K-1:0][31:0]        t_aw_addr, t_ar_addr;
  logic [K-1:0][2:0]         t_aw_size, t_ar_size;
  logic [K-1:0][AxiDW-1:0]   t_w_data;
  logic [K-1:0][AxiDW/8-1:0] t_w_strb;
  logic aw_here, ar_here;
  assign aw_here   = aw_sel_i[TW-1 -: 2] == quad_id_i;
  assign ar_here   = ar_sel_i[TW-1 -: 2] == quad_id_i;
  assign aw_id_o   = aw_here ? t_aw_id  [aw_sel_i[1:0]] : '0;
  assign aw_addr_o = aw_here ? t_aw_addr[aw_sel_i[1:0]] : '0;
  assign aw_size_o = aw_here ? t_aw_size[aw_sel_i[1:0]] : '0;
  assign w_data_o  = aw_here ? t_w_data [aw_sel_i[1:0]] : '0;
  assign w_strb_o  = aw_here ? t_w_strb [aw_sel_i[1:0]] : '0;
  assign ar_id_o   = ar_here ? t_ar_id  [ar_sel_i[1:0]] : '0;
  assign ar_addr_o = ar_here ? t_ar_addr[ar_sel_i[1:0]] : '0;
  assign ar_size_o = ar_here ? t_ar_size[ar_sel_i[1:0]] : '0;

  for (genvar k = 0; k < K; k++) begin : g_tile
    mp_tile #(
      .NumCoresPerTile (NumCoresPerTile), .NumBanksPerTile (NumBanksPerTile),
      .NumTilesPerGroup(NumTilesPerGroup), .NumGroups      (NumGroups),
      .BankWords       (BankWords),        .SeqBits        (SeqBits),
      .NumOutstanding  (NumOutstanding),   .AxiDW          (AxiDW),
      .BootAddr        (BootAddr)
    ) i_tile (
      .clk_i, .rst_ni,
      .group_id_i      (group_id_i),
      .tile_id_i       ({quad_id_i, 2'(k)}),
      .wake_i          (wake_i    [k*NumCoresPerTile +: NumCoresPerTile]),
      .sleeping_o      (sleeping_o[k*NumCoresPerTile +: NumCoresPerTile]),
      .illegal_o       (illegal_o [k*NumCoresPerTile +: NumCoresPerTile]),
      .req_out_valid_o (t_rqo_valid[k]), .req_out_ready_i (t_rqo_ready[k]), .req_out_data_o (t_rqo_data[k]),
      .req_in_valid_i  (t_rqi_valid[k]), .req_in_ready_o  (t_rqi_ready[k]), .req_in_data_i  (t_rqi_data[k]),
      .rsp_out_valid_o (t_rso_valid[k]), .rsp_out_ready_i (t_rso_ready[k]), .rsp_out_data_o (t_rso_data[k]),
      .rsp_in_valid_i  (t_rsi_valid[k]), .rsp_in_ready_o  (t_rsi_ready[k]), .rsp_in_data_i  (t_rsi_data[k]),
      .dma_req_valid_i (td_req_valid[k]), .dma_req_ready_o (td_req_ready[k]),
      .dma_req_data_i  (td_req_data[k]),
      .dma_rsp_valid_o (td_rsp_valid[k]), .dma_rsp_ready_i (td_rsp_ready[k]),
      .dma_rsp_data_o  (td_rsp_data[k]),
      .axi_aw_id_o    (t_aw_id[k]),      .axi_aw_addr_o (t_aw_addr[k]),   .axi_aw_size_o (t_aw_size[k]),
      .axi_aw_valid_o (aw_valid_o[k]),   .axi_aw_ready_i (aw_ready_i[k]),
      .axi_w_data_o   (t_w_data[k]),     .axi_w_strb_o  (t_w_strb[k]),
      .axi_w_valid_o  (w_valid_o[k]),    .axi_w_ready_i (w_ready_i[k]),
      .axi_b_id_i     (b_id_i),          .axi_b_valid_i (b_valid_i[k]),   .axi_b_ready_o (b_ready_o[k]),
      .axi_ar_id_o    (t_ar_id[k]),      .axi_ar_addr_o (t_ar_addr[k]),   .axi_ar_size_o (t_ar_size[k]),
      .axi_ar_valid_o (ar_valid_o[k]),   .axi_ar_ready_i (ar_ready_i[k]),
      .axi_r_id_i     (r_id_i),          .axi_r_data_i  (r_data_i),
      .axi_r_valid_i  (r_valid_i[k]),    .axi_r_ready_o (r_ready_o[k])
    );
  end

  // ------------------------------------- this quad's share of the crossbars
  for (genvar d = 0; d < NumDirs; d++) begin : g_dir
    // the sixteen sources in the group's order: source s is tile s%4 of quad
    // s/4, which is this quad (j = 0) or its neighbour j = (s/4) ^ quad_id_i
    logic [T-1:0]           q_valid, q_ready, p_valid, p_ready;
    logic [T-1:0][TW-1:0]   q_tgt, p_tgt;
    logic [T-1:0][ReqW-1:0] q_data;
    logic [T-1:0][RspW-1:0] p_data;
    // this quad's outputs: the requests to, and responses for, its own tiles
    logic [K-1:0]           x_valid, x_ready, y_valid, y_ready;
    logic [K-1:0][ReqW-1:0] x_data;
    logic [K-1:0][RspW-1:0] y_data;

    for (genvar s = 0; s < T; s++) begin : g_src
      localparam int unsigned SQ = s / K, SK = s % K;
      logic [1:0] j;
      assign j = 2'(SQ) ^ quad_id_i;
      always_comb begin
        if (j == 2'd0) begin
          q_valid[s] = t_rqo_valid[SK][d];  q_data[s] = t_rqo_data[SK][d];
          p_valid[s] = t_rso_valid[SK][d];  p_data[s] = t_rso_data[SK][d];
        end else begin
          q_valid[s] = xq_in_valid_i[d][j-1][SK];  q_data[s] = xq_in_data_i[d][j-1][SK];
          p_valid[s] = xp_in_valid_i[d][j-1][SK];  p_data[s] = xp_in_data_i[d][j-1][SK];
        end
      end
      assign q_tgt[s] = q_data[s][ReqW-1 -: TW];
      assign p_tgt[s] = p_data[s][TagW + CW +: TW];   // src_tile
    end

    // the readies: this quad's grants of a neighbour's source go back to it;
    // its own tiles' readies OR its grants with the three neighbours'
    for (genvar jj = 1; jj < 4; jj++) begin : g_nbr
      for (genvar k = 0; k < K; k++) begin : g_k
        logic [1:0] sq;
        assign sq = 2'(jj) ^ quad_id_i;          // the neighbour's quad index
        assign xq_in_gnt_o[d][jj-1][k] = q_ready[{sq, 2'(k)}];
        assign xp_in_gnt_o[d][jj-1][k] = p_ready[{sq, 2'(k)}];
        assign xq_out_valid_o[d][jj-1][k] = t_rqo_valid[k][d];
        assign xq_out_data_o [d][jj-1][k] = t_rqo_data [k][d];
        assign xp_out_valid_o[d][jj-1][k] = t_rso_valid[k][d];
        assign xp_out_data_o [d][jj-1][k] = t_rso_data [k][d];
      end
    end
    for (genvar k = 0; k < K; k++) begin : g_own
      assign t_rqo_ready[k][d] = q_ready[{quad_id_i, 2'(k)}] | xq_out_gnt_i[d][0][k]
                               | xq_out_gnt_i[d][1][k] | xq_out_gnt_i[d][2][k];
      assign t_rso_ready[k][d] = p_ready[{quad_id_i, 2'(k)}] | xp_out_gnt_i[d][0][k]
                               | xp_out_gnt_i[d][1][k] | xp_out_gnt_i[d][2][k];
    end

    mp_xbar_slice #(.NI(T), .NO(K), .DW(ReqW)) i_req_xbar (
      .clk_i, .rst_ni, .base_i ({quad_id_i, 2'd0}),
      .in_valid_i (q_valid), .in_ready_o (q_ready), .in_tgt_i (q_tgt), .in_data_i (q_data),
      .out_valid_o (x_valid), .out_ready_i (x_ready), .out_data_o (x_data)
    );
    mp_xbar_slice #(.NI(T), .NO(K), .DW(RspW)) i_rsp_xbar (
      .clk_i, .rst_ni, .base_i ({quad_id_i, 2'd0}),
      .in_valid_i (p_valid), .in_ready_o (p_ready), .in_tgt_i (p_tgt), .in_data_i (p_data),
      .out_valid_o (y_valid), .out_ready_i (y_ready), .out_data_o (y_data)
    );

    if (d == DirL) begin : g_local
      for (genvar k = 0; k < K; k++) begin : g_t
        assign t_rqi_valid[k][d] = x_valid[k];
        assign x_ready[k]        = t_rqi_ready[k][d];
        assign t_rqi_data[k][d]  = x_data[k];
        assign t_rsi_valid[k][d] = y_valid[k];
        assign y_ready[k]        = t_rsi_ready[k][d];
        assign t_rsi_data[k][d]  = y_data[k];
      end
    end else begin : g_remote
      for (genvar k = 0; k < K; k++) begin : g_t
        mp_pipe_reg #(.DW(ReqW)) i_req_reg (
          .clk_i, .rst_ni,
          .in_valid_i  (x_valid[k]), .in_ready_o (x_ready[k]), .in_data_i (x_data[k]),
          .out_valid_o (req_out_valid_o[d-1][k]), .out_ready_i (req_out_ready_i[d-1][k]),
          .out_data_o  (req_out_data_o[d-1][k])
        );
        mp_pipe_reg #(.DW(RspW)) i_rsp_reg (
          .clk_i, .rst_ni,
          .in_valid_i  (y_valid[k]), .in_ready_o (y_ready[k]), .in_data_i (y_data[k]),
          .out_valid_o (rsp_out_valid_o[d-1][k]), .out_ready_i (rsp_out_ready_i[d-1][k]),
          .out_data_o  (rsp_out_data_o[d-1][k])
        );
        assign t_rqi_valid[k][d]       = req_in_valid_i[d-1][k];
        assign req_in_ready_o[d-1][k]  = t_rqi_ready[k][d];
        assign t_rqi_data[k][d]        = req_in_data_i[d-1][k];
        assign t_rsi_valid[k][d]       = rsp_in_valid_i[d-1][k];
        assign rsp_in_ready_o[d-1][k]  = t_rsi_ready[k][d];
        assign t_rsi_data[k][d]        = rsp_in_data_i[d-1][k];
      end
    end
  end

  // ------------------------------------------------ the quad's DMA backend
  mp_dma_be #(.TPB(K), .NumBanks(NumBanksPerTile), .RowW(RowW), .RunW(RunW), .TW(TW),
              .BW(BW), .MetaW(MetaW), .AxiDW(AxiDW)) i_be (
    .clk_i, .rst_ni,
    .base_i        ((RunW+7)'(group_id_i) * (RunW+7)'(T * 64) + (RunW+7)'(quad_id_i) * (RunW+7)'(K * 64)),
    .req_valid_i   (be_valid_i), .req_ready_o (be_ready_o), .req_i (be_req_i),
    .done_o        (be_done_o),
    .t_req_valid_o (td_req_valid), .t_req_ready_i (td_req_ready), .t_req_data_o (td_req_data),
    .t_rsp_valid_i (td_rsp_valid), .t_rsp_ready_o (td_rsp_ready), .t_rsp_data_i (td_rsp_data),
    .aw_addr_o (be_aw_addr_o), .aw_len_o (be_aw_len_o), .aw_valid_o (be_aw_valid_o),
    .aw_ready_i (be_aw_ready_i),
    .w_data_o (be_w_data_o), .w_strb_o (be_w_strb_o), .w_last_o (be_w_last_o),
    .w_valid_o (be_w_valid_o), .w_ready_i (be_w_ready_i),
    .b_valid_i (be_b_valid_i), .b_ready_o (be_b_ready_o),
    .ar_addr_o (be_ar_addr_o), .ar_len_o (be_ar_len_o), .ar_valid_o (be_ar_valid_o),
    .ar_ready_i (be_ar_ready_i),
    .r_data_i (be_r_data_i), .r_valid_i (be_r_valid_i), .r_ready_o (be_r_ready_o)
  );
endmodule

// NO of the NOT outputs of mp_xbar's fully connected crossbar, base_i ..
// base_i + NO - 1: the same round-robin arbiter and multiplexer per output as
// mp_xbar (hw/rtl/mp_xbar.sv), and in_ready_o the OR of this slice's grants
// only. The OR over all slices is mp_xbar's in_ready_o.
module mp_xbar_slice #(
  parameter int unsigned NI  = 16,
  parameter int unsigned NO  = 4,
  parameter int unsigned NOT = 16,
  parameter int unsigned DW  = 32,
  localparam int unsigned TW = (NOT > 1) ? $clog2(NOT) : 1,
  localparam int unsigned SW = (NI > 1) ? $clog2(NI) : 1
) (
  input  logic                   clk_i,
  input  logic                   rst_ni,
  input  logic [TW-1:0]          base_i,
  input  logic [NI-1:0]          in_valid_i,
  output logic [NI-1:0]          in_ready_o,
  input  logic [NI-1:0][TW-1:0]  in_tgt_i,
  input  logic [NI-1:0][DW-1:0]  in_data_i,
  output logic [NO-1:0]          out_valid_o,
  input  logic [NO-1:0]          out_ready_i,
  output logic [NO-1:0][DW-1:0]  out_data_o
);
  logic [NO-1:0][NI-1:0] req, gnt;
  logic [NO-1:0][SW-1:0] src;

  for (genvar o = 0; o < NO; o++) begin : g_out
    for (genvar i = 0; i < NI; i++) begin : g_req
      assign req[o][i] = in_valid_i[i] && (in_tgt_i[i] == base_i + TW'(o));
    end
    mp_rr_arb #(.N(NI)) i_arb (
      .clk_i, .rst_ni,
      .req_i     (req[o]),
      .advance_i (out_ready_i[o]),
      .gnt_o     (gnt[o]),
      .idx_o     (src[o]),
      .valid_o   (out_valid_o[o])
    );
    assign out_data_o[o] = in_data_i[src[o]];
  end

  always_comb begin
    in_ready_o = '0;
    for (int unsigned o = 0; o < NO; o++)
      for (int unsigned i = 0; i < NI; i++)
        if (gnt[o][i] && out_ready_i[o]) in_ready_o[i] = 1'b1;
  end
endmodule

// mp_axi_mux (hw/rtl/mp_group.sv) with its request payload multiplexers moved
// out, into the quads: the AXI node over the group's sixteen tiles as D-0013
// splits it. The arbiters, the AW/W lock and the response decode are
// mp_axi_mux's, line for line; what it no longer does is s_*_i[idx]. It
// names the tile its arbiters chose (aw_sel_o, ar_sel_o), each quad puts that
// tile's payload on its bus if the tile is its own and zero if not, and the
// group ORs the four buses into aw_*_i, w_*_i and ar_*_i here. The response
// payload leaves once (b_id_o, r_id_o, r_data_o), as mp_axi_mux gives every
// input the same. Only NumIn > 1, mp_axi_mux's g_mux.
module mp_axi_mux_core #(
  parameter int unsigned NumIn = 16,
  parameter int unsigned InIdW = 6,
  parameter int unsigned AxiDW = 512,
  localparam int unsigned SW   = $clog2(NumIn),
  localparam int unsigned SIW  = $clog2(NumIn),
  localparam int unsigned OutIdW = InIdW + SW
) (
  input  logic                           clk_i,
  input  logic                           rst_ni,
  input  logic [NumIn-1:0]               s_aw_valid_i,
  output logic [NumIn-1:0]               s_aw_ready_o,
  output logic [SIW-1:0]                 aw_sel_o,
  input  logic [InIdW-1:0]               aw_id_i,
  input  logic [31:0]                    aw_addr_i,
  input  logic [2:0]                     aw_size_i,
  input  logic [NumIn-1:0]               s_w_valid_i,
  output logic [NumIn-1:0]               s_w_ready_o,
  input  logic [AxiDW-1:0]               w_data_i,
  input  logic [AxiDW/8-1:0]             w_strb_i,
  output logic [NumIn-1:0]               s_b_valid_o,
  output logic [InIdW-1:0]               b_id_o,
  input  logic [NumIn-1:0]               s_b_ready_i,
  input  logic [NumIn-1:0]               s_ar_valid_i,
  output logic [NumIn-1:0]               s_ar_ready_o,
  output logic [SIW-1:0]                 ar_sel_o,
  input  logic [InIdW-1:0]               ar_id_i,
  input  logic [31:0]                    ar_addr_i,
  input  logic [2:0]                     ar_size_i,
  output logic [NumIn-1:0]               s_r_valid_o,
  output logic [InIdW-1:0]               r_id_o,
  output logic [AxiDW-1:0]               r_data_o,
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
  // AR
  logic [NumIn-1:0] ar_gnt;
  logic [SIW-1:0]   ar_idx;
  logic             ar_any;
  mp_rr_arb #(.N(NumIn)) i_ar_arb (
    .clk_i, .rst_ni, .req_i (s_ar_valid_i), .advance_i (m_ar_ready_i),
    .gnt_o (ar_gnt), .idx_o (ar_idx), .valid_o (ar_any)
  );
  assign ar_sel_o     = ar_idx;
  assign m_ar_valid_o = ar_any;
  assign m_ar_id_o    = {ar_idx, ar_id_i};
  assign m_ar_addr_o  = ar_addr_i;
  assign m_ar_size_o  = ar_size_i;
  assign s_ar_ready_o = m_ar_ready_i ? ar_gnt : '0;

  // AW and W, as mp_axi_mux
  logic             lock_q, lock_aw_q;
  logic [SIW-1:0]   lock_idx_q;
  logic [NumIn-1:0] aw_gnt;
  logic [SIW-1:0]   aw_idx, w_idx;
  logic             aw_any, aw_fire, w_fire;
  mp_rr_arb #(.N(NumIn)) i_aw_arb (
    .clk_i, .rst_ni, .req_i (lock_q ? '0 : s_aw_valid_i),
    .advance_i (aw_fire), .gnt_o (aw_gnt), .idx_o (aw_idx), .valid_o (aw_any)
  );
  assign w_idx        = lock_q ? lock_idx_q : aw_idx;
  assign aw_sel_o     = w_idx;
  assign m_aw_valid_o = lock_q ? (lock_aw_q && s_aw_valid_i[lock_idx_q]) : aw_any;
  assign m_aw_id_o    = {w_idx, aw_id_i};
  assign m_aw_addr_o  = aw_addr_i;
  assign m_aw_size_o  = aw_size_i;
  assign m_w_valid_o  = lock_q ? (!lock_aw_q && s_w_valid_i[lock_idx_q])
                               : (aw_any && s_w_valid_i[aw_idx]);
  assign m_w_data_o   = w_data_i;
  assign m_w_strb_o   = w_strb_i;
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
      lock_aw_q  <= w_fire;
      lock_idx_q <= aw_idx;
    end
  end

  // responses by the ID's top bits
  logic [SIW-1:0] b_idx, r_idx;
  assign b_idx    = m_b_id_i[OutIdW-1 -: SW];
  assign r_idx    = m_r_id_i[OutIdW-1 -: SW];
  assign b_id_o   = m_b_id_i[InIdW-1:0];
  assign r_id_o   = m_r_id_i[InIdW-1:0];
  assign r_data_o = m_r_data_i;
  for (genvar i = 0; i < NumIn; i++) begin : g_rsp
    assign s_b_valid_o[i] = m_b_valid_i && b_idx == SIW'(i);
    assign s_r_valid_o[i] = m_r_valid_i && r_idx == SIW'(i);
  end
  assign m_b_ready_o = s_b_ready_i[b_idx];
  assign m_r_ready_o = s_r_ready_i[r_idx];
endmodule
