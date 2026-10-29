// The DMA (DMA-ARCH-001, DMA-CHAIN-001, DMA-SPLIT-001, DMA-BE-001, D-0015,
// D-0025): one frontend with its splitter per cluster, a distributor per
// cluster and per group, and the backends, each owning TPB consecutive tiles.
//
// A transfer is cut into line requests — one per 4 KiB SPM line at the design
// point — each naming the line's bank row, the runs [lo, hi) it covers and the
// L2 address its run 0 corresponds to. A run is one tile's 64 contiguous bytes
// of the line, and one 512-bit AXI beat: SRC, DST and LEN are multiples of
// 64 B (D-0025), so no run is ever partial. Run r of a line is global tile r.
// A distributor hands each child the part of a request in the child's runs;
// a backend moves its runs as one burst. Completions travel back up in order.

// the line request: {write_l2, row, lo, hi, l2_base}
package mp_dma_pkg;
  function automatic int unsigned dma_req_w(input int unsigned row_w, input int unsigned run_w);
    return 1 + row_w + 2 * (run_w + 1) + 32;
  endfunction
endpackage

// --------------------------------------------------------------- frontend
// The registers of D-0015 at 0x4000_1000, reached over a simple slave port
// the system drives; a queue of two transfers; the splitter.
module mp_dma_front #(
  parameter int unsigned NumTiles  = 64,
  parameter int unsigned RowW      = 8,
  parameter int unsigned SpmBytes  = 1 << 20,
  localparam int unsigned RunW     = (NumTiles > 1) ? $clog2(NumTiles) : 1,
  localparam int unsigned LineB    = NumTiles * 64,
  localparam int unsigned LineW    = $clog2(LineB),
  localparam int unsigned ReqW     = mp_dma_pkg::dma_req_w(RowW, RunW)
) (
  input  logic             clk_i,
  input  logic             rst_ni,
  // register window
  input  logic             reg_valid_i,
  output logic             reg_ready_o,
  input  logic             reg_write_i,
  input  logic [11:0]      reg_addr_i,
  input  logic [31:0]      reg_wdata_i,
  output logic             reg_rsp_valid_o,
  output logic [31:0]      reg_rsp_rdata_o,
  // to the cluster distributor
  output logic             req_valid_o,
  input  logic             req_ready_i,
  output logic [ReqW-1:0]  req_o,
  input  logic             done_i
);
  localparam int unsigned QD = 2;                      // D-0015, interim
  logic [31:0] src_q, dst_q, len_q, next_id_q, done_id_q;

  logic [QD-1:0]        q_valid;
  logic [QD-1:0]        q_wl2;                         // SPM -> L2
  logic [QD-1:0][31:0]  q_spm, q_l2, q_len, q_id, q_lines, q_done;
  logic                 q_head;                        // the oldest entry
  logic                 sp_idx;                        // the entry being split
  logic [31:0]          sp_line_q;                     // lines issued of it

  // ------------------------------------------------------------ registers
  logic start, full;
  assign full  = &q_valid;
  assign start = reg_valid_i && !reg_write_i && reg_addr_i == 12'h00C;
  assign reg_ready_o = !(start && full);

  logic        rsp_valid_q;
  logic [31:0] rsp_q;
  assign reg_rsp_valid_o = rsp_valid_q;
  assign reg_rsp_rdata_o = rsp_q;

  // ------------------------------------------------------------- splitter
  logic        sp_go;
  logic [31:0] sp_first, sp_last, sp_row;
  assign sp_go    = q_valid[sp_idx] && sp_line_q < q_lines[sp_idx];
  assign sp_first = q_spm[sp_idx] >> LineW;
  assign sp_last  = (q_spm[sp_idx] + q_len[sp_idx] - 1) >> LineW;
  assign sp_row   = sp_first + sp_line_q;
  logic [RunW:0] lo, hi;
  always_comb begin
    lo = '0; hi = (RunW+1)'(NumTiles);
    if (sp_line_q == 0) lo = (RunW+1)'((q_spm[sp_idx] & (LineB - 1)) >> 6);
    if (sp_row == sp_last) hi = (RunW+1)'((((q_spm[sp_idx] + q_len[sp_idx] - 1) & (LineB - 1)) >> 6) + 1);
  end
  logic [31:0] l2_base;
  assign l2_base     = q_l2[sp_idx] - q_spm[sp_idx] + (sp_row << LineW);
  assign req_valid_o = sp_go;
  assign req_o       = {q_wl2[sp_idx], RowW'(sp_row), lo, hi, l2_base};

  // --------------------------------------------------------------- update
  logic in_spm_src;
  assign in_spm_src = src_q < SpmBytes;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      src_q <= '0; dst_q <= '0; len_q <= '0; next_id_q <= 32'd1; done_id_q <= '0;
      q_valid <= '0; q_wl2 <= '0; q_spm <= '0; q_l2 <= '0; q_len <= '0; q_id <= '0;
      q_lines <= '0; q_done <= '0; q_head <= 1'b0; sp_idx <= 1'b0; sp_line_q <= '0;
      rsp_valid_q <= 1'b0; rsp_q <= '0;
    end else begin
      rsp_valid_q <= reg_valid_i && reg_ready_o;
      if (reg_valid_i && reg_ready_o) begin
        rsp_q <= '0;
        if (reg_write_i) begin
          case (reg_addr_i)
            12'h000: src_q <= reg_wdata_i;
            12'h004: dst_q <= reg_wdata_i;
            12'h008: len_q <= reg_wdata_i;
            default: ;
          endcase
        end else begin
          case (reg_addr_i)
            12'h000: rsp_q <= src_q;
            12'h004: rsp_q <= dst_q;
            12'h008: rsp_q <= len_q;
            12'h00C: begin                                   // START
              automatic logic t = q_valid[q_head] ? !q_head : q_head;
              rsp_q        <= next_id_q;
              next_id_q    <= next_id_q + 1;
              q_valid[t]   <= 1'b1;
              q_wl2[t]     <= in_spm_src;
              q_spm[t]     <= in_spm_src ? src_q : dst_q;
              q_l2[t]      <= in_spm_src ? dst_q : src_q;
              q_len[t]     <= len_q;
              q_id[t]      <= next_id_q;
              q_lines[t]   <= len_q == 0 ? 32'd0 :
                              (((in_spm_src ? src_q : dst_q) + len_q - 1) >> LineW)
                              - ((in_spm_src ? src_q : dst_q) >> LineW) + 1;
              q_done[t]    <= '0;
            end
            12'h010: rsp_q <= done_id_q;
            12'h014: rsp_q <= {31'b0, |q_valid};
            default: ;
          endcase
        end
      end
      // the splitter: one line request per cycle; it follows the head, and
      // moves to the younger entry once the head is fully split
      if (!q_valid[sp_idx]) begin
        sp_idx    <= q_head;
        sp_line_q <= '0;
      end else if (sp_go && req_ready_i) begin
        sp_line_q <= sp_line_q + 1;
      end else if (!sp_go && sp_idx == q_head && q_valid[!q_head]) begin
        sp_idx    <= !q_head;
        sp_line_q <= '0;
      end
      // completions, in order, to the oldest transfer; a transfer is done when
      // every line it was cut into is
      if (q_valid[q_head]) begin
        automatic logic [31:0] d = q_done[q_head] + 32'(done_i);
        q_done[q_head] <= d;
        if (d == q_lines[q_head]) begin
          done_id_q       <= q_id[q_head];
          q_valid[q_head] <= 1'b0;
          q_head          <= !q_head;
        end
      end
    end
  end
