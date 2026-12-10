// A behavioural model of ASAP7's DFFASRHQNx1_ASAP7_75t_R, for a zero-delay
// simulation of a routed jpeg_core netlist under Verilator (cj_driver.py
// --netlist).
//
// hdl/scripts/asap7-cells.sh's model set has no asynchronous set/reset flop --
// no design before this one mapped to it -- and the vendor's model
// (platforms/asap7/verilog/stdcell/asap7sc7p5t_SEQ_RVT_TT_220101.v) is built on
// UDPs (altos_dff_sr_*) that Verilator does not simulate. The function, read
// from that file and its liberty: QN is the inverted state; RESETN low forces
// the state to 0 (QN = 1), SETN low forces it to 1 (QN = 0), both
// asynchronously; otherwise the state takes D on the rising CLK edge. ORFS maps
// only the core's two asynchronously reset FIFOs' pointers and counts to it
// (jpeg_idct_fifo.v and jpeg_output_fifo.v, `posedge rst_i`: 20 flops at
// bb03cce), with SETN tied high, so the order of the two overrides when both
// are low never arises.

module DFFASRHQNx1_ASAP7_75t_R (QN, D, RESETN, SETN, CLK);
    output reg QN;
    input D, RESETN, SETN, CLK;

    always @(posedge CLK or negedge RESETN or negedge SETN)
        if (!RESETN)
            QN <= 1'b1;
        else if (!SETN)
            QN <= 1'b0;
        else
            QN <= ~D;
endmodule
