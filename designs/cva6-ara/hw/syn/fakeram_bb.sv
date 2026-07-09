// fakeram_bb.sv — synthesis/elaboration blackboxes for the ASAP7 fakeram SRAM
// macros (TODO #14). One per distinct tc_sram geometry in cva6ara_soc; the
// tc_sram wrapper (tc_sram.sv) instantiates these by name and OpenROAD binds
// the matching LEF/LIB at floorplan (config.mk ADDITIONAL_LEFS/LIBS).
//
// The behavioural bodies live in verilog/fakeram7_*.v (FakeRAM2.0 output, used
// for gate-level sim / SDF). For RTL->GDS we want them opaque, so the front-end
// (gen-slang.sh) reads these blackbox stubs instead. Port list matches the
// generated macros exactly: single-port, whole-word (no byte-enable, no reset).
//
// Regenerate the macro set with gen-srams.sh; if a new geometry appears, add a
// blackbox here and a branch in tc_sram.sv.

/* verilator lint_off DECLFILENAME */
(* blackbox *) module fakeram7_32768x64 (
  output logic [63:0]  rd_out, input logic [14:0] addr_in,
  input  logic         we_in,  input logic [63:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_8192x64 (
  output logic [63:0]  rd_out, input logic [12:0] addr_in,
  input  logic         we_in,  input logic [63:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_64x256 (
  output logic [255:0] rd_out, input logic [5:0]  addr_in,
  input  logic         we_in,  input logic [255:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_64x128 (
  output logic [127:0] rd_out, input logic [5:0]  addr_in,
  input  logic         we_in,  input logic [127:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_64x64 (
  output logic [63:0]  rd_out, input logic [5:0]  addr_in,
  input  logic         we_in,  input logic [63:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_64x47 (
  output logic [46:0]  rd_out, input logic [5:0]  addr_in,
  input  logic         we_in,  input logic [46:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

(* blackbox *) module fakeram7_64x46 (
  output logic [45:0]  rd_out, input logic [5:0]  addr_in,
  input  logic         we_in,  input logic [45:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule

// systolic tile scratchpad bank (#61.6) — 512x32 (view in systolic_tile/{lef,lib}).
(* blackbox *) module fakeram7_512x32 (
  output logic [31:0]  rd_out, input logic [8:0]  addr_in,
  input  logic         we_in,  input logic [31:0] wd_in,
  input  logic         clk,    input logic        ce_in);
endmodule
/* verilator lint_on DECLFILENAME */
