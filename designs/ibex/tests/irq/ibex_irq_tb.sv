// Fetch enable and interrupts on ibex_minimal_synth (TODO #177d, ibex Q-001).
//
// A bench of this repository's own: the suite's three benches never drive
// fetch_enable_i or an interrupt. It wraps the synthesis wrapper itself, with a
// 64 KiB memory on both ports (grant in the request's cycle, response the next)
// and four words of MMIO at 0x10000 that irq_test.S writes. It runs irq_test.S
// (+firmware=<vmem>) in three phases and prints what it observed, one line per
// observation; the test reads those lines and holds them to the clauses.
//
//   FETCH_OFF_RESET  instr_requests=<n>  with fetch enable off for 200 cycles after reset
//   IRQ <name> mcause=<h> mip=<h>        each interrupt raised alone, held until acknowledged
//   FETCH_OFF_RUN    instr_requests=<n> data_requests=<n>
//                                        fetch enable dropped mid-run, after a 32-cycle drain
//   RESUMED          count_stores=<n>    the main loop running again once it is back on
module ibex_irq_tb;
  import pulp_benchmark_ibex_pkg::*;

  logic clk = 1'b0, rst_n = 1'b1;
  always #5 clk = ~clk;

  localparam logic [3:0] MuBiOn = 4'b0101, MuBiOff = 4'b1010;  // ibex_pkg's IbexMuBiOn/Off
  logic [3:0]  fetch_enable = MuBiOff;
  logic        irq_software = 0, irq_timer = 0, irq_external = 0, irq_nm = 0;
  logic [14:0] irq_fast = '0;

  ibex_inputs_t  in;
  ibex_outputs_t out;

  ibex_minimal_synth dut (
    .clk_i                 (clk),
    .rst_ni                (rst_n),
    .test_en_i             (1'b0),
    .ram_cfg_icache_tag_i  ('0),
    .ram_cfg_icache_data_i ('0),
    .hart_id_i             (32'h0),
    .boot_addr_i           (32'h0),
    .irq_software_i        (irq_software),
    .irq_timer_i           (irq_timer),
    .irq_external_i        (irq_external),
    .irq_fast_i            (irq_fast),
    .irq_nm_i              (irq_nm),
    .scramble_key_valid_i  (1'b0),
    .scramble_key_i        ('0),
    .scramble_nonce_i      ('0),
    .debug_req_i           (1'b0),
    .fetch_enable_i        (fetch_enable),
    .mcounteren_writable_i (MuBiOff),
    .scan_rst_ni           (1'b1),
    .inputs_i              (in),
    .outputs_o             (out)
  );

  // Memory: 64 KiB at 0x0, both ports.
  logic [31:0] mem [16384];
  logic [31:0] ack_q, mip_q;
  int unsigned acks = 0, readies = 0, count_stores = 0;

  assign in.instr_gnt_i        = out.instr_req_o;
  assign in.data_gnt_i         = out.data_req_o;
  assign in.instr_rdata_intg_i = '0;
  assign in.data_rdata_intg_i  = '0;
  assign in.instr_err_i        = 1'b0;
  assign in.data_err_i         = 1'b0;

  always_ff @(posedge clk) begin
    in.instr_rvalid_i <= out.instr_req_o;
    in.instr_rdata_i  <= mem[out.instr_addr_o[15:2]];
    in.data_rvalid_i  <= out.data_req_o;
    in.data_rdata_i   <= mem[out.data_addr_o[15:2]];
    if (out.data_req_o && out.data_we_o) begin
      if (out.data_addr_o[31:16] == 16'h0001) begin
        unique case (out.data_addr_o[3:0])
          4'h0: begin ack_q <= out.data_wdata_o; acks++; end
          4'h4: mip_q <= out.data_wdata_o;
          4'h8: readies++;
          4'hc: count_stores++;
          default: ;
        endcase
      end else begin
        for (int b = 0; b < 4; b++)
          if (out.data_be_o[b]) mem[out.data_addr_o[15:2]][8*b +: 8] <= out.data_wdata_o[8*b +: 8];
      end
    end
  end

  // Raise one interrupt line, wait for the handler's acknowledgement, drop it.
  task automatic raise(string name, int fast = -1);
    int unsigned acks0 = acks;
    int unsigned waited = 0;
    case (name)
      "software": irq_software = 1;
      "timer":    irq_timer = 1;
      "external": irq_external = 1;
      "nm":       irq_nm = 1;
      default:    irq_fast[fast] = 1;
    endcase
    while (acks == acks0 && waited < 2000) begin @(posedge clk); waited++; end
    irq_software = 0; irq_timer = 0; irq_external = 0; irq_nm = 0; irq_fast = '0;
    if (acks == acks0) $display("IRQ %s TIMEOUT", name);
    else $display("IRQ %s mcause=%08h mip=%08h", name, ack_q, mip_q);
    repeat (20) @(posedge clk);
  endtask

  string firmware;
  int unsigned n_instr, n_data, at;
  initial begin
    if (!$value$plusargs("firmware=%s", firmware)) $fatal(1, "+firmware=<vmem> is required");
    for (int i = 0; i < 16384; i++) mem[i] = 32'h0000_0013;  // nop
    $readmemh(firmware, mem);
    #1 rst_n = 1'b0;
    repeat (5) @(posedge clk);
    rst_n = 1'b1;

    // Phase 1: fetch enable off after reset.
    n_instr = 0;
    repeat (200) begin @(posedge clk); if (out.instr_req_o) n_instr++; end
    $display("FETCH_OFF_RESET instr_requests=%0d", n_instr);
    fetch_enable = MuBiOn;

    // Phase 2: each interrupt alone.
    at = 0;
    while (readies == 0 && at < 2000) begin @(posedge clk); at++; end
    if (readies == 0) $fatal(1, "the program never reported READY");
    repeat (20) @(posedge clk);
    raise("software");
    raise("timer");
    raise("external");
    for (int i = 0; i < 15; i++) raise($sformatf("fast%0d", i), i);
    raise("nm");

    // Phase 3: fetch enable off mid-run, then on again.
    fetch_enable = MuBiOff;
    repeat (32) @(posedge clk);
    n_instr = 0; n_data = 0;
    repeat (500) begin
      @(posedge clk);
      if (out.instr_req_o) n_instr++;
      if (out.data_req_o) n_data++;
    end
    $display("FETCH_OFF_RUN instr_requests=%0d data_requests=%0d", n_instr, n_data);
    at = count_stores;
    fetch_enable = MuBiOn;
    repeat (200) @(posedge clk);
    $display("RESUMED count_stores=%0d", count_stores - at);
    $display("DONE");
    $finish;
  end
endmodule
