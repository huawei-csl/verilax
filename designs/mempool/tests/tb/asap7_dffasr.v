// A Verilator-readable model of ASAP7's asynchronous set/reset flip-flop. The
// platform's own (asap7sc7p5t_SEQ_*.v) is written with UDP tables Verilator
// does not take; the function is this: an active-low reset clears Q (QN = 1),
// an active-low set sets it, otherwise QN captures ~D on the rising clock.
module DFFASRHQNx1_ASAP7_75t_R (output reg QN, input D, input RESETN, input SETN, input CLK);
  always @(posedge CLK or negedge RESETN or negedge SETN)
    if (!RESETN)    QN <= 1'b1;
    else if (!SETN) QN <= 1'b0;
    else            QN <= ~D;
endmodule
