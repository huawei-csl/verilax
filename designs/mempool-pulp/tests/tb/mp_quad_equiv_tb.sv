// D-0013: the group built from four quads (pnr/quad/mp_group_q.sv) against the
// group as written (hw/rtl/mp_group.sv), side by side, cycle for cycle.
//
// Both instantiate `mp_tile`, which this file replaces by a stub: its outputs
// are a function of its tile and group index and the cycle only, so the
// tiles of both groups drive the same values, valids and readies random at
// the density a run picks (+DENSITY=<percent>, default 50). The group's own
// inputs are random too, the same into both. Each cycle every output of the
// two groups, and every input of each of the 32 tiles (what the glue drives
// into a tile), is compared; a difference prints where and stops.
// What it holds: the glue (crossbars, boundary registers, AXI tree, RO cache,
// DMA) partitioned into quads computes exactly what mp_group computes.
// What it does not: the tile itself, which is the same module in both.
// Build with --x-initial 0: registers without a reset start equal in both.
`timescale 1ns / 1ps
module mp_tile
  import mempool_pkg::*;
#(
  parameter int unsigned NumCoresPerTile = 4,
  parameter int unsigned NumBanksPerTile = 16,
  parameter int unsigned NumTilesPerGroup = 16,
  parameter int unsigned NumGroups       = 4,
  parameter int unsigned BankWords       = 256,
  parameter int unsigned SeqBits         = 6,
  parameter int unsigned NumOutstanding  = 8,
  parameter int unsigned AxiDW           = 512,
  parameter logic [31:0] BootAddr        = 32'h4001_0000,
  localparam int unsigned CW    = cl2(NumCoresPerTile),
  localparam int unsigned BW    = cl2(NumBanksPerTile),
  localparam int unsigned TW    = cl2(NumTilesPerGroup),
  localparam int unsigned GW    = cl2(NumGroups),
  localparam int unsigned RowW  = cl2(BankWords),
  localparam int unsigned TagW  = cl2(NumOutstanding),
  localparam int unsigned MetaW = GW + TW + CW + TagW,
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned RspW  = 32 + MetaW,
  localparam int unsigned IdW   = 1 + CW + TagW
) (
  input  logic                         clk_i,
  input  logic                         rst_ni,
  input  logic [GW-1:0]                group_id_i,
  input  logic [TW-1:0]                tile_id_i,
  input  logic [NumCoresPerTile-1:0]   wake_i,
  output logic [NumCoresPerTile-1:0]   sleeping_o,
  output logic [NumCoresPerTile-1:0]   illegal_o,
  output logic [NumDirs-1:0]           req_out_valid_o,
  input  logic [NumDirs-1:0]           req_out_ready_i,
  output logic [NumDirs-1:0][ReqW-1:0] req_out_data_o,
  input  logic [NumDirs-1:0]           req_in_valid_i,
  output logic [NumDirs-1:0]           req_in_ready_o,
  input  logic [NumDirs-1:0][ReqW-1:0] req_in_data_i,
  output logic [NumDirs-1:0]           rsp_out_valid_o,
  input  logic [NumDirs-1:0]           rsp_out_ready_i,
  output logic [NumDirs-1:0][RspW-1:0] rsp_out_data_o,
  input  logic [NumDirs-1:0]           rsp_in_valid_i,
  output logic [NumDirs-1:0]           rsp_in_ready_o,
  input  logic [NumDirs-1:0][RspW-1:0] rsp_in_data_i,
  input  logic                         dma_req_valid_i,
  output logic                         dma_req_ready_o,
  input  logic [ReqW-1:0]              dma_req_data_i,
  output logic                         dma_rsp_valid_o,
  input  logic                         dma_rsp_ready_i,
  output logic [RspW-1:0]              dma_rsp_data_o,
  output logic [IdW-1:0]               axi_aw_id_o,
  output logic [31:0]                  axi_aw_addr_o,
  output logic [2:0]                   axi_aw_size_o,
  output logic                         axi_aw_valid_o,
  input  logic                         axi_aw_ready_i,
  output logic [AxiDW-1:0]             axi_w_data_o,
  output logic [AxiDW/8-1:0]           axi_w_strb_o,
  output logic                         axi_w_valid_o,
  input  logic                         axi_w_ready_i,
  input  logic [IdW-1:0]               axi_b_id_i,
  input  logic                         axi_b_valid_i,
  output logic                         axi_b_ready_o,
  output logic [IdW-1:0]               axi_ar_id_o,
  output logic [31:0]                  axi_ar_addr_o,
  output logic [2:0]                   axi_ar_size_o,
  output logic                         axi_ar_valid_o,
  input  logic                         axi_ar_ready_i,
  input  logic [IdW-1:0]               axi_r_id_i,
  input  logic [AxiDW-1:0]             axi_r_data_i,
  input  logic                         axi_r_valid_i,
  output logic                         axi_r_ready_o
);
  // everything the glue drives into the tile, for the testbench to compare
  logic [NumCoresPerTile + 2*NumDirs + NumDirs*(ReqW+RspW) + 2*NumDirs + 2 + ReqW + 1
         + 2 + IdW + 1 + 1 + IdW + AxiDW + 1 - 1:0] seen;
  assign seen = {wake_i, req_out_ready_i, rsp_out_ready_i, req_in_data_i, rsp_in_data_i,
                 req_in_valid_i, rsp_in_valid_i, dma_req_valid_i, dma_rsp_ready_i,
                 dma_req_data_i, axi_aw_ready_i, axi_w_ready_i, axi_b_id_i, axi_b_valid_i,
                 axi_ar_ready_i, axi_r_id_i, axi_r_data_i, axi_r_valid_i};

  int unsigned cyc;
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) cyc <= 0; else cyc <= cyc + 1;

  // splitmix32 of (cycle, tile, group, salt): the same in both groups
  function automatic logic [31:0] h(input int unsigned salt);
    logic [31:0] z;
    z = cyc * 32'h9e37_79b9 + {tile_id_i, group_id_i} * 32'h85eb_ca6b + salt * 32'hc2b2_ae35;
    z = (z ^ (z >> 16)) * 32'h7feb_352d;
    z = (z ^ (z >> 15)) * 32'h846c_a68b;
    return z ^ (z >> 16);
  endfunction
  function automatic logic bit_p(input int unsigned salt);
    int unsigned density;
    if (!$value$plusargs("DENSITY=%d", density)) density = 50;
    return (h(salt) % 100) < density;
  endfunction
  function automatic logic [1023:0] wide(input int unsigned salt);
    for (int i = 0; i < 32; i++) wide[i*32 +: 32] = h(salt * 64 + i);
  endfunction

  always_comb begin
    sleeping_o = NumCoresPerTile'(h(1));
    illegal_o  = NumCoresPerTile'(h(2));
    for (int d = 0; d < NumDirs; d++) begin
      req_out_valid_o[d] = bit_p(10 + d);
      req_out_data_o[d]  = ReqW'(wide(20 + d));
      rsp_out_valid_o[d] = bit_p(30 + d);
      rsp_out_data_o[d]  = RspW'(wide(40 + d));
      req_in_ready_o[d]  = bit_p(50 + d) | bit_p(54 + d);
      rsp_in_ready_o[d]  = bit_p(60 + d) | bit_p(64 + d);
    end
    dma_req_ready_o = bit_p(70);
    dma_rsp_valid_o = bit_p(71);
    dma_rsp_data_o  = RspW'(wide(72));
    axi_aw_id_o    = IdW'(h(80));  axi_aw_addr_o = h(81);  axi_aw_size_o = 3'(h(82));
    axi_aw_valid_o = bit_p(83);
    axi_w_data_o   = AxiDW'(wide(84)); axi_w_strb_o = (AxiDW/8)'(wide(85)); axi_w_valid_o = bit_p(86);
    axi_b_ready_o  = bit_p(87);
    axi_ar_id_o    = IdW'(h(88));  axi_ar_addr_o = h(89);  axi_ar_size_o = 3'(h(90));
    axi_ar_valid_o = bit_p(91);
    axi_r_ready_o  = bit_p(92);
  end
endmodule

module mp_quad_equiv_tb
  import mempool_pkg::*;
;
  localparam int unsigned T = 16, NG = 4, NC = 4 * T;
  localparam int unsigned TW = 4, GW = 2, CW = 2, TagW = 3, RowW = 8, BW = 4;
  localparam int unsigned MetaW = GW + TW + CW + TagW;
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW;
  localparam int unsigned RspW  = 32 + MetaW;
  localparam int unsigned AxiDW = 512;
  localparam int unsigned RunW  = $clog2(T * NG);
  localparam int unsigned DReqW = mp_dma_pkg::dma_req_w(RowW, RunW);

  logic clk = 0, rst_n = 0;
  always #1 clk = ~clk;

  // the group's inputs, random, into both
  logic [GW-1:0]            group_id;
  logic [NC-1:0]            wake;
  logic [3:0][31:0]         roc_start, roc_end;
  logic                     roc_flush, dma_req_valid;
  logic [DReqW-1:0]         dma_req;
  logic [2:0][T-1:0]        req_out_ready, req_in_valid, rsp_out_ready, rsp_in_valid;
  logic [2:0][T-1:0][ReqW-1:0] req_in_data;
  logic [2:0][T-1:0][RspW-1:0] rsp_in_data;
  logic aw_ready, w_ready, b_valid, ar_ready, r_last, r_valid;
  logic [AxiDW-1:0] r_data;
  logic [15:0] b_id, r_id;

  `define GROUP_PORTS(P) \
    .clk_i (clk), .rst_ni (rst_n), .group_id_i (group_id), .wake_i (wake), \
    .sleeping_o (P``_sleeping), .illegal_o (P``_illegal), \
    .roc_start_i (roc_start), .roc_end_i (roc_end), .roc_flush_i (roc_flush), \
    .dma_req_valid_i (dma_req_valid), .dma_req_ready_o (P``_dma_ready), .dma_req_i (dma_req), \
    .dma_done_o (P``_dma_done), \
    .req_out_valid_o (P``_rqo_valid), .req_out_ready_i (req_out_ready), .req_out_data_o (P``_rqo_data), \
    .req_in_valid_i (req_in_valid), .req_in_ready_o (P``_rqi_ready), .req_in_data_i (req_in_data), \
    .rsp_out_valid_o (P``_rso_valid), .rsp_out_ready_i (rsp_out_ready), .rsp_out_data_o (P``_rso_data), \
    .rsp_in_valid_i (rsp_in_valid), .rsp_in_ready_o (P``_rsi_ready), .rsp_in_data_i (rsp_in_data), \
    .axi_aw_id_o (P``_aw_id), .axi_aw_addr_o (P``_aw_addr), .axi_aw_len_o (P``_aw_len), \
    .axi_aw_size_o (P``_aw_size), .axi_aw_valid_o (P``_aw_valid), .axi_aw_ready_i (aw_ready), \
    .axi_w_data_o (P``_w_data), .axi_w_strb_o (P``_w_strb), .axi_w_last_o (P``_w_last), \
    .axi_w_valid_o (P``_w_valid), .axi_w_ready_i (w_ready), \
    .axi_b_id_i (b_id), .axi_b_valid_i (b_valid), .axi_b_ready_o (P``_b_ready), \
    .axi_ar_id_o (P``_ar_id), .axi_ar_addr_o (P``_ar_addr), .axi_ar_len_o (P``_ar_len), \
    .axi_ar_size_o (P``_ar_size), .axi_ar_valid_o (P``_ar_valid), .axi_ar_ready_i (ar_ready), \
    .axi_r_id_i (r_id), .axi_r_data_i (r_data), .axi_r_last_i (r_last), \
    .axi_r_valid_i (r_valid), .axi_r_ready_o (P``_r_ready)

  `define GROUP_OUTS(P) \
    logic [NC-1:0] P``_sleeping, P``_illegal; \
    logic P``_dma_ready, P``_dma_done; \
    logic [2:0][T-1:0] P``_rqo_valid, P``_rqi_ready, P``_rso_valid, P``_rsi_ready; \
    logic [2:0][T-1:0][ReqW-1:0] P``_rqo_data; \
    logic [2:0][T-1:0][RspW-1:0] P``_rso_data; \
    logic [15:0] P``_aw_id, P``_ar_id; \
    logic [31:0] P``_aw_addr, P``_ar_addr; \
    logic [7:0]  P``_aw_len, P``_ar_len; \
    logic [2:0]  P``_aw_size, P``_ar_size; \
    logic P``_aw_valid, P``_w_last, P``_w_valid, P``_b_ready, P``_ar_valid, P``_r_ready; \
    logic [AxiDW-1:0] P``_w_data; \
    logic [AxiDW/8-1:0] P``_w_strb;

  `GROUP_OUTS(a)
  `GROUP_OUTS(b)
  mp_group   i_a (`GROUP_PORTS(a));
  mp_group_q i_b (`GROUP_PORTS(b));

  `define SAME(x) if ((a_``x) !== (b_``x)) begin \
      $display("FAIL cycle %0d: %s differs: %h vs %h", cycle, `"x`", a_``x, b_``x); fails++; end

  int unsigned cycle = 0, fails = 0, ncycles;
  logic [AxiDW/8-1:0][7:0] a_w_bytes, b_w_bytes;
  int unsigned density;
  logic [T-1:0] tile_diff;

  // every tile's inputs, the group's own tile t against the quad's tile t%4 of quad t/4
  for (genvar t = 0; t < T; t++) begin : g_cmp
    assign tile_diff[t] = i_a.g_tile[t].i_tile.seen !== i_b.g_quad[t/4].i_quad.g_tile[t%4].i_tile.seen;
  end

  function automatic logic p(input int unsigned pct);
    return ($urandom % 100) < pct;
  endfunction

  task automatic randomize_inputs();
    group_id = 2'(1);
    for (int i = 0; i < NC; i++) wake[i] = p(density);
    for (int i = 0; i < 4; i++) begin roc_start[i] = $urandom; roc_end[i] = $urandom; end
    roc_flush = p(2);
    dma_req_valid = p(density);
    for (int i = 0; i < DReqW; i++) dma_req[i] = $urandom;
    for (int d = 0; d < 3; d++)
      for (int t = 0; t < T; t++) begin
        req_out_ready[d][t] = p(density + 20); rsp_out_ready[d][t] = p(density + 20);
        req_in_valid[d][t]  = p(density);      rsp_in_valid[d][t]  = p(density);
        for (int b = 0; b < ReqW; b++) req_in_data[d][t][b] = $urandom;
        for (int b = 0; b < RspW; b++) rsp_in_data[d][t][b] = $urandom;
      end
    aw_ready = p(density + 20); w_ready = p(density + 20); ar_ready = p(density + 20);
    b_valid = p(density); r_valid = p(density); r_last = p(50);
    b_id = 16'($urandom); r_id = 16'($urandom);
    for (int i = 0; i < AxiDW / 32; i++) r_data[i*32 +: 32] = $urandom;
  endtask

  initial begin
    if (!$value$plusargs("CYCLES=%d", ncycles)) ncycles = 20000;
    if (!$value$plusargs("DENSITY=%d", density)) density = 50;
    randomize_inputs();
    repeat (3) @(negedge clk);
    rst_n = 1;
    for (cycle = 0; cycle < ncycles && fails == 0; cycle++) begin
      @(negedge clk);
      randomize_inputs();
      #0.5;
      `SAME(sleeping) `SAME(illegal) `SAME(dma_ready) `SAME(dma_done)
      `SAME(rqo_valid) `SAME(rqi_ready) `SAME(rso_valid) `SAME(rsi_ready)
      `SAME(rqo_data) `SAME(rso_data)
      `SAME(aw_id) `SAME(aw_addr) `SAME(aw_len) `SAME(aw_size) `SAME(aw_valid)
      // W's payload only with its valid, and only the bytes its strobe enables: the DMA
      // backend's w_data_o is a part-select of its run buffer (mp_dma.sv) that reaches
      // past the buffer's end, idle or at a short line's disabled bytes, and Verilator
      // reads that as whatever host memory follows, differently in each model
      `SAME(w_valid) `SAME(b_ready)
      if (a_w_valid) begin
        `SAME(w_strb) `SAME(w_last)
        for (int i = 0; i < AxiDW / 8; i++) a_w_bytes[i] = a_w_strb[i] ? a_w_data[i*8 +: 8] : 8'h0;
        for (int i = 0; i < AxiDW / 8; i++) b_w_bytes[i] = b_w_strb[i] ? b_w_data[i*8 +: 8] : 8'h0;
        `SAME(w_bytes)
      end
      `SAME(ar_id) `SAME(ar_addr) `SAME(ar_len) `SAME(ar_size) `SAME(ar_valid) `SAME(r_ready)
      if (|tile_diff) begin
        $display("FAIL cycle %0d: the inputs of tiles %b differ", cycle, tile_diff);
        fails++;
      end
    end
    $display("%s: %0d cycles at density %0d, %0d differences",
             fails == 0 ? "PASS" : "FAIL", cycle, density, fails);
    $finish;
  end
endmodule
