// The tile's instruction path (IC-001, IC-L0-001, IC-L1-001, D-0004).
//
// mp_l0: a core's private L0 — four fully associative 256-bit lines looked up
// combinationally in series with the single-stage core, and a prefetcher
// (D-0017 item 1, D-0024): it scans the executing line from the PC on for the
// first backward conditional branch or jal, registers that target's line, and
// requests it ahead of the next line when the L0 lacks it. One request is in
// the L1 at a time. Flip-flops stand in for the paper's latch-based SCM
// (D-0009 item 1).
module mp_l0 #(
  parameter int unsigned NumLines = 4,        // PRM-L0-001
  localparam int unsigned LW = 256,
  localparam int unsigned LAW = 27            // line address: pc[31:5]
) (
  input  logic           clk_i,
  input  logic           rst_ni,
  input  logic           flush_i,
  // core
  input  logic [31:0]    addr_i,
  input  logic           req_i,
  output logic [31:0]    data_o,
  output logic           valid_o,
  // refill request to the L1
  output logic           l1_req_valid_o,
  input  logic           l1_req_ready_i,
  output logic [LAW-1:0] l1_req_addr_o,
  // refill response, broadcast by the L1 to the L0s it names
  input  logic           l1_rsp_valid_i,
  input  logic [LAW-1:0] l1_rsp_addr_i,
  input  logic [LW-1:0]  l1_rsp_data_i
);
  localparam int unsigned IW = (NumLines > 1) ? $clog2(NumLines) : 1;

  logic [NumLines-1:0]          valid_q;
  logic [NumLines-1:0][LAW-1:0] tag_q;
  logic [NumLines-1:0][LW-1:0]  line_q;
  logic [IW-1:0]                victim_q;
  logic                         pend_q;     // a request is in the L1
  logic [LAW-1:0]               pend_addr_q;

  logic [LAW-1:0]      cur_line, next_line;
  logic [NumLines-1:0] hit_vec, next_vec;
  logic [IW-1:0]       hit_idx;
  logic                hit, next_hit;
  assign cur_line  = addr_i[31:5];
  assign next_line = cur_line + 1'b1;

  always_comb begin
    hit_idx = '0;
    for (int unsigned i = 0; i < NumLines; i++) begin
      hit_vec[i]  = valid_q[i] && tag_q[i] == cur_line;
      next_vec[i] = valid_q[i] && tag_q[i] == next_line;
      if (hit_vec[i]) hit_idx = IW'(i);
    end
  end
  assign hit      = |hit_vec;
  assign next_hit = |next_vec;
  assign valid_o  = req_i && hit;
  assign data_o   = line_q[hit_idx][32*addr_i[4:2] +: 32];

  // the scan: the first predictable target at or after the PC in this line
  logic           scan_found;
  logic [31:0]    scan_target;
  always_comb begin
    scan_found  = 1'b0;
    scan_target = '0;
    for (int j = 7; j >= 0; j--) begin
      logic [31:0] inst, pc;
      inst = line_q[hit_idx][32*j +: 32];
      pc   = {cur_line, 3'(j), 2'b00};
      if (3'(j) >= addr_i[4:2]) begin
        if (inst[6:0] == 7'b1100011 && inst[31]) begin              // backward branch
          scan_found  = 1'b1;
          scan_target = pc + {{20{inst[31]}}, inst[7], inst[30:25], inst[11:8], 1'b0};
        end else if (inst[6:0] == 7'b1101111) begin                 // jal
          scan_found  = 1'b1;
          scan_target = pc + {{12{inst[31]}}, inst[19:12], inst[20], inst[30:21], 1'b0};
        end
      end
    end
  end
  // registered, so the scan stays off the fetch and the L1 request paths; a
  // prefetch waits until the current line has been scanned once
  logic           tgt_valid_q, scanned_q;
  logic [LAW-1:0] tgt_line_q, scanned_line_q;
  logic           scanned;
  assign scanned = scanned_q && scanned_line_q == cur_line;
  logic           tgt_have;
  always_comb begin
    tgt_have = pend_q && pend_addr_q == tgt_line_q;
    for (int unsigned i = 0; i < NumLines; i++)
      if (valid_q[i] && tag_q[i] == tgt_line_q) tgt_have = 1'b1;
  end

  // a demand miss first, then a predicted target, then the next line
  logic           want;
  logic [LAW-1:0] want_addr;
  always_comb begin
    want      = 1'b0;
    want_addr = cur_line;
    if (req_i && !hit) begin
      want = 1'b1;
    end else if (req_i && hit && scanned && tgt_valid_q && !tgt_have && tgt_line_q != cur_line) begin
      want = 1'b1; want_addr = tgt_line_q;
    end else if (req_i && hit && scanned && !next_hit) begin
      want = 1'b1; want_addr = next_line;
    end
  end
  assign l1_req_valid_o = want && !pend_q;
  assign l1_req_addr_o  = want_addr;

  // the victim is never the line being executed
  logic [IW-1:0] victim;
  always_comb begin
    victim = victim_q;
    if (hit && hit_idx == victim_q) victim = (victim_q == IW'(NumLines-1)) ? '0 : victim_q + 1'b1;
  end

  logic fill;
  assign fill = pend_q && l1_rsp_valid_i && l1_rsp_addr_i == pend_addr_q;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_q  <= '0;
      victim_q <= '0;
      pend_q   <= 1'b0;
      tgt_valid_q <= 1'b0;
      tgt_line_q  <= '0;
      scanned_q   <= 1'b0;
      scanned_line_q <= '0;
    end else begin
      tgt_valid_q    <= req_i && hit && scan_found;
      scanned_q      <= req_i && hit;
      scanned_line_q <= cur_line;
      if (req_i && hit && scan_found) tgt_line_q <= scan_target[31:5];
      if (l1_req_valid_o && l1_req_ready_i) begin
        pend_q      <= 1'b1;
      end else if (fill) begin
        pend_q <= 1'b0;
      end
      if (fill) begin
        valid_q[victim] <= 1'b1;
        victim_q        <= (victim == IW'(NumLines-1)) ? '0 : victim + 1'b1;
      end
      if (flush_i) valid_q <= '0;
    end
  end
  always_ff @(posedge clk_i) begin
    if (l1_req_valid_o && l1_req_ready_i) pend_addr_q <= want_addr;
    if (fill) begin
      tag_q[victim]  <= l1_rsp_addr_i;
      line_q[victim] <= l1_rsp_data_i;
    end
  end
endmodule

// mp_l1i: the tile's shared L1 instruction cache, the paper's "Serial L1"
// (IC-L1-001, D-0004): 2 KiB, two ways of 256-bit lines, tags in flip-flops
// (for the paper's latches, D-0009), both ways' data merged in one SRAM. The
// lookup is serial — tags in the request cycle, then only the hit way's data —
// and pipelined, one lookup per cycle. A miss refills over the tile's AXI port
// as one 256-bit read; requests for the line while it is in flight join it,
// and the refill answers all of them at once. One refill at a time and a
// per-set round-robin victim are this tree's choices (Q-010, D-0008).
module mp_l1i #(
  parameter int unsigned NumL0   = 4,
  parameter int unsigned NumSets = 32,         // PRM-L1I-001: 2 KiB / 2 ways / 32 B
  parameter int unsigned AxiDW   = 512,
  localparam int unsigned LW  = 256,
  localparam int unsigned LAW = 27,
  localparam int unsigned SetW = (NumSets > 1) ? $clog2(NumSets) : 1,
  localparam int unsigned TagW = LAW - SetW,
  localparam int unsigned RW   = (NumL0 > 1) ? $clog2(NumL0) : 1
) (
  input  logic                      clk_i,
  input  logic                      rst_ni,
  // the L0s
  input  logic [NumL0-1:0]          req_valid_i,
  output logic [NumL0-1:0]          req_ready_o,
  input  logic [NumL0-1:0][LAW-1:0] req_addr_i,
  output logic [NumL0-1:0]          rsp_valid_o,
  output logic [LAW-1:0]            rsp_addr_o,
  output logic [LW-1:0]             rsp_data_o,
  // refill: one-beat AXI reads, issued by the tile's AXI adapter
  output logic                      refill_valid_o,
  input  logic                      refill_ready_i,
  output logic [31:0]               refill_addr_o,
  input  logic                      refill_rsp_valid_i,
  output logic                      refill_rsp_ready_o,
  input  logic [AxiDW-1:0]          refill_rsp_data_i
);
  logic [1:0][NumSets-1:0]           tvalid_q;
  logic [1:0][NumSets-1:0][TagW-1:0] tag_q;
  logic [NumSets-1:0]                lru_q;      // the way the next refill of the set replaces

  // the one refill in flight
  logic             mshr_q, mshr_sent_q;
  logic [LAW-1:0]   mshr_addr_q;
  logic [NumL0-1:0] mshr_wait_q;
  logic             mshr_way_q;

  // stage B: the data read issued last cycle
  logic             b_valid_q;
  logic [NumL0-1:0] b_mask_q;
  logic [LAW-1:0]   b_addr_q;

  // the refill returning claims the SRAM and the response bus this cycle
  logic refill_now;
  assign refill_rsp_ready_o = mshr_q && mshr_sent_q && !b_valid_q;
  assign refill_now         = refill_rsp_valid_i && refill_rsp_ready_o;

  // stage A: arbitrate one L0, look up its tags
  logic [NumL0-1:0] arb_gnt;
  logic [RW-1:0]    arb_idx;
  logic             arb_valid, a_fire;
  logic [LAW-1:0]   a_addr;
  logic [SetW-1:0]  a_set;
  logic [TagW-1:0]  a_tag;
  logic [1:0]       a_hitw;
  logic             a_hit, a_join, a_alloc, a_accept;

  assign a_addr = req_addr_i[arb_idx];
  assign a_set  = a_addr[SetW-1:0];
  assign a_tag  = a_addr[LAW-1:SetW];
  for (genvar w = 0; w < 2; w++) begin : g_way
    assign a_hitw[w] = tvalid_q[w][a_set] && tag_q[w][a_set] == a_tag;
  end
  assign a_hit    = |a_hitw;
  assign a_join   = !a_hit && mshr_q && mshr_addr_q == a_addr;
  assign a_alloc  = !a_hit && !mshr_q;
  assign a_accept = arb_valid && !refill_now && (a_hit || a_join || a_alloc);
  assign a_fire   = a_accept;

  mp_rr_arb #(.N(NumL0)) i_arb (
    .clk_i, .rst_ni,
    .req_i     (req_valid_i),
    .advance_i (a_fire),
    .gnt_o     (arb_gnt),
    .idx_o     (arb_idx),
    .valid_o   (arb_valid)
  );
  assign req_ready_o = a_fire ? arb_gnt : '0;

  // the data SRAM: both ways merged, {way, set}
  logic              sram_ce, sram_we;
  logic [SetW:0]     sram_addr;
  logic [LW-1:0]     sram_rdata, refill_line;
  assign refill_line = refill_rsp_data_i[(mshr_addr_q[0] ? LW : 0) +: LW];
  always_comb begin
    if (refill_now) begin
      sram_ce = 1'b1; sram_we = 1'b1; sram_addr = {mshr_way_q, mshr_addr_q[SetW-1:0]};
    end else begin
      sram_ce = a_fire && a_hit; sram_we = 1'b0; sram_addr = {a_hitw[1], a_set};
    end
  end
  mp_sram #(.Words(2*NumSets), .Width(LW)) i_data (
    .clk_i,
    .ce_i    (sram_ce),
    .we_i    (sram_we),
    .addr_i  (sram_addr),
    .wdata_i (refill_line),
    .be_i    ({(LW/8){1'b1}}),
    .rdata_o (sram_rdata)
  );

  // responses: last cycle's hit, or the refill answering every waiting L0
  always_comb begin
    rsp_valid_o = '0;
    rsp_addr_o  = b_addr_q;
    rsp_data_o  = sram_rdata;
    if (refill_now) begin
      rsp_valid_o = mshr_wait_q | ((a_fire && a_join) ? arb_gnt : '0);
      rsp_addr_o  = mshr_addr_q;
      rsp_data_o  = refill_line;
    end else if (b_valid_q) begin
      rsp_valid_o = b_mask_q;
    end
  end

  assign refill_valid_o = mshr_q && !mshr_sent_q;
  assign refill_addr_o  = {mshr_addr_q, 5'b0};

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      tvalid_q    <= '0;
      lru_q       <= '0;
      mshr_q      <= 1'b0;
      mshr_sent_q <= 1'b0;
      mshr_wait_q <= '0;
      b_valid_q   <= 1'b0;
    end else begin
      b_valid_q <= a_fire && a_hit;
      if (refill_valid_o && refill_ready_i) mshr_sent_q <= 1'b1;
      if (refill_now) begin
        mshr_q      <= 1'b0;
        mshr_sent_q <= 1'b0;
        mshr_wait_q <= '0;
        tvalid_q[mshr_way_q][mshr_addr_q[SetW-1:0]] <= 1'b1;
        lru_q[mshr_addr_q[SetW-1:0]] <= !mshr_way_q;
      end else if (a_fire && a_alloc) begin
        mshr_q      <= 1'b1;
        mshr_wait_q <= arb_gnt;
      end else if (a_fire && a_join) begin
        mshr_wait_q <= mshr_wait_q | arb_gnt;
      end
    end
  end
  always_ff @(posedge clk_i) begin
    b_mask_q <= arb_gnt;
    b_addr_q <= a_addr;
    if (refill_now) tag_q[mshr_way_q][mshr_addr_q[SetW-1:0]] <= mshr_addr_q[LAW-1:SetW];
    if (a_fire && a_alloc && !refill_now) begin
      mshr_addr_q <= a_addr;
      // an invalid way first, else the set's round-robin way
      mshr_way_q  <= !tvalid_q[0][a_set] ? 1'b0 : !tvalid_q[1][a_set] ? 1'b1 : lru_q[a_set];
    end
  end
endmodule
