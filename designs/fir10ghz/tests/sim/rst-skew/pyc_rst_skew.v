// A register's synchronous reset, arriving late — IO-RST-001, D-0026. A test
// double, never synthesised: `test_reset.py` builds a second harness over the
// same emitted `fir6_top.v` in which `fir6_sim.skewed_verilog` gives every
// pyCircuit storage primitive (sv2v's `dff_*`/`dffe_*` specialisations) one
// instance of this module and resets each bit from its output `r[b]` instead of
// from `rst`, and nothing else about the design changes.
//
// D-0026 times the `rst` port as an N-cycle path (`set_multicycle_path -setup N
// -from [get_ports rst]`, `-hold N-1`): the reset tree may take up to N clock
// periods, so a flip-flop sees a change of `rst` at any one of the N edges after
// it was launched, and its neighbour at a different one. This module makes that
// happen on purpose. Each BIT of each register sees the rising edge of `rst`
// `da` cycles late and the falling edge `dr` cycles late, with `da` and `dr`
// drawn independently in 0 .. N-1 from a hash of the instance path, the bit and
// the `+rst_seed=<n>` plusarg — so every seed is a different layout of the
// reset tree, and the six cells (one module, six instances) differ from each
// other. N is `RST_SKEW_N`, defined on the verilator command line from the
// clause (fir6_model.RESET_CYCLES).
//
// Seen through two delays, a reset pulse of M >= N cycles at the port is high
// at this bit from `da` to `M - 1 + dr`: the OR of the two delayed copies when
// the rise is no slower than the fall, their AND when it is. Both are at least
// one cycle long, which is IO-RST-001's reason for asking M >= N.
`ifndef RST_SKEW_N
`define RST_SKEW_N 2
`endif
module pyc_rst_skew #(
  parameter WIDTH = 1
) (
  input              clk,
  input              rst,
  output [WIDTH-1:0] r
);
  localparam integer N = `RST_SKEW_N;
  // hist[j] is `rst` as it was presented j+1 cycles ago.
  reg [N-1:0] hist = {N{1'b0}};
  always @(posedge clk) hist <= {hist[N-2:0], rst};

  integer da [0:WIDTH-1];
  integer dr [0:WIDTH-1];
  integer seed, b, i;
  reg [63:0] h;
  string path;

  function automatic [63:0] mix(input [63:0] z0);
    reg [63:0] z;
    begin
      z = z0 + 64'h9E3779B97F4A7C15;
      z = (z ^ (z >> 30)) * 64'hBF58476D1CE4E5B9;
      z = (z ^ (z >> 27)) * 64'h94D049BB133111EB;
      mix = z ^ (z >> 31);
    end
  endfunction

  initial begin
    if (!$value$plusargs("rst_seed=%d", seed)) seed = 0;
    path = $sformatf("%m");
    h = mix(64'(seed));
    for (i = 0; i < path.len(); i = i + 1) h = mix(h ^ 64'(path.getc(i)));
    for (b = 0; b < WIDTH; b = b + 1) begin
      da[b] = int'(mix(h ^ 64'(2 * b)) % 64'(N));
      dr[b] = int'(mix(h ^ 64'(2 * b + 1)) % 64'(N));
    end
  end

  function automatic delayed(input integer dly, input cur, input [N-1:0] hh);
    delayed = (dly == 0) ? cur : hh[dly - 1];
  endfunction

  genvar g;
  generate
    for (g = 0; g < WIDTH; g = g + 1) begin : bit_
      wire ra = delayed(da[g], rst, hist);
      wire rr = delayed(dr[g], rst, hist);
      assign r[g] = (da[g] <= dr[g]) ? (ra | rr) : (ra & rr);
    end
  endgenerate
endmodule
