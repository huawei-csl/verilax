// A fully connected valid/ready crossbar: NI requesters, NO targets, one
// round-robin arbiter per target. Every crossbar of TopH is one of these
// (ICN-TOP-001): the tile crossbar (requesters -> banks), the response
// crossbar back, and each group's 16x16 request and response crossbars.
module mp_xbar #(
  parameter int unsigned NI = 4,
  parameter int unsigned NO = 4,
  parameter int unsigned DW = 32,
  localparam int unsigned TW = (NO > 1) ? $clog2(NO) : 1,
  localparam int unsigned SW = (NI > 1) ? $clog2(NI) : 1
) (
  input  logic                   clk_i,
  input  logic                   rst_ni,
  input  logic [NI-1:0]          in_valid_i,
  output logic [NI-1:0]          in_ready_o,
  input  logic [NI-1:0][TW-1:0]  in_tgt_i,
  input  logic [NI-1:0][DW-1:0]  in_data_i,
  output logic [NO-1:0]          out_valid_o,
  input  logic [NO-1:0]          out_ready_i,
  output logic [NO-1:0][DW-1:0]  out_data_o,
  output logic [NO-1:0][SW-1:0]  out_src_o
);
  logic [NO-1:0][NI-1:0] req, gnt;

  for (genvar o = 0; o < NO; o++) begin : g_out
    for (genvar i = 0; i < NI; i++) begin : g_req
      if (NO > 1) begin : g_sel
        assign req[o][i] = in_valid_i[i] && (in_tgt_i[i] == TW'(o));
      end else begin : g_all
        assign req[o][i] = in_valid_i[i];
      end
    end
    mp_rr_arb #(.N(NI)) i_arb (
      .clk_i, .rst_ni,
      .req_i     (req[o]),
      .advance_i (out_ready_i[o]),
      .gnt_o     (gnt[o]),
      .idx_o     (out_src_o[o]),
      .valid_o   (out_valid_o[o])
    );
    assign out_data_o[o] = in_data_i[out_src_o[o]];
  end

  always_comb begin
    in_ready_o = '0;
    for (int unsigned o = 0; o < NO; o++)
      for (int unsigned i = 0; i < NI; i++)
        if (gnt[o][i] && out_ready_i[o]) in_ready_o[i] = 1'b1;
  end
endmodule
