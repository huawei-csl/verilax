// The IPU's divider alone (CORE-OPEN-001, D-0002 item 1): every divide and
// remainder, signed and unsigned, on corner operands and random ones of every
// magnitude, checked against the RISC-V M results and against the early-exit
// latency -- one cycle per significant bit of the dividend's magnitude.
module mp_ipu_tb;
  logic        clk = 1'b0, rst_n = 1'b0;
  logic        in_valid, in_ready, out_valid;
  logic [3:0]  in_op;
  logic [31:0] in_a, in_b, out_data;
  logic [4:0]  in_rd, out_rd;

  always #5 clk = ~clk;

  mp_ipu i_dut (
    .clk_i(clk), .rst_ni(rst_n),
    .in_valid_i(in_valid), .in_ready_o(in_ready),
    .in_op_i(in_op), .in_a_i(in_a), .in_b_i(in_b), .in_c_i(32'd0), .in_mode_i(9'd0), .in_rd_i(in_rd),
    .out_valid_o(out_valid), .out_ready_i(1'b1), .out_rd_o(out_rd), .out_data_o(out_data)
  );

  int errors = 0, checked = 0;

  // the RISC-V M result: op 4 div, 5 divu, 6 rem, 7 remu
  function automatic logic [31:0] golden(logic [3:0] op, logic [31:0] a, logic [31:0] b);
    logic signed [31:0] sa = a, sb = b, sq, sr;
    if (b == 0) return op[1] ? a : 32'hFFFF_FFFF;
    if (!op[0] && a == 32'h8000_0000 && b == 32'hFFFF_FFFF) return op[1] ? 32'd0 : a;
    sq = sa / sb;                              // signed context, kept apart from a and b
    sr = sa % sb;
    unique case (op)
      4'd4:    return sq;
      4'd5:    return a / b;
      4'd6:    return sr;
      default: return a % b;
    endcase
  endfunction

  // cycles from the issue edge to the result: 2 for a pipelined op, plus one
  // start cycle and one per significant dividend bit for a non-zero divisor
  function automatic int expect_lat(logic [3:0] op, logic [31:0] a, logic [31:0] b);
    logic [31:0] mag = (!op[0] && a[31]) ? -a : a;
    int bits = 0;
    if (b == 0) return 2;
    for (int i = 0; i < 32; i++) if (mag[i]) bits = i + 1;
    return 2 + 1 + bits;
  endfunction

  task automatic one(logic [3:0] op, logic [31:0] a, logic [31:0] b);
    int lat = 0;
    @(negedge clk);
    in_valid = 1'b1; in_op = op; in_a = a; in_b = b; in_rd = 5'(checked);
    @(posedge clk); #1;
    in_valid = 1'b0;
    while (!out_valid) begin
      @(posedge clk); #1;
      lat++;
      if (lat > 64) break;
    end
    lat++;
    if (out_data !== golden(op, a, b) || out_rd !== 5'(checked)) begin
      errors++;
      if (errors < 10)
        $display("FAIL op %0d a %h b %h: got %h, want %h", op, a, b, out_data, golden(op, a, b));
    end
    if (lat != expect_lat(op, a, b)) begin
      errors++;
      if (errors < 10)
        $display("FAIL op %0d a %h b %h: %0d cycles, want %0d", op, a, b, lat, expect_lat(op, a, b));
    end
    checked++;
  endtask

  logic [31:0] corners [10] = '{32'd0, 32'd1, 32'd2, 32'd7, 32'h7FFF_FFFF, 32'h8000_0000,
                                32'h8000_0001, 32'hFFFF_FFFF, 32'hFFFF_FFFE, 32'h0001_0000};

  initial begin
    in_valid = 1'b0;
    repeat (3) @(posedge clk);
    rst_n = 1'b1;
    for (int op = 4; op < 8; op++)
      foreach (corners[i])
        foreach (corners[j])
          one(4'(op), corners[i], corners[j]);
    for (int n = 0; n < 4000; n++) begin
      logic [31:0] a = $urandom, b = $urandom;
      a = a >> ($urandom % 32);                  // every dividend magnitude
      b = b >> ($urandom % 32);
      if ($urandom % 2) a = -a;
      if ($urandom % 4 == 0) b = -b;
      one(4'(4 + $urandom % 4), a, b);
    end
    if (errors == 0) $display("PASS %0d divides", checked);
    else $display("FAIL %0d of %0d", errors, checked);
    $finish;
  end
endmodule
