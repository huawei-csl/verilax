// One valid/ready pipeline register at full throughput, or a wire when
// Bypass is set. The interconnect's cycle budget (ICN-LAT-001, D-0008) is
// spent entirely in these: one on each side of the group boundary and one at
// each tile's remote request and response ports.
module mp_pipe_reg #(
  parameter int unsigned DW     = 32,
  parameter bit          Bypass = 1'b0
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
  end else begin : g_reg
    logic          valid_q;
    logic [DW-1:0] data_q;
    assign in_ready_o  = !valid_q || out_ready_i;
    assign out_valid_o = valid_q;
    assign out_data_o  = data_q;
    always_ff @(posedge clk_i or negedge rst_ni) begin
      if (!rst_ni) valid_q <= 1'b0;
      else if (in_ready_o) valid_q <= in_valid_i;
    end
    always_ff @(posedge clk_i) begin
      if (in_ready_o && in_valid_i) data_q <= in_data_i;
    end
  end
endmodule
