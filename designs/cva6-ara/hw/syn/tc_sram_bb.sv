// tc_sram_bb.sv — synthesis blackbox for tech_cells_generic tc_sram.
//
// The real tc_sram is a behavioural SRAM model (with a $urandom/$clog2-unrolled
// `initial` block for sim memory init) that we do NOT want to synthesise: every
// tc_sram instance maps to a real ASAP7 SRAM macro at synth time (#H14, see
// MEMORY-INVENTORY.md). gen-slang.sh substitutes this empty blackbox for the
// real source so yosys-slang elaborates the SoC with tc_sram as a leaf.
//
// Signature mirrors deps/tech_cells_generic/src/rtl/tc_sram.sv, but the three
// `type` parameters (addr_t/data_t/be_t) are inlined as packed vectors —
// yosys-slang blackboxes may not carry type parameters.
(* blackbox *)
module tc_sram #(
  parameter int unsigned NumWords    = 32'd1024,
  parameter int unsigned DataWidth   = 32'd128,
  parameter int unsigned ByteWidth   = 32'd8,
  parameter int unsigned NumPorts    = 32'd2,
  parameter int unsigned Latency     = 32'd1,
  parameter              SimInit     = "none",
  parameter bit          PrintSimCfg = 1'b0,
  parameter              ImplKey     = "none",
  parameter int unsigned AddrWidth = (NumWords > 32'd1) ? $clog2(NumWords) : 32'd1,
  parameter int unsigned BeWidth   = (DataWidth + ByteWidth - 32'd1) / ByteWidth
) (
  input  logic                                 clk_i,
  input  logic                                 rst_ni,
  input  logic  [NumPorts-1:0]                 req_i,
  input  logic  [NumPorts-1:0]                 we_i,
  input  logic  [NumPorts-1:0][AddrWidth-1:0]  addr_i,
  input  logic  [NumPorts-1:0][DataWidth-1:0]  wdata_i,
  input  logic  [NumPorts-1:0][BeWidth-1:0]    be_i,
  output logic  [NumPorts-1:0][DataWidth-1:0]  rdata_o
);
endmodule