endmodule

// ------------------------------------------------------------ distributor
// Child c owns runs [Base + c*RPC, Base + (c+1)*RPC). A request is held until
// every child it touches has taken its part; completions are joined in order.
module mp_dma_dist #(
  parameter int unsigned NumChild = 4,
  parameter int unsigned RPC      = 16,       // runs per child
  parameter int unsigned RowW     = 8,
  parameter int unsigned RunW     = 6,
  localparam int unsigned ReqW    = mp_dma_pkg::dma_req_w(RowW, RunW)
) (
  input  logic                          clk_i,
  input  logic                          rst_ni,
  input  logic [RunW:0]                 base_i,      // the first run this node owns
  input  logic                          req_valid_i,
  output logic                          req_ready_o,
  input  logic [ReqW-1:0]               req_i,
  output logic                          done_o,
  output logic [NumChild-1:0]           c_valid_o,
  input  logic [NumChild-1:0]           c_ready_i,
  output logic [NumChild-1:0][ReqW-1:0] c_req_o,
  input  logic [NumChild-1:0]           c_done_i
);
  localparam int unsigned JD = 8;             // requests awaiting completion
  localparam int unsigned JW = $clog2(JD);
  logic              wl2;
  logic [RowW-1:0]   row;
  logic [RunW:0]     lo, hi;
  logic [31:0]       l2b;
  assign {wl2, row, lo, hi, l2b} = req_i;

  logic [NumChild-1:0] touch, sent_q;
  always_comb begin
    for (int c = 0; c < NumChild; c++) begin
      automatic logic [RunW:0] clo = base_i + (RunW+1)'(c * RPC);
      automatic logic [RunW:0] chi = clo + (RunW+1)'(RPC);
      automatic logic [RunW:0] l = (lo > clo) ? lo : clo;
      automatic logic [RunW:0] h = (hi < chi) ? hi : chi;
      touch[c]   = l < h;
      c_req_o[c] = {wl2, row, l, h, l2b};
    end
  end

  logic [JD-1:0]               jv_q;
  logic [JD-1:0][NumChild-1:0] jm_q;
  logic [JW-1:0]               jh_q, jt_q;
  logic [NumChild-1:0][JW:0]   cd_q;          // completions per child not yet joined
  logic                        room, all_sent;
  assign room     = !jv_q[jt_q];
  assign c_valid_o = (req_valid_i && room) ? (touch & ~sent_q) : '0;
  assign all_sent = &((sent_q | (c_valid_o & c_ready_i)) | ~touch);
  assign req_ready_o = room && all_sent;

  logic head_done;
  always_comb begin
    head_done = jv_q[jh_q];
    for (int c = 0; c < NumChild; c++)
      if (jm_q[jh_q][c] && cd_q[c] == 0 && !c_done_i[c]) head_done = 1'b0;
  end
  assign done_o = head_done;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      sent_q <= '0; jv_q <= '0; jm_q <= '0; jh_q <= '0; jt_q <= '0; cd_q <= '0;
    end else begin
      if (req_valid_i && req_ready_o) begin
        sent_q     <= '0;
        jv_q[jt_q] <= 1'b1;
        jm_q[jt_q] <= touch;
        jt_q       <= jt_q + 1'b1;
      end else begin
        sent_q <= sent_q | (c_valid_o & c_ready_i);
      end
      for (int c = 0; c < NumChild; c++)
        cd_q[c] <= cd_q[c] + (JW+1)'(c_done_i[c]) - (JW+1)'(head_done && jm_q[jh_q][c]);
      if (head_done) begin
        jv_q[jh_q] <= 1'b0;
        jh_q       <= jh_q + 1'b1;
      end
    end
  end
