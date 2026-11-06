// A group's read-only cache on the AXI tree (ROC-CACHE-001, ROC-PIPE-001,
// D-0017 item 3): 8 KiB of 512-bit lines, 2 ways x 64 sets, between the
// group's AXI node and its upstream port.
//
// LineBits sweeps the line for VER-AXI-001 (mempool:D-0034); at its default, the bus's
// width, everything below the next paragraph holds unchanged. A line wider
// than the bus is refilled by a burst of LineBits/AxiDW beats and answers with
// the beat holding the requested address. A narrower line answers with its own
// lanes only, the others zero; a cacheable read wider than a line (the tile's
// 256-bit refill on a 128-bit line) is taken as one cache request per line in
// stage 1, one after another, and its parts' responses are merged into one:
// a part whose line is still refilling makes the next one wait (ROC-ORD-001),
// and only one such split read is in the cache at a time.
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
  parameter int unsigned LineBits = AxiDW,                  // mempool:D-0034
  localparam int unsigned MIdW    = SIdW + 1,
  localparam int unsigned DW      = (LineBits > AxiDW) ? LineBits : AxiDW,   // a line as stored
  localparam int unsigned Beats   = (LineBits > AxiDW) ? LineBits / AxiDW : 1,
  localparam int unsigned NSel    = (LineBits > AxiDW) ? Beats : AxiDW / LineBits,
  localparam int unsigned SelW    = (NSel > 1) ? $clog2(NSel) : 1,
  localparam int unsigned BeatOffW = $clog2(AxiDW / 8),
  localparam int unsigned OffW    = $clog2(LineBits / 8),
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
  output logic [7:0]            m_ar_len_o,
  output logic                  m_ar_valid_o,
  input  logic                  m_ar_ready_i,
  input  logic [MIdW-1:0]       m_r_id_i,
  input  logic [AxiDW-1:0]      m_r_data_i,
  input  logic                  m_r_last_i,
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
  logic [NumMiss-1:0][DW-1:0]        ms_data_q;

  logic [NumWait-1:0]                wt_valid_q;
  logic [NumWait-1:0][SIdW-1:0]      wt_id_q;
  logic [NumWait-1:0][MW-1:0]        wt_ms_q;
  logic [NumWait-1:0]                wt_mp_q;       // a part of a split read
  logic [NumWait-1:0][SelW-1:0]      wt_sel_q;      // its beat, or its lanes

  logic                              flush_pending_q;

  // stage 1: the AR register
  logic                l_valid_q, l_cacheable_q;
  logic [SIdW-1:0]     l_id_q;
  logic [31:0]         l_addr_q;
  logic [2:0]          l_size_q;
  logic [3:0]          l_parts_q;      // parts of a split read left, this one included
  logic                l_mp_q;         // this read is split

  // the one split read in the cache, and its parts merged so far
  logic                sp_busy_q;
  logic [3:0]          sp_need_q, sp_got_q;
  logic [AxiDW-1:0]    sp_acc_q;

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
  logic [HD-1:0][DW-1:0]        hf_data_q;
  logic [HD-1:0]                hf_mp_q;
  logic [HD-1:0][SelW-1:0]      hf_sel_q;
  logic                         rd_q;             // a hit read issued last cycle
  logic [SIdW-1:0]              rd_id_q;
  logic                         rd_mp_q;
  logic [SelW-1:0]              rd_sel_q;
  logic                         hf_pop;
  logic [SelW-1:0]              l_sel;

  logic                         refill_fire, refill_wr;
  logic [MW-1:0]                refill_ms;
  logic [DW-1:0]                refill_line;
  logic                         refill_way;
  logic [SetW-1:0]              refill_set;

  logic                         sram_ce, sram_we;
  logic [SetW:0]                sram_addr;
  logic [DW-1:0]                sram_rdata;

  // ------------------------------------------------------- stage 1 decisions
  logic l_bypass_go, l_hit_go, l_miss_go, l_done, hit_room;
  logic byp_ar_valid, byp_ar_ready, ref_ar_valid, ref_ar_ready;
  logic [MW-1:0] ref_ms;

  assign hit_room = (32'(hf_valid_q[0]) + 32'(hf_valid_q[1]) + 32'(rd_q)
                     - 32'(hf_pop)) < HD;
  assign byp_ar_valid = l_valid_q && !l_cacheable_q && !l_id_waits;
  assign l_bypass_go  = byp_ar_valid && byp_ar_ready;
  assign l_hit_go     = l_valid_q && l_cacheable_q && !l_id_waits && l_hit
                        && hit_room && !refill_wr;
  assign l_miss_go    = l_valid_q && l_cacheable_q && !l_id_waits && !l_hit && wt_any_free
                        && (l_ms_hit || ms_any_free);
  assign l_done       = l_bypass_go || l_hit_go || l_miss_go;

  logic s_cacheable, s_split;
  always_comb begin
    s_cacheable = 1'b0;
    for (int i = 0; i < 4; i++)
      if (s_ar_addr_i >= region_start_i[i] && s_ar_addr_i < region_end_i[i])
        s_cacheable = 1'b1;
  end
  assign s_split = s_cacheable && (32'd1 << s_ar_size_i) > LineBits / 8;
  // a flush in waiting holds back new cacheable reads, not the bypass; a
  // split read waits for the one before it to be answered
  assign s_ar_ready_o = (!l_valid_q || (l_done && l_parts_q <= 4'd1))
                        && !(flush_pending_q && s_cacheable) && !(s_split && sp_busy_q);
  // the beat of a wide line, or the lanes of a narrow one, the read is for
  if (LineBits > AxiDW) begin : g_sel_beat
    assign l_sel = l_addr_q[BeatOffW +: SelW];
  end else if (LineBits < AxiDW) begin : g_sel_lane
    assign l_sel = l_addr_q[OffW +: SelW];
  end else begin : g_sel_none
    assign l_sel = '0;
  end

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
  assign m_ar_size_o  = ref_ar_valid ? 3'($clog2(((LineBits < AxiDW) ? LineBits : AxiDW) / 8))
                                     : l_size_q;
  assign m_ar_len_o   = ref_ar_valid ? 8'(Beats - 1) : 8'd0;

  // --------------------------------------- R upstream: refills always taken
  logic m_r_refill;
  assign m_r_refill  = m_r_valid_i && m_r_id_i[SIdW];
  assign refill_fire = m_r_refill;
  assign refill_wr   = m_r_refill && (Beats == 1 || m_r_last_i);   // the line's last beat
  assign refill_ms   = MW'(m_r_id_i[MW-1:0]);
  assign refill_set  = ms_line_q[refill_ms][SetW-1:0];
  assign refill_way  = !valid_q[refill_set][0] ? 1'b0 :
                       !valid_q[refill_set][1] ? 1'b1 : victim_q[refill_set];

  // a wide line's beats gather in its slot; the last completes it
  logic [7:0] rb_q;               // the refill beat expected next
  if (Beats > 1) begin : g_line_beats
    always_comb begin
      refill_line = ms_data_q[refill_ms];
      refill_line[rb_q[SelW-1:0]*AxiDW +: AxiDW] = m_r_data_i;
    end
  end else begin : g_line_one
    assign refill_line = DW'(m_r_data_i);
  end

  always_comb begin
    if (refill_wr) begin
      sram_ce = 1'b1; sram_we = 1'b1; sram_addr = {refill_way, refill_set};
    end else begin
      sram_ce = l_hit_go; sram_we = 1'b0; sram_addr = {l_hitw[1], l_set};
    end
  end
  mp_sram #(.Words(2 * NumSets), .Width(DW)) i_data (
    .clk_i   (clk_i),
    .ce_i    (sram_ce),
    .we_i    (sram_we),
    .addr_i  (sram_addr),
    .wdata_i (refill_line),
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
  // the requested beat of a wide line, or a narrow line's lanes
  function automatic logic [AxiDW-1:0] pick(input logic [DW-1:0] line, input logic [SelW-1:0] sel);
    logic [AxiDW-1:0] o;
    if (LineBits > AxiDW) o = line[sel*AxiDW +: AxiDW];
    else if (LineBits < AxiDW) begin
      o = '0;
      o[sel*LineBits +: LineBits] = line[sel*LineBits +: LineBits];
    end else o = line[AxiDW-1:0];
    return o;
  endfunction

  logic r_byp, r_drain, r_hit, r_mp, r_absorb, r_take;
  logic [AxiDW-1:0] r_data;
  assign r_byp   = m_r_valid_i && !m_r_id_i[SIdW];
  assign r_drain = !r_byp && dr_valid;
  assign r_hit   = !r_byp && !dr_valid && hf_valid_q[0];
  assign r_mp    = r_drain ? wt_mp_q[dr_w] : r_hit && hf_mp_q[0];
  assign r_data  = r_drain ? pick(ms_data_q[wt_ms_q[dr_w]], wt_sel_q[dr_w])
                           : pick(hf_data_q[0], hf_sel_q[0]);
  // a split read's parts are merged here; all but the last are taken silently
  assign r_absorb = r_mp && sp_got_q + 4'd1 < sp_need_q;
  assign r_take   = s_r_ready_i || r_absorb;
  assign m_r_ready_o = m_r_refill || (r_byp && s_r_ready_i);
  assign s_r_valid_o = r_byp || ((dr_valid || hf_valid_q[0]) && !r_absorb);
  assign s_r_id_o    = r_byp ? m_r_id_i[SIdW-1:0] : r_drain ? wt_id_q[dr_w] : hf_id_q[0];
  assign s_r_data_o  = r_byp ? m_r_data_i : r_mp ? (sp_acc_q | r_data) : r_data;
  assign hf_pop      = r_hit && r_take;

  // --------------------------------------------------------------- update
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_q <= '0; tag_q <= '0; victim_q <= '0;
      ms_valid_q <= '0; ms_issued_q <= '0; ms_filled_q <= '0; ms_line_q <= '0; ms_data_q <= '0;
      wt_valid_q <= '0; wt_id_q <= '0; wt_ms_q <= '0; wt_mp_q <= '0; wt_sel_q <= '0;
      flush_pending_q <= 1'b0;
      l_valid_q <= 1'b0; l_cacheable_q <= 1'b0; l_id_q <= '0; l_addr_q <= '0; l_size_q <= '0;
      l_parts_q <= '0; l_mp_q <= 1'b0;
      sp_busy_q <= 1'b0; sp_need_q <= '0; sp_got_q <= '0; sp_acc_q <= '0;
      hf_valid_q <= '0; hf_id_q <= '0; hf_data_q <= '0; hf_mp_q <= '0; hf_sel_q <= '0;
      rd_q <= 1'b0; rd_id_q <= '0; rd_mp_q <= 1'b0; rd_sel_q <= '0; rb_q <= '0;
    end else begin
      // stage 1: a split read moves on to its next line after each part
      if (s_ar_valid_i && s_ar_ready_o) begin
        l_valid_q <= 1'b1; l_cacheable_q <= s_cacheable;
        l_id_q <= s_ar_id_i; l_addr_q <= s_ar_addr_i; l_size_q <= s_ar_size_i;
        l_parts_q <= s_split ? 4'((32'd1 << s_ar_size_i) / (LineBits / 8)) : 4'd1;
        l_mp_q    <= s_split;
        if (s_split) begin
          sp_busy_q <= 1'b1;
          sp_need_q <= 4'((32'd1 << s_ar_size_i) / (LineBits / 8));
          sp_got_q  <= '0;
          sp_acc_q  <= '0;
        end
      end else if (l_done && l_parts_q > 4'd1) begin
        l_parts_q <= l_parts_q - 4'd1;
        l_addr_q  <= l_addr_q + 32'(LineBits / 8);
      end else if (l_done) begin
        l_valid_q <= 1'b0;
      end
      // a split read's part merged, or the whole answered
      if ((r_drain || r_hit) && r_mp && r_take) begin
        if (r_absorb) begin
          sp_got_q <= sp_got_q + 4'd1;
          sp_acc_q <= sp_acc_q | r_data;
        end else begin
          sp_busy_q <= 1'b0;
        end
      end
      // a miss: join or allocate, and wait
      if (l_miss_go) begin
        wt_valid_q[wt_free] <= 1'b1;
        wt_id_q[wt_free]    <= l_id_q;
        wt_mp_q[wt_free]    <= l_mp_q;
        wt_sel_q[wt_free]   <= l_sel;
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
      if (refill_fire && !refill_wr) begin
        ms_data_q[refill_ms] <= refill_line;
        rb_q <= rb_q + 8'd1;
      end
      if (refill_wr) begin
        rb_q <= '0;
        ms_filled_q[refill_ms] <= 1'b1;
        ms_data_q[refill_ms]   <= refill_line;
        valid_q[refill_set][refill_way] <= 1'b1;
        tag_q[refill_set][refill_way]   <= ms_line_q[refill_ms][31-OffW -: TagW];
        if (valid_q[refill_set] == 2'b11) victim_q[refill_set] <= ~victim_q[refill_set];
      end
      // a waiter drained; its slot frees when it was the last
      if (r_drain && r_take) begin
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
      rd_q     <= l_hit_go;
      rd_id_q  <= l_id_q;
      rd_mp_q  <= l_mp_q;
      rd_sel_q <= l_sel;
      begin
        automatic logic [HD-1:0]           v = hf_valid_q;
        automatic logic [HD-1:0][SIdW-1:0] id = hf_id_q;
        automatic logic [HD-1:0][DW-1:0]   d = hf_data_q;
        automatic logic [HD-1:0]           mp = hf_mp_q;
        automatic logic [HD-1:0][SelW-1:0] sl = hf_sel_q;
        if (hf_pop) begin
          v = {1'b0, v[HD-1:1]}; id = {SIdW'(0), id[HD-1:1]}; d = {DW'(0), d[HD-1:1]};
          mp = {1'b0, mp[HD-1:1]}; sl = {SelW'(0), sl[HD-1:1]};
        end
        if (rd_q) begin
          if (!v[0]) begin v[0] = 1'b1; id[0] = rd_id_q; d[0] = sram_rdata; mp[0] = rd_mp_q; sl[0] = rd_sel_q; end
          else       begin v[1] = 1'b1; id[1] = rd_id_q; d[1] = sram_rdata; mp[1] = rd_mp_q; sl[1] = rd_sel_q; end
        end
        hf_valid_q <= v; hf_id_q <= id; hf_data_q <= d; hf_mp_q <= mp; hf_sel_q <= sl;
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

// A place for a read-only cache in the AXI tree: the cache, or with
// Enable = 0 a wire that prepends the same ID bit, always 0 — the cacheless
// tree VER-AXI-001 measures against (mempool:D-0034).
module mp_roc_slot #(
  parameter bit          Enable   = 1'b1,
  parameter int unsigned SIdW     = 8,
  parameter int unsigned AxiDW    = 512,
  parameter int unsigned NumSets  = 64,
  parameter int unsigned LineBits = AxiDW,
  localparam int unsigned MIdW    = SIdW + 1
) (
  input  logic                  clk_i,
  input  logic                  rst_ni,
  input  logic [3:0][31:0]      region_start_i,
  input  logic [3:0][31:0]      region_end_i,
  input  logic                  flush_i,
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
  output logic [7:0]            m_ar_len_o,
  output logic                  m_ar_valid_o,
  input  logic                  m_ar_ready_i,
  input  logic [MIdW-1:0]       m_r_id_i,
  input  logic [AxiDW-1:0]      m_r_data_i,
  input  logic                  m_r_last_i,
  input  logic                  m_r_valid_i,
  output logic                  m_r_ready_o
);
  if (Enable) begin : g_roc
    mp_roc #(.SIdW(SIdW), .AxiDW(AxiDW), .NumSets(NumSets), .LineBits(LineBits)) i_roc (.*);
  end else begin : g_wire
    assign m_aw_id_o = {1'b0, s_aw_id_i};  assign m_aw_addr_o = s_aw_addr_i;
    assign m_aw_size_o = s_aw_size_i;      assign m_aw_valid_o = s_aw_valid_i;
    assign s_aw_ready_o = m_aw_ready_i;
    assign m_w_data_o = s_w_data_i;  assign m_w_strb_o = s_w_strb_i;
    assign m_w_valid_o = s_w_valid_i; assign s_w_ready_o = m_w_ready_i;
    assign s_b_id_o = m_b_id_i[SIdW-1:0]; assign s_b_valid_o = m_b_valid_i;
    assign m_b_ready_o = s_b_ready_i;
    assign m_ar_id_o = {1'b0, s_ar_id_i};  assign m_ar_addr_o = s_ar_addr_i;
    assign m_ar_size_o = s_ar_size_i;      assign m_ar_len_o = 8'd0;
    assign m_ar_valid_o = s_ar_valid_i;    assign s_ar_ready_o = m_ar_ready_i;
    assign s_r_id_o = m_r_id_i[SIdW-1:0];  assign s_r_data_o = m_r_data_i;
    assign s_r_valid_o = m_r_valid_i;      assign m_r_ready_o = s_r_ready_i;
  end
endmodule
