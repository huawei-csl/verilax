// Vector bench for VER-ARITH-001 and VER-HS-001: one operation per line in,
// the wrapper's outputs per line out. The unit has no state (ARCH-COMB-001),
// so each line is applied, settled for 1 time unit, and sampled.
module fma_vec_tb;
  logic [2:0][31:0] operands; logic [2:0] boxed; logic [2:0] rnd; logic [4:0] op;
  logic op_mod, tag, mask, aux, in_valid, out_ready, flush;
  logic [31:0] result; logic [4:0] status; logic ext, tag_o, mask_o, aux_o, out_valid, in_ready, busy;
  cvfpu_fp32_fma_synth dut (.clk_i(1'b0), .rst_ni(1'b1), .operands_i(operands), .is_boxed_i(boxed),
    .rnd_mode_i(rnd), .op_i(op), .op_mod_i(op_mod), .tag_i(tag), .mask_i(mask), .aux_i(aux),
    .in_valid_i(in_valid), .in_ready_o(in_ready), .flush_i(flush), .result_o(result),
    .status_o(status), .extension_bit_o(ext), .tag_o(tag_o), .mask_o(mask_o), .aux_o(aux_o),
    .out_valid_o(out_valid), .out_ready_i(out_ready), .busy_o(busy));
  int fi, fo, n; string inf, outf;
  logic [31:0] a, b, c; logic [2:0] bx, r; logic [4:0] o; logic m; logic [5:0] hs;
  initial begin
    if (!$value$plusargs("in=%s", inf) || !$value$plusargs("out=%s", outf)) $fatal(1, "+in= +out=");
    fi = $fopen(inf, "r"); fo = $fopen(outf, "w");
    while ($fscanf(fi, "%h %h %h %h %h %h %h %h\n", a, b, c, bx, r, o, m, hs) == 8) begin
      operands = {c, b, a}; boxed = bx; rnd = r; op = o; op_mod = m;
      {tag, mask, aux, in_valid, out_ready, flush} = hs;
      #1;
      $fwrite(fo, "%08h %02h %0d %0d %0d %0d %0d %0d %0d\n", result, status, ext, tag_o, mask_o,
              aux_o, out_valid, in_ready, busy);
    end
    $fclose(fo); $finish;
  end
endmodule
