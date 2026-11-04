// Port-only declarations of the three SRAM macros, for synthesis. The models in
// pnr/verilog/ are for simulation; ORFS takes the cells from pnr/lib/.
(* blackbox *)
module fakeram7_256x32m (
  output logic [31:0] rd_out,
  input  logic [7:0]  addr_in,
  input  logic        we_in,
  input  logic [31:0] wd_in,
  input  logic [3:0]  w_mask_in,
  input  logic        clk,
  input  logic        ce_in
);
endmodule

(* blackbox *)
module fakeram7_64x256m (
  output logic [255:0] rd_out,
  input  logic [5:0]   addr_in,
  input  logic         we_in,
  input  logic [255:0] wd_in,
  input  logic [31:0]  w_mask_in,
  input  logic         clk,
  input  logic         ce_in
);
endmodule

// The group's (pnr/group/srams.cfg, D-0007): the RO cache's data array.
(* blackbox *)
module fakeram7_128x512m (
  output logic [511:0] rd_out,
  input  logic [6:0]   addr_in,
  input  logic         we_in,
  input  logic [511:0] wd_in,
  input  logic [63:0]  w_mask_in,
  input  logic         clk,
  input  logic         ce_in
);
endmodule
