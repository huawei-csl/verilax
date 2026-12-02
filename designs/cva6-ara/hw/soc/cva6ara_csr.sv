// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// Top-level control/status register block: generated csr_reg_top (TL-UL
// device) + end-of-computation latch.
//
// EOC mechanism (mirrors ara_soc's ctrl_registers): firmware writes
// (code << 1) | 1 to the EXIT register (offset 0xC); this block latches the
// valid bit and the code, and the top level exposes them as
// exit_o = {code, valid} so the testbench convention
// `if (exit_o[0]) $finish(exit_o >> 1)` holds.
//
// CTRL.{GO,SOFT_RST} and STATUS.{BUSY,DONE} are reserved until the
// accelerator datapath lands: hardware ignores / zeroes them.
//
// See docs/architecture/cva6ara-soc-top.md §7.

module cva6ara_csr #(
  // Hardware revision reported in VERSION; matches the Hjson revision 0.1.0.
  parameter logic [7:0] VersionMajor = 8'd0,
  parameter logic [7:0] VersionMinor = 8'd1,
  parameter logic [7:0] VersionPatch = 8'd0,
  // Dependent parameters. DO NOT CHANGE!
  localparam int unsigned ExitCodeWidth = 32
) (
  input  logic                     clk_i,
  input  logic                     rst_ni,
  // TL-UL device port
  input  tlul_pkg::tl_h2d_t        tl_i,
  output tlul_pkg::tl_d2h_t        tl_o,
  // End of computation: valid latches once EXIT is written with bit 0 set.
  output logic                     exit_valid_o,
  output logic [ExitCodeWidth-1:0] exit_code_o
);

  csr_reg_pkg::csr_reg2hw_t reg2hw;
  csr_reg_pkg::csr_hw2reg_t hw2reg;

  logic reg_intg_err;

  csr_reg_top i_csr_reg_top (
    .clk_i     (clk_i       ),
    .rst_ni    (rst_ni      ),
    .tl_i      (tl_i        ),
    .tl_o      (tl_o        ),
    .reg2hw    (reg2hw      ),
    .hw2reg    (hw2reg      ),
    .intg_err_o(reg_intg_err)
  );

  // Hard-wired version; status reserved.
  assign hw2reg.version.major.d = VersionMajor;
  assign hw2reg.version.minor.d = VersionMinor;
  assign hw2reg.version.patch.d = VersionPatch;
  assign hw2reg.status.busy.d   = 1'b0;
  assign hw2reg.status.done.d   = 1'b0;

  // EXIT: the written value is (code << 1) | valid. Latch on the write
  // strobe; once valid, the first exit code sticks.
  logic                     exit_valid_q, exit_valid_d;
  logic [ExitCodeWidth-1:0] exit_code_q, exit_code_d;

  always_comb begin
    exit_valid_d = exit_valid_q;
    exit_code_d  = exit_code_q;
    if (reg2hw.exit.qe && !exit_valid_q) begin
      exit_valid_d = reg2hw.exit.q[0];
      exit_code_d  = {1'b0, reg2hw.exit.q[ExitCodeWidth-1:1]};
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      exit_valid_q <= 1'b0;
      exit_code_q  <= '0;
    end else begin
      exit_valid_q <= exit_valid_d;
      exit_code_q  <= exit_code_d;
    end
  end

  assign exit_valid_o = exit_valid_q;
  assign exit_code_o  = exit_code_q;

  // Consume unused reg2hw fields (CTRL reserved) and the integrity error
  // (no alert infrastructure at bring-up).
  logic unused_signals;
  assign unused_signals = &{1'b1, reg_intg_err,
                            reg2hw.ctrl.go.q, reg2hw.ctrl.soft_rst.q};

endmodule : cva6ara_csr
