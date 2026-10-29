// One valid/ready pipeline register at full throughput. The interconnect's
// cycle budget (ICN-LAT-001, D-0008) is spent entirely in these: one on each
// side of the group boundary and one at each tile's remote request and
// response ports.
//
// By default it is a two-entry skid buffer, so in_ready_o is a register too:
// no ready travels combinationally through it. That is what keeps a tile's ports, and a
// group's boundary, free of paths that enter and leave in the same cycle
// (D-0008). The data path is unchanged: one register, one cycle. The second
// entry only fills when the consumer stalls. Skid = 0 gives the plain
// one-entry register, whose ready passes through combinationally — for a
// port whose ready arrives early, where only the data path needs cutting.
module mp_pipe_reg #(
  parameter int unsigned DW     = 32,
  parameter bit          Bypass = 1'b0,
  parameter bit          Skid   = 1'b1
) (
  input  logic          clk_i,
  input  logic          rst_ni,
  input  logic          in_valid_i,
  output logic          in_ready_o,
  input  logic [DW-1:0] in_data_i,
  output logic          out_valid_o,
  input  logic          out_ready_i,
  output logic [DW-1:0] out_data_o
);
  if (Bypass) begin : g_bypass
    assign out_valid_o = in_valid_i;
    assign in_ready_o  = out_ready_i;
    assign out_data_o  = in_data_i;
  end else if (!Skid) begin : g_plain
    logic          valid_q;
    logic [DW-1:0] data_q;
    assign in_ready_o  = !valid_q || out_ready_i;
    assign out_valid_o = valid_q;
    assign out_data_o  = data_q;
    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni)         valid_q <= 1'b0;
      else if (in_ready_o) valid_q <= in_valid_i;
    end
    always_ff @(posedge clk_i) begin
      if (in_ready_o && in_valid_i) data_q <= in_data_i;
    end
  end else begin : g_reg
    logic          valid_q, skid_valid_q;
    logic [DW-1:0] data_q, skid_q;
    assign in_ready_o  = !skid_valid_q;
    assign out_valid_o = valid_q;
    assign out_data_o  = data_q;
    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni) begin
        valid_q      <= 1'b0;
        skid_valid_q <= 1'b0;
      end else begin
        if (!valid_q || out_ready_i) begin
          // the output moves: refill it from the skid entry, else the input
          valid_q      <= skid_valid_q || (in_valid_i && in_ready_o);
          skid_valid_q <= 1'b0;
        end else if (in_valid_i && in_ready_o) begin
          // the output is stuck and a new word arrives: park it
          skid_valid_q <= 1'b1;
        end
      end
    end
    always_ff @(posedge clk_i) begin
      if (!valid_q || out_ready_i) data_q <= skid_valid_q ? skid_q : in_data_i;
      if (valid_q && !out_ready_i && in_valid_i && in_ready_o) skid_q <= in_data_i;
    end
  end
endmodule
