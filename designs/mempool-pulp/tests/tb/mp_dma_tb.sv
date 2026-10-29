// The DMA chain in isolation (DMA-SW-001, DMA-BE-001, D-0004, D-0005): the
// frontend, the cluster distributor, two groups' distributors and their four
// backends of four tiles each — the design point's backend — against a byte
// model of the tiles' SPM and of an L2 behind each backend's AXI port. Both
// sides stall at random. Random byte-granular transfers, two queued at a
// time, are checked byte for byte against a reference copy, and so are the
// bursts' legality (64-byte aligned, inside one 4 KiB page, at most 256 beats)
// and the transfer ids. The launch-to-read-request latency of an idle engine
// is checked against the paper's 2 cycles + 1 per midend. Prints PASS or FAIL.
module mp_dma_tb;
  localparam int unsigned G     = 2;
  localparam int unsigned T     = 16;                       // tiles per group
  localparam int unsigned NBE   = 4;
  localparam int unsigned TPB   = T / NBE;
  localparam int unsigned NT    = G * T;
  localparam int unsigned RunW  = $clog2(NT);
  localparam int unsigned OffW  = RunW + 6;
  localparam int unsigned RowW  = 6;
  localparam int unsigned TW    = $clog2(T);
  localparam int unsigned BW    = 4;
  localparam int unsigned MetaW = 11;
  localparam int unsigned LineB = NT * 64;
  localparam int unsigned SpmB  = LineB << RowW;            // 128 KiB
  localparam int unsigned L2B   = 1 << 16;
  localparam logic [31:0] L2Base = 32'h8000_0000;
  localparam int unsigned DReqW = mp_dma_pkg::dma_req_w(RowW, RunW);
  localparam int unsigned TReqW = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW;
  localparam int unsigned TRspW = 32 + MetaW;
  localparam int unsigned L2Lat = 6;

  logic clk = 0, rst_n = 0;
  always #1 clk = ~clk;
  longint unsigned cycle = 0;
  always @(posedge clk) cycle <= cycle + 1;
  int errors = 0;

  // ------------------------------------------------------------------ DUT
  logic        reg_valid, reg_ready, reg_write, reg_rsp_valid;
  logic [11:0] reg_addr;
  logic [31:0] reg_wdata, reg_rsp_rdata;
  logic                    fd_valid, fd_ready, fd_done;
  logic [DReqW-1:0]        fd_req;
  logic [G-1:0]            gd_valid, gd_ready, gd_done;
  logic [G-1:0][DReqW-1:0] gd_req;

  mp_dma_front #(.NumTiles(NT), .RowW(RowW), .SpmBytes(SpmB)) i_front (
    .clk_i (clk), .rst_ni (rst_n),
    .reg_valid_i (reg_valid), .reg_ready_o (reg_ready), .reg_write_i (reg_write),
    .reg_addr_i (reg_addr), .reg_wdata_i (reg_wdata),
    .reg_rsp_valid_o (reg_rsp_valid), .reg_rsp_rdata_o (reg_rsp_rdata),
    .req_valid_o (fd_valid), .req_ready_i (fd_ready), .req_o (fd_req), .done_i (fd_done)
  );
  mp_dma_dist #(.NumChild(G), .RPC(T), .RowW(RowW), .RunW(RunW)) i_cdist (
    .clk_i (clk), .rst_ni (rst_n), .base_i ('0),
    .req_valid_i (fd_valid), .req_ready_o (fd_ready), .req_i (fd_req), .done_o (fd_done),
    .c_valid_o (gd_valid), .c_ready_i (gd_ready), .c_req_o (gd_req), .c_done_i (gd_done)
  );

  // the tiles' DMA ports, and each backend's AXI port, flattened by backend
  localparam int unsigned NBT = G * NBE;
  logic [NT-1:0]             tq_valid, tq_ready, ts_valid, ts_ready;
  logic [NT-1:0][TReqW-1:0]  tq_data;
  logic [NT-1:0][TRspW-1:0]  ts_data;
  logic [NBT-1:0][31:0]      aw_addr, ar_addr;
  logic [NBT-1:0][7:0]       aw_len, ar_len;
  logic [NBT-1:0]            aw_valid, aw_ready, w_valid, w_ready, w_last, b_valid, b_ready;
  logic [NBT-1:0]            ar_valid, ar_ready, r_valid, r_ready;
  logic [NBT-1:0][511:0]     w_data, r_data;
  logic [NBT-1:0][63:0]      w_strb;

  for (genvar g = 0; g < G; g++) begin : g_group
    logic [NBE-1:0]             be_valid, be_ready, be_done;
    logic [NBE-1:0][DReqW-1:0]  be_req;
    mp_dma_dist #(.NumChild(NBE), .RPC(TPB), .RowW(RowW), .RunW(RunW)) i_gdist (
      .clk_i (clk), .rst_ni (rst_n), .base_i ((OffW+1)'(g * T * 64)),
      .req_valid_i (gd_valid[g]), .req_ready_o (gd_ready[g]), .req_i (gd_req[g]),
      .done_o (gd_done[g]),
      .c_valid_o (be_valid), .c_ready_i (be_ready), .c_req_o (be_req), .c_done_i (be_done)
    );
    for (genvar b = 0; b < NBE; b++) begin : g_be
      localparam int unsigned I = g * NBE + b;
      localparam int unsigned F = g * T + b * TPB;           // its first tile
      mp_dma_be #(.TPB(TPB), .NumBanks(16), .RowW(RowW), .RunW(RunW), .TW(TW), .BW(BW),
                  .MetaW(MetaW), .AxiDW(512)) i_be (
        .clk_i (clk), .rst_ni (rst_n), .base_i ((OffW+1)'(F * 64)),
        .req_valid_i (be_valid[b]), .req_ready_o (be_ready[b]), .req_i (be_req[b]),
        .done_o (be_done[b]),
        .t_req_valid_o (tq_valid[F +: TPB]), .t_req_ready_i (tq_ready[F +: TPB]),
        .t_req_data_o  (tq_data [F +: TPB]),
        .t_rsp_valid_i (ts_valid[F +: TPB]), .t_rsp_ready_o (ts_ready[F +: TPB]),
        .t_rsp_data_i  (ts_data [F +: TPB]),
        .aw_addr_o (aw_addr[I]), .aw_len_o (aw_len[I]), .aw_valid_o (aw_valid[I]),
        .aw_ready_i (aw_ready[I]),
        .w_data_o (w_data[I]), .w_strb_o (w_strb[I]), .w_last_o (w_last[I]),
        .w_valid_o (w_valid[I]), .w_ready_i (w_ready[I]),
        .b_valid_i (b_valid[I]), .b_ready_o (b_ready[I]),
        .ar_addr_o (ar_addr[I]), .ar_len_o (ar_len[I]), .ar_valid_o (ar_valid[I]),
        .ar_ready_i (ar_ready[I]),
        .r_data_i (r_data[I]), .r_valid_i (r_valid[I]), .r_ready_o (r_ready[I])
      );
    end
  end

  // --------------------------------------------------------------- memories
  logic [7:0] spm [SpmB];
  logic [7:0] l2  [L2B];
  logic [7:0] spm_ref [SpmB];
  logic [7:0] l2_ref  [L2B];

  // the tiles: a request is taken when ready (random), answered 1-3 cycles on, in order
  typedef struct { longint unsigned due; logic [TRspW-1:0] rsp; } trsp_t;
  for (genvar t = 0; t < NT; t++) begin : g_tile
    trsp_t q[$];
    always @(posedge clk) begin
      if (!rst_n) begin
        tq_ready[t] <= 1'b0; ts_valid[t] <= 1'b0; q.delete();
      end else begin
        if (tq_valid[t] && tq_ready[t]) begin
          automatic logic [TReqW-1:0] d = tq_data[t];
          automatic logic [MetaW-1:0] meta = d[MetaW-1:0];
          automatic logic [31:0]      wd   = d[MetaW+4 +: 32];
          automatic logic [3:0]       be   = d[MetaW+36 +: 4];
          automatic logic             wen  = d[MetaW+40];
          automatic logic [BW-1:0]    word = d[MetaW+41 +: BW];
          automatic logic [RowW-1:0]  row  = d[MetaW+41+BW +: RowW];
          automatic int unsigned      a    = int'(row) * LineB + t * 64 + int'(word) * 4;
          automatic logic [31:0]      rd;
          automatic trsp_t r;
          for (int i = 0; i < 4; i++) begin
            rd[8*i +: 8] = spm[a + i];
            if (wen && be[i]) spm[a + i] = wd[8*i +: 8];
          end
          r.due = cycle + 1 + $urandom_range(0, 2); r.rsp = {rd, meta};
          q.push_back(r);
        end
        tq_ready[t] <= ($urandom_range(0, 3) != 0);
        ts_valid[t] <= 1'b0;
        if (q.size() != 0 && q[0].due <= cycle) begin
          ts_valid[t] <= 1'b1; ts_data[t] <= q[0].rsp;
          void'(q.pop_front());
        end
      end
    end
  end

  // each backend's L2 port: in-order bursts, checked for legality
  longint unsigned first_ar = 0;                            // the first AR presented
  always @(posedge clk) if (rst_n && |ar_valid && first_ar == 0) first_ar = cycle;
  typedef struct { longint unsigned due; logic [511:0] data; } beat_t;
  for (genvar i = 0; i < NBT; i++) begin : g_l2
    beat_t rq[$];
    longint unsigned bq[$];
    logic [31:0] waddr; int wleft; bit wopen;
    task automatic legal(input logic [31:0] a, input logic [7:0] len, input string ch);
      automatic logic [31:0] last = a + 64 * int'(len);
      if (a[5:0] != 0 || a[31:12] != last[31:12] || a < L2Base || last - L2Base >= L2B) begin
        $display("FAIL backend %0d %s burst %h len %0d illegal", i, ch, a, len);
        errors++;
      end
    endtask
    always @(posedge clk) begin
      if (!rst_n) begin
        ar_ready[i] <= 0; r_valid[i] <= 0; aw_ready[i] <= 0; w_ready[i] <= 0; b_valid[i] <= 0;
        wopen = 0; rq.delete(); bq.delete();
      end else begin
        if (ar_valid[i] && ar_ready[i]) begin
          legal(ar_addr[i], ar_len[i], "AR");
          for (int k = 0; k <= int'(ar_len[i]); k++) begin
            automatic beat_t bt;
            bt.due = cycle + L2Lat + k;
            for (int j = 0; j < 64; j++) bt.data[8*j +: 8] = l2[(ar_addr[i] - L2Base + 64 * k + j) % L2B];
            rq.push_back(bt);
          end
        end
        if (r_valid[i] && r_ready[i]) void'(rq.pop_front());
        if (aw_valid[i] && aw_ready[i]) begin
          legal(aw_addr[i], aw_len[i], "AW");
          waddr = aw_addr[i]; wleft = int'(aw_len[i]) + 1; wopen = 1;
        end
        if (w_valid[i] && w_ready[i]) begin
          if (!wopen) begin $display("FAIL backend %0d W before AW", i); errors++; end
          for (int j = 0; j < 64; j++)
            if (w_strb[i][j]) l2[(waddr - L2Base + j) % L2B] = w_data[i][8*j +: 8];
          waddr += 64; wleft--;
          if (w_last[i] != (wleft == 0)) begin $display("FAIL backend %0d W last", i); errors++; end
          if (wleft == 0) begin wopen = 0; bq.push_back(cycle + L2Lat); end
        end
        if (b_valid[i]) void'(bq.pop_front());
        ar_ready[i] <= ($urandom_range(0, 2) != 0);
        aw_ready[i] <= !wopen && ($urandom_range(0, 2) != 0);
        w_ready[i]  <= ($urandom_range(0, 2) != 0);
        r_valid[i]  <= 0;
        if (rq.size() != 0 && rq[0].due <= cycle && !(r_valid[i] && !r_ready[i])) begin
          r_valid[i] <= 1; r_data[i] <= rq[0].data;
        end else if (r_valid[i] && !r_ready[i]) r_valid[i] <= 1;
        b_valid[i] <= bq.size() != 0 && bq[0] <= cycle && !b_valid[i];
      end
    end
  end

  // ------------------------------------------------------- the register port
  task automatic reg_access(input logic wr, input logic [11:0] a, input logic [31:0] wd,
                            output logic [31:0] rd);
    @(negedge clk);
    reg_valid = 1; reg_write = wr; reg_addr = a; reg_wdata = wd;
    @(posedge clk);
    while (!reg_ready) @(posedge clk);
    @(negedge clk);
    reg_valid = 0;
    while (!reg_rsp_valid) @(negedge clk);
    rd = reg_rsp_rdata;
  endtask
  logic [31:0] next_id = 1;
  task automatic launch(input logic [31:0] dst, input logic [31:0] src, input logic [31:0] len,
                        output logic [31:0] id);
    logic [31:0] x;
    reg_access(1, 12'h000, src, x);
    reg_access(1, 12'h004, dst, x);
    reg_access(1, 12'h008, len, x);
    reg_access(0, 12'h014, '0, id);
    if (id != next_id) begin $display("FAIL launch id %0d, wanted %0d", id, next_id); errors++; end
    next_id++;
    for (int i = 0; i < int'(len); i++) begin                  // the reference copy
      if (src < SpmB) l2_ref[(dst - L2Base + i) % L2B] = spm_ref[src + i];
      else            spm_ref[dst + i] = l2_ref[(src - L2Base + i) % L2B];
    end
  endtask
  task automatic wait_done(input logic [31:0] id);
    logic [31:0] st;
    int n = 0;
    do begin reg_access(0, 12'h00C, '0, st); n++; end while ($signed(st - id) < 0 && n < 20000);
    if ($signed(st - id) < 0) begin $display("FAIL transfer %0d never completed", id); errors++; end
  endtask

  // a random transfer inside one half of both memories, so two queued never overlap
  task automatic random_transfer(input int half, output logic [31:0] id);
    int unsigned len, so, lo;
    case ($urandom_range(0, 3))
      0: len = $urandom_range(1, 8);
      1: len = $urandom_range(1, 300);
      default: len = $urandom_range(1, 3 * LineB);
    endcase
    so = half * SpmB / 2 + $urandom_range(0, SpmB / 2 - len);
    lo = half * L2B / 2 + $urandom_range(0, L2B / 2 - len);
    if ($urandom_range(0, 1)) launch(L2Base + lo, so, len, id);
    else                      launch(so, L2Base + lo, len, id);
  endtask

  initial begin
    logic [31:0] id0, id1, x;
    longint unsigned t_launch;
    reg_valid = 0; reg_write = 0; reg_addr = '0; reg_wdata = '0;
    for (int i = 0; i < SpmB; i++) begin spm[i] = 8'($urandom); spm_ref[i] = spm[i]; end
    for (int i = 0; i < L2B; i++)  begin l2[i]  = 8'($urandom); l2_ref[i]  = l2[i]; end
    repeat (3) @(posedge clk);
    rst_n = 1;

    // configuration reads 0; the latency of an idle engine, launch to read request
    reg_access(0, 12'h010, '0, x);
    if (x != 0) begin $display("FAIL configuration reads %h", x); errors++; end
    reg_access(1, 12'h000, L2Base + 32'h1234, x);
    reg_access(1, 12'h004, 32'h0000_0100, x);
    reg_access(1, 12'h008, 32'd100, x);
    @(negedge clk);
    reg_valid = 1; reg_write = 0; reg_addr = 12'h014;
    @(posedge clk);
    t_launch = cycle;
    @(negedge clk);
    reg_valid = 0;
    while (first_ar == 0) @(posedge clk);
    $display("launch to read request: %0d cycles", first_ar - t_launch);
    if (first_ar - t_launch != 5) begin
      $display("FAIL launch to read request %0d cycles, wanted 2 + 3 midends", first_ar - t_launch);
      errors++;
    end
    for (int i = 0; i < 100; i++) spm_ref[32'h100 + i] = l2_ref[32'h1234 + i];
    next_id = 2;
    wait_done(1);

    // random transfers, two queued at a time
    for (int n = 0; n < 150; n++) begin
      random_transfer(0, id0);
      random_transfer(1, id1);
      wait_done(id1);
    end
    for (int i = 0; i < SpmB; i++)
      if (spm[i] !== spm_ref[i]) begin $display("FAIL spm[%h] = %h, wanted %h", i, spm[i], spm_ref[i]); errors++; break; end
    for (int i = 0; i < L2B; i++)
      if (l2[i] !== l2_ref[i]) begin $display("FAIL l2[%h] = %h, wanted %h", i, l2[i], l2_ref[i]); errors++; break; end
    $display("%0d transfers in %0d cycles", next_id - 1, cycle);
    if (errors == 0) $display("PASS"); else $display("FAIL: %0d error(s)", errors);
    $finish;
  end
  initial begin
    #4000000;
    $display("FAIL timeout");
    $finish;
  end
endmodule
