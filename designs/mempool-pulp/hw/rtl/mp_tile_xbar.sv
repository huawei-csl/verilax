// The tile crossbar (ICN-TILE-001): N cores and E external requesters (the
// four incoming remote ports and the DMA port) to B banks.
//
// Two classes per bank, each round-robin within itself (ICN-ARB-001), so that
// an external port's ready never depends on what this tile's cores request in
// the same cycle: that ready leaves the tile and lands on a register in
// another tile, and through a single class it would sit at the end of the
// core's whole fetch-to-bank path (D-0008). External requests win a bank by
// default; when a core loses one to an external request that the bank takes,
// the bank's turn flag gives the cores the next cycle outright, with the
// external ports held off, so no requester of either class starves. The flag
// moves only on a grant the bank accepts: moving it in a cycle the bank was
// busy (an AMO's write-back) let the cores take every free cycle and starved
// the external ports (TODO #141i).
module mp_tile_xbar #(
  parameter int unsigned NC = 4,         // cores, inputs 0 .. NC-1
  parameter int unsigned NE = 5,         // external ports, inputs NC .. NC+NE-1
  parameter int unsigned NO = 16,
  parameter int unsigned DW = 32,
  localparam int unsigned NI = NC + NE,
  localparam int unsigned TW = (NO > 1) ? $clog2(NO) : 1,
  localparam int unsigned SW = (NI > 1) ? $clog2(NI) : 1,
  localparam int unsigned CW = (NC > 1) ? $clog2(NC) : 1,
  localparam int unsigned EW = (NE > 1) ? $clog2(NE) : 1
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
  logic [NO-1:0][NC-1:0] creq, cgnt;
  logic [NO-1:0][NE-1:0] ereq, egnt;
  logic [NO-1:0]         turn_q;

  for (genvar o = 0; o < NO; o++) begin : g_out
    logic [CW-1:0] cidx;
    logic [EW-1:0] eidx;
    logic          cany, eany, use_ext;
    for (genvar i = 0; i < NI; i++) begin : g_req
      logic hit;
      assign hit = in_valid_i[i] && ((NO == 1) || in_tgt_i[i] == TW'(o));
      if (i < NC) begin : g_c
        assign creq[o][i] = hit;
      end else begin : g_e
        assign ereq[o][i-NC] = hit;
      end
    end
    assign use_ext = eany && !turn_q[o];

    mp_rr_arb #(.N(NC)) i_carb (
      .clk_i, .rst_ni, .req_i (creq[o]), .advance_i (!use_ext && out_ready_i[o]),
      .gnt_o (cgnt[o]), .idx_o (cidx), .valid_o (cany)
    );
    mp_rr_arb #(.N(NE)) i_earb (
      .clk_i, .rst_ni, .req_i (ereq[o]), .advance_i (use_ext && out_ready_i[o]),
      .gnt_o (egnt[o]), .idx_o (eidx), .valid_o (eany)
    );

    assign out_valid_o[o] = use_ext || cany;
    assign out_src_o[o]   = use_ext ? SW'(NC + eidx) : SW'(cidx);
    assign out_data_o[o]  = in_data_i[out_src_o[o]];

    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni)                         turn_q[o] <= 1'b0;
      else if (!cany)                      turn_q[o] <= 1'b0;
      else if (use_ext && out_ready_i[o])  turn_q[o] <= 1'b1;  // a core lost: its turn next
      else if (!use_ext && out_ready_i[o]) turn_q[o] <= 1'b0;  // a core won
      // neither moved (the bank was busy): the turn stays where it is
    end
  end

  always_comb begin
    in_ready_o = '0;
    for (int unsigned o = 0; o < NO; o++) begin
      for (int unsigned i = 0; i < NC; i++)
        if (cgnt[o][i] && !use_ext_f(o) && out_ready_i[o]) in_ready_o[i] = 1'b1;
      for (int unsigned i = 0; i < NE; i++)
        if (egnt[o][i] && !turn_q[o] && out_ready_i[o]) in_ready_o[NC+i] = 1'b1;
    end
  end

  function automatic logic use_ext_f(input int unsigned o);
    return (|ereq[o]) && !turn_q[o];
  endfunction
endmodule
