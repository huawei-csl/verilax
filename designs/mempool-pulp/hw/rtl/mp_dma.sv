// The DMA (mempool:DMA-ARCH-001, mempool:DMA-CHAIN-001, mempool:DMA-SPLIT-001,
// DMA-SW-001, DMA-BE-001, D-0004, D-0005): the DMA engine paper's register
// frontend with an mp_split midend per cluster, an mp_dist midend per cluster
// and per group, and the paper's backends, each owning TPB consecutive tiles.
//
// A transfer is byte-granular (D-0005). The splitter cuts it into line
// requests, one per 4 KiB SPM line at the design point, each naming the line's
// bank row, the bytes [lo, hi) of the line it covers and the L2 address of the
// line's byte 0. A distributor hands each child the part of a request in the
// child's bytes; a backend moves its part, realigning the byte stream between
// the L2's 64-byte beats and its tiles' 64-byte runs. Completions travel back
// up in order. Each midend registers its request (mp_pipe_reg), so a launch
// reaches the backend's read request in the paper's 2 cycles + 1 per midend.

// the line request: {write_l2, row, lo, hi, l2_base}; lo and hi are byte
// offsets in the line, RunW + 7 bits wide
package mp_dma_pkg;
  function automatic int unsigned dma_req_w(input int unsigned row_w, input int unsigned run_w);
    return 1 + row_w + 2 * (run_w + 7) + 32;
  endfunction
endpackage

