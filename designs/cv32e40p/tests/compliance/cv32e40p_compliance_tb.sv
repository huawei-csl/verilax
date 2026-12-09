// RISC-V compliance harness for cv32e40p_core (TODO #177c, cv32e40p Q-001).
//
// Ibex's compliance top (ibex/main/dv/riscv_compliance/rtl/ibex_riscv_compliance.sv
// in the PULP suite package) with cv32e40p_core where ibex_top was: the same
// memory map, and the package's own bus.sv and riscv_testutil.sv, compiled
// unchanged. Only the RAM is this file's, so that each program is loaded at run
// time from +firmware=<vmem>:
//
//   0x0000_0000  64 KiB RAM      every program and its signature
//   0x0002_0000  1 KiB           riscv_testutil: signature bounds, halt,
//                                then the signature read back and compared with
//                                +SIGNATURE_REFERENCE=<file>, word by word
//
// Ibex boots at boot_addr[31:8] + 0x80 and starts with mtvec at boot_addr's
// base; cv32e40p boots at boot_addr_i and loads mtvec from mtvec_addr_i, so the
// two are driven with 0x80 and 0x0 to give the programs the same start.
module cv32e40p_compliance_tb;
  localparam int unsigned RamSizeWords = 64 * 1024 / 4;
  int unsigned MaxCycles = 100000;  // the suite's --term-after-cycles

  // rst_n starts high and falls at 1 ns: the asynchronous resets act on a
  // negedge, and a signal that starts low gives them none.
  logic clk = 1'b0, rst_n = 1'b1;
  always #5 clk = ~clk;

  typedef enum logic [1:0] { TestUtilHost, CoreD, CoreI } bus_host_e;
  typedef enum logic { Ram, TestUtilDevice } bus_device_e;
  localparam int unsigned NrDevices = 2;
  localparam int unsigned NrHosts = 3;

  logic           host_req    [NrHosts];
  logic           host_gnt    [NrHosts];
  logic [31:0]    host_addr   [NrHosts];
  logic           host_we     [NrHosts];
  logic [ 3:0]    host_be     [NrHosts];
  logic [31:0]    host_wdata  [NrHosts];
  logic           host_rvalid [NrHosts];
  logic [31:0]    host_rdata  [NrHosts];
  logic           host_err    [NrHosts];
  logic           device_req    [NrDevices];
  logic [31:0]    device_addr   [NrDevices];
  logic           device_we     [NrDevices];
  logic [ 3:0]    device_be     [NrDevices];
  logic [31:0]    device_wdata  [NrDevices];
  logic           device_rvalid [NrDevices];
  logic [31:0]    device_rdata  [NrDevices];
  logic           device_err    [NrDevices];
  logic [31:0] cfg_device_addr_base [NrDevices];
  logic [31:0] cfg_device_addr_mask [NrDevices];
  assign cfg_device_addr_base[Ram] = 32'h0;
  assign cfg_device_addr_mask[Ram] = ~32'(RamSizeWords * 4 - 1);
  assign cfg_device_addr_base[TestUtilDevice] = 32'h20000;
  assign cfg_device_addr_mask[TestUtilDevice] = ~32'h3FF;

  bus #(.NrDevices(NrDevices), .NrHosts(NrHosts), .DataWidth(32), .AddressWidth(32)) u_bus (
    .clk_i (clk), .rst_ni (rst_n),
    .host_req_i (host_req), .host_gnt_o (host_gnt), .host_addr_i (host_addr),
    .host_we_i (host_we), .host_be_i (host_be), .host_wdata_i (host_wdata),
    .host_rvalid_o (host_rvalid), .host_rdata_o (host_rdata), .host_err_o (host_err),
    .device_req_o (device_req), .device_addr_o (device_addr), .device_we_o (device_we),
    .device_be_o (device_be), .device_wdata_o (device_wdata), .device_rvalid_i (device_rvalid),
    .device_rdata_i (device_rdata), .device_err_i (device_err),
    .cfg_device_addr_base, .cfg_device_addr_mask);

  assign host_we[CoreI]    = 1'b0;
  assign host_be[CoreI]    = 4'hf;
  assign host_wdata[CoreI] = '0;

  cv32e40p_core u_core (
    .clk_i               (clk),
    .rst_ni              (rst_n),
    .pulp_clock_en_i     (1'b0),
    .scan_cg_en_i        (1'b0),
    .boot_addr_i         (32'h0000_0080),
    .mtvec_addr_i        (32'h0000_0000),
    .dm_halt_addr_i      (32'h1A11_0800),
    .hart_id_i           (32'h0),
    .dm_exception_addr_i (32'h0),
    .instr_req_o         (host_req[CoreI]),
    .instr_gnt_i         (host_gnt[CoreI]),
    .instr_rvalid_i      (host_rvalid[CoreI]),
    .instr_addr_o        (host_addr[CoreI]),
    .instr_rdata_i       (host_rdata[CoreI]),
    .data_req_o          (host_req[CoreD]),
    .data_gnt_i          (host_gnt[CoreD]),
    .data_rvalid_i       (host_rvalid[CoreD]),
    .data_we_o           (host_we[CoreD]),
    .data_be_o           (host_be[CoreD]),
    .data_addr_o         (host_addr[CoreD]),
    .data_wdata_o        (host_wdata[CoreD]),
    .data_rdata_i        (host_rdata[CoreD]),
    .apu_busy_o          (),
    .apu_req_o           (),
    .apu_gnt_i           (1'b0),
    .apu_operands_o      (),
    .apu_op_o            (),
    .apu_flags_o         (),
    .apu_rvalid_i        (1'b0),
    .apu_result_i        ('0),
    .apu_flags_i         ('0),
    .irq_i               ('0),
    .irq_ack_o           (),
    .irq_id_o            (),
    .debug_req_i         (1'b0),
    .debug_havereset_o   (),
    .debug_running_o     (),
    .debug_halted_o      (),
    .fetch_enable_i      (1'b1),
    .core_sleep_o        ()
  );

  // The RAM: one-cycle read latency, as ram_1p has; errors never.
  logic [31:0] mem [RamSizeWords];
  logic [$clog2(RamSizeWords)-1:0] widx;
  assign widx = device_addr[Ram][$clog2(RamSizeWords)+1:2];
  assign device_err[Ram] = 1'b0;
  always_ff @(posedge clk) begin
    device_rvalid[Ram] <= device_req[Ram];
    if (device_req[Ram]) begin
      if (device_we[Ram])
        for (int b = 0; b < 4; b++)
          if (device_be[Ram][b]) mem[widx][8*b +: 8] <= device_wdata[Ram][8*b +: 8];
      device_rdata[Ram] <= mem[widx];
    end
  end

  riscv_testutil u_riscv_testutil (
    .clk_i (clk), .rst_ni (rst_n),
    .dev_req_i (device_req[TestUtilDevice]), .dev_we_i (device_we[TestUtilDevice]),
    .dev_addr_i (device_addr[TestUtilDevice]), .dev_wdata_i (device_wdata[TestUtilDevice]),
    .dev_rvalid_o (device_rvalid[TestUtilDevice]), .dev_rdata_o (device_rdata[TestUtilDevice]),
    .dev_be_i (device_be[TestUtilDevice]), .dev_err_o (device_err[TestUtilDevice]),
    .host_req_o (host_req[TestUtilHost]), .host_gnt_i (host_gnt[TestUtilHost]),
    .host_rvalid_i (host_rvalid[TestUtilHost]), .host_addr_o (host_addr[TestUtilHost]),
    .host_rdata_i (host_rdata[TestUtilHost]));
  assign host_we[TestUtilHost]    = 1'b0;
  assign host_be[TestUtilHost]    = 4'hf;
  assign host_wdata[TestUtilHost] = '0;

  string firmware;
  initial begin
    if (!$value$plusargs("firmware=%s", firmware)) $fatal(1, "+firmware=<vmem> is required");
    void'($value$plusargs("max_cycles=%d", MaxCycles));
    for (int i = 0; i < RamSizeWords; i++) mem[i] = '0;
    $readmemh(firmware, mem);
    #1 rst_n = 1'b0;
    repeat (5) @(posedge clk);
    rst_n = 1'b1;
    repeat (MaxCycles) @(posedge clk);
    $fatal(1, "TIMEOUT after %0d cycles", MaxCycles);
  end
endmodule
