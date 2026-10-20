// Cycle-by-cycle comparison of a probe `fir6_top` against the emitted RTL.
//
// `ref_top` is <build>/fir6_top.v with its top renamed; `fir6_top` is the probe.
// Stimulus: random samples and coefficients with -128 and +127 forced one time in
// eight each (the corners FIR-RANGE-001's bound is attained at), x_valid 5/8 of
// cycles, a coefficient shift 1/8 and never in the same cycle as a sample
// (IO-COEF-003 is a contract on the producer), idle cycles between, and a reset
// every 20000 cycles so the reset state is compared more than once.
//
// Prints `done: <n> valid results compared, <m> mismatches`; run.sh treats any
// m > 0 as a refusal to place the probe.
`ifndef CYCLES
`define CYCLES 60000
`endif
module tb;
  reg clk = 0, rst = 1, xv = 0, cs = 0;
  reg [7:0] xd = 0, ci = 0;
  wire yv_r, yv_d;
  wire [31:0] yd_r, yd_d;
  ref_top  R(.clk(clk), .rst(rst), .x_valid(xv), .x_data(xd), .c_shift(cs), .c_in(ci),
             .y_valid(yv_r), .y_data(yd_r));
  fir6_top D(.clk(clk), .rst(rst), .x_valid(xv), .x_data(xd), .c_shift(cs), .c_in(ci),
             .y_valid(yv_d), .y_data(yd_d));
  integer i, err = 0, nv = 0, r;
  always #5 clk = ~clk;
  initial begin
    repeat (2) @(negedge clk);
    rst = 0;
    for (i = 0; i < `CYCLES; i = i + 1) begin
      @(negedge clk);
      if (yv_r !== yv_d || (yv_r && yd_r !== yd_d)) begin
        err = err + 1;
        if (err < 5) $display("MISMATCH cycle %0d: ref %h probe %h", i, yd_r, yd_d);
      end
      if (yv_r) nv = nv + 1;
      r = $random;
      xd = (r[3:0] == 0) ? 8'h80 : (r[3:0] == 1) ? 8'h7f : $random;
      ci = (r[7:4] == 0) ? 8'h80 : (r[7:4] == 1) ? 8'h7f : $random;
      case (r[10:8])
        0:       begin xv = 0; cs = 1; end
        1, 2:    begin xv = 0; cs = 0; end
        default: begin xv = 1; cs = 0; end
      endcase
      if (i % 20000 == 7) begin rst = 1; @(negedge clk); rst = 0; end
    end
    $display("done: %0d valid results compared, %0d mismatches", nv, err);
    $finish;
  end
endmodule
