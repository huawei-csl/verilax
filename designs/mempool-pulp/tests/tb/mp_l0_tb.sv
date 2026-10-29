// mp_l0's prefetcher in isolation (D-0017 item 1, D-0024): one line holding
// a backward branch at word 2 (bne x1, x0, -64) and a jal at word 5 (+0x100).
// From word 0 the first predictable target is the branch's, two lines back;
// from word 3 it is the jal's, eight lines on; with both present, the next
// line. Prints PASS or FAIL.
module mp_l0_tb;
  localparam logic [31:0] Base = 32'h8000_0400;            // line 0x0400_0020
  localparam logic [31:0] Bne  = 32'hFC00_90E3;
  localparam logic [31:0] Jal  = 32'h1000_006F;
  logic clk = 0, rst_n = 0;
  always #1 clk = ~clk;
  logic [31:0] addr; logic req, valid, rq_valid, rq_ready, rs_valid;
  logic [31:0] data;
  logic [26:0] rq_addr, rs_addr;
  logic [255:0] rs_data;
  int errors = 0;
  mp_l0 dut (.clk_i (clk), .rst_ni (rst_n), .flush_i (1'b0),
             .addr_i (addr), .req_i (req), .data_o (data), .valid_o (valid),
             .l1_req_valid_o (rq_valid), .l1_req_ready_i (rq_ready), .l1_req_addr_o (rq_addr),
             .l1_rsp_valid_i (rs_valid), .l1_rsp_addr_i (rs_addr), .l1_rsp_data_i (rs_data));

  function automatic logic [255:0] line_with(input logic [31:0] w2, input logic [31:0] w5);
    logic [255:0] l = '0;
    for (int i = 0; i < 8; i++) l[32*i +: 32] = 32'h0000_0013;   // nop
    l[64 +: 32] = w2; l[160 +: 32] = w5;
    return l;
  endfunction

  // wait for the L0's next request, check its line, and answer it; the bench
  // samples and drives on the falling edge, the DUT moves on the rising one
  task automatic expect_req(input logic [26:0] line, input logic [255:0] d, input string what);
    int n = 0;
    @(negedge clk);
    while (!rq_valid && n < 20) begin @(negedge clk); n++; end
    if (!rq_valid || rq_addr != line) begin
      $display("FAIL %s: wanted line %h, got %s%h", what, line, rq_valid ? "" : "no request, ", rq_addr);
      errors++;
    end
    rq_ready = 1;                                             // accepted at the next edge
    @(negedge clk);
    rq_ready = 0;
    rs_valid = 1; rs_addr = line; rs_data = d;
    @(negedge clk);
    rs_valid = 0;
  endtask

  initial begin
    req = 0; rq_ready = 0; rs_valid = 0; addr = Base;
    repeat (3) @(posedge clk);
    rst_n = 1;
    @(negedge clk);
    req = 1; addr = Base;                                     // word 0
    expect_req(Base[31:5], line_with(Bne, Jal), "demand miss");
    expect_req(Base[31:5] - 2, line_with(0, 0), "backward branch target");
    expect_req(Base[31:5] + 1, line_with(0, 0), "next line");
    addr = Base + 12;                                         // word 3: past the branch
    expect_req(Base[31:5] + 8, line_with(0, 0), "jal target");
    repeat (5) @(negedge clk);
    if (rq_valid) begin $display("FAIL: a request with every line present: %h", rq_addr); errors++; end
    if (errors == 0) $display("PASS"); else $display("FAIL");
    $finish;
  end
endmodule
