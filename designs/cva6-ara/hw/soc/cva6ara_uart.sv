// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// Minimal byte-stream UART: generated uart_reg_top (TL-UL device) + TX/RX
// FIFOs + interrupt primitives. No serial shifter / baud rate — the byte
// stream ports are consumed/driven directly by the simulation testbench.
//
// Register map (hw/spec/blocks/uart.hjson -> sw/include/uart.h):
//   INTR_STATE 0x0 / INTR_ENABLE 0x4 / INTR_TEST 0x8
//   TXDATA 0xC / RXDATA 0x10 / STATUS 0x14
//
// Interrupt events (fixed watermarks, OpenTitan event style):
//   tx_watermark: TX FIFO level transitions to empty (watermark 1)
//   rx_watermark: RX FIFO level transitions to non-empty
//
// See docs/architecture/cva6ara-soc-top.md §6.

module cva6ara_uart #(
  parameter int unsigned TxFifoDepth = 16,
  parameter int unsigned RxFifoDepth = 16,
  // Dependent parameters. DO NOT CHANGE!
  localparam int unsigned ByteWidth  = 8
) (
  input  logic                 clk_i,
  input  logic                 rst_ni,
  // TL-UL device port
  input  tlul_pkg::tl_h2d_t    tl_i,
  output tlul_pkg::tl_d2h_t    tl_o,
  // TX byte stream (testbench prints these)
  output logic [ByteWidth-1:0] tx_byte_o,
  output logic                 tx_valid_o,
  input  logic                 tx_ready_i,
  // RX byte stream (testbench injection; dropped when the FIFO is full)
  input  logic [ByteWidth-1:0] rx_byte_i,
  input  logic                 rx_valid_i,
  // Interrupt lines
  output logic                 intr_tx_watermark_o,
  output logic                 intr_rx_watermark_o
);

  `include "common_cells/registers.svh"

  uart_reg_pkg::uart_reg2hw_t reg2hw;
  uart_reg_pkg::uart_hw2reg_t hw2reg;

  logic reg_intg_err;

  uart_reg_top i_uart_reg_top (
    .clk_i     (clk_i       ),
    .rst_ni    (rst_ni      ),
    .tl_i      (tl_i        ),
    .tl_o      (tl_o        ),
    .reg2hw    (reg2hw      ),
    .hw2reg    (hw2reg      ),
    .intg_err_o(reg_intg_err)
  );

  //////////
  //  TX  //
  //////////

  logic tx_full, tx_empty;
  logic tx_push, tx_pop;
  logic [$clog2(TxFifoDepth)-1:0] tx_usage;

  // Byte enqueued by a TXDATA write; dropped when full (sw polls STATUS.TX_FULL).
  assign tx_push    = reg2hw.txdata.qe && !tx_full;
  assign tx_valid_o = !tx_empty;
  assign tx_pop     = tx_valid_o && tx_ready_i;

  fifo_v3 #(
    .FALL_THROUGH(1'b0       ),
    .DATA_WIDTH  (ByteWidth  ),
    .DEPTH       (TxFifoDepth)
  ) i_tx_fifo (
    .clk_i     (clk_i          ),
    .rst_ni    (rst_ni         ),
    .flush_i   (1'b0           ),
    .testmode_i(1'b0           ),
    .full_o    (tx_full        ),
    .empty_o   (tx_empty       ),
    .usage_o   (tx_usage       ),
    .data_i    (reg2hw.txdata.q),
    .push_i    (tx_push        ),
    .data_o    (tx_byte_o      ),
    .pop_i     (tx_pop         )
  );

  //////////
  //  RX  //
  //////////

  logic rx_full, rx_empty;
  logic rx_push, rx_pop;
  logic [$clog2(RxFifoDepth)-1:0] rx_usage;

  // Push on injection (drop when full); pop on an RXDATA read.
  assign rx_push = rx_valid_i && !rx_full;
  assign rx_pop  = reg2hw.rxdata.data.re && !rx_empty;

  fifo_v3 #(
    .FALL_THROUGH(1'b0       ),
    .DATA_WIDTH  (ByteWidth  ),
    .DEPTH       (RxFifoDepth)
  ) i_rx_fifo (
    .clk_i     (clk_i               ),
    .rst_ni    (rst_ni              ),
    .flush_i   (1'b0                ),
    .testmode_i(1'b0                ),
    .full_o    (rx_full             ),
    .empty_o   (rx_empty            ),
    .usage_o   (rx_usage            ),
    .data_i    (rx_byte_i           ),
    .push_i    (rx_push             ),
    .data_o    (hw2reg.rxdata.data.d),
    .pop_i     (rx_pop              )
  );

  assign hw2reg.rxdata.empty.d  = rx_empty;
  assign hw2reg.status.tx_full.d  = tx_full;
  assign hw2reg.status.rx_empty.d = rx_empty;

  //////////////////
  //  Interrupts  //
  //////////////////

  // Edge-detect the FIFO state to generate single-cycle events.
  logic tx_empty_q, rx_empty_q;
  `FF(tx_empty_q, tx_empty, 1'b1)
  `FF(rx_empty_q, rx_empty, 1'b1)

  logic event_tx_watermark, event_rx_watermark;
  assign event_tx_watermark = tx_empty && !tx_empty_q;  // fell to empty
  assign event_rx_watermark = !rx_empty && rx_empty_q;  // rose to non-empty

  prim_intr_hw #(
    .Width(1)
  ) i_intr_tx_watermark (
    .clk_i                 (clk_i                             ),
    .rst_ni                (rst_ni                            ),
    .event_intr_i          (event_tx_watermark                ),
    .reg2hw_intr_enable_q_i(reg2hw.intr_enable.tx_watermark.q ),
    .reg2hw_intr_test_q_i  (reg2hw.intr_test.tx_watermark.q   ),
    .reg2hw_intr_test_qe_i (reg2hw.intr_test.tx_watermark.qe  ),
    .reg2hw_intr_state_q_i (reg2hw.intr_state.tx_watermark.q  ),
    .hw2reg_intr_state_de_o(hw2reg.intr_state.tx_watermark.de ),
    .hw2reg_intr_state_d_o (hw2reg.intr_state.tx_watermark.d  ),
    .intr_o                (intr_tx_watermark_o               )
  );

  prim_intr_hw #(
    .Width(1)
  ) i_intr_rx_watermark (
    .clk_i                 (clk_i                             ),
    .rst_ni                (rst_ni                            ),
    .event_intr_i          (event_rx_watermark                ),
    .reg2hw_intr_enable_q_i(reg2hw.intr_enable.rx_watermark.q ),
    .reg2hw_intr_test_q_i  (reg2hw.intr_test.rx_watermark.q   ),
    .reg2hw_intr_test_qe_i (reg2hw.intr_test.rx_watermark.qe  ),
    .reg2hw_intr_state_q_i (reg2hw.intr_state.rx_watermark.q  ),
    .hw2reg_intr_state_de_o(hw2reg.intr_state.rx_watermark.de ),
    .hw2reg_intr_state_d_o (hw2reg.intr_state.rx_watermark.d  ),
    .intr_o                (intr_rx_watermark_o               )
  );

  // Consume unused reg2hw fields (RXDATA is hwext: its q mirrors hw2reg.d and
  // the empty-field read strobe duplicates data.re) and the integrity error
  // (no alert infrastructure at bring-up).
  logic unused_signals;
  assign unused_signals = &{1'b1, reg_intg_err, tx_usage, rx_usage,
                            reg2hw.rxdata.data.q, reg2hw.rxdata.empty.q,
                            reg2hw.rxdata.empty.re};

endmodule : cva6ara_uart
