// Simulation testbench for MemPool: the cluster in the evaluation system of
// ARCH-SYS-001 / SYS-EVAL-001, reduced to what a program needs.
//
//   L2           0x8000_0000, 16 MiB, every group port, 12 cycles (SYS-L2-001)
//   control      0x4000_0000  EOC      write (code << 1) | 1 to end the run
//                0x4000_0004  WAKE     write a core index, or ~0 for all
//                0x4000_0008  PUTCHAR  write a character
//                0x4000_000C  NCORES   read the core count
//                0x4000_0010  ROC_FLUSH          write: flush every RO cache
//                0x4000_0020  ROC_START/END0..3  RW: the four cacheable regions
//   boot ROM     0x4001_0000  lui t0, 0x80000; jr t0 — the reset address
//                             (SYS-BOOT-001, D-0022)
//   DMA          0x4000_1000  the cluster's frontend (D-0015), through its port
//   SPM          0x0000_0000, the cluster's own (ADDR-VIEW-001)
//
// The RO-cache registers are held and read back here and drive every
// group's RO cache; a write to ROC_FLUSH is a one-cycle flush pulse.
//
// TileOnly=1 puts ONE mp_tile in place of the cluster, with no parameters
// given, so the same bench runs the tile's RTL and its gate netlists: tile 0
// of group 0 in the design point's address map, its remote ports answered by
// a behavioural model of the other 63 tiles' banks, at the latencies the
// group and the cluster would give (3 and 5 cycles, ICN-LAT-001).
//
// The memory map is this tree's (D-0013). The system is a simulation model,
// not hardware (D-0022). Verilator,
// --binary --timing; plusargs +l2=<hex> (32-bit words from 0x8000_0000),
// +max_cycles=<n>, +trace_rsp to log every core's memory responses, +vcd=<path>
// for the common per-cycle dump hdl/scripts/port_coverage.py reads (TODO #131d).
// Every DMA transfer is reported as it completes, `[tb] dma <id> start <cycle>
// done <cycle> r <beats> w <beats>`: the cycles the frontend took its START and
// recorded it DONE, and the R and W beats every group port carried meanwhile
// (VER-DMA-001's utilization, TODO #141n).
//
// Built with MP_GATE_TILE=<n> (mempool_sim.model(gate_tile=...), TODO #141q),
// global tile n of the cluster is the routed netlist `mp_tile_gate` and the
// rest stay RTL (D-0041); the probes into every tile's internals below are left
// out, since that one has none. Then +act=<vcd> +act_on=<hex> +act_off=<hex>
// open the power run's trace when core 0 stores to act_on (kernel.h's
// kernel_t0, the region's start) and end the run when it stores to act_off
// (kernel_t1), so the trace is the measured region and nothing else, with
// `[tb] activity window <first> <last> <cycles>`. HalfPeriod sets the clock's
// half period in time units, so that with --timescale 1ps/1ps the trace's
// clock is the SDC's (hdl/scripts/power.sh, THE TIME BASE).
module mempool_tb;
  import mempool_pkg::*;

  parameter int unsigned NumCoresPerTile  = 2;
  parameter int unsigned NumBanksPerTile  = 16;
  parameter int unsigned NumTilesPerGroup = 2;
  parameter int unsigned NumGroups        = 4;
  parameter int unsigned BankWords        = 256;
  parameter int unsigned SeqBits          = 6;
  parameter int unsigned NumOutstanding   = 8;
  parameter bit          TileOnly         = 1'b0;
  parameter int unsigned NumDmaBackends   = 0;           // per group; 0: the design's own
  parameter int unsigned AxiRadix         = 16;          // VER-AXI-001's space (D-0034)
  parameter bit          RocEnable        = 1'b1;
  parameter int unsigned RocLineBits      = 512;
  parameter int unsigned HalfPeriod       = 1;           // in time units; see above
  localparam int unsigned AxiDW = 512;
  localparam int unsigned T     = NumTilesPerGroup;
  localparam int unsigned G     = TileOnly ? 1 : NumGroups;      // AXI ports
  localparam int unsigned CW    = cl2(NumCoresPerTile);
  localparam int unsigned TagW  = cl2(NumOutstanding);
  localparam int unsigned NBE   = (NumDmaBackends != 0) ? NumDmaBackends
                                : (T >= 4) ? 4 : T;      // DMA backends per group
  localparam int unsigned IdW   = 1 + CW + TagW + ((T > 1 && !TileOnly) ? $clog2(T) : 0)
                                + (TileOnly ? 0 : 1 + $clog2(1 + NBE))    // RO cache, outer node
                                + ((!TileOnly && AxiRadix < T) ? 1 : 0);  // a lower level's cache
  localparam int unsigned NC    = TileOnly ? NumCoresPerTile : NumCoresPerTile * T * G;
  localparam int unsigned L2Words = 1 << 22;   // 16 MiB (D-0013)
  localparam int unsigned L2Lat   = 12;

  logic clk = 1'b0, rst_n = 1'b0;
  always #(HalfPeriod) clk = ~clk;

  logic [NC-1:0]                wake, sleeping, illegal;
  logic [3:0][31:0]             roc_start, roc_end;   // [START, END); END <= START is off
  logic                         roc_flush, roc_flush_req;
  logic [G-1:0][IdW-1:0]        aw_id, ar_id, b_id, r_id;
  logic [G-1:0][31:0]           aw_addr, ar_addr;
  logic [G-1:0][2:0]            aw_size, ar_size;
  logic [G-1:0][7:0]            aw_len, ar_len;
  logic [G-1:0]                 w_last, r_last;
  // the DMA frontend's register window, driven from the queue below
  logic                         dreg_valid, dreg_ready, dreg_write, dreg_rsp_valid;
  logic [11:0]                  dreg_addr;
  logic [31:0]                  dreg_wdata, dreg_rsp_rdata;
  logic [G-1:0]                 aw_valid, aw_ready, w_valid, w_ready, b_valid, b_ready;
  logic [G-1:0]                 ar_valid, ar_ready, r_valid, r_ready;
  logic [G-1:0][AxiDW-1:0]      w_data, r_data;
  logic [G-1:0][AxiDW/8-1:0]    w_strb;