endmodule

// ---------------------------------------------------------------- backend
// TPB tiles' runs of a line as one AXI burst; up to NS line requests in
// flight (four, D-0015, interim). L2 -> SPM: the AR burst's beats land in a
// beat buffer and each tile port writes its beat's 16 words. SPM -> L2: each
// tile port reads its 16 words into the buffer, then AW and the W burst.
// Every word carries {slot, word} as its metadata; a slot retires in order
// when its writes are acknowledged, or its B has come back. Each pointer
// carries the ring's lap beside the slot index, and acts on — or skips — a
// slot only when the slot was allocated in that lap: a slot still holding an
// older line of the other direction is waited on, not passed.
module mp_dma_be #(
  parameter int unsigned TPB      = 4,
  parameter int unsigned NumBanks = 16,
  parameter int unsigned RowW     = 8,
  parameter int unsigned RunW     = 6,
  parameter int unsigned TW       = 4,        // the tile request's target field
  parameter int unsigned BW       = 4,
  parameter int unsigned MetaW    = 11,
  parameter int unsigned AxiDW    = 512,
  localparam int unsigned ReqW    = mp_dma_pkg::dma_req_w(RowW, RunW),
  localparam int unsigned TReqW   = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned TRspW   = 32 + MetaW
) (
  input  logic                        clk_i,
  input  logic                        rst_ni,
  input  logic [RunW:0]               base_i,
  input  logic                        req_valid_i,
  output logic                        req_ready_o,
  input  logic [ReqW-1:0]             req_i,
  output logic                        done_o,
  // the tiles' DMA ports
  output logic [TPB-1:0]              t_req_valid_o,
  input  logic [TPB-1:0]              t_req_ready_i,
  output logic [TPB-1:0][TReqW-1:0]   t_req_data_o,
  input  logic [TPB-1:0]              t_rsp_valid_i,
  output logic [TPB-1:0]              t_rsp_ready_o,
  input  logic [TPB-1:0][TRspW-1:0]   t_rsp_data_i,
  // AXI master, ID 0 throughout so responses keep order
  output logic [31:0]                 aw_addr_o,
  output logic [7:0]                  aw_len_o,
  output logic                        aw_valid_o,
  input  logic                        aw_ready_i,
  output logic [AxiDW-1:0]            w_data_o,
  output logic                        w_last_o,
  output logic                        w_valid_o,
  input  logic                        w_ready_i,
  input  logic                        b_valid_i,
  output logic                        b_ready_o,
  output logic [31:0]                 ar_addr_o,
  output logic [7:0]                  ar_len_o,
  output logic                        ar_valid_o,
  input  logic                        ar_ready_i,
  input  logic [AxiDW-1:0]            r_data_i,
  input  logic                        r_valid_i,
  output logic                        r_ready_o
);
  localparam int unsigned NS  = 4;
  localparam int unsigned SW  = 2;
  localparam int unsigned KW  = (TPB > 1) ? $clog2(TPB) : 1;
  localparam int unsigned WPB = AxiDW / 32;              // words per beat, = NumBanks
  localparam int unsigned CW  = $clog2(TPB * WPB + 1);
  if (MetaW < SW + BW) $error("mp_dma_be: MetaW %0d < %0d", MetaW, SW + BW);
  if (WPB != NumBanks) $error("mp_dma_be: a run must be one beat");

  logic              in_wl2;
  logic [RowW-1:0]   in_row;
  logic [RunW:0]     in_lo, in_hi;
  logic [31:0]       in_l2b;
  assign {in_wl2, in_row, in_lo, in_hi, in_l2b} = req_i;

  // the slots
  logic [NS-1:0]              s_valid, s_wl2, s_ar, s_aw, s_b, s_lap;
  logic [NS-1:0][RowW-1:0]    s_row;
  logic [NS-1:0][KW:0]        s_first, s_n;
  logic [NS-1:0][31:0]        s_addr;
  logic [NS-1:0][CW-1:0]      s_cnt;                     // words outstanding
  logic [NS-1:0][KW:0]        s_beats;                   // R beats in
  logic [NS-1:0][TPB-1:0]     s_bv;                      // beat j present
  logic [NS-1:0][TPB-1:0][AxiDW-1:0] buf_q;
  logic [SW:0]   head_q, tail_q, ar_p, r_p, aw_p, b_p;   // {lap, slot}
  // slot p[SW-1:0] holds the line pointer p is due to handle
  function automatic logic cur(input logic [SW:0] p);
    return s_valid[p[SW-1:0]] && s_lap[p[SW-1:0]] == p[SW];
  endfunction
  logic [KW:0]   w_beat_q;

  // ----------------------------------------------------------------- input
  assign req_ready_o = !s_valid[tail_q[SW-1:0]];

  // --------------------------------------------------------------- AR, R
  assign ar_valid_o = cur(ar_p) && !s_wl2[ar_p[SW-1:0]] && !s_ar[ar_p[SW-1:0]];
  assign ar_addr_o  = s_addr[ar_p[SW-1:0]];
  assign ar_len_o   = 8'(s_n[ar_p[SW-1:0]] - 1);
  assign r_ready_o  = cur(r_p) && !s_wl2[r_p[SW-1:0]] && s_ar[r_p[SW-1:0]];

  // ------------------------------------------------------------- AW, W, B
  assign aw_valid_o = cur(aw_p) && s_wl2[aw_p[SW-1:0]] && !s_aw[aw_p[SW-1:0]] && s_cnt[aw_p[SW-1:0]] == 0;
  assign aw_addr_o  = s_addr[aw_p[SW-1:0]];
  assign aw_len_o   = 8'(s_n[aw_p[SW-1:0]] - 1);
  assign w_valid_o  = cur(aw_p) && s_wl2[aw_p[SW-1:0]] && s_aw[aw_p[SW-1:0]];
  assign w_data_o   = buf_q[aw_p[SW-1:0]][w_beat_q[KW-1:0]];
  assign w_last_o   = w_beat_q == s_n[aw_p[SW-1:0]] - 1;
  assign b_ready_o  = 1'b1;

  // ------------------------------------------------------------ tile ports
  logic [TPB-1:0][SW:0]   tp_p;
  logic [TPB-1:0][BW-1:0] tp_w;
  logic [TPB-1:0]         tp_in, tp_ok;
  for (genvar k = 0; k < TPB; k++) begin : g_tp
    logic [SW-1:0] s;
    logic [KW:0]   j;
    assign s = tp_p[k][SW-1:0];
    assign j = (KW+1)'(k) - s_first[s];
    assign tp_in[k] = (KW+1)'(k) >= s_first[s] && (KW+1)'(k) < s_first[s] + s_n[s];
    assign tp_ok[k] = cur(tp_p[k]) && tp_in[k] && (s_wl2[s] || s_bv[s][j[KW-1:0]]);
    assign t_req_valid_o[k] = tp_ok[k];
    assign t_req_data_o[k]  = {TW'(0), s_row[s], tp_w[k], !s_wl2[s], 4'hF,
                               buf_q[s][j[KW-1:0]][32*tp_w[k] +: 32], 4'd0,
                               (MetaW-SW-BW)'(0), s, tp_w[k]};
    assign t_rsp_ready_o[k] = 1'b1;
  end

  // ---------------------------------------------------------------- retire
  logic retire;
  assign retire = cur(head_q) && (s_wl2[head_q[SW-1:0]] ? s_b[head_q[SW-1:0]]
                  : (s_beats[head_q[SW-1:0]] == s_n[head_q[SW-1:0]] && s_cnt[head_q[SW-1:0]] == 0));
  assign done_o = retire;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      s_valid <= '0; s_lap <= '0; s_wl2 <= '0; s_ar <= '0; s_aw <= '0; s_b <= '0; s_row <= '0;
      s_first <= '0; s_n <= '0; s_addr <= '0; s_cnt <= '0; s_beats <= '0; s_bv <= '0;
      head_q <= '0; tail_q <= '0; ar_p <= '0; r_p <= '0; aw_p <= '0; b_p <= '0;
      w_beat_q <= '0; tp_p <= '0; tp_w <= '0;
    end else begin
      // a line request into the tail slot
      if (req_valid_i && req_ready_o) begin
        s_valid[tail_q[SW-1:0]] <= 1'b1;
        s_lap[tail_q[SW-1:0]]   <= tail_q[SW];
        s_wl2[tail_q[SW-1:0]]   <= in_wl2;
        s_ar[tail_q[SW-1:0]] <= 1'b0; s_aw[tail_q[SW-1:0]] <= 1'b0; s_b[tail_q[SW-1:0]] <= 1'b0;
        s_row[tail_q[SW-1:0]]   <= in_row;
        s_first[tail_q[SW-1:0]] <= (KW+1)'(in_lo - base_i);
        s_n[tail_q[SW-1:0]]     <= (KW+1)'(in_hi - in_lo);
        s_addr[tail_q[SW-1:0]]  <= in_l2b + 32'(in_lo) * 64;
        s_cnt[tail_q[SW-1:0]]   <= CW'((in_hi - in_lo) * WPB);
        s_beats[tail_q[SW-1:0]] <= '0;
        s_bv[tail_q[SW-1:0]]    <= '0;
        tail_q          <= tail_q + 1'b1;
      end
      // AR, in slot order, past the other direction's slots
      if (cur(ar_p) && (s_wl2[ar_p[SW-1:0]] || s_ar[ar_p[SW-1:0]])) ar_p <= ar_p + 1'b1;
      else if (ar_valid_o && ar_ready_i) begin s_ar[ar_p[SW-1:0]] <= 1'b1; ar_p <= ar_p + 1'b1; end
      // R beats, in order
      if (cur(r_p) && s_wl2[r_p[SW-1:0]]) r_p <= r_p + 1'b1;
      else if (r_valid_i && r_ready_o) begin
        buf_q[r_p[SW-1:0]][s_beats[r_p[SW-1:0]][KW-1:0]] <= r_data_i;
        s_bv[r_p[SW-1:0]][s_beats[r_p[SW-1:0]][KW-1:0]]  <= 1'b1;
        s_beats[r_p[SW-1:0]] <= s_beats[r_p[SW-1:0]] + 1'b1;
        if (s_beats[r_p[SW-1:0]] == s_n[r_p[SW-1:0]] - 1) r_p <= r_p + 1'b1;
      end
      // AW, then W beats, in slot order
      if (cur(aw_p) && !s_wl2[aw_p[SW-1:0]]) aw_p <= aw_p + 1'b1;
      else begin
        if (aw_valid_o && aw_ready_i) s_aw[aw_p[SW-1:0]] <= 1'b1;
        if (w_valid_o && w_ready_i) begin
          w_beat_q <= w_last_o ? '0 : w_beat_q + 1'b1;
          if (w_last_o) aw_p <= aw_p + 1'b1;
        end
      end
      // B, in order
      if (cur(b_p) && !s_wl2[b_p[SW-1:0]]) b_p <= b_p + 1'b1;
      else if (b_valid_i) begin s_b[b_p[SW-1:0]] <= 1'b1; b_p <= b_p + 1'b1; end
      // tile ports: 16 words per run, in slot order
      for (int k = 0; k < TPB; k++) begin
        if (cur(tp_p[k]) && !tp_in[k]) tp_p[k] <= tp_p[k] + 1'b1;
        else if (t_req_valid_o[k] && t_req_ready_i[k]) begin
          tp_w[k] <= tp_w[k] + 1'b1;
          if (tp_w[k] == BW'(NumBanks - 1)) tp_p[k] <= tp_p[k] + 1'b1;
        end
      end
      // tile responses: an acknowledged write, or a word read into the buffer
      begin
        automatic logic [NS-1:0][CW-1:0] dec = '0;
        for (int k = 0; k < TPB; k++)
          if (t_rsp_valid_i[k]) begin
            automatic logic [SW-1:0] s  = t_rsp_data_i[k][BW +: SW];
            automatic logic [BW-1:0] w  = t_rsp_data_i[k][BW-1:0];
            automatic logic [KW:0]   jj = (KW+1)'(k) - s_first[s];
            dec[s] = dec[s] + 1'b1;
            if (s_wl2[s]) buf_q[s][jj[KW-1:0]][32*w +: 32] <= t_rsp_data_i[k][TRspW-1 -: 32];
          end
        for (int s = 0; s < NS; s++)
          if (dec[s] != 0) s_cnt[s] <= s_cnt[s] - dec[s];
      end
      // retire
      if (retire) begin
        s_valid[head_q[SW-1:0]] <= 1'b0;
        head_q <= head_q + 1'b1;
      end
    end
  end
endmodule
