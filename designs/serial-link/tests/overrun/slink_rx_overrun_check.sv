// Counts the flits the receive CDC FIFO drops (TODO #177b, Q-002).
//
// slink_phys_layer_rx pushes into its cdc_fifo_gray on every forwarded-clock
// edge with src_valid_i tied to 1 and src_ready_o left open, so a full FIFO
// drops a flit silently. Upstream's own check of that is commented out
// ("TODO: Fix assertion during reset"). This module is bound onto the receiver
// from outside the sources and counts the drops after reset, so the suite's
// files are compiled unchanged.
module slink_rx_overrun_check #(
  parameter int W = 16
) (
  input logic         clk_i,
  input logic         rst_ni,
  input logic         valid_i,
  input logic         ready_i,
  input logic [W-1:0] data_i,
  // The read side, in the receiver's own clock domain: with the push count it
  // gives the FIFO's fill, and its peak is the margin an overrun would eat.
  input logic         rd_clk_i,
  input logic         rd_i
);
  int unsigned pops = 0, peak = 0;
  always @(posedge rd_clk_i) if (rst_ni && rd_i) pops++;
  // With +slink_flit_log=<file>, every accepted flit is appended to <file> as
  // "rx <instance> <time> <data>", for a comparison with what the far end sent.
  int fd = 0;
  string log_path;
  initial if ($value$plusargs("slink_flit_log=%s", log_path)) fd = $fopen(log_path, "a");
  int unsigned drops = 0, pushes = 0;
  // Reset edges, so a flit can be placed against the receiver's reset.
  always @(rst_ni) if (fd != 0) begin
    $fdisplay(fd, "rst %m %0t %b", $time, rst_ni); $fflush(fd);
  end
  always @(posedge clk_i) begin
    // The count of accepted pushes is the check's own control: a run that
    // reports none has not observed the FIFO, and its zero drops mean nothing.
    if (rst_ni && valid_i && ready_i) begin
      pushes++;
      if (pushes - pops > peak) peak = pushes - pops;
      if (fd != 0) begin $fdisplay(fd, "rx %m %0t %h", $time, data_i); $fflush(fd); end
    end
    if (rst_ni && valid_i && !ready_i) begin
      if (drops == 0) begin
        $display("[OVERRUN] %m: first dropped flit at %0t", $time);
        $fflush();  // a run that stalls after its first drop must still say so
      end
      drops++;
    end
  end
  final $display("[OVERRUN] %m: %0d dropped flit(s), %0d pushed, peak fill %0d", drops, pushes,
                 peak);
endmodule

bind slink_phys_layer_rx slink_rx_overrun_check #(.W($bits(data_in))) i_overrun_check (
  .clk_i   ( ddr_rcv_clk_i            ),
  .rst_ni  ( rst_ni                   ),
  .valid_i ( i_cdc_in.src_valid_i     ),
  .ready_i ( i_cdc_in.src_ready_o     ),
  .data_i  ( data_in                  ),
  .rd_clk_i( clk_i                    ),
  .rd_i    ( data_in_valid_o & data_in_ready_i )
);

// The sending side of the same log: every flit the transmitter hands to its
// lanes, in the sender's clock domain.
module slink_tx_flit_log #(
  parameter int W = 16
) (
  input logic         clk_i,
  input logic         rst_ni,
  input logic         valid_i,
  input logic         ready_i,
  input logic [W-1:0] data_i
);
  int fd = 0;
  string log_path;
  initial if ($value$plusargs("slink_flit_log=%s", log_path)) fd = $fopen(log_path, "a");
  always @(posedge clk_i)
    if (fd != 0 && rst_ni && valid_i && ready_i) begin
      $fdisplay(fd, "tx %m %0t %h", $time, data_i); $fflush(fd);
    end
endmodule

bind slink_phys_layer_tx slink_tx_flit_log #(.W($bits(data_out_i))) i_flit_log (
  .clk_i   ( clk_i            ),
  .rst_ni  ( rst_ni           ),
  .valid_i ( data_out_valid_i ),
  .ready_i ( data_out_ready_o ),
  .data_i  ( data_out_i       )
);
