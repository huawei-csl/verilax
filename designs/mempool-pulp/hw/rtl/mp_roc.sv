// A group's read-only cache on the AXI tree (ROC-CACHE-001, ROC-PIPE-001,
// D-0017 item 3): 8 KiB of 512-bit lines, 2 ways x 64 sets, between the
// group's AXI node and its upstream port.
//
// A read inside one of the four software-set regions [start, end) is
// cacheable; every other read and every write takes the bypass, unchanged but
// for one ID bit the cache prepends upstream (0: bypass, 1: its own refill).
// Every transaction here is single-beat and a line is one beat (D-0019), so a
// response carries the whole line and the requester picks its word, as it
// does from the bypass.
//
// The four stages of ROC-PIPE-001:
//   1. AXI to cache  — the AR register (`l_*`) and the R arbiter at the end
//   2. lookup        — the tag compare on `l_*`, tags in flip-flops
//   3. handler       — a hit reads the data array into the hit FIFO; a miss
//                      joins the miss slot holding its line, or takes a free
//                      one, and waits in the waiter buffer
//   4. refill        — a slot's AR upstream, and its line written back into
//                      the data array and kept in the slot until its waiters
//                      have drained
// Up to NumMiss misses are outstanding (four, interim until VER-AXI-001).
// ROC-ORD-001: a request whose ID matches a waiting one stalls in stage 1, so
// a hit never overtakes an earlier miss with its ID. A flush blocks new
// cacheable reads until no miss is in flight, then invalidates every line.
module mp_roc #(
  parameter int unsigned SIdW     = 8,
  parameter int unsigned AxiDW    = 512,
  parameter int unsigned NumSets  = 64,
  parameter int unsigned NumMiss  = 4,
  parameter int unsigned NumWait  = 16,
  localparam int unsigned MIdW    = SIdW + 1,
  localparam int unsigned OffW    = $clog2(AxiDW / 8),
  localparam int unsigned SetW    = $clog2(NumSets),
  localparam int unsigned TagW    = 32 - OffW - SetW,
  localparam int unsigned MW      = (NumMiss > 1) ? $clog2(NumMiss) : 1,
  localparam int unsigned WW      = (NumWait > 1) ? $clog2(NumWait) : 1
) (
  input  logic                  clk_i,
  input  logic                  rst_ni,
  // the regions and the flush, from the system's control registers (D-0013)
  input  logic [3:0][31:0]      region_start_i,
  input  logic [3:0][31:0]      region_end_i,
  input  logic                  flush_i,
  // from the group's AXI node
  input  logic [SIdW-1:0]       s_aw_id_i,
  input  logic [31:0]           s_aw_addr_i,
  input  logic [2:0]            s_aw_size_i,
  input  logic                  s_aw_valid_i,
  output logic                  s_aw_ready_o,
  input  logic [AxiDW-1:0]      s_w_data_i,
  input  logic [AxiDW/8-1:0]    s_w_strb_i,
  input  logic                  s_w_valid_i,
  output logic                  s_w_ready_o,
  output logic [SIdW-1:0]       s_b_id_o,
  output logic                  s_b_valid_o,
  input  logic                  s_b_ready_i,
  input  logic [SIdW-1:0]       s_ar_id_i,
  input  logic [31:0]           s_ar_addr_i,
  input  logic [2:0]            s_ar_size_i,
  input  logic                  s_ar_valid_i,
  output logic                  s_ar_ready_o,
  output logic [SIdW-1:0]       s_r_id_o,
  output logic [AxiDW-1:0]      s_r_data_o,
  output logic                  s_r_valid_o,
  input  logic                  s_r_ready_i,
  // upstream
  output logic [MIdW-1:0]       m_aw_id_o,
  output logic [31:0]           m_aw_addr_o,
  output logic [2:0]            m_aw_size_o,
  output logic                  m_aw_valid_o,
  input  logic                  m_aw_ready_i,
  output logic [AxiDW-1:0]      m_w_data_o,
  output logic [AxiDW/8-1:0]    m_w_strb_o,
  output logic                  m_w_valid_o,
  input  logic                  m_w_ready_i,
  input  logic [MIdW-1:0]       m_b_id_i,
  input  logic                  m_b_valid_i,
  output logic                  m_b_ready_o,
  output logic [MIdW-1:0]       m_ar_id_o,
  output logic [31:0]           m_ar_addr_o,
  output logic [2:0]            m_ar_size_o,
  output logic                  m_ar_valid_o,
  input  logic                  m_ar_ready_i,
  input  logic [MIdW-1:0]       m_r_id_i,
  input  logic [AxiDW-1:0]      m_r_data_i,
  input  logic                  m_r_valid_i,
  output logic                  m_r_ready_o
);
  // ------------------------------------------------------ writes: the bypass
  assign m_aw_id_o    = {1'b0, s_aw_id_i};
  assign m_aw_addr_o  = s_aw_addr_i;
  assign m_aw_size_o  = s_aw_size_i;
  assign m_aw_valid_o = s_aw_valid_i;
  assign s_aw_ready_o = m_aw_ready_i;
  assign m_w_data_o   = s_w_data_i;
  assign m_w_strb_o   = s_w_strb_i;
  assign m_w_valid_o  = s_w_valid_i;
  assign s_w_ready_o  = m_w_ready_i;
  assign s_b_id_o     = m_b_id_i[SIdW-1:0];
  assign s_b_valid_o  = m_b_valid_i;
  assign m_b_ready_o  = s_b_ready_i;

  // ------------------------------------------------------------ the state
  logic [NumSets-1:0][1:0]           valid_q;
  logic [NumSets-1:0][1:0][TagW-1:0] tag_q;
  logic [NumSets-1:0]                victim_q;      // per-set round-robin

  logic [NumMiss-1:0]                ms_valid_q, ms_issued_q, ms_filled_q;
  logic [NumMiss-1:0][31-OffW:0]     ms_line_q;
  logic [NumMiss-1:0][AxiDW-1:0]     ms_data_q;

  logic [NumWait-1:0]                wt_valid_q;
  logic [NumWait-1:0][SIdW-1:0]      wt_id_q;
  logic [NumWait-1:0][MW-1:0]        wt_ms_q;

  logic                              flush_pending_q;

  // stage 1: the AR register
  logic                l_valid_q, l_cacheable_q;
  logic [SIdW-1:0]     l_id_q;
  logic [31:0]         l_addr_q;
  logic [2:0]          l_size_q;

  // ----------------------------------------------------------- stage 2
  logic [SetW-1:0]     l_set;
  logic [TagW-1:0]     l_tag;
  logic [31-OffW:0]    l_line;
  logic [1:0]          l_hitw;
  logic                l_hit, l_id_waits;
  logic [MW-1:0]       l_ms_match, ms_free;
  logic                l_ms_hit, ms_any_free;
  logic [WW-1:0]       wt_free;
  logic                wt_any_free;

  assign l_set  = l_addr_q[OffW +: SetW];
  assign l_tag  = l_addr_q[31 -: TagW];
  assign l_line = l_addr_q[31:OffW];
  for (genvar w = 0; w < 2; w++) begin : g_cmp
    assign l_hitw[w] = valid_q[l_set][w] && tag_q[l_set][w] == l_tag;
  end
  assign l_hit = |l_hitw;

  always_comb begin
    l_id_waits = 1'b0;
    for (int i = 0; i < NumWait; i++)
      if (wt_valid_q[i] && wt_id_q[i] == l_id_q) l_id_waits = 1'b1;
    l_ms_hit = 1'b0; l_ms_match = '0;
    for (int i = 0; i < NumMiss; i++)
      if (ms_valid_q[i] && !ms_filled_q[i] && ms_line_q[i] == l_line) begin
        l_ms_hit = 1'b1; l_ms_match = MW'(i);
      end
    ms_any_free = 1'b0; ms_free = '0;
    for (int i = NumMiss - 1; i >= 0; i--)
      if (!ms_valid_q[i]) begin ms_any_free = 1'b1; ms_free = MW'(i); end
    wt_any_free = 1'b0; wt_free = '0;
    for (int i = NumWait - 1; i >= 0; i--)
      if (!wt_valid_q[i]) begin wt_any_free = 1'b1; wt_free = WW'(i); end
  end

  // ------------------------------------------------- the data array, hits
  localparam int unsigned HD = 2;                 // the hit FIFO's depth
  logic [HD-1:0]                hf_valid_q;
  logic [HD-1:0][SIdW-1:0]      hf_id_q;
  logic [HD-1:0][AxiDW-1:0]     hf_data_q;
  logic                         rd_q;             // a hit read issued last cycle
  logic [SIdW-1:0]              rd_id_q;
  logic                         hf_pop;

  logic                         refill_fire;
  logic [MW-1:0]                refill_ms;
  logic                         refill_way;
  logic [SetW-1:0]              refill_set;

  logic                         sram_ce, sram_we;
  logic [SetW:0]                sram_addr;
  logic [AxiDW-1:0]             sram_rdata;

  // ------------------------------------------------------- stage 1 decisions
  logic l_bypass_go, l_hit_go, l_miss_go, l_done, hit_room;
  logic byp_ar_valid, byp_ar_ready, ref_ar_valid, ref_ar_ready;
  logic [MW-1:0] ref_ms;

  assign hit_room = (32'(hf_valid_q[0]) + 32'(hf_valid_q[1]) + 32'(rd_q)
                     - 32'(hf_pop)) < HD;
  assign byp_ar_valid = l_valid_q && !l_cacheable_q && !l_id_waits;
  assign l_bypass_go  = byp_ar_valid && byp_ar_ready;
  assign l_hit_go     = l_valid_q && l_cacheable_q && !l_id_waits && l_hit
                        && hit_room && !refill_fire;
  assign l_miss_go    = l_valid_q && l_cacheable_q && !l_id_waits && !l_hit && wt_any_free
                        && (l_ms_hit || ms_any_free);
  assign l_done       = l_bypass_go || l_hit_go || l_miss_go;

  logic s_cacheable;
  always_comb begin
    s_cacheable = 1'b0;
    for (int i = 0; i < 4; i++)
      if (s_ar_addr_i >= region_start_i[i] && s_ar_addr_i < region_end_i[i])
        s_cacheable = 1'b1;
  end
  // a flush in waiting holds back new cacheable reads, not the bypass
  assign s_ar_ready_o = (!l_valid_q || l_done) && !(flush_pending_q && s_cacheable);

  // -------------------------------------------------- AR upstream: refills first
  always_comb begin
    ref_ar_valid = 1'b0; ref_ms = '0;
    for (int i = NumMiss - 1; i >= 0; i--)
      if (ms_valid_q[i] && !ms_issued_q[i]) begin ref_ar_valid = 1'b1; ref_ms = MW'(i); end
  end
  assign ref_ar_ready = m_ar_ready_i;
  assign byp_ar_ready = m_ar_ready_i && !ref_ar_valid;
  assign m_ar_valid_o = ref_ar_valid || byp_ar_valid;
  assign m_ar_id_o    = ref_ar_valid ? {1'b1, SIdW'(ref_ms)} : {1'b0, l_id_q};
  assign m_ar_addr_o  = ref_ar_valid ? {ms_line_q[ref_ms], {OffW{1'b0}}} : l_addr_q;
  assign m_ar_size_o  = ref_ar_valid ? 3'($clog2(AxiDW / 8)) : l_size_q;

  // --------------------------------------- R upstream: refills always taken
  logic m_r_refill;
  assign m_r_refill  = m_r_valid_i && m_r_id_i[SIdW];
  assign refill_fire = m_r_refill;
  assign refill_ms   = MW'(m_r_id_i[MW-1:0]);
  assign refill_set  = ms_line_q[refill_ms][SetW-1:0];
  assign refill_way  = !valid_q[refill_set][0] ? 1'b0 :
                       !valid_q[refill_set][1] ? 1'b1 : victim_q[refill_set];

  always_comb begin
    if (refill_fire) begin
      sram_ce = 1'b1; sram_we = 1'b1; sram_addr = {refill_way, refill_set};
    end else begin
      sram_ce = l_hit_go; sram_we = 1'b0; sram_addr = {l_hitw[1], l_set};
    end
  end
  mp_sram #(.Words(2 * NumSets), .Width(AxiDW)) i_data (
    .clk_i   (clk_i),
    .ce_i    (sram_ce),
    .we_i    (sram_we),
    .addr_i  (sram_addr),
    .wdata_i (m_r_data_i),
    .be_i    ('1),
    .rdata_o (sram_rdata)
  );

  // ---------------------------------------- R to the node: bypass, drain, hit
  logic          dr_valid;
  logic [WW-1:0] dr_w;
  always_comb begin
    dr_valid = 1'b0; dr_w = '0;
    for (int i = NumWait - 1; i >= 0; i--)
      if (wt_valid_q[i] && ms_filled_q[wt_ms_q[i]]) begin dr_valid = 1'b1; dr_w = WW'(i); end
  end
  logic r_byp, r_drain, r_hit;
  assign r_byp   = m_r_valid_i && !m_r_id_i[SIdW];
  assign r_drain = !r_byp && dr_valid;
  assign r_hit   = !r_byp && !dr_valid && hf_valid_q[0];
  assign m_r_ready_o = m_r_refill || (r_byp && s_r_ready_i);
  assign s_r_valid_o = r_byp || dr_valid || hf_valid_q[0];
  assign s_r_id_o    = r_byp ? m_r_id_i[SIdW-1:0] : r_drain ? wt_id_q[dr_w] : hf_id_q[0];
  assign s_r_data_o  = r_byp ? m_r_data_i : r_drain ? ms_data_q[wt_ms_q[dr_w]] : hf_data_q[0];
  assign hf_pop      = r_hit && s_r_ready_i;

  // --------------------------------------------------------------- update
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_q <= '0; tag_q <= '0; victim_q <= '0;
      ms_valid_q <= '0; ms_issued_q <= '0; ms_filled_q <= '0; ms_line_q <= '0; ms_data_q <= '0;
      wt_valid_q <= '0; wt_id_q <= '0; wt_ms_q <= '0;
      flush_pending_q <= 1'b0;
      l_valid_q <= 1'b0; l_cacheable_q <= 1'b0; l_id_q <= '0; l_addr_q <= '0; l_size_q <= '0;
      hf_valid_q <= '0; hf_id_q <= '0; hf_data_q <= '0; rd_q <= 1'b0; rd_id_q <= '0;
    end else begin
      // stage 1
      if (s_ar_valid_i && s_ar_ready_o) begin
        l_valid_q <= 1'b1; l_cacheable_q <= s_cacheable;
        l_id_q <= s_ar_id_i; l_addr_q <= s_ar_addr_i; l_size_q <= s_ar_size_i;
      end else if (l_done) begin
        l_valid_q <= 1'b0;
      end
      // a miss: join or allocate, and wait
      if (l_miss_go) begin
        wt_valid_q[wt_free] <= 1'b1;
        wt_id_q[wt_free]    <= l_id_q;
        wt_ms_q[wt_free]    <= l_ms_hit ? l_ms_match : ms_free;
        if (!l_ms_hit) begin
          ms_valid_q[ms_free]  <= 1'b1;
          ms_issued_q[ms_free] <= 1'b0;
          ms_filled_q[ms_free] <= 1'b0;
          ms_line_q[ms_free]   <= l_line;
        end
      end
      if (ref_ar_valid && ref_ar_ready) ms_issued_q[ref_ms] <= 1'b1;
      // a refill: the line into the array and the slot
      if (refill_fire) begin
        ms_filled_q[refill_ms] <= 1'b1;
        ms_data_q[refill_ms]   <= m_r_data_i;
        valid_q[refill_set][refill_way] <= 1'b1;
        tag_q[refill_set][refill_way]   <= ms_line_q[refill_ms][31-OffW -: TagW];
        if (valid_q[refill_set] == 2'b11) victim_q[refill_set] <= ~victim_q[refill_set];
      end
      // a waiter drained; its slot frees when it was the last
      if (r_drain && s_r_ready_i) begin
        automatic logic last = 1'b1;
        wt_valid_q[dr_w] <= 1'b0;
        for (int i = 0; i < NumWait; i++)
          if (i != int'(dr_w) && wt_valid_q[i] && wt_ms_q[i] == wt_ms_q[dr_w]) last = 1'b0;
        if (last) begin
          ms_valid_q[wt_ms_q[dr_w]]  <= 1'b0;
          ms_filled_q[wt_ms_q[dr_w]] <= 1'b0;
        end
      end
      // hits: the read lands in the FIFO a cycle later
      rd_q    <= l_hit_go;
      rd_id_q <= l_id_q;
      begin
        automatic logic [HD-1:0]           v = hf_valid_q;
        automatic logic [HD-1:0][SIdW-1:0] id = hf_id_q;
        automatic logic [HD-1:0][AxiDW-1:0] d = hf_data_q;
        if (hf_pop) begin
          v = {1'b0, v[HD-1:1]}; id = {SIdW'(0), id[HD-1:1]}; d = {AxiDW'(0), d[HD-1:1]};
        end
        if (rd_q) begin
          if (!v[0])      begin v[0] = 1'b1; id[0] = rd_id_q; d[0] = sram_rdata; end
          else            begin v[1] = 1'b1; id[1] = rd_id_q; d[1] = sram_rdata; end
        end
        hf_valid_q <= v; hf_id_q <= id; hf_data_q <= d;
      end
      // the flush
      if (flush_i) flush_pending_q <= 1'b1;
      if ((flush_pending_q || flush_i) && ms_valid_q == '0 && !(l_miss_go && !l_ms_hit)) begin
        valid_q <= '0;
        flush_pending_q <= 1'b0;
      end
    end
  end
endmodule
