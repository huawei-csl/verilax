// Copyright 2021 ETH Zurich and University of Bologna.
// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// Top-level Verilator testbench for the native cva6ara_soc.
// Adapted from hw/vendor/ara/hardware/tb/ara_tb_verilator.sv
// (SHL-0.51).
//
// Clock/reset are driven by the C++ sim controller (lowrisc simutil, see
// cva6ara_tb.cpp); this module instantiates the DUT, sinks the UART TX byte
// stream to stdout, and turns the EXIT CSR write into $finish.
//
// EOC convention (ara_soc / cva6ara_csr): exit_o = {code, valid};
// simulation status = exit_o >> 1.

module cva6ara_tb_verilator #(
    parameter int unsigned NrLanes = 0,
    parameter int unsigned VLEN    = 0
  )(
    input  logic        clk_i,
    input  logic        rst_ni,
    output logic [63:0] exit_o
  );

  /*********
   *  DUT  *
   *********/

  logic [7:0] uart_tx_byte;
  logic       uart_tx_valid;

  cva6ara_soc #(
    .NrLanes(NrLanes),
    .VLEN   (VLEN   )
  ) dut (
    .clk_i          (clk_i        ),
    .rst_ni         (rst_ni       ),
    .exit_o         (exit_o       ),
    .uart_tx_byte_o (uart_tx_byte ),
    .uart_tx_valid_o(uart_tx_valid),
    .uart_tx_ready_i(1'b1         ), // TB sink never back-pressures
    .uart_rx_byte_i (8'h00        ),
    .uart_rx_valid_i(1'b0         )
  );

  /**********
   *  UART  *
   **********/

  // Print each dequeued TX byte immediately (the sim is also run under
  // `stdbuf -o0`, but flush explicitly so redirected output stays live).
  always @(posedge clk_i) begin
    if (rst_ni && uart_tx_valid) begin
      $write("%c", uart_tx_byte);
      $fflush;
    end
  end

  /*********
   *  EOC  *
   *********/

  // `rst_ni &&`, for the same reason the UART sink above has it. At RTL every
  // register comes out of the simulator at zero, so `exit_o` reads 0 through
  // reset whether or not anyone looked. A GATE netlist has no such courtesy:
  // ASAP7's flops present QN, so a netlist powered up all-QN-low is a design
  // whose `exit_o` is ALL ONES before it has been clocked, and this block used
  // to read that as the program finishing with exit code 0x7fff_ffff on the
  // very first edge -- `Executed cycles: 0`, before the async reset that is
  // about to clear it. Both power-up states are honest; sampling end-of-test
  // during reset is what was not well posed (the same finding as TODO #28).
  always @(posedge clk_i) begin
    if (rst_ni && exit_o[0]) begin
      if (exit_o >> 1) begin
        $write("Core Test *** FAILURE *** (exit code = %0d)\n", exit_o >> 1);
      end else begin
        $write("Core Test *** SUCCESS *** (exit code = 0)\n");
      end
      $finish;
    end
  end

endmodule : cva6ara_tb_verilator
