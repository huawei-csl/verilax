// mit_tb — the clock, the reset and the trace around mkTHMit, for mit_driver.py.
//
// The compiler's main.v runs mkTHMit at a 10-tick clock with no say over the
// trace; the power trace needs the clock's half period in the VCD's own ticks
// (hdl/scripts/power.sh: THE TIME BASE) and a trace of the block alone. So:
//
//   HALF          half the clock period in ticks (a -G parameter; the tick is
//                 one unit of the simulator's --timescale)
//   +vcd=<path>   trace mkH264Mit (th.h264) to <path> from the first cycle
//                 after reset to the end of the run
//
// The reset is held for the first four rising edges, as BSV's synchronous
// reset wants at least one. The run ends at the harness's own $finish, when the
// stream's end has left the decoder (mkFinalOutput), and prints its length in
// cycles last: `CYCLES <n>`.
module mit_tb;
    parameter integer HALF = 5;

    reg CLK = 1'b0;
    reg RST_N = 1'b0;
    reg [8*512:1] vcd;
    reg dump = 1'b0;
    integer cycle = 0;

    mkTHMit th(.CLK(CLK), .RST_N(RST_N));

    initial begin
        if ($value$plusargs("vcd=%s", vcd)) dump = 1'b1;
    end

    always #HALF CLK = ~CLK;

    always @(posedge CLK) begin
        cycle <= cycle + 1;
        if (cycle == 3) RST_N <= 1'b1;
        if (dump && cycle == 4) begin
            $dumpfile(vcd);
            $dumpvars(0, th.h264);
        end
    end

    final $display("CYCLES %0d", cycle);
endmodule
