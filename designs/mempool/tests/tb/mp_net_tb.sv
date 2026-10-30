// The network study's bench (VER-NET-001, VER-HYB-001, D-0032): traffic
// generators in place of every core (mp_tg.sv, under +define+MP_TRAFFIC_GEN), and one
// of the three topologies of ICN-ALT-001 / ICN-TOP-001 joining the tiles.
//
//   Topology 0  TopH — the design: mempool_cluster with its groups, as built
//   Topology 1  Top1 — every tile's port 0 into one 64x64 radix-4 butterfly
//   Topology 4  Top4 — port c of every tile into butterfly c, four of them
//
// Top1 and Top4 are the same tiles (mp_tile with Topology 1 or 4), elaborated
// as one group of all the tiles so that every other tile is "remote", joined
// here by butterflies of 4x4 round-robin switches (mp_xbar) with one register
// stage midway (mp_pipe_reg, after the first of the three layers) on requests
// and on responses: tile out + midway + tile in = 5 cycles, as the paper's.
// They exist to be measured, not built (PRM-TOPO-001).
//
// Plusargs: +cycles=<n> after the warmup (default 10000), and mp_tg's own.
// Built with --binary --timing (tests/mempool_net.py).
module mp_net_tb;
  import mempool_pkg::*;

  parameter int unsigned Topology         = 0;
  parameter int unsigned NumCoresPerTile  = 4;
  parameter int unsigned NumTilesPerGroup = 16;
  parameter int unsigned NumGroups        = 4;
  parameter int unsigned SeqBits          = 6;

  logic clk = 1'b0, rst_n = 1'b0;
  always #1 clk = ~clk;

  longint warmup, cycles, n;
  initial begin
    if (!$value$plusargs("tg_warmup=%d", warmup)) warmup = 1000;
    if (!$value$plusargs("cycles=%d", cycles)) cycles = 10000;
    repeat (4) @(posedge clk);
    rst_n = 1'b1;
    for (n = 0; n < warmup + cycles; n++) @(posedge clk);
    $finish;
  end

  if (Topology == 0) begin : g_toph
    localparam int unsigned G  = NumGroups;
    localparam int unsigned NC = NumCoresPerTile * NumTilesPerGroup * G;
    localparam int unsigned T  = NumTilesPerGroup;
    localparam int unsigned CW = cl2(NumCoresPerTile);
    localparam int unsigned TagW = cl2(8);
    localparam int unsigned NBE = (T >= 4) ? 4 : T;
    localparam int unsigned IdW = 1 + CW + TagW + ((T > 1) ? $clog2(T) : 0) + 1 + $clog2(1 + NBE);
    logic [NC-1:0] sleeping, illegal;
    logic [G-1:0][IdW-1:0] aw_id, ar_id;
    logic [G-1:0][31:0] aw_addr, ar_addr;
    logic [G-1:0][7:0] aw_len, ar_len;
    logic [G-1:0][2:0] aw_size, ar_size;
    logic [G-1:0] aw_valid, w_valid, w_last, b_ready, ar_valid, r_ready;
    logic [G-1:0][511:0] w_data;
    logic [G-1:0][63:0] w_strb;
    logic dma_ready, dma_rsp_valid;
    logic [31:0] dma_rdata;
    mempool_cluster #(
      .NumCoresPerTile (NumCoresPerTile), .NumTilesPerGroup (NumTilesPerGroup),
      .NumGroups (NumGroups), .SeqBits (SeqBits)
    ) dut (
      .clk_i (clk), .rst_ni (rst_n),
      .wake_i ('0), .sleeping_o (sleeping), .illegal_o (illegal),
      .roc_start_i ('0), .roc_end_i ('0), .roc_flush_i (1'b0),
      .dma_reg_valid_i (1'b0), .dma_reg_ready_o (dma_ready), .dma_reg_write_i (1'b0),
      .dma_reg_addr_i ('0), .dma_reg_wdata_i ('0),
      .dma_reg_rsp_valid_o (dma_rsp_valid), .dma_reg_rsp_rdata_o (dma_rdata),
      .axi_aw_id_o (aw_id), .axi_aw_addr_o (aw_addr), .axi_aw_len_o (aw_len),
      .axi_aw_size_o (aw_size), .axi_aw_valid_o (aw_valid), .axi_aw_ready_i ('0),
      .axi_w_data_o (w_data), .axi_w_strb_o (w_strb), .axi_w_last_o (w_last),
      .axi_w_valid_o (w_valid), .axi_w_ready_i ('0),
      .axi_b_id_i ('0), .axi_b_valid_i ('0), .axi_b_ready_o (b_ready),
      .axi_ar_id_o (ar_id), .axi_ar_addr_o (ar_addr), .axi_ar_len_o (ar_len),
      .axi_ar_size_o (ar_size), .axi_ar_valid_o (ar_valid), .axi_ar_ready_i ('0),
      .axi_r_id_i ('0), .axi_r_data_i ('0), .axi_r_last_i ('0), .axi_r_valid_i ('0),
      .axi_r_ready_o (r_ready)
    );
  end else begin : g_bfly
    mp_net_bfly #(
      .Topology (Topology), .NumCoresPerTile (NumCoresPerTile),
      .NumTiles (NumTilesPerGroup * NumGroups), .SeqBits (SeqBits)
    ) dut (.clk_i (clk), .rst_ni (rst_n));
  end
endmodule

// Top1 / Top4: NumTiles tiles as one group, their remote ports joined by one
// (Top1) or four (Top4) butterflies, each with a request and a response
// network; a response is routed back by the source tile its metadata carries.
module mp_net_bfly
  import mempool_pkg::*;
#(
  parameter int unsigned Topology        = 1,
  parameter int unsigned NumCoresPerTile = 4,
  parameter int unsigned NumTiles        = 64,
  parameter int unsigned SeqBits         = 6,
  localparam int unsigned NumBanksPerTile = 16,
  localparam int unsigned BankWords = 256,
  localparam int unsigned NT    = NumTiles,
  localparam int unsigned CW    = cl2(NumCoresPerTile),
  localparam int unsigned BW    = cl2(NumBanksPerTile),
  localparam int unsigned TW    = cl2(NT),
  localparam int unsigned GW    = 1,
  localparam int unsigned RowW  = cl2(BankWords),
  localparam int unsigned TagW  = cl2(8),
  localparam int unsigned MetaW = GW + TW + CW + TagW,
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned RspW  = 32 + MetaW,
  localparam int unsigned IdW   = 1 + CW + TagW,
  localparam int unsigned NB    = (Topology == 4) ? NumCoresPerTile : 1
) (
  input logic clk_i,
  input logic rst_ni
);
  logic [NT-1:0][NumDirs-1:0]           rqo_valid, rqo_ready, rqi_valid, rqi_ready;
  logic [NT-1:0][NumDirs-1:0]           rso_valid, rso_ready, rsi_valid, rsi_ready;
  logic [NT-1:0][NumDirs-1:0][ReqW-1:0] rqo_data, rqi_data;
  logic [NT-1:0][NumDirs-1:0][RspW-1:0] rso_data, rsi_data;

  for (genvar t = 0; t < NT; t++) begin : g_tile
    logic [NumCoresPerTile-1:0] sleeping, illegal;
    logic dma_ready, dma_rsp_valid, aw_valid, w_valid, b_ready, ar_valid, r_ready;
    logic [RspW-1:0] dma_rsp_data;
    logic [IdW-1:0] aw_id, ar_id;
    logic [31:0] aw_addr, ar_addr;
    logic [2:0] aw_size, ar_size;
    logic [511:0] w_data;
    logic [63:0] w_strb;
    mp_tile #(
      .NumCoresPerTile (NumCoresPerTile), .NumTilesPerGroup (NT), .NumGroups (1),
      .SeqBits (SeqBits), .Topology (Topology)
    ) i_tile (
      .clk_i, .rst_ni,
      .group_id_i ('0), .tile_id_i (TW'(t)),
      .wake_i ('0), .sleeping_o (sleeping), .illegal_o (illegal),
      .req_out_valid_o (rqo_valid[t]), .req_out_ready_i (rqo_ready[t]), .req_out_data_o (rqo_data[t]),
      .req_in_valid_i  (rqi_valid[t]), .req_in_ready_o  (rqi_ready[t]), .req_in_data_i  (rqi_data[t]),
      .rsp_out_valid_o (rso_valid[t]), .rsp_out_ready_i (rso_ready[t]), .rsp_out_data_o (rso_data[t]),
      .rsp_in_valid_i  (rsi_valid[t]), .rsp_in_ready_o  (rsi_ready[t]), .rsp_in_data_i  (rsi_data[t]),
      .dma_req_valid_i (1'b0), .dma_req_ready_o (dma_ready), .dma_req_data_i ('0),
      .dma_rsp_valid_o (dma_rsp_valid), .dma_rsp_ready_i (1'b1), .dma_rsp_data_o (dma_rsp_data),
      .axi_aw_id_o (aw_id), .axi_aw_addr_o (aw_addr), .axi_aw_size_o (aw_size),
      .axi_aw_valid_o (aw_valid), .axi_aw_ready_i (1'b0),
      .axi_w_data_o (w_data), .axi_w_strb_o (w_strb), .axi_w_valid_o (w_valid), .axi_w_ready_i (1'b0),
      .axi_b_id_i ('0), .axi_b_valid_i (1'b0), .axi_b_ready_o (b_ready),
      .axi_ar_id_o (ar_id), .axi_ar_addr_o (ar_addr), .axi_ar_size_o (ar_size),
      .axi_ar_valid_o (ar_valid), .axi_ar_ready_i (1'b0),
      .axi_r_id_i ('0), .axi_r_data_i ('0), .axi_r_valid_i (1'b0), .axi_r_ready_o (r_ready)
    );
  end

  for (genvar k = 0; k < NumDirs; k++) begin : g_net
    if (k < NB) begin : g_bfly
      logic [NT-1:0]           q_valid, q_ready, qo_valid, qo_ready;
      logic [NT-1:0][TW-1:0]   q_dst, s_dst;
      logic [NT-1:0][ReqW-1:0] q_data, qo_data;
      logic [NT-1:0]           s_valid, s_ready, so_valid, so_ready;
      logic [NT-1:0][RspW-1:0] s_data, so_data;
      for (genvar t = 0; t < NT; t++) begin : g_port
        assign q_valid[t]      = rqo_valid[t][k];
        assign rqo_ready[t][k] = q_ready[t];
        assign q_data[t]       = rqo_data[t][k];
        assign q_dst[t]        = rqo_data[t][k][ReqW-1 -: TW];
        assign rqi_valid[t][k] = qo_valid[t];
        assign qo_ready[t]     = rqi_ready[t][k];
        assign rqi_data[t][k]  = qo_data[t];
        assign s_valid[t]      = rso_valid[t][k];
        assign rso_ready[t][k] = s_ready[t];
        assign s_data[t]       = rso_data[t][k];
        assign s_dst[t]        = rso_data[t][k][TagW + CW +: TW];   // the source tile
        assign rsi_valid[t][k] = so_valid[t];
        assign so_ready[t]     = rsi_ready[t][k];
        assign rsi_data[t][k]  = so_data[t];
      end
      mp_bfly #(.N(NT), .DW(ReqW)) i_req (
        .clk_i, .rst_ni,
        .in_valid_i (q_valid), .in_ready_o (q_ready), .in_dst_i (q_dst), .in_data_i (q_data),
        .out_valid_o (qo_valid), .out_ready_i (qo_ready), .out_data_o (qo_data)
      );
      mp_bfly #(.N(NT), .DW(RspW)) i_rsp (
        .clk_i, .rst_ni,
        .in_valid_i (s_valid), .in_ready_o (s_ready), .in_dst_i (s_dst), .in_data_i (s_data),
        .out_valid_o (so_valid), .out_ready_i (so_ready), .out_data_o (so_data)
      );
    end else begin : g_none
      for (genvar t = 0; t < NT; t++) begin : g_port
        assign rqo_ready[t][k] = 1'b1;
        assign rqi_valid[t][k] = 1'b0;
        assign rqi_data[t][k]  = '0;
        assign rso_ready[t][k] = 1'b1;
        assign rsi_valid[t][k] = 1'b0;
        assign rsi_data[t][k]  = '0;
      end
    end
  end
endmodule

// An N x N radix-R butterfly (ICN-ALT-001): log_R(N) layers of R x R
// round-robin switches. Layer l sets digit l of a word's position to digit l
// of its destination, so after the last layer the position is the
// destination. A register stage (a two-entry skid buffer per lane) follows
// layer MidReg-1; MidReg = 0 has none.
module mp_bfly #(
  parameter int unsigned N      = 64,
  parameter int unsigned R      = 4,
  parameter int unsigned DW     = 32,
  parameter int unsigned MidReg = 1,
  localparam int unsigned AW = $clog2(N),
  localparam int unsigned DigW = $clog2(R),
  localparam int unsigned L  = AW / DigW
) (
  input  logic                  clk_i,
  input  logic                  rst_ni,
  input  logic [N-1:0]          in_valid_i,
  output logic [N-1:0]          in_ready_o,
  input  logic [N-1:0][AW-1:0]  in_dst_i,
  input  logic [N-1:0][DW-1:0]  in_data_i,
  output logic [N-1:0]          out_valid_o,
  input  logic [N-1:0]          out_ready_i,
  output logic [N-1:0][DW-1:0]  out_data_o
);
  if (L * DigW != AW || (1 << AW) != N) begin : g_bad
    $error("mp_bfly: N must be a power of R");
  end
  // stage l is the input of layer l; stage L the output
  logic [L:0][N-1:0]             st_valid, st_ready;
  logic [L:0][N-1:0][AW+DW-1:0]  st_data;
  for (genvar p = 0; p < N; p++) begin : g_in
    assign st_valid[0][p] = in_valid_i[p];
    assign in_ready_o[p]  = st_ready[0][p];
    assign st_data[0][p]  = {in_dst_i[p], in_data_i[p]};
    assign out_valid_o[p] = st_valid[L][p];
    assign st_ready[L][p] = out_ready_i[p];
    assign out_data_o[p]  = st_data[L][p][DW-1:0];
  end
  for (genvar l = 0; l < L; l++) begin : g_layer
    logic [N-1:0]            x_valid, x_ready;
    logic [N-1:0][AW+DW-1:0] x_data;
    for (genvar j = 0; j < N / R; j++) begin : g_sw
      // the R positions that differ only in digit l
      localparam int unsigned Lo = j % (1 << (l * DigW));
      localparam int unsigned Hi = j >> (l * DigW);
      logic [R-1:0]                i_valid, i_ready, o_valid, o_ready;
      logic [R-1:0][DigW-1:0]      i_tgt;
      logic [R-1:0][AW+DW-1:0]     i_data, o_data;
      for (genvar k = 0; k < R; k++) begin : g_k
        localparam int unsigned P = (Hi << ((l + 1) * DigW)) | (k << (l * DigW)) | Lo;
        assign i_valid[k] = st_valid[l][P];
        assign st_ready[l][P] = i_ready[k];
        assign i_data[k]  = st_data[l][P];
        assign i_tgt[k]   = st_data[l][P][DW + l * DigW +: DigW];
        assign x_valid[P] = o_valid[k];
        assign o_ready[k] = x_ready[P];
        assign x_data[P]  = o_data[k];
      end
      mp_xbar #(.NI(R), .NO(R), .DW(AW + DW)) i_sw (
        .clk_i, .rst_ni,
        .in_valid_i (i_valid), .in_ready_o (i_ready), .in_tgt_i (i_tgt), .in_data_i (i_data),
        .out_valid_o (o_valid), .out_ready_i (o_ready), .out_data_o (o_data), .out_src_o ()
      );
    end
    for (genvar p = 0; p < N; p++) begin : g_out
      mp_pipe_reg #(.DW(AW + DW), .Bypass(l + 1 != MidReg)) i_reg (
        .clk_i, .rst_ni,
        .in_valid_i (x_valid[p]), .in_ready_o (x_ready[p]), .in_data_i (x_data[p]),
        .out_valid_o (st_valid[l+1][p]), .out_ready_i (st_ready[l+1][p]),
        .out_data_o (st_data[l+1][p])
      );
    end
  end
endmodule