`ifndef MP_TB_NO_CLUSTER   // a gate-netlist build carries no cluster RTL
  if (!TileOnly) begin : g_cluster
  mempool_cluster #(
      .NumCoresPerTile (NumCoresPerTile), .NumBanksPerTile (NumBanksPerTile),
      .NumTilesPerGroup(NumTilesPerGroup), .NumGroups      (NumGroups),
      .BankWords       (BankWords),        .SeqBits        (SeqBits),
      .NumOutstanding  (NumOutstanding),   .AxiDW          (AxiDW),
      .NumDmaBackends  (NumDmaBackends),
      .AxiRadix        (AxiRadix),         .RocEnable      (RocEnable),
      .RocLineBits     (RocLineBits)
    ) dut (
      .clk_i (clk), .rst_ni (rst_n),
      .wake_i (wake), .sleeping_o (sleeping), .illegal_o (illegal),
      .roc_start_i (roc_start), .roc_end_i (roc_end), .roc_flush_i (roc_flush),
      .dma_reg_valid_i (dreg_valid), .dma_reg_ready_o (dreg_ready), .dma_reg_write_i (dreg_write),
      .dma_reg_addr_i (dreg_addr), .dma_reg_wdata_i (dreg_wdata),
      .dma_reg_rsp_valid_o (dreg_rsp_valid), .dma_reg_rsp_rdata_o (dreg_rsp_rdata),
      .axi_aw_len_o (aw_len), .axi_w_last_o (w_last), .axi_ar_len_o (ar_len), .axi_r_last_i (r_last),
      .axi_aw_id_o (aw_id), .axi_aw_addr_o (aw_addr), .axi_aw_size_o (aw_size),
      .axi_aw_valid_o (aw_valid), .axi_aw_ready_i (aw_ready),
      .axi_w_data_o (w_data), .axi_w_strb_o (w_strb), .axi_w_valid_o (w_valid),
      .axi_w_ready_i (w_ready),
      .axi_b_id_i (b_id), .axi_b_valid_i (b_valid), .axi_b_ready_o (b_ready),
      .axi_ar_id_o (ar_id), .axi_ar_addr_o (ar_addr), .axi_ar_size_o (ar_size),
      .axi_ar_valid_o (ar_valid), .axi_ar_ready_i (ar_ready),
      .axi_r_id_i (r_id), .axi_r_data_i (r_data), .axi_r_valid_i (r_valid),
      .axi_r_ready_o (r_ready)
    );
  end else
`endif
  if (1) begin : g_tile
    assign aw_len = '0; assign ar_len = '0; assign w_last = '1;
    assign dreg_ready = 1'b0; assign dreg_rsp_valid = 1'b0; assign dreg_rsp_rdata = '0;
    mp_tile_world #(
      .NumCoresPerTile (NumCoresPerTile), .NumBanksPerTile (NumBanksPerTile),
      .NumTilesPerGroup(NumTilesPerGroup), .NumGroups      (NumGroups),
      .BankWords       (BankWords),        .NumOutstanding (NumOutstanding),
      .AxiDW           (AxiDW)
    ) world (
      .clk_i (clk), .rst_ni (rst_n),
      .wake_i (wake), .sleeping_o (sleeping), .illegal_o (illegal),
      .axi_aw_id_o (aw_id), .axi_aw_addr_o (aw_addr), .axi_aw_size_o (aw_size),
      .axi_aw_valid_o (aw_valid), .axi_aw_ready_i (aw_ready),
      .axi_w_data_o (w_data), .axi_w_strb_o (w_strb), .axi_w_valid_o (w_valid),
      .axi_w_ready_i (w_ready),
      .axi_b_id_i (b_id), .axi_b_valid_i (b_valid), .axi_b_ready_o (b_ready),
      .axi_ar_id_o (ar_id), .axi_ar_addr_o (ar_addr), .axi_ar_size_o (ar_size),
      .axi_ar_valid_o (ar_valid), .axi_ar_ready_i (ar_ready),
      .axi_r_id_i (r_id), .axi_r_data_i (r_data), .axi_r_valid_i (r_valid),
      .axi_r_ready_o (r_ready)
    );
  end

  // ------------------------------------------------------------ L2 + control
  logic [31:0] l2 [L2Words];
  longint unsigned cycle = 0;
  int unsigned     max_cycles = 2_000_000;
  bit              done = 0;
  int unsigned     exit_code = 0;
  logic [NC-1:0]   wake_q, wake_req;
  assign wake = wake_q;
  int unsigned      roc_flushes = 0;
  localparam logic [31:0] BootRom [2] = '{32'h8000_02B7, 32'h0002_8067};

  typedef struct { longint unsigned due; logic [IdW-1:0] id; logic [AxiDW-1:0] data; bit last; } rsp_t;
  // response FIFOs per port, as rings (Verilator mishandled an array of queues)
  localparam int unsigned QD = 256;
  rsp_t rq [G][QD];
  rsp_t bq [G][QD];
  int unsigned rq_h [G], rq_t [G], bq_h [G], bq_t [G];

  // AW and W may arrive in either order: hold whichever came first; a burst's
  // beats are written one by one at consecutive 64-byte lines
  bit                 aw_held [G];
  logic [IdW-1:0]     aw_hid  [G];
  logic [31:0]        aw_haddr[G];
  int unsigned        aw_hlen [G], w_cnt [G];
  int unsigned        wport;   // the port of the write being done, for the DMA window
  logic [IdW-1:0]     wid;

  // accesses to the DMA window wait here for the frontend, in order
  typedef struct { int unsigned port; logic [IdW-1:0] id; bit write; logic [31:0] addr;
                   logic [31:0] data; } dacc_t;
  dacc_t       dq [$];
  bit          dq_busy;            // the head was accepted; its response is due
  dacc_t       dq_cur;
  bit                 w_held  [G];
  logic [AxiDW-1:0]   w_hdata [G];
  logic [AxiDW/8-1:0] w_hstrb [G];

  function automatic logic [AxiDW-1:0] read_line(input logic [31:0] addr);
    logic [AxiDW-1:0] line;
    logic [31:0] base;
    base = {addr[31:6], 6'b0};
    for (int i = 0; i < AxiDW/32; i++) begin
      logic [31:0] a;
      a = base + 32'(4*i);
      if (a[31:28] == 4'h8 && (a - 32'h8000_0000) < 4*L2Words)
        line[32*i +: 32] = l2[(a - 32'h8000_0000) >> 2];
      else if (a == 32'h4000_000C)
        line[32*i +: 32] = NC;
      else if (a >= 32'h4000_0020 && a < 32'h4000_0040)
        line[32*i +: 32] = a[2] ? roc_end[a[4:3]] : roc_start[a[4:3]];
      else if (a == 32'h4001_0000 || a == 32'h4001_0004)
        line[32*i +: 32] = BootRom[a[2]];
      else
        line[32*i +: 32] = 32'h0;
    end
    return line;
  endfunction

  task automatic do_write(input logic [31:0] addr, input logic [AxiDW-1:0] data,
                          input logic [AxiDW/8-1:0] strb);
    logic [31:0] base;
    base = {addr[31:6], 6'b0};
    for (int i = 0; i < AxiDW/32; i++) begin
      logic [31:0] a, word, old;
      logic [3:0]  be;
      a    = base + 32'(4*i);
      be   = strb[4*i +: 4];
      word = data[32*i +: 32];
      if (be == 4'h0) continue;
      if (a[31:28] == 4'h8 && (a - 32'h8000_0000) < 4*L2Words) begin
        old = l2[(a - 32'h8000_0000) >> 2];
        for (int b = 0; b < 4; b++) if (be[b]) old[8*b +: 8] = word[8*b +: 8];
        l2[(a - 32'h8000_0000) >> 2] = old;
      end else if (a == 32'h4000_0000) begin
        if (word[0]) begin
          done = 1;
          exit_code = word >> 1;
        end
      end else if (a == 32'h4000_0004) begin
        if (word == 32'hFFFF_FFFF) wake_req = '1;
        else if (word < NC) wake_req[word] = 1'b1;
      end else if (a == 32'h4000_0008) begin
        $write("%c", word[7:0]);
      end else if (a[31:12] == 20'h40001) begin
        dacc_t d;
        d.port = wport; d.id = wid; d.write = 1; d.addr = a; d.data = word;
        dq.push_back(d);
      end else if (a == 32'h4000_0010) begin
        roc_flushes++;
        roc_flush_req = 1'b1;
      end else if (a >= 32'h4000_0020 && a < 32'h4000_0040) begin
        if (be != 4'hF) $fatal(1, "[tb] RO-cache register written with be %x", be);
        if (a[2]) roc_end[a[4:3]] = word; else roc_start[a[4:3]] = word;
      end
    end
  endtask

  always_ff @(posedge clk) begin
    cycle <= cycle + 1;
    wake_req = '0;
    roc_flush_req = 1'b0;
    if (rst_n) begin
      for (int g = 0; g < G; g++) begin
        if (r_valid[g] && r_ready[g]) rq_h[g] = (rq_h[g] + 1) % QD;
        if (b_valid[g] && b_ready[g]) bq_h[g] = (bq_h[g] + 1) % QD;
        if (ar_valid[g] && ar_ready[g]) begin
          if (ar_addr[g][31:12] == 20'h40001) begin
            dacc_t d;
            d.port = g; d.id = ar_id[g]; d.write = 0; d.addr = ar_addr[g]; d.data = '0;
            dq.push_back(d);
          end else
          for (int k = 0; k <= int'(ar_len[g]); k++) begin
            rsp_t r;
            r.due = cycle + L2Lat; r.id = ar_id[g]; r.last = k == int'(ar_len[g]);
            r.data = read_line(ar_addr[g] + 32'(64 * k));
            rq[g][rq_t[g]] = r; rq_t[g] = (rq_t[g] + 1) % QD;
            if (rq_t[g] == rq_h[g]) $fatal(1, "[tb] read response FIFO overflow");
          end
        end
        if (aw_valid[g] && aw_ready[g]) begin
          aw_held[g] = 1; aw_hid[g] = aw_id[g]; aw_haddr[g] = aw_addr[g];
          aw_hlen[g] = aw_len[g]; w_cnt[g] = 0;
        end
        if (w_valid[g] && w_ready[g]) begin
          w_held[g] = 1; w_hdata[g] = w_data[g]; w_hstrb[g] = w_strb[g];
        end
        if (aw_held[g] && w_held[g]) begin
          wport = g; wid = aw_hid[g];
          do_write(aw_haddr[g] + 32'(64 * w_cnt[g]), w_hdata[g], w_hstrb[g]);
          w_held[g] = 0;
          if (w_cnt[g] == aw_hlen[g]) begin
            rsp_t b;
            b.due = cycle + L2Lat; b.id = aw_hid[g]; b.data = '0; b.last = 1;
            bq[g][bq_t[g]] = b; bq_t[g] = (bq_t[g] + 1) % QD;
            if (bq_t[g] == bq_h[g]) $fatal(1, "[tb] write response FIFO overflow");
            aw_held[g] = 0;
          end
          w_cnt[g]++;
        end
      end
    end
    // the DMA window: one access at a time through the frontend's port; a
    // read's word comes back in its lane of the line, a write's B is already due
    if (dq_busy && dreg_rsp_valid) begin
      if (!dq_cur.write) begin
        rsp_t r;
        r.due = cycle; r.id = dq_cur.id; r.last = 1; r.data = '0;
        r.data[32*dq_cur.addr[5:2] +: 32] = dreg_rsp_rdata;
        rq[dq_cur.port][rq_t[dq_cur.port]] = r;
        rq_t[dq_cur.port] = (rq_t[dq_cur.port] + 1) % QD;
      end
      dq_busy = 0;
    end
    if (dreg_valid && dreg_ready) begin
      dq_cur = dq.pop_front();
      dq_busy = 1;
      dreg_valid <= 1'b0;
    end else if (!dreg_valid && !dq_busy && dq.size() > 0) begin
      dreg_valid <= 1'b1;
      dreg_write <= dq[0].write;
      dreg_addr  <= dq[0].addr[11:0];
      dreg_wdata <= dq[0].data;
    end
    // a wake-up is a one-cycle pulse, registered like every other output
    wake_q <= wake_req;
    roc_flush <= roc_flush_req;
    // the response channels, registered from the queues
    for (int g = 0; g < G; g++) begin
      aw_ready[g] <= !aw_held[g];
      w_ready[g]  <= !w_held[g];
      ar_ready[g] <= 1'b1;
      r_valid[g]  <= rq_h[g] != rq_t[g] && rq[g][rq_h[g]].due <= cycle + 1;
      r_id[g]     <= rq[g][rq_h[g]].id;
      r_data[g]   <= rq[g][rq_h[g]].data;
      r_last[g]   <= rq[g][rq_h[g]].last;
      b_valid[g]  <= bq_h[g] != bq_t[g] && bq[g][bq_h[g]].due <= cycle + 1;
      b_id[g]     <= bq[g][bq_h[g]].id;
    end
  end

  // ------------------------------------------------------- trace, core 0
  bit trace_rsp;
`ifndef MP_TB_NO_CLUSTER
`ifdef MP_GATE_TILE         // each tile sits one generate block deeper (mp_group.sv)
`define C0 g_cluster.dut.g_group[0].i_group.g_tile[0].g_rtl.i_tile.g_core[0].i_core
  if (`MP_GATE_TILE == 0) begin : g_gate_not_0
    $error("MP_GATE_TILE must not be 0: core 0's tile marks the power window");
  end
`else
`define C0 g_cluster.dut.g_group[0].i_group.g_tile[0].i_tile.g_core[0].i_core
`endif
  if (!TileOnly) begin : g_trace
  always @(posedge clk) begin
    if (trace_rsp && rst_n) begin
      if (`C0.issue)
        $display("[%0d] c0 pc %08x inst %08x", cycle, `C0.pc_q, `C0.inst);
      if (`C0.data_req_valid_o && `C0.data_req_ready_i)
        $display("[%0d] c0 req %08x w%0d be %x wd %08x amo %0d tag %0d", cycle,
                 `C0.data_req_addr_o, `C0.data_req_write_o, `C0.data_req_be_o,
                 `C0.data_req_wdata_o, `C0.data_req_amo_o, `C0.data_req_tag_o);
      if (ar_valid[0] && ar_ready[0]) $display("[%0d] ar0 %08x id %x size %0d", cycle, ar_addr[0], ar_id[0], ar_size[0]);
      if (aw_valid[0] && aw_ready[0]) $display("[%0d] aw0 %08x id %x", cycle, aw_addr[0], aw_id[0]);
      if (w_valid[0] && w_ready[0])   $display("[%0d] w0", cycle);
      if (b_valid[0] && b_ready[0])   $display("[%0d] b0 id %x", cycle, b_id[0]);
      if (r_valid[0] && r_ready[0])   $display("[%0d] r0 id %x", cycle, r_id[0]);
      if (r_valid[0] && !r_ready[0])  $display("[%0d] r0 stalled id %x", cycle, r_id[0]);
      if (`C0.data_rsp_valid_i)
        $display("[%0d] c0 rsp %08x tag %0d", cycle, `C0.data_rsp_rdata_i, `C0.data_rsp_tag_i);
    end
  end
  end
`endif

`ifndef MP_TB_NO_CLUSTER
  // ------------------------------------------------- DMA transfers, timed
  if (!TileOnly) begin : g_dma_mon
    longint unsigned r_beats = 0, w_beats = 0;
    longint unsigned t_start [int unsigned];
    longint unsigned t_r0 [int unsigned], t_w0 [int unsigned];
    logic [31:0] next_q = 32'd1, done_q = 32'd0;
    always @(posedge clk) if (rst_n) begin
      for (int g = 0; g < G; g++) begin
        if (r_valid[g] && r_ready[g]) r_beats++;
        if (w_valid[g] && w_ready[g]) w_beats++;
      end
      if (g_cluster.dut.i_dma_front.next_id_q != next_q) begin
        t_start[next_q] = cycle; t_r0[next_q] = r_beats; t_w0[next_q] = w_beats;
        next_q = g_cluster.dut.i_dma_front.next_id_q;
      end
      if (g_cluster.dut.i_dma_front.done_id_q != done_q) begin
        done_q = g_cluster.dut.i_dma_front.done_id_q;
        $display("[tb] dma %0d start %0d done %0d r %0d w %0d", done_q, t_start[done_q], cycle,
                 r_beats - t_r0[done_q], w_beats - t_w0[done_q]);
      end
    end
  end

  bit dump_now = 0;
  // +watch_lo=<hex> +watch_hi=<hex> +watch_core=<n>: report stores into
  // [lo, hi) by any core but that one
  logic [31:0] watch_lo = 0, watch_hi = 0;
  int unsigned watch_core = 0;
  initial begin
    void'($value$plusargs("watch_lo=%h", watch_lo));
    void'($value$plusargs("watch_hi=%h", watch_hi));
    void'($value$plusargs("watch_core=%d", watch_core));
  end
`ifndef MP_GATE_TILE
  if (!TileOnly) begin : g_dump
    for (genvar gg = 0; gg < G; gg++) begin : g_g
      always @(posedge clk) if (dump_now)
        $display("[tb] group %0d tiles aw %b/%b w %b/%b b %b/%b | node aw %0d/%0d w %0d/%0d b %0d/%0d lock %0d aw_owed %0d idx %0d | outer w_open %0d",
          gg, g_cluster.dut.g_group[gg].i_group.t_aw_valid, g_cluster.dut.g_group[gg].i_group.t_aw_ready,
          g_cluster.dut.g_group[gg].i_group.t_w_valid, g_cluster.dut.g_group[gg].i_group.t_w_ready,
          g_cluster.dut.g_group[gg].i_group.t_b_valid, g_cluster.dut.g_group[gg].i_group.t_b_ready,
          g_cluster.dut.g_group[gg].i_group.n_aw_valid, g_cluster.dut.g_group[gg].i_group.n_aw_ready,
          g_cluster.dut.g_group[gg].i_group.n_w_valid, g_cluster.dut.g_group[gg].i_group.n_w_ready,
          g_cluster.dut.g_group[gg].i_group.n_b_valid, g_cluster.dut.g_group[gg].i_group.n_b_ready,
          g_cluster.dut.g_group[gg].i_group.i_axi_mux.g_mux.lock_q,
          g_cluster.dut.g_group[gg].i_group.i_axi_mux.g_mux.lock_aw_q,
          g_cluster.dut.g_group[gg].i_group.i_axi_mux.g_mux.lock_idx_q,
          g_cluster.dut.g_group[gg].i_group.i_axi_outer.w_open_q);
      for (genvar tt = 0; tt < T; tt++) begin : g_t
        for (genvar cc = 0; cc < NumCoresPerTile; cc++) begin : g_c
`define CC g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core
          always @(posedge clk) if (watch_lo != watch_hi && `CC.data_req_valid_o && `CC.data_req_ready_i
                                    && `CC.data_req_write_o && `CC.data_req_addr_o >= watch_lo
                                    && `CC.data_req_addr_o < watch_hi && ((gg * T + tt) * NumCoresPerTile + cc) != watch_core)
            $display("[%0d] watch: core %0d pc %08x writes %08x", cycle, (gg * T + tt) * NumCoresPerTile + cc,
                     `CC.pc_q, `CC.data_req_addr_o);
          always @(posedge clk) if (dump_now)
            $display("[tb] core g%0d t%0d c%0d pc %08x sb %0d sleep %0d ok %0d haz %0d slot %0d rv %0d rr %0d empty %0d", gg, tt, cc,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.pc_q,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.sb_q != 0,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.sleeping_q,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.inst_ok,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.hazard,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.slot_free,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.data_req_valid_o,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.data_req_ready_i,
              g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.g_core[cc].i_core.lsu_empty);
        end
        always @(posedge clk) if (dump_now)
          $display("[tb] tile g%0d t%0d ro_valid %b ro_ready %b out_valid %b out_ready %b in_valid %b in_ready %b rs_in_v %b rs_in_r %b rs_out_v %b rs_out_r %b", gg, tt,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.ro_valid,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.ro_ready,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.req_out_valid_o,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.req_out_ready_i,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.req_in_valid_i,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.req_in_ready_o,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.rsp_in_valid_i,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.rsp_in_ready_o,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.rsp_out_valid_o,
            g_cluster.dut.g_group[gg].i_group.g_tile[tt].i_tile.rsp_out_ready_i);
      end
    end
  end
`endif
`endif

`ifdef MP_GATE_TILE
  // ------------------------------------------------- the power window
  // Core 0 is RTL (the routed tile is never tile 0), so its store port says
  // when the region opens and closes. See the header.
  string act;
  logic [31:0] act_on = 0, act_off = 0;
  bit act_open = 0;
  longint unsigned act_first = 0;
  initial begin
    void'($value$plusargs("act=%s", act));
    void'($value$plusargs("act_on=%h", act_on));
    void'($value$plusargs("act_off=%h", act_off));
    if (act != "" && act_on == act_off) $fatal(1, "[tb] +act needs +act_on and +act_off");
  end
  always @(posedge clk) if (rst_n && act != "" && `C0.data_req_valid_o && `C0.data_req_ready_i
                            && `C0.data_req_write_o && `C0.data_req_wdata_o != '0) begin
    // nonzero: a cycle count, not crt0 clearing the variable at boot
    if (!act_open && `C0.data_req_addr_o == act_on) begin
      $dumpfile(act);
      $dumpvars(0, mempool_tb);
      act_open = 1;
      act_first = cycle;
    end else if (act_open && `C0.data_req_addr_o == act_off) begin
      $display("[tb] activity window %0d %0d %0d", act_first, cycle, cycle - act_first);
      $dumpflush;
      $finish;
    end
  end
`endif

  // ------------------------------------------------------------- the dump
  // +vcd=<path>: the DUT's scope is what port_coverage.py reads. Verilator
  // traces whatever the model was built to trace (`--trace-depth`, set in
  // mempool_sim.model()) and ignores the scope and level given here.
  string vcd;
  if (TileOnly) begin : g_vcd_tile
    initial if ($value$plusargs("vcd=%s", vcd)) begin
      $dumpfile(vcd);
      $dumpvars(1, g_tile.world.i_tile);
    end
  end
`ifndef MP_TB_NO_CLUSTER
  else begin : g_vcd_cluster
    initial if ($value$plusargs("vcd=%s", vcd)) begin
      $dumpfile(vcd);
      $dumpvars(1, g_cluster.dut);
    end
  end
`endif

  // ------------------------------------------------------------------- run
  initial begin
    string hex;
    for (int i = 0; i < L2Words; i++) l2[i] = 32'h0;
    for (int g = 0; g < G; g++) begin
      aw_held[g] = 0; w_held[g] = 0; aw_hlen[g] = 0; w_cnt[g] = 0; rq_h[g] = 0; rq_t[g] = 0; bq_h[g] = 0; bq_t[g] = 0;
    end
    wake_q = '0;
    roc_start = '0; roc_end = '0; roc_flush = 1'b0;
    dreg_valid = 1'b0; dreg_write = 1'b0; dreg_addr = '0; dreg_wdata = '0; dq_busy = 0;
    aw_ready = '0; w_ready = '0; ar_ready = '0; r_valid = '0; b_valid = '0;
    if (!$value$plusargs("l2=%s", hex)) begin
      $display("[tb] no +l2=<hex> given");
      $finish;
    end
    void'($value$plusargs("max_cycles=%d", max_cycles));
    trace_rsp = $test$plusargs("trace_rsp");
    $readmemh(hex, l2);
    if (TileOnly)
      $display("[tb] one tile: %0d cores, %0d banks, in a %0d x %0d-tile address map",
               NumCoresPerTile, NumBanksPerTile, NumGroups, T);
    else
      $display("[tb] %0d cores: %0d groups x %0d tiles x %0d cores, %0d banks/tile",
               NC, G, T, NumCoresPerTile, NumBanksPerTile);
    repeat (5) @(posedge clk);
    rst_n = 1'b1;
    while (!done && cycle < max_cycles && illegal == '0) @(posedge clk);
    if (illegal != '0) begin
`ifndef MP_TB_NO_CLUSTER
      dump_now = 1; @(posedge clk); @(posedge clk);
`endif
      $display("[tb] FAIL: illegal instruction, cores %b", illegal);
      $fatal(1);
    end
    if (!done) begin
      $display("[tb] sleeping %b", sleeping);
      for (int g = 0; g < G; g++)
        $display("[tb] port %0d aw %0d/%0d w %0d/%0d b %0d/%0d ar %0d/%0d r %0d/%0d held aw %0d w %0d cnt %0d len %0d bq %0d rq %0d", g,
          aw_valid[g], aw_ready[g], w_valid[g], w_ready[g], b_valid[g], b_ready[g], ar_valid[g], ar_ready[g],
          r_valid[g], r_ready[g], aw_held[g], w_held[g], w_cnt[g], aw_hlen[g], (bq_t[g] + QD - bq_h[g]) % QD,
          (rq_t[g] + QD - rq_h[g]) % QD);
`ifndef MP_TB_NO_CLUSTER
      dump_now = 1; @(posedge clk); @(posedge clk);
`endif
      $display("[tb] FAIL: timeout after %0d cycles", cycle);
      $fatal(1);
    end
    $display("[tb] EOC %0d after %0d cycles", exit_code, cycle);
    if (exit_code != 0) $fatal(1);
    $finish;
  end
endmodule
