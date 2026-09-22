// seq.v — the two ASAP7 sequential cells ORFS does not re-implement.
//
// WHY THIS FILE EXISTS. ASAP7's own behavioural models use 1995 UDP tables,
// which Verilator will not implement and has no plans to (verilator#5243). ORFS
// ships `verilog/stdcell/dff.v` and `empty.v` as re-implementations so that
// post-synthesis simulation works at all — but `dff.v` covers only the three
// plain `DFFHQN` flops, because that is every sequential cell the designs ORFS
// exercises happen to use. A design whose RTL has an ASYNCHRONOUS reset does not
// map to those: yosys picks `DFFASRHQN`, and nothing models it.
//
// That is this SoC. CVA6 and Ara reset asynchronously on `rst_ni`, and its
// netlist is 63 266 `DFFASRHQNx1` — the design's main flop — plus two `DLLx1`
// latches. Without these two modules every one of them is a missing module and
// the gate-level legs cannot elaborate, let alone run a program.
//
// NOT IN THE SUBMODULE. `toolchains/openroad` is a pin, and a file added inside
// it is a local edit to something this repository does not own. These sit beside
// ORFS's two files at read time instead, which is all `dff.v` and `empty.v` are
// to Verilator anyway.
//
// DERIVED FROM THE VENDOR'S UDP NETLIST, not guessed. Each cell below states the
// line of `asap7sc7p5t_SEQ_RVT_TT_220101.v` it comes from and what that line
// says, because "a flop, obviously" is how an inverted output or an active-high
// enable gets modelled backwards and every test still passes.

// DFFASRHQNx1 — async set + async reset, INVERTED output, no enable.
//
// The vendor's function block, in full:
//
//     not (int_fwire_d,  delayed_D);          // d = ~D
//     not (int_fwire_s,  delayed_RESETN);     // the primitive's SET  is ~RESETN
//     not (int_fwire_r,  delayed_SETN);       // the primitive's RESET is ~SETN
//     altos_dff_sr_0 (int_fwire_IQN, notifier, delayed_CLK, d, s, r, xcr_0);
//     buf (QN, int_fwire_IQN);
//
// Three things to read off it, and all three are easy to get wrong:
//
//   * The output is QN. Clocked, `QN <= ~D` — the same as ORFS's `DFFHQN` model,
//     which is the cross-check that this reading of the primitive is right.
//   * RESETN drives the primitive's SET, so RESETN asserted low puts QN HIGH,
//     i.e. Q low. That is an ordinary active-low reset-to-zero; it only looks
//     inverted because the pin that comes out is QN.
//   * SETN drives the primitive's RESET, so SETN low puts QN low, i.e. Q high.
//
// Priority is RESETN over SETN, following the primitive's own argument order.
// In this netlist it is unobservable — 63 169 instances tie SETN off and drive
// RESETN, 97 do the reverse, and none drives both — but a model that leaves it
// undefined would be the thing that breaks on the next netlist.
module DFFASRHQNx1_ASAP7_75t_R (QN, D, RESETN, SETN, CLK);
    output reg QN;
    input D, RESETN, SETN, CLK;

    always @(posedge CLK or negedge RESETN or negedge SETN) begin
        if (!RESETN)     QN <= 1'b1;      // Q = 0
        else if (!SETN)  QN <= 1'b0;      // Q = 1
        else             QN <= ~D;
    end
endmodule

// DLLx1 — level-sensitive latch, TRANSPARENT WHILE CLK IS LOW.
//
//     not (int_fwire_clk, delayed_CLK);            // the latch enable is ~CLK
//     altos_latch (int_fwire_IQ, notifier, int_fwire_clk, delayed_D);
//     buf (Q, int_fwire_IQ);
//
// The enable is inverted, so this is transparent on CLK low and holds on CLK
// high — the vendor's own `specify` says the same thing twice over, with
// `(negedge CLK => (Q+:D))` and `$width (negedge CLK …)`.
module DLLx1_ASAP7_75t_R (Q, D, CLK);
    output reg Q;
    input D, CLK;

    always @(*) begin
        if (!CLK) Q = D;
    end
endmodule
