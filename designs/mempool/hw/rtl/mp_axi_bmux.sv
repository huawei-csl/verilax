// An N:1 AXI multiplexer for bursts: the group's outer node, where the RO
// cache's upstream port and the DMA backends' ports join (D-0019 item 2,
// D-0025). Round-robin on AR and on AW; once an AW passes, W beats are taken
// from the same master only, up to its last beat. The master index is
// prepended to the ID so responses route back; R beats pass with their
// last flag. A master must not hold its AW back waiting for its W.
module mp_axi_bmux #(
  parameter int unsigned NumIn = 2,
  parameter int unsigned InIdW = 8,
  parameter int unsigned AxiDW = 512,
  localparam int unsigned SW   = (NumIn > 1) ? $clog2(NumIn) : 0,
  localparam int unsigned SIW  = (NumIn > 1) ? $clog2(NumIn) : 1,
  localparam int unsigned OutIdW = InIdW + SW
) (
  input  logic                           clk_i,
  input  logic                           rst_ni,
  input  logic [NumIn-1:0][InIdW-1:0]    s_aw_id_i,
  input  logic [NumIn-1:0][31:0]         s_aw_addr_i,
  input  logic [NumIn-1:0][7:0]          s_aw_len_i,
  input  logic [NumIn-1:0][2:0]          s_aw_size_i,
  input  logic [NumIn-1:0]               s_aw_valid_i,
  output logic [NumIn-1:0]               s_aw_ready_o,
  input  logic [NumIn-1:0][AxiDW-1:0]    s_w_data_i,
  input  logic [NumIn-1:0][AxiDW/8-1:0]  s_w_strb_i,
  input  logic [NumIn-1:0]               s_w_last_i,
  input  logic [NumIn-1:0]               s_w_valid_i,
  output logic [NumIn-1:0]               s_w_ready_o,
  output logic [NumIn-1:0][InIdW-1:0]    s_b_id_o,
  output logic [NumIn-1:0]               s_b_valid_o,
  input  logic [NumIn-1:0]               s_b_ready_i,
  input  logic [NumIn-1:0][InIdW-1:0]    s_ar_id_i,
  input  logic [NumIn-1:0][31:0]         s_ar_addr_i,
  input  logic [NumIn-1:0][7:0]          s_ar_len_i,
  input  logic [NumIn-1:0][2:0]          s_ar_size_i,
  input  logic [NumIn-1:0]               s_ar_valid_i,
  output logic [NumIn-1:0]               s_ar_ready_o,
  output logic [NumIn-1:0][InIdW-1:0]    s_r_id_o,
  output logic [NumIn-1:0][AxiDW-1:0]    s_r_data_o,
  output logic [NumIn-1:0]               s_r_last_o,
  output logic [NumIn-1:0]               s_r_valid_o,
  input  logic [NumIn-1:0]               s_r_ready_i,
  output logic [OutIdW-1:0]              m_aw_id_o,
  output logic [31:0]                    m_aw_addr_o,
  output logic [7:0]                     m_aw_len_o,
  output logic [2:0]                     m_aw_size_o,
  output logic                           m_aw_valid_o,
  input  logic                           m_aw_ready_i,
  output logic [AxiDW-1:0]               m_w_data_o,
  output logic [AxiDW/8-1:0]             m_w_strb_o,
  output logic                           m_w_last_o,
  output logic                           m_w_valid_o,
  input  logic                           m_w_ready_i,
  input  logic [OutIdW-1:0]              m_b_id_i,
  input  logic                           m_b_valid_i,
  output logic                           m_b_ready_o,
  output logic [OutIdW-1:0]              m_ar_id_o,
  output logic [31:0]                    m_ar_addr_o,
  output logic [7:0]                     m_ar_len_o,
  output logic [2:0]                     m_ar_size_o,
  output logic                           m_ar_valid_o,
  input  logic                           m_ar_ready_i,
  input  logic [OutIdW-1:0]              m_r_id_i,
  input  logic [AxiDW-1:0]               m_r_data_i,
  input  logic                           m_r_last_i,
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
  assign m_ar_valid_o = ar_any;
  assign m_ar_id_o    = {SW'(ar_idx), s_ar_id_i[ar_idx]};
  assign m_ar_addr_o  = s_ar_addr_i[ar_idx];
  assign m_ar_len_o   = s_ar_len_i[ar_idx];
  assign m_ar_size_o  = s_ar_size_i[ar_idx];
  assign s_ar_ready_o = m_ar_ready_i ? ar_gnt : '0;

  // AW, then that master's W beats to the last; no new AW meanwhile
  logic             w_open_q;
  logic [SIW-1:0]   w_idx_q;
  logic [NumIn-1:0] aw_gnt;
  logic [SIW-1:0]   aw_idx;
  logic             aw_any, aw_fire, w_fire;
  mp_rr_arb #(.N(NumIn)) i_aw_arb (
    .clk_i, .rst_ni, .req_i (w_open_q ? '0 : s_aw_valid_i),
    .advance_i (aw_fire), .gnt_o (aw_gnt), .idx_o (aw_idx), .valid_o (aw_any)
  );
  assign m_aw_valid_o = !w_open_q && aw_any;
  assign m_aw_id_o    = {SW'(aw_idx), s_aw_id_i[aw_idx]};
  assign m_aw_addr_o  = s_aw_addr_i[aw_idx];
  assign m_aw_len_o   = s_aw_len_i[aw_idx];
  assign m_aw_size_o  = s_aw_size_i[aw_idx];
  assign aw_fire      = m_aw_valid_o && m_aw_ready_i;
  assign m_w_valid_o  = w_open_q && s_w_valid_i[w_idx_q];
  assign m_w_data_o   = s_w_data_i[w_idx_q];
  assign m_w_strb_o   = s_w_strb_i[w_idx_q];
  assign m_w_last_o   = s_w_last_i[w_idx_q];
  assign w_fire       = m_w_valid_o && m_w_ready_i;
  always_comb begin
    s_aw_ready_o = '0;
    s_w_ready_o  = '0;
    if (m_aw_valid_o) s_aw_ready_o[aw_idx] = m_aw_ready_i;
    if (w_open_q)     s_w_ready_o[w_idx_q] = m_w_ready_i;
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      w_open_q <= 1'b0;
      w_idx_q  <= '0;
    end else if (aw_fire) begin
      w_open_q <= 1'b1;
      w_idx_q  <= aw_idx;
    end else if (w_fire && m_w_last_o) begin
      w_open_q <= 1'b0;
    end
  end

  // responses by the ID's top bits
  logic [SIW-1:0] b_idx, r_idx;
  if (NumIn > 1) begin : g_idx
    assign b_idx = m_b_id_i[OutIdW-1 -: SW];
    assign r_idx = m_r_id_i[OutIdW-1 -: SW];
  end else begin : g_one
    assign b_idx = '0;
    assign r_idx = '0;
  end
  for (genvar i = 0; i < NumIn; i++) begin : g_rsp
    assign s_b_id_o[i]    = m_b_id_i[InIdW-1:0];
    assign s_b_valid_o[i] = m_b_valid_i && b_idx == SIW'(i);
    assign s_r_id_o[i]    = m_r_id_i[InIdW-1:0];
    assign s_r_data_o[i]  = m_r_data_i;
    assign s_r_last_o[i]  = m_r_last_i;
    assign s_r_valid_o[i] = m_r_valid_i && r_idx == SIW'(i);
  end
  assign m_b_ready_o = s_b_ready_i[b_idx];
  assign m_r_ready_o = s_r_ready_i[r_idx];
endmodule
