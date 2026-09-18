// tc_sram.sv — synthesis wrapper mapping tech_cells_generic `tc_sram` onto the
// ASAP7 fakeram SRAM macros (TODO #14, "wrapper tc_sram -> macro mapping").
//
// WHY a wrapper and not a blackbox: every SoC memory instantiates the *one*
// parameterised module `tc_sram`. If we blackbox tc_sram, all 34 instances keep
// the single master name `tc_sram` (with differing parameters) — and OpenROAD
// maps an instance to a LEF MACRO by *module name*, so it can't tell a 256 KiB
// RAM from a 64x46 cache tag. This wrapper resolves each (NumWords, DataWidth)
// at elaboration to a distinctly-named fakeram macro, so the post-elaboration
// netlist carries real macro names that the LEF/LIB (gen-srams.sh) back.
//
// The interface is identical to deps/tech_cells_generic/src/rtl/tc_sram.sv (the
// three type params inlined as packed vectors, matching tc_sram_bb.sv) so the
// surrounding RTL connects unchanged. The front-end (gen-slang.sh) reads this
// in place of the behavioural tc_sram.
//
// Modelling notes (predictive ASAP7 flow, ADR-0005 — not a real PDK):
//   * All reachable instances are single-port (NumPorts==1); see
//     MEMORY-INVENTORY.md. Port index 0 is wired through.
//   * be_i (byte-enable) is wired through to the macro's `w_mask_in`, which is
//     the same signal under the generator's name: one bit per byte, ceil
//     (DataWidth/8) wide, the top bit covering a partial byte at 46 and 47 bits.
//     It was dropped here once, on the claim that the RAM path drives full 64b
//     words. It does not: CVA6 write-throughs a `sw` as a 4-byte AXI strobe, its
//     dcache data array is BYTE_ACCESS(1), and Ara's VRF banks write under a
//     mask. With be_i dropped each of those wrote the whole word and clobbered
//     the bytes beside it, which is what `conform-synth` caught -- a netlist
//     disagreeing with firmware the `rtl` leg passes. rst_ni is still unused
//     (the macros have no reset).
//   * Latency==1 matches the fakeram single-cycle synchronous read.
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

  if (NumWords == 32'd32768 && DataWidth == 32'd64) begin : g_ram
    fakeram7_32768x64 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd8192 && DataWidth == 32'd64) begin : g_rom
    fakeram7_8192x64 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd64 && DataWidth == 32'd256) begin : g_dcache_data
    fakeram7_64x256 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd64 && DataWidth == 32'd128) begin : g_icache_data
    fakeram7_64x128 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd64 && DataWidth == 32'd64) begin : g_vrf
    fakeram7_64x64 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd64 && DataWidth == 32'd47) begin : g_tag47
    fakeram7_64x47 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd64 && DataWidth == 32'd46) begin : g_tag46
    fakeram7_64x46 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else if (NumWords == 32'd512 && DataWidth == 32'd32) begin : g_spad
    // systolic tile scratchpad bank (#61.6): 64x of this 512x32 macro make the
    // 128 KiB tile-local TCDM. Distinct from the SoC set (cva6ara_soc has no
    // 512x32); its fakeram view lives in hw/syn/designs/systolic_tile/{lef,lib}.
    fakeram7_512x32 i_macro (
      .clk(clk_i), .ce_in(req_i[0]), .we_in(we_i[0]),
      .addr_in(addr_i[0]), .wd_in(wdata_i[0]), .rd_out(rdata_o[0]),
      .w_mask_in(be_i[0]));
  end else begin : g_unmapped
    // Drift guard: an instance with no macro. Elaboration of THIS branch fails
    // on the undeclared module below (untaken branches are not elaborated).
    // Fix: add the (NumWords x DataWidth) tuple to srams.cfg, regenerate with
    // gen-srams.sh, add a blackbox in fakeram_bb.sv and a branch here.
    tc_sram_UNMAPPED_GEOMETRY__see_MEMORY_INVENTORY i_err ();
  end

endmodule