// --------------------------------------------------------------- frontend
// The register frontend of D-0004 at 0x4000_1000, reached over a simple slave
// port the system drives; a queue of two transfers; the splitter.
module mp_dma_front #(
  parameter int unsigned NumTiles  = 64,
  parameter int unsigned RowW      = 8,
  parameter int unsigned SpmBytes  = 1 << 20,
  localparam int unsigned RunW     = (NumTiles > 1) ? $clog2(NumTiles) : 1,
  localparam int unsigned OffW     = RunW + 6,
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
  localparam int unsigned QD = 2;                      // mempool:D-0015, interim
  logic [31:0] src_q, dst_q, len_q, next_id_q, done_id_q;

  logic [QD-1:0]        q_valid;
  logic [QD-1:0]        q_wl2;                         // SPM -> L2
  logic [QD-1:0][31:0]  q_spm, q_l2, q_len, q_id, q_lines, q_done;
  logic                 q_head;                        // the oldest entry
  logic                 sp_idx;                        // the entry being split
  logic [31:0]          sp_line_q;                     // lines issued of it

  // ------------------------------------------------------------ registers
  logic launch, full;
  assign full   = &q_valid;
  assign launch = reg_valid_i && !reg_write_i && reg_addr_i == 12'h014;
  assign reg_ready_o = !(launch && full);

  logic        rsp_valid_q;
  logic [31:0] rsp_q;
  assign reg_rsp_valid_o = rsp_valid_q;
  assign reg_rsp_rdata_o = rsp_q;

  // ----------------------------------------------- splitter (mp_split, 4 KiB)
  logic        sp_go, sp_ready;
  logic [31:0] sp_first, sp_last, sp_row;
  assign sp_go    = q_valid[sp_idx] && sp_line_q < q_lines[sp_idx];
  assign sp_first = q_spm[sp_idx] >> LineW;
  assign sp_last  = (q_spm[sp_idx] + q_len[sp_idx] - 1) >> LineW;
  assign sp_row   = sp_first + sp_line_q;
  logic [OffW:0] lo, hi;
  always_comb begin
    lo = '0; hi = (OffW+1)'(LineB);
    if (sp_line_q == 0) lo = (OffW+1)'(q_spm[sp_idx] & (LineB - 1));
    if (sp_row == sp_last) hi = (OffW+1)'(((q_spm[sp_idx] + q_len[sp_idx] - 1) & (LineB - 1)) + 1);
  end
  logic [31:0] l2_base;
  assign l2_base = q_l2[sp_idx] - q_spm[sp_idx] + (sp_row << LineW);

  // the splitter's register: its cycle of the launch-to-request latency
  mp_pipe_reg #(.DW(ReqW)) i_sp_reg (
    .clk_i, .rst_ni,
    .in_valid_i  (sp_go), .in_ready_o (sp_ready),
    .in_data_i   ({q_wl2[sp_idx], RowW'(sp_row), lo, hi, l2_base}),
    .out_valid_o (req_valid_o), .out_ready_i (req_ready_i), .out_data_o (req_o)
  );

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
            default: ;                                       // configuration: no option yet
          endcase
        end else begin
          case (reg_addr_i)
            12'h000: rsp_q <= src_q;
            12'h004: rsp_q <= dst_q;
            12'h008: rsp_q <= len_q;
            12'h00C: rsp_q <= done_id_q;                     // status
            12'h014: begin                                   // transfer_id: launch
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
            default: ;                                       // configuration reads 0
          endcase
        end
      end
      // the splitter: one line request per cycle; it follows the head, and
      // moves to the younger entry once the head is fully split
      if (!q_valid[sp_idx]) begin
        sp_idx    <= q_head;
        sp_line_q <= '0;
      end else if (sp_go && sp_ready) begin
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

// ------------------------------------------------- distributor (mp_dist)
// Child c owns the line's bytes [Base + c*RPC*64, Base + (c+1)*RPC*64). A
// request is held until every child it touches has taken its part; completions
// are joined in order. Each child's part leaves through a register: the
// midend's cycle of the launch-to-request latency.
module mp_dma_dist #(
  parameter int unsigned NumChild = 4,
  parameter int unsigned RPC      = 16,       // runs (tiles) per child
  parameter int unsigned RowW     = 8,
  parameter int unsigned RunW     = 6,
  localparam int unsigned OffW    = RunW + 6,
  localparam int unsigned ReqW    = mp_dma_pkg::dma_req_w(RowW, RunW)
) (
  input  logic                          clk_i,
  input  logic                          rst_ni,
  input  logic [OffW:0]                 base_i,      // the first byte this node owns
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
  logic [OffW:0]     lo, hi;
  logic [31:0]       l2b;
  assign {wl2, row, lo, hi, l2b} = req_i;

  logic [NumChild-1:0]           touch, sent_q, p_valid, p_ready;
  logic [NumChild-1:0][ReqW-1:0] p_req;
  always_comb begin
    for (int c = 0; c < NumChild; c++) begin
      automatic logic [OffW:0] clo = base_i + (OffW+1)'(c * RPC * 64);
      automatic logic [OffW:0] chi = clo + (OffW+1)'(RPC * 64);
      automatic logic [OffW:0] l = (lo > clo) ? lo : clo;
      automatic logic [OffW:0] h = (hi < chi) ? hi : chi;
      touch[c] = l < h;
      p_req[c] = {wl2, row, l, h, l2b};
    end
  end
  for (genvar c = 0; c < NumChild; c++) begin : g_reg
    mp_pipe_reg #(.DW(ReqW)) i_reg (
      .clk_i, .rst_ni,
      .in_valid_i  (p_valid[c]), .in_ready_o (p_ready[c]), .in_data_i (p_req[c]),
      .out_valid_o (c_valid_o[c]), .out_ready_i (c_ready_i[c]), .out_data_o (c_req_o[c])
    );
  end

  logic [JD-1:0]               jv_q;
  logic [JD-1:0][NumChild-1:0] jm_q;
  logic [JW-1:0]               jh_q, jt_q;
  logic [NumChild-1:0][JW:0]   cd_q;          // completions per child not yet joined
  logic                        room, all_sent;
  assign room     = !jv_q[jt_q];
  assign p_valid  = (req_valid_i && room) ? (touch & ~sent_q) : '0;
  assign all_sent = &((sent_q | (p_valid & p_ready)) | ~touch);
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
        sent_q <= sent_q | (p_valid & p_ready);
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
// The DMA engine paper's backend (DMA-BE-001, D-0004 item 3, D-0005): its
// share is TPB tiles' runs of a line, SB = TPB * 64 contiguous bytes, of which
// a request names the bytes [lo, hi). On the L2 side those are the bytes from
// P = l2_base + base on, which lie in the 64-byte beats from P0 = P & ~63:
// beat k holds share bytes 64k - dl .. 64k - dl + 63, dl = P & 63, so a share
// touches up to TPB + 1 beats.
//   legalizer   the beats kf..kl as one AXI burst, or two where they cross a
//               4 KiB page; never near 256 beats
//   transport   NS = 4 line requests in flight (slots), retired in order; read
//               and write decoupled — AR/R, the tile ports and AW/W/B each
//               walk the slots with their own pointer
//   dataflow    a slot's buffer holds the L2 beats (L2 -> SPM) or the share's
//               runs (SPM -> L2); a tile word is cut out of the beats, and a W
//               beat out of the runs, at the byte offset dl
// A tile word only partly in [lo, hi) is written with its byte enables, a W
// beat only partly in it with its strobes. Every word carries {slot, word} as
// its metadata. Each pointer carries the ring's lap beside the slot index, and
// acts on — or skips — a slot only when the slot was allocated in that lap.
module mp_dma_be #(
  parameter int unsigned TPB      = 4,
  parameter int unsigned NumBanks = 16,
  parameter int unsigned RowW     = 8,
  parameter int unsigned RunW     = 6,
  parameter int unsigned TW       = 4,        // the tile request's target field
  parameter int unsigned BW       = 4,
  parameter int unsigned MetaW    = 11,
  parameter int unsigned AxiDW    = 512,
  localparam int unsigned OffW    = RunW + 6,
  localparam int unsigned ReqW    = mp_dma_pkg::dma_req_w(RowW, RunW),
  localparam int unsigned TReqW   = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned TRspW   = 32 + MetaW
) (
  input  logic                        clk_i,
  input  logic                        rst_ni,
  input  logic [OffW:0]               base_i,     // the first byte of the line it owns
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
  output logic [AxiDW/8-1:0]          w_strb_o,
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
  localparam int unsigned NS  = 4;                       // D-0008: four outstanding (VER-DMA-001)
  localparam int unsigned SW  = 2;
  localparam int unsigned NB  = TPB + 1;                 // L2 beats a share can touch
  localparam int unsigned KW  = $clog2(NB + 1);          // a beat index, or a count of beats
  localparam int unsigned SB  = TPB * 64;                // share bytes
  localparam int unsigned XW  = $clog2(SB + 64) + 1;     // a share offset, with dl added
  localparam int unsigned WPB = AxiDW / 32;              // words per beat, = NumBanks
  localparam int unsigned CW  = $clog2(TPB * WPB + 1);
  localparam int unsigned DB  = NB * AxiDW;              // a slot's buffer, in bits
  if (MetaW < SW + BW) $error("mp_dma_be: MetaW %0d < %0d", MetaW, SW + BW);
  if (WPB != NumBanks || AxiDW != 512) $error("mp_dma_be: a run must be one 512-bit beat");

  logic              in_wl2;
  logic [RowW-1:0]   in_row;
  logic [OffW:0]     in_lo, in_hi;
  logic [31:0]       in_l2b;
  assign {in_wl2, in_row, in_lo, in_hi, in_l2b} = req_i;

  // the legalizer, on the incoming request
  logic [XW-1:0] n_lo, n_hi;
  logic [31:0]   n_p, n_p0;
  logic [5:0]    n_dl;
  logic [KW-1:0] n_kf, n_kl, n_ks;
  logic [CW-1:0] n_cnt;
  always_comb begin
    automatic logic [31:0] af, al;
    n_lo = XW'(in_lo - base_i);
    n_hi = XW'(in_hi - base_i);
    n_p  = in_l2b + 32'(base_i);
    n_dl = n_p[5:0];
    n_p0 = {n_p[31:6], 6'b0};
    n_kf = KW'((XW'(n_dl) + n_lo) >> 6);
    n_kl = KW'((XW'(n_dl) + n_hi - 1) >> 6);
    af   = n_p0 + 32'(n_kf) * 64;
    al   = n_p0 + 32'(n_kl) * 64;
    n_ks = (af[31:12] != al[31:12]) ? KW'(n_kf + KW'((13'h1000 - 13'(af[11:0])) >> 6)) : KW'(n_kl + 1);
    n_cnt = CW'(((n_hi - 1) >> 2) - (n_lo >> 2) + 1);
  end

  // the slots
  logic [NS-1:0]              s_valid, s_wl2, s_lap, s_two, s_bd;
  logic [NS-1:0][1:0]         s_ar, s_b;                 // bursts requested, acknowledged
  logic [NS-1:0][RowW-1:0]    s_row;
  logic [NS-1:0][XW-1:0]      s_lo, s_hi;
  logic [NS-1:0][31:0]        s_p0;
  logic [NS-1:0][5:0]         s_dl;
  logic [NS-1:0][KW-1:0]      s_kf, s_kl, s_ks;
  logic [NS-1:0][CW-1:0]      s_cnt;                     // words outstanding
  logic [NS-1:0][KW-1:0]      s_beats;                   // R beats in
  logic [NS-1:0][DB-1:0]      buf_q;
  logic [SW:0]   head_q, tail_q, ar_p, r_p, aw_p, b_p;   // {lap, slot}
  // slot p[SW-1:0] holds the line pointer p is due to handle
  function automatic logic cur(input logic [SW:0] p);
    return s_valid[p[SW-1:0]] && s_lap[p[SW-1:0]] == p[SW];
  endfunction
  // burst i of slot s: its first beat and its beat count less one
  function automatic logic [KW-1:0] bfirst(input logic [SW-1:0] s, input logic i);
    return i ? s_ks[s] : s_kf[s];
  endfunction
  function automatic logic [KW-1:0] blast(input logic [SW-1:0] s, input logic i);
    return (i || !s_two[s]) ? s_kl[s] : KW'(s_ks[s] - 1);
  endfunction

  // ----------------------------------------------------------------- input
  assign req_ready_o = !s_valid[tail_q[SW-1:0]];

  // --------------------------------------------------------------- AR, R
  logic [SW-1:0] ars, rs, aws;
  logic          ar_i;
  assign ars        = ar_p[SW-1:0];
  assign ar_i       = s_ar[ars][0];
  assign ar_valid_o = cur(ar_p) && !s_wl2[ars] && s_ar[ars] != (s_two[ars] ? 2'd2 : 2'd1);
  assign ar_addr_o  = s_p0[ars] + 32'(bfirst(ars, ar_i)) * 64;
  assign ar_len_o   = 8'(blast(ars, ar_i) - bfirst(ars, ar_i));
  assign rs         = r_p[SW-1:0];
  assign r_ready_o  = cur(r_p) && !s_wl2[rs] && s_ar[rs] != 2'd0;

  // ------------------------------------------------------------- AW, W, B
  // W beat k of a slot: its runs viewed as NB + 1 beats with one empty beat
  // below them, cut at 64 - dl bytes, and strobed where its bytes are in [lo, hi)
  logic          aw_done_q, w_bi_q;
  logic [KW-1:0] w_k_q;
  logic [(NB+1)*AxiDW-1:0] w_runs;
  assign aws        = aw_p[SW-1:0];
  assign aw_valid_o = cur(aw_p) && s_wl2[aws] && s_cnt[aws] == 0 && !aw_done_q;
  assign aw_addr_o  = s_p0[aws] + 32'(bfirst(aws, w_bi_q)) * 64;
  assign aw_len_o   = 8'(blast(aws, w_bi_q) - bfirst(aws, w_bi_q));
  assign w_valid_o  = cur(aw_p) && s_wl2[aws] && aw_done_q;
  assign w_runs     = {AxiDW'(0), buf_q[aws][TPB*AxiDW-1:0], AxiDW'(0)};
  assign w_data_o   = w_runs[AxiDW * w_k_q + 8 * (64 - s_dl[aws]) +: AxiDW];
  always_comb begin
    for (int i = 0; i < AxiDW / 8; i++) begin
      automatic logic [XW:0] o = (XW+1)'(64 * w_k_q + i);       // share byte + dl
      w_strb_o[i] = o >= (XW+1)'(s_dl[aws]) + (XW+1)'(s_lo[aws])
                 && o <  (XW+1)'(s_dl[aws]) + (XW+1)'(s_hi[aws]);
    end
  end
  assign w_last_o   = w_k_q == blast(aws, w_bi_q);
  assign b_ready_o  = 1'b1;

  // ------------------------------------------------------------ tile ports
  // port k is run k of the share; it writes or reads the words of the run in
  // [lo, hi), the first and last with their byte enables
  logic [TPB-1:0][SW:0]   tp_p;
  logic [TPB-1:0][BW-1:0] tp_w;                          // the word due, once begun
  logic [TPB-1:0]         tp_go;                         // begun on this slot
  logic [TPB-1:0]         tp_in, tp_ok;
  logic [TPB-1:0][BW-1:0] tp_wlo, tp_whi, tp_word;
  for (genvar k = 0; k < TPB; k++) begin : g_tp
    logic [SW-1:0] s;
    logic [XW-1:0] rlo, rhi, o;
    logic [KW-1:0] need;
    logic [3:0]    be;
    logic [31:0]   data;
    logic [DB-1:0] beats;
    assign s     = tp_p[k][SW-1:0];
    assign rlo   = (s_lo[s] > XW'(64 * k)) ? s_lo[s] : XW'(64 * k);
    assign rhi   = (s_hi[s] < XW'(64 * k + 64)) ? s_hi[s] : XW'(64 * k + 64);
    assign tp_in[k]   = rlo < rhi;
    assign tp_wlo[k]  = BW'((rlo - XW'(64 * k)) >> 2);
    assign tp_whi[k]  = BW'((rhi - XW'(64 * k) - 1) >> 2);
    assign tp_word[k] = tp_go[k] ? tp_w[k] : tp_wlo[k];
    assign o     = XW'(64 * k) + XW'(4 * tp_word[k]);
    // the last beat this word's bytes lie in, of those the slot fetches
    assign need  = ((XW'(s_dl[s]) + o + 3) >> 6) > XW'(s_kl[s]) ? s_kl[s]
                 : KW'((XW'(s_dl[s]) + o + 3) >> 6);
    for (genvar b = 0; b < 4; b++) begin : g_be
      assign be[b] = (o + XW'(b)) >= s_lo[s] && (o + XW'(b)) < s_hi[s];
    end
    assign beats = buf_q[s];
    assign data  = beats[8 * (XW'(s_dl[s]) + o) +: 32];
    assign tp_ok[k] = cur(tp_p[k]) && tp_in[k] && (s_wl2[s] || s_kf[s] + s_beats[s] > need);
    assign t_req_valid_o[k] = tp_ok[k];
    assign t_req_data_o[k]  = {TW'(0), s_row[s], tp_word[k], !s_wl2[s], s_wl2[s] ? 4'hF : be,
                               data, 4'd0, (MetaW-SW-BW)'(0), s, tp_word[k]};
    assign t_rsp_ready_o[k] = 1'b1;
  end

  // ---------------------------------------------------------------- retire
  logic retire;
  logic [SW-1:0] hs;
  assign hs     = head_q[SW-1:0];
  assign retire = cur(head_q) && (s_wl2[hs] ? s_bd[hs]
                  : (s_kf[hs] + s_beats[hs] == s_kl[hs] + 1 && s_cnt[hs] == 0));
  assign done_o = retire;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      s_valid <= '0; s_lap <= '0; s_wl2 <= '0; s_two <= '0; s_bd <= '0; s_ar <= '0; s_b <= '0;
      s_row <= '0; s_lo <= '0; s_hi <= '0; s_p0 <= '0; s_dl <= '0; s_kf <= '0; s_kl <= '0;
      s_ks <= '0; s_cnt <= '0; s_beats <= '0;
      head_q <= '0; tail_q <= '0; ar_p <= '0; r_p <= '0; aw_p <= '0; b_p <= '0;
      aw_done_q <= 1'b0; w_bi_q <= 1'b0; w_k_q <= '0; tp_p <= '0; tp_w <= '0; tp_go <= '0;
    end else begin
      // a line request into the tail slot
      if (req_valid_i && req_ready_o) begin
        automatic logic [SW-1:0] t = tail_q[SW-1:0];
        s_valid[t] <= 1'b1;
        s_lap[t]   <= tail_q[SW];
        s_wl2[t]   <= in_wl2;
        s_two[t]   <= n_ks <= n_kl;
        s_bd[t]    <= 1'b0;
        s_ar[t]    <= '0;
        s_b[t]     <= '0;
        s_row[t]   <= in_row;
        s_lo[t]    <= n_lo;
        s_hi[t]    <= n_hi;
        s_p0[t]    <= n_p0;
        s_dl[t]    <= n_dl;
        s_kf[t]    <= n_kf;
        s_kl[t]    <= n_kl;
        s_ks[t]    <= n_ks;
        s_cnt[t]   <= n_cnt;
        s_beats[t] <= '0;
        tail_q     <= tail_q + 1'b1;
      end
      // AR, a slot's one or two bursts, in slot order, past the other direction's slots
      if (cur(ar_p) && s_wl2[ars]) ar_p <= ar_p + 1'b1;
      else if (ar_valid_o && ar_ready_i) begin
        s_ar[ars] <= s_ar[ars] + 2'd1;
        if (ar_i || !s_two[ars]) ar_p <= ar_p + 1'b1;
      end
      // R beats, in order, into the beat they are
      if (cur(r_p) && s_wl2[rs]) r_p <= r_p + 1'b1;
      else if (r_valid_i && r_ready_o) begin
        buf_q[rs][AxiDW * (s_kf[rs] + s_beats[rs]) +: AxiDW] <= r_data_i;
        s_beats[rs] <= s_beats[rs] + 1'b1;
        if (s_kf[rs] + s_beats[rs] == s_kl[rs]) r_p <= r_p + 1'b1;
      end
      // AW, then its W beats, burst by burst, in slot order
      if (cur(aw_p) && !s_wl2[aws]) aw_p <= aw_p + 1'b1;
      else begin
        if (aw_valid_o && aw_ready_i) begin
          aw_done_q <= 1'b1;
          w_k_q     <= bfirst(aws, w_bi_q);
        end
        if (w_valid_o && w_ready_i) begin
          w_k_q <= w_k_q + 1'b1;
          if (w_last_o) begin
            aw_done_q <= 1'b0;
            if (w_bi_q || !s_two[aws]) begin
              w_bi_q <= 1'b0;
              aw_p   <= aw_p + 1'b1;
            end else w_bi_q <= 1'b1;
          end
        end
      end
      // B, in order: a slot is written once each of its bursts is acknowledged
      if (cur(b_p) && !s_wl2[b_p[SW-1:0]]) b_p <= b_p + 1'b1;
      else if (b_valid_i) begin
        s_b[b_p[SW-1:0]] <= s_b[b_p[SW-1:0]] + 2'd1;
        if (s_b[b_p[SW-1:0]] == 2'd1 || !s_two[b_p[SW-1:0]]) begin
          s_bd[b_p[SW-1:0]] <= 1'b1;
          b_p <= b_p + 1'b1;
        end
      end
      // tile ports: the run's words in [lo, hi), in slot order
      for (int k = 0; k < TPB; k++) begin
        if (cur(tp_p[k]) && !tp_in[k]) tp_p[k] <= tp_p[k] + 1'b1;
        else if (t_req_valid_o[k] && t_req_ready_i[k]) begin
          if (tp_word[k] == tp_whi[k]) begin
            tp_go[k] <= 1'b0;
            tp_p[k]  <= tp_p[k] + 1'b1;
          end else begin
            tp_go[k] <= 1'b1;
            tp_w[k]  <= tp_word[k] + 1'b1;
          end
        end
      end
      // tile responses: an acknowledged write, or a word read into its run
      begin
        automatic logic [NS-1:0][CW-1:0] dec = '0;
        for (int k = 0; k < TPB; k++)
          if (t_rsp_valid_i[k]) begin
            automatic logic [SW-1:0] s = t_rsp_data_i[k][BW +: SW];
            automatic logic [BW-1:0] w = t_rsp_data_i[k][BW-1:0];
            dec[s] = dec[s] + 1'b1;
            if (s_wl2[s]) buf_q[s][AxiDW * k + 32 * w +: 32] <= t_rsp_data_i[k][TRspW-1 -: 32];
          end
        for (int s = 0; s < NS; s++)
          if (dec[s] != 0) s_cnt[s] <= s_cnt[s] - dec[s];
      end
      // retire
      if (retire) begin
        s_valid[hs] <= 1'b0;
        head_q <= head_q + 1'b1;
      end
    end
  end
endmodule
