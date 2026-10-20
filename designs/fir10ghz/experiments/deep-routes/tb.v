// Cycle-by-cycle comparison of a probe `fir6_top` against the emitted RTL,
// allowing the probe a latency other than one.
//
// `ref_top` is <build>/fir6_top.v with its top renamed; `fir6_top` is the probe,
// whose latency is `LAT` cycles (gen.py --info), the reference's `REFLAT`
// (3 since D-0015; pipeline-routes' copy of this bench assumed 1). The
// reference's (y_valid, y_data) is pushed through a LAT-REFLAT deep line and the probe must match the
// line's output every cycle: y_valid identically, y_data wherever it is valid.
// A reset clears the line as it clears the probe's pipeline, so results in
// flight on either side are dropped together.
//
// Stimulus is arith-routes' bench's: random samples and coefficients with -128
// and +127 forced one time in eight each (the corners FIR-RANGE-001's bound is
// attained at), x_valid 5/8 of cycles, a coefficient shift 1/8 and never in the
// same cycle as a sample (IO-COEF-003), idle cycles between, and a reset every
// 20000 cycles so the reset state is compared more than once.
//
// `MASK` > 0 (the direct form) skips the results of the first MASK samples
// accepted after a coefficient shift: the transposed chain and the direct form
// differ there by construction (gen.py says why), and the arithmetic is still
// checked on every other result. `RARE` makes a shift 1/128 of cycles instead
// of 1/8 (the other cycles idle), so that a masked probe is also held to most
// of its results rather than to the minority that fall six samples clear of a
// shift; run.sh runs a masked probe both ways.
//
// Prints `done: <n> valid results compared, <m> mismatches (<s> masked)`;
// run.sh treats any m > 0 as a refusal to place the probe.
`ifndef CYCLES
`define CYCLES 60000
`endif
`ifndef LAT
`define LAT 1
`endif
`ifndef REFLAT
`define REFLAT 1
`endif
`ifndef MASK
`define MASK 0
`endif
`ifndef RARE
`define RARE 0
`endif
module tb;
  localparam D = `LAT - `REFLAT;
  reg clk = 0, rst = 1, xv = 0, cs = 0;
  reg [7:0] xd = 0, ci = 0;
  wire yv_r, yv_d;
  wire [31:0] yd_r, yd_d;
  ref_top  R(.clk(clk), .rst(rst), .x_valid(xv), .x_data(xd), .c_shift(cs), .c_in(ci),
             .y_valid(yv_r), .y_data(yd_r));
  fir6_top P(.clk(clk), .rst(rst), .x_valid(xv), .x_data(xd), .c_shift(cs), .c_in(ci),
             .y_valid(yv_d), .y_data(yd_d));

  // the results the direct form may not be held to: the reference's result in
  // the current cycle is for the sample accepted at the last edge, and that
  // sample is masked when fewer than MASK samples were accepted since a shift
  reg [7:0] quiet = 0;
  reg m_cur = 0;
  always @(posedge clk) begin
    if (rst) begin quiet <= 0; m_cur <= 0; end
    else begin
      if (cs) quiet <= `MASK;
      else if (xv && quiet != 0) quiet <= quiet - 1;
      m_cur <= xv && (quiet != 0);
    end
  end

  // the delay line on the reference's output, flushed by reset
  reg [D:0] dv;
  reg [D:0] dm;
  reg [31:0] dd [0:D];
  integer j;
  always @(posedge clk) begin
    if (rst) begin
      for (j = 0; j <= D; j = j + 1) begin dv[j] <= 1'b0; dm[j] <= 1'b0; end
    end else begin
      for (j = D; j >= 1; j = j - 1) begin dv[j] <= dv[j-1]; dm[j] <= dm[j-1]; dd[j] <= dd[j-1]; end
      dv[0] <= yv_r; dm[0] <= m_cur; dd[0] <= yd_r;
    end
  end
  // D = 0: the reference's own output, this cycle; D >= 1: the line's last stage
  wire        exp_v = (D == 0) ? yv_r  : dv[(D == 0) ? 0 : D-1];
  wire        exp_m = (D == 0) ? m_cur : dm[(D == 0) ? 0 : D-1];
  wire [31:0] exp_d = (D == 0) ? yd_r  : dd[(D == 0) ? 0 : D-1];

  integer i, err = 0, nv = 0, nm = 0, r;
  always #5 clk = ~clk;
  initial begin
    repeat (2) @(negedge clk);
    rst = 0;
    for (i = 0; i < `CYCLES; i = i + 1) begin
      @(negedge clk);
      if (yv_d !== exp_v) begin
        err = err + 1;
        if (err < 5) $display("MISMATCH cycle %0d: valid ref %b probe %b", i, exp_v, yv_d);
      end else if (exp_v && !exp_m && yd_d !== exp_d) begin
        err = err + 1;
        if (err < 5) $display("MISMATCH cycle %0d: ref %h probe %h", i, exp_d, yd_d);
      end
      if (exp_v && !exp_m) nv = nv + 1;
      if (exp_v && exp_m) nm = nm + 1;
      r = $random;
      xd = (r[3:0] == 0) ? 8'h80 : (r[3:0] == 1) ? 8'h7f : $random;
      ci = (r[7:4] == 0) ? 8'h80 : (r[7:4] == 1) ? 8'h7f : $random;
      case (r[10:8])
        0:       begin xv = 0; cs = (`RARE == 0) || (r[14:11] == 0); end
        1, 2:    begin xv = 0; cs = 0; end
        default: begin xv = 1; cs = 0; end
      endcase
      if (i % 20000 == 7) begin rst = 1; @(negedge clk); rst = 0; end
    end
    $display("done: %0d valid results compared, %0d mismatches (%0d masked)", nv, err, nm);
    $finish;
  end
endmodule
