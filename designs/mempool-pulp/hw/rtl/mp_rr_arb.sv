// Round-robin arbiter (ICN-ARB-001: starvation-free, D-0008). The grant is a
// function of the requests and the pointer only, never of the downstream
// ready, so no combinational loop can close through it. The pointer moves past
// the winner only when the grant is consumed.
module mp_rr_arb #(
  parameter int unsigned N  = 4,
  localparam int unsigned IW = (N > 1) ? $clog2(N) : 1
) (
  input  logic          clk_i,
  input  logic          rst_ni,
  input  logic [N-1:0]  req_i,
  input  logic          advance_i,
  output logic [N-1:0]  gnt_o,
  output logic [IW-1:0] idx_o,
  output logic          valid_o
);
  if (N == 1) begin : g_one
    assign gnt_o   = req_i;
    assign idx_o   = '0;
    assign valid_o = req_i[0];
  end else begin : g_rr
    logic [IW-1:0] ptr_q;
    logic [N-1:0]  mask, req_hi;
    logic [IW-1:0] idx_hi, idx_all;

    always_comb begin
      for (int unsigned i = 0; i < N; i++) mask[i] = (i >= ptr_q);
    end
    assign req_hi = req_i & mask;

    always_comb begin
      idx_hi  = '0;
      idx_all = '0;
      for (int i = N-1; i >= 0; i--) begin
        if (req_hi[i]) idx_hi  = IW'(i);
        if (req_i[i])  idx_all = IW'(i);
      end
    end

    assign valid_o = |req_i;
    assign idx_o   = (|req_hi) ? idx_hi : idx_all;
    always_comb begin
      gnt_o = '0;
      if (valid_o) gnt_o[idx_o] = 1'b1;
    end

    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni)                   ptr_q <= '0;
      else if (valid_o && advance_i) ptr_q <= (idx_o == IW'(N-1)) ? '0 : idx_o + 1'b1;
    end
  end
endmodule
