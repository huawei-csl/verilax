// mit_lbuf — one line buffer of mkH264Mit: the FakeRAM2.0 macro of its shape.
//
// MemFakeRam.bsv imports this module with the buffer's address and word widths
// as parameters; each of upstream's five shapes maps to one macro of
// ../pnr/srams.cfg. The write is whole-word (every mask bit set): mkMemED
// stores a whole word. Any other shape instantiates a module that does not
// exist, so it fails at elaboration instead of being built from flip-flops.
module mit_lbuf #(
    parameter ADDR_WIDTH = 8,
    parameter BITS       = 20
) (
    input                   clk,
    input                   ce_in,
    input                   we_in,
    input  [ADDR_WIDTH-1:0] addr_in,
    input  [BITS-1:0]       wd_in,
    output [BITS-1:0]       rd_out
);
    localparam MASK_BITS = (BITS + 7) / 8;
    wire [MASK_BITS-1:0] mask = {MASK_BITS{1'b1}};

    generate
        if (ADDR_WIDTH == 8 && BITS == 20) begin : m
            fakeram7_256x20  u (.clk(clk), .ce_in(ce_in), .we_in(we_in), .addr_in(addr_in),
                                .wd_in(wd_in), .w_mask_in(mask), .rd_out(rd_out));
        end else if (ADDR_WIDTH == 9 && BITS == 68) begin : m
            fakeram7_512x68  u (.clk(clk), .ce_in(ce_in), .we_in(we_in), .addr_in(addr_in),
                                .wd_in(wd_in), .w_mask_in(mask), .rd_out(rd_out));
        end else if (ADDR_WIDTH == 9 && BITS == 32) begin : m
            fakeram7_512x32  u (.clk(clk), .ce_in(ce_in), .we_in(we_in), .addr_in(addr_in),
                                .wd_in(wd_in), .w_mask_in(mask), .rd_out(rd_out));
        end else if (ADDR_WIDTH == 12 && BITS == 32) begin : m
            fakeram7_4096x32 u (.clk(clk), .ce_in(ce_in), .we_in(we_in), .addr_in(addr_in),
                                .wd_in(wd_in), .w_mask_in(mask), .rd_out(rd_out));
        end else if (ADDR_WIDTH == 7 && BITS == 13) begin : m
            fakeram7_128x13  u (.clk(clk), .ce_in(ce_in), .we_in(we_in), .addr_in(addr_in),
                                .wd_in(wd_in), .w_mask_in(mask), .rd_out(rd_out));
        end else begin : m
            mit_lbuf_no_macro_of_this_shape u ();
        end
    endgenerate
endmodule
