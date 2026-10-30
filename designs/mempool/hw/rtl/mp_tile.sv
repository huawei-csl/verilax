// The tile (ARCH-TILE-001): N cores with their L0s, the shared L1
// instruction cache, B SPM banks, the fully connected tile crossbar, the
// remote interconnect with four outgoing and four incoming request ports
// (L, E, N, NE by the xor that separates the groups, ICN-DIR-001), one port
// for the DMA backend that owns the tile, and one AXI master port.
//
// Where the cycles go (ICN-LAT-001, Q-005 reading 1, D-0008):
//   local      core -> address decode -> tile crossbar -> bank        1 cycle
//   remote     + a register on the outgoing request port and one on the
//              incoming response port, both in this tile                3 cycles
//   other group + one register on each side of the group boundary
//              (mp_group)                                               5 cycles
// An incoming request goes straight into this tile's crossbar and a bank's
// response straight out of its response port: those two paths are the
// ones the group's crossbars add their wire to.
//
// The tile's position is an input (group_id_i, tile_id_i) so that one netlist
// serves every position, and so that the tile alone can be hardened with
// the cluster's address map (D-0006).
module mp_tile
  import mempool_pkg::*;
#(
  parameter int unsigned NumCoresPerTile = 4,      // PRM-CORES-001
  parameter int unsigned NumBanksPerTile = 16,     // PRM-BANKS-001
  parameter int unsigned NumTilesPerGroup = 16,    // PRM-TILES-001
  parameter int unsigned NumGroups       = 4,      // PRM-GROUPS-001
  parameter int unsigned BankWords       = 256,    // PRM-BANKSZ-001
  parameter int unsigned SeqBits         = 6,      // PRM-SEQ-001 (D-0012)
  parameter int unsigned NumOutstanding  = 8,      // PRM-OUTST-001
  parameter int unsigned AxiDW           = 512,    // PRM-AXIW-001
  parameter logic [31:0] BootAddr        = 32'h4001_0000,
  // The network study's topologies (VER-NET-001, D-0032); 0 is the design.
  // Which remote port a request leaves by: 0 TopH, by direction
  // (ICN-DIR-001); 1 Top1, every request through port 0; 4 Top4, core c
  // through port c. Top1 and Top4 are elaborated as one group of all the
  // tiles, their ports joined by butterflies (tests/tb/mp_net_tb.sv).
  parameter int unsigned Topology        = 0,
  // derived widths, all at least one bit
  localparam int unsigned CW    = cl2(NumCoresPerTile),
  localparam int unsigned BW    = cl2(NumBanksPerTile),
  localparam int unsigned TW    = cl2(NumTilesPerGroup),
  localparam int unsigned GW    = cl2(NumGroups),
  localparam int unsigned RowW  = cl2(BankWords),
  localparam int unsigned TagW  = cl2(NumOutstanding),
  localparam int unsigned MetaW = GW + TW + CW + TagW,
  localparam int unsigned ReqW  = TW + RowW + BW + 1 + 4 + 32 + 4 + MetaW,
  localparam int unsigned RspW  = 32 + MetaW,
  localparam int unsigned IdW   = 1 + CW + TagW
) (
  input  logic                         clk_i,
  input  logic                         rst_ni,
  input  logic [GW-1:0]                group_id_i,
  input  logic [TW-1:0]                tile_id_i,
  input  logic [NumCoresPerTile-1:0]   wake_i,
  output logic [NumCoresPerTile-1:0]   sleeping_o,
  output logic [NumCoresPerTile-1:0]   illegal_o,
  // remote interconnect, indexed by direction
  output logic [NumDirs-1:0]           req_out_valid_o,
  input  logic [NumDirs-1:0]           req_out_ready_i,
  output logic [NumDirs-1:0][ReqW-1:0] req_out_data_o,
  input  logic [NumDirs-1:0]           req_in_valid_i,
  output logic [NumDirs-1:0]           req_in_ready_o,
  input  logic [NumDirs-1:0][ReqW-1:0] req_in_data_i,
  output logic [NumDirs-1:0]           rsp_out_valid_o,
  input  logic [NumDirs-1:0]           rsp_out_ready_i,
  output logic [NumDirs-1:0][RspW-1:0] rsp_out_data_o,
  input  logic [NumDirs-1:0]           rsp_in_valid_i,
  output logic [NumDirs-1:0]           rsp_in_ready_o,
  input  logic [NumDirs-1:0][RspW-1:0] rsp_in_data_i,
  // the DMA backend's port into the tile crossbar (DMA-BE-001, D-0025)
  input  logic                         dma_req_valid_i,
  output logic                         dma_req_ready_o,
  input  logic [ReqW-1:0]              dma_req_data_i,
  output logic                         dma_rsp_valid_o,
  input  logic                         dma_rsp_ready_i,
  output logic [RspW-1:0]              dma_rsp_data_o,
  // AXI master (AXI-TILE-001): single-beat transactions only
  output logic [IdW-1:0]               axi_aw_id_o,
  output logic [31:0]                  axi_aw_addr_o,
  output logic [2:0]                   axi_aw_size_o,
  output logic                         axi_aw_valid_o,
  input  logic                         axi_aw_ready_i,
  output logic [AxiDW-1:0]             axi_w_data_o,
  output logic [AxiDW/8-1:0]           axi_w_strb_o,
  output logic                         axi_w_valid_o,
  input  logic                         axi_w_ready_i,
  input  logic [IdW-1:0]               axi_b_id_i,
  input  logic                         axi_b_valid_i,
  output logic                         axi_b_ready_o,
  output logic [IdW-1:0]               axi_ar_id_o,
  output logic [31:0]                  axi_ar_addr_o,
  output logic [2:0]                   axi_ar_size_o,
  output logic                         axi_ar_valid_o,
  input  logic                         axi_ar_ready_i,
  input  logic [IdW-1:0]               axi_r_id_i,
  input  logic [AxiDW-1:0]             axi_r_data_i,
  input  logic                         axi_r_valid_i,
  output logic                         axi_r_ready_o
);
  localparam int unsigned N = NumCoresPerTile;
  localparam int unsigned B = NumBanksPerTile;
  // address field widths in bits, which may be zero (ADDR-INT-001)
  localparam int unsigned Bb = $clog2(NumBanksPerTile);
  localparam int unsigned Tb = $clog2(NumTilesPerGroup * NumGroups);
  localparam int unsigned Tg = $clog2(NumTilesPerGroup);
  localparam int unsigned Rb = $clog2(BankWords);
  localparam int unsigned SpmBits = 2 + Bb + Tb + Rb;
  localparam int unsigned OwnW = MetaW - TagW;
  // tile crossbar requesters: cores, then the four incoming ports, then the DMA
  localparam int unsigned NumIni = N + NumDirs + 1;
  localparam int unsigned IniW = cl2(NumIni);
  localparam int unsigned BReqW = RowW + 1 + 4 + 32 + 4 + MetaW;
  // response crossbar: banks, the four incoming response ports, AXI -> cores,
  // the four outgoing response ports, the DMA
  localparam int unsigned NumRspSrc = B + NumDirs + 1;
  localparam int unsigned NumRspDst = NumIni;

  // ------------------------------------------------------------------ cores
  logic [N-1:0]           c_req_valid, c_req_ready, c_req_write;
  logic [N-1:0][31:0]     c_req_addr, c_req_wdata;
  logic [N-1:0][3:0]      c_req_be, c_req_amo;
  logic [N-1:0][TagW-1:0] c_req_tag;
  logic [N-1:0]           c_rsp_valid;
  logic [N-1:0][31:0]     c_rsp_rdata;
  logic [N-1:0][TagW-1:0] c_rsp_tag;
  logic [N-1:0][31:0]     c_inst_addr, c_inst_data;
  logic [N-1:0]           c_inst_req, c_inst_valid;

  logic [N-1:0]           l0_req_valid, l0_req_ready, l1_rsp_valid;
  logic [N-1:0][26:0]     l0_req_addr;
  logic [26:0]            l1_rsp_addr;
  logic [255:0]           l1_rsp_data;

  if (!(Topology == 0 || Topology == 1 || (Topology == 4 && N <= NumDirs))) begin : g_bad_topo
    $error("mp_tile: Topology must be 0 (TopH), 1 (Top1) or 4 (Top4, at most four cores)");
  end

  for (genvar c = 0; c < N; c++) begin : g_core
    logic [31:0] hart_id;
    assign hart_id = 32'((32'(group_id_i) * NumTilesPerGroup + 32'(tile_id_i)) * N + c);
`ifdef MP_TRAFFIC_GEN
    // the network study's traffic generator in the core's place, on the same
    // ports and under the same name (VER-TG-001, tests/tb/mp_tg.sv); a
    // simulation-only build, never hardened (D-0032)
    mp_tg #(
      .NumOutstanding (NumOutstanding), .BootAddr (BootAddr), .CoresPerTile (N),
      .SpmBytes       (NumBanksPerTile * BankWords * 4 * NumTilesPerGroup * NumGroups),
      .SeqBytes       ((Tb > 0) ? (NumBanksPerTile * 4) << SeqBits : 0)
    ) i_core (
`else
    mp_core #(.NumOutstanding(NumOutstanding), .BootAddr(BootAddr)) i_core (
`endif
      .clk_i, .rst_ni,
      .hart_id_i        (hart_id),
      .wake_i           (wake_i[c]),
      .inst_addr_o      (c_inst_addr[c]),
      .inst_req_o       (c_inst_req[c]),
      .inst_data_i      (c_inst_data[c]),
      .inst_valid_i     (c_inst_valid[c]),
      .data_req_valid_o (c_req_valid[c]),
      .data_req_ready_i (c_req_ready[c]),
      .data_req_addr_o  (c_req_addr[c]),
      .data_req_write_o (c_req_write[c]),
      .data_req_be_o    (c_req_be[c]),
      .data_req_wdata_o (c_req_wdata[c]),
      .data_req_amo_o   (c_req_amo[c]),
      .data_req_tag_o   (c_req_tag[c]),
      .data_rsp_valid_i (c_rsp_valid[c]),
      .data_rsp_rdata_i (c_rsp_rdata[c]),
      .data_rsp_tag_i   (c_rsp_tag[c]),
      .sleeping_o       (sleeping_o[c]),
      .illegal_o        (illegal_o[c])
    );
    mp_l0 i_l0 (
      .clk_i, .rst_ni,
      .flush_i        (1'b0),
      .addr_i         (c_inst_addr[c]),
      .req_i          (c_inst_req[c]),
      .data_o         (c_inst_data[c]),
      .valid_o        (c_inst_valid[c]),
      .l1_req_valid_o (l0_req_valid[c]),
      .l1_req_ready_i (l0_req_ready[c]),
      .l1_req_addr_o  (l0_req_addr[c]),
      .l1_rsp_valid_i (l1_rsp_valid[c]),
      .l1_rsp_addr_i  (l1_rsp_addr),
      .l1_rsp_data_i  (l1_rsp_data)
    );
  end

  logic         refill_valid, refill_ready, refill_rsp_valid, refill_rsp_ready;
  logic [31:0]  refill_addr;
  mp_l1i #(.NumL0(N), .AxiDW(AxiDW)) i_l1i (
    .clk_i, .rst_ni,
    .req_valid_i        (l0_req_valid),
    .req_ready_o        (l0_req_ready),
    .req_addr_i         (l0_req_addr),
    .rsp_valid_o        (l1_rsp_valid),
    .rsp_addr_o         (l1_rsp_addr),
    .rsp_data_o         (l1_rsp_data),
    .refill_valid_o     (refill_valid),
    .refill_ready_i     (refill_ready),
    .refill_addr_o      (refill_addr),
    .refill_rsp_valid_i (refill_rsp_valid),
    .refill_rsp_ready_o (refill_rsp_ready),
    .refill_rsp_data_i  (axi_r_data_i)
  );

  // ------------------------------------------------- address decode (ADDR-*)
  // The hybrid scrambler (ADDR-HYB-001) is wires and one multiplexer.
  function automatic logic [31:0] scramble(input logic [31:0] a);
    logic [31:0] o;
    o = a;
    for (int unsigned i = 0; i < SeqBits; i++) o[Bb + 2 + Tb + i] = a[Bb + 2 + i];
    for (int unsigned i = 0; i < Tb; i++)      o[Bb + 2 + i]      = a[Bb + 2 + SeqBits + i];
    return o;
  endfunction

  typedef enum logic [1:0] { DstLocal, DstRemote, DstAxi } dst_e;

  dst_e   [N-1:0]          c_dst;
  logic   [N-1:0][1:0]     c_dir;
  logic   [N-1:0][BW-1:0]  c_bank;
  logic   [N-1:0][RowW-1:0] c_row;
  logic   [N-1:0][TW-1:0]  c_ttile;
  logic   [N-1:0][MetaW-1:0] c_meta;

  for (genvar c = 0; c < N; c++) begin : g_dec
    logic [31:0] a, s;
    logic [31:0] gtile, tgrp, ttile;
    logic        in_spm, in_seq;
    assign a      = c_req_addr[c];
    assign in_spm = (SpmBits >= 32) ? 1'b1 : ((a >> SpmBits) == 32'd0);
    assign in_seq = (Tb > 0) && (SeqBits > 0) && ((a >> (Tb + SeqBits + Bb + 2)) == 32'd0);
    assign s      = in_seq ? scramble(a) : a;
    assign gtile  = (s >> (2 + Bb)) & ((32'd1 << Tb) - 1);
    assign tgrp   = gtile >> Tg;
    assign ttile  = gtile & ((32'd1 << Tg) - 1);
    assign c_bank[c]  = BW'((s >> 2) & ((32'd1 << Bb) - 1));
    assign c_row[c]   = RowW'((s >> (2 + Bb + Tb)) & ((32'd1 << Rb) - 1));
    assign c_ttile[c] = TW'(ttile);
    assign c_dir[c]   = (Topology == 1) ? 2'd0 :
                        (Topology == 4) ? 2'(c) : 2'(tgrp) ^ 2'(group_id_i);
    assign c_dst[c]   = !in_spm ? DstAxi :
                        (GW'(tgrp) == group_id_i && TW'(ttile) == tile_id_i) ? DstLocal : DstRemote;
    assign c_meta[c]  = {group_id_i, tile_id_i, CW'(c), c_req_tag[c]};
  end

  // ------------------------------------------------- the tile crossbar
  logic [NumIni-1:0]            ini_valid, ini_ready;
  logic [NumIni-1:0][BW-1:0]    ini_bank;
  logic [NumIni-1:0][BReqW-1:0] ini_data;

  for (genvar c = 0; c < N; c++) begin : g_ini_core
    assign ini_valid[c] = c_req_valid[c] && c_dst[c] == DstLocal;
    assign ini_bank[c]  = c_bank[c];
    assign ini_data[c]  = {c_row[c], c_req_write[c], c_req_be[c], c_req_wdata[c],
                           c_req_amo[c], c_meta[c]};
  end
  for (genvar d = 0; d < NumDirs; d++) begin : g_ini_rem
    // an incoming request: drop the target tile, it is this one
    assign ini_valid[N+d]   = req_in_valid_i[d];
    assign req_in_ready_o[d] = ini_ready[N+d];
    assign ini_bank[N+d]    = req_in_data_i[d][ReqW-TW-RowW-1 -: BW];
    assign ini_data[N+d]    = {req_in_data_i[d][ReqW-TW-1 -: RowW],
                               req_in_data_i[d][ReqW-TW-RowW-BW-1:0]};
  end
  assign ini_valid[N+NumDirs] = dma_req_valid_i;
  assign dma_req_ready_o      = ini_ready[N+NumDirs];
  assign ini_bank[N+NumDirs]  = dma_req_data_i[ReqW-TW-RowW-1 -: BW];
  assign ini_data[N+NumDirs]  = {dma_req_data_i[ReqW-TW-1 -: RowW],
                                 dma_req_data_i[ReqW-TW-RowW-BW-1:0]};

  logic [B-1:0]            bk_valid, bk_ready;
  logic [B-1:0][BReqW-1:0] bk_data;
  logic [B-1:0][IniW-1:0]  bk_ini;

  mp_tile_xbar #(.NC(N), .NE(NumDirs + 1), .NO(B), .DW(BReqW)) i_tile_xbar (
    .clk_i, .rst_ni,
    .in_valid_i  (ini_valid),
    .in_ready_o  (ini_ready),
    .in_tgt_i    (ini_bank),
    .in_data_i   (ini_data),
    .out_valid_o (bk_valid),
    .out_ready_i (bk_ready),
    .out_data_o  (bk_data),
    .out_src_o   (bk_ini)
  );

  // ------------------------------------------------------------------ banks
  logic [NumRspSrc-1:0]            rs_valid, rs_ready;
  logic [NumRspSrc-1:0][IniW-1:0]  rs_tgt;
  logic [NumRspSrc-1:0][RspW-1:0]  rs_data;

  for (genvar k = 0; k < B; k++) begin : g_bank
    logic [RowW-1:0]  row;
    logic             write;
    logic [3:0]       be, amo;
    logic [31:0]      wdata, rdata;
    logic [MetaW-1:0] meta, rmeta;
    assign {row, write, be, wdata, amo, meta} = bk_data[k];
    mp_bank #(.RowW(RowW), .MetaW(MetaW), .OwnerW(OwnW), .IniW(IniW)) i_bank (
      .clk_i, .rst_ni,
      .req_valid_i (bk_valid[k]),
      .req_ready_o (bk_ready[k]),
      .req_row_i   (row),
      .req_write_i (write),
      .req_be_i    (be),
      .req_wdata_i (wdata),
      .req_amo_i   (amo),
      .req_meta_i  (meta),
      .req_owner_i (meta[MetaW-1:TagW]),
      .req_ini_i   (bk_ini[k]),
      .rsp_valid_o (rs_valid[k]),
      .rsp_ready_i (rs_ready[k]),
      .rsp_rdata_o (rdata),
      .rsp_meta_o  (rmeta),
      .rsp_ini_o   (rs_tgt[k])
    );
    assign rs_data[k] = {rdata, rmeta};
  end

  // ----------------------------------------- remote requests: out, registered
  logic [N-1:0]       rq_valid, rq_ready;
  logic [N-1:0][1:0]  rq_dir;
  logic [N-1:0][ReqW-1:0] rq_data;
  for (genvar c = 0; c < N; c++) begin : g_rq
    assign rq_valid[c] = c_req_valid[c] && c_dst[c] == DstRemote;
    assign rq_dir[c]   = c_dir[c];
    assign rq_data[c]  = {c_ttile[c], c_row[c], c_bank[c], c_req_write[c], c_req_be[c],
                          c_req_wdata[c], c_req_amo[c], c_meta[c]};
  end
  logic [NumDirs-1:0]           ro_valid, ro_ready;
  logic [NumDirs-1:0][ReqW-1:0] ro_data;
  mp_xbar #(.NI(N), .NO(NumDirs), .DW(ReqW)) i_remote_xbar (
    .clk_i, .rst_ni,
    .in_valid_i  (rq_valid),
    .in_ready_o  (rq_ready),
    .in_tgt_i    (rq_dir),
    .in_data_i   (rq_data),
    .out_valid_o (ro_valid),
    .out_ready_i (ro_ready),
    .out_data_o  (ro_data),
    .out_src_o   ()
  );
  for (genvar d = 0; d < NumDirs; d++) begin : g_req_out
    mp_pipe_reg #(.DW(ReqW)) i_reg (
      .clk_i, .rst_ni,
      .in_valid_i  (ro_valid[d]),
      .in_ready_o  (ro_ready[d]),
      .in_data_i   (ro_data[d]),
      .out_valid_o (req_out_valid_o[d]),
      .out_ready_i (req_out_ready_i[d]),
      .out_data_o  (req_out_data_o[d])
    );
  end

  // ----------------------------------------- remote responses: in, registered
  for (genvar d = 0; d < NumDirs; d++) begin : g_rsp_in
    logic [RspW-1:0] data;
    mp_pipe_reg #(.DW(RspW)) i_reg (
      .clk_i, .rst_ni,
      .in_valid_i  (rsp_in_valid_i[d]),
      .in_ready_o  (rsp_in_ready_o[d]),
      .in_data_i   (rsp_in_data_i[d]),
      .out_valid_o (rs_valid[B+d]),
      .out_ready_i (rs_ready[B+d]),
      .out_data_o  (data)
    );
    assign rs_data[B+d] = data;
    assign rs_tgt[B+d]  = IniW'(data[TagW +: CW]);     // src_core
  end

  // --------------------------------------------------------- AXI adapter
  logic            ax_valid, ax_ready;
  logic [CW-1:0]   ax_core;
  logic [32+1+4+32+4+TagW-1:0] ax_data;
  logic [N-1:0]    aq_valid, aq_ready;
  logic [N-1:0][32+1+4+32+4+TagW-1:0] aq_data;
  for (genvar c = 0; c < N; c++) begin : g_aq
    assign aq_valid[c] = c_req_valid[c] && c_dst[c] == DstAxi;
    assign aq_data[c]  = {c_req_addr[c], c_req_write[c], c_req_be[c], c_req_wdata[c],
                          c_req_amo[c], c_req_tag[c]};
  end
  mp_xbar #(.NI(N), .NO(1), .DW(32+1+4+32+4+TagW)) i_axi_xbar (
    .clk_i, .rst_ni,
    .in_valid_i  (aq_valid),
    .in_ready_o  (aq_ready),
    .in_tgt_i    ('0),
    .in_data_i   (aq_data),
    .out_valid_o (ax_valid),
    .out_ready_i (ax_ready),
    .out_data_o  (ax_data),
    .out_src_o   (ax_core)
  );

  for (genvar c = 0; c < N; c++) begin : g_ready
    always_comb begin
      unique case (c_dst[c])
        DstLocal:  c_req_ready[c] = ini_ready[c];
        DstRemote: c_req_ready[c] = rq_ready[c];
        default:   c_req_ready[c] = aq_ready[c];
      endcase
    end
  end

  logic [IdW-1:0]     aw_id, ar_id;
  logic [31:0]        aw_addr, ar_addr;
  logic [2:0]         aw_size, ar_size;
  logic               aw_valid, aw_ready, w_valid, w_ready, ar_valid, ar_ready;
  logic [AxiDW-1:0]   w_data;
  logic [AxiDW/8-1:0] w_strb;
  logic          axr_valid, axr_ready;
  logic [CW-1:0] axr_core;
  logic [TagW-1:0] axr_tag;
  logic [31:0]   axr_rdata;
  mp_tile_axi #(.CW(CW), .TagW(TagW), .AxiDW(AxiDW)) i_axi (
    .clk_i, .rst_ni,
    .req_valid_i        (ax_valid),
    .req_ready_o        (ax_ready),
    .req_core_i         (ax_core),
    .req_data_i         (ax_data),
    .refill_valid_i     (refill_valid),
    .refill_ready_o     (refill_ready),
    .refill_addr_i      (refill_addr),
    .refill_rsp_valid_o (refill_rsp_valid),
    .refill_rsp_ready_i (refill_rsp_ready),
    .rsp_valid_o        (axr_valid),
    .rsp_ready_i        (axr_ready),
    .rsp_core_o         (axr_core),
    .rsp_tag_o          (axr_tag),
    .rsp_rdata_o        (axr_rdata),
    .axi_aw_id_o (aw_id), .axi_aw_addr_o (aw_addr), .axi_aw_size_o (aw_size),
    .axi_aw_valid_o (aw_valid), .axi_aw_ready_i (aw_ready),
    .axi_w_data_o (w_data), .axi_w_strb_o (w_strb), .axi_w_valid_o (w_valid),
    .axi_w_ready_i (w_ready),
    .axi_b_id_i, .axi_b_valid_i, .axi_b_ready_o,
    .axi_ar_id_o (ar_id), .axi_ar_addr_o (ar_addr), .axi_ar_size_o (ar_size),
    .axi_ar_valid_o (ar_valid), .axi_ar_ready_i (ar_ready),
    .axi_r_id_i, .axi_r_data_i, .axi_r_valid_i, .axi_r_ready_o
  );

  // The request channels leave through a register: a core's access outside
  // the SPM is otherwise combinational from its fetch to the port, and the L2
  // behind the port is tens of cycles away anyway (SYS-L2-001, D-0008).
  mp_pipe_reg #(.DW(IdW + 32 + 3), .Skid(1'b0)) i_aw_reg (
    .clk_i, .rst_ni,
    .in_valid_i (aw_valid), .in_ready_o (aw_ready), .in_data_i ({aw_id, aw_addr, aw_size}),
    .out_valid_o (axi_aw_valid_o), .out_ready_i (axi_aw_ready_i),
    .out_data_o ({axi_aw_id_o, axi_aw_addr_o, axi_aw_size_o})
  );
  mp_pipe_reg #(.DW(AxiDW + AxiDW/8), .Skid(1'b0)) i_w_reg (
    .clk_i, .rst_ni,
    .in_valid_i (w_valid), .in_ready_o (w_ready), .in_data_i ({w_data, w_strb}),
    .out_valid_o (axi_w_valid_o), .out_ready_i (axi_w_ready_i),
    .out_data_o ({axi_w_data_o, axi_w_strb_o})
  );
  mp_pipe_reg #(.DW(IdW + 32 + 3), .Skid(1'b0)) i_ar_reg (
    .clk_i, .rst_ni,
    .in_valid_i (ar_valid), .in_ready_o (ar_ready), .in_data_i ({ar_id, ar_addr, ar_size}),
    .out_valid_o (axi_ar_valid_o), .out_ready_i (axi_ar_ready_i),
    .out_data_o ({axi_ar_id_o, axi_ar_addr_o, axi_ar_size_o})
  );
  assign rs_valid[B+NumDirs] = axr_valid;
  assign axr_ready           = rs_ready[B+NumDirs];
  assign rs_tgt[B+NumDirs]   = IniW'(axr_core);
  assign rs_data[B+NumDirs]  = {axr_rdata, group_id_i, tile_id_i, axr_core, axr_tag};

  // ----------------------------------------------- the response crossbar
  logic [NumRspDst-1:0]           rd_valid, rd_ready;
  logic [NumRspDst-1:0][RspW-1:0] rd_data;
  mp_xbar #(.NI(NumRspSrc), .NO(NumRspDst), .DW(RspW)) i_rsp_xbar (
    .clk_i, .rst_ni,
    .in_valid_i  (rs_valid),
    .in_ready_o  (rs_ready),
    .in_tgt_i    (rs_tgt),
    .in_data_i   (rs_data),
    .out_valid_o (rd_valid),
    .out_ready_i (rd_ready),
    .out_data_o  (rd_data),
    .out_src_o   ()
  );
  for (genvar c = 0; c < N; c++) begin : g_crsp
    assign c_rsp_valid[c] = rd_valid[c];
    assign rd_ready[c]    = 1'b1;              // a core always takes its response
    assign c_rsp_rdata[c] = rd_data[c][RspW-1 -: 32];
    assign c_rsp_tag[c]   = rd_data[c][TagW-1:0];
  end
  for (genvar d = 0; d < NumDirs; d++) begin : g_rsp_out
    assign rsp_out_valid_o[d] = rd_valid[N+d];
    assign rd_ready[N+d]      = rsp_out_ready_i[d];
    assign rsp_out_data_o[d]  = rd_data[N+d];
  end
  assign dma_rsp_valid_o       = rd_valid[N+NumDirs];
  assign rd_ready[N+NumDirs]   = dma_rsp_ready_i;
  assign dma_rsp_data_o        = rd_data[N+NumDirs];

endmodule

// The tile's AXI adapter (AXI-TILE-001, Q-012 reading 1, D-0008): the cores'
// accesses outside the SPM and the L1 instruction cache's refills share one
// master port. Every transaction is a single beat; the AXI ID is
// {refill, core, tag}, so responses route back with no table but the word
// offset of each read. An AMO outside the SPM is issued as a plain read.
module mp_tile_axi #(
  parameter int unsigned CW    = 2,
  parameter int unsigned TagW  = 3,
  parameter int unsigned AxiDW = 512,
  localparam int unsigned IdW  = 1 + CW + TagW,
  localparam int unsigned ReqW = 32 + 1 + 4 + 32 + 4 + TagW,
  localparam int unsigned OffW = $clog2(AxiDW / 32)
) (
  input  logic               clk_i,
  input  logic               rst_ni,
  input  logic               req_valid_i,
  output logic               req_ready_o,
  input  logic [CW-1:0]      req_core_i,
  input  logic [ReqW-1:0]    req_data_i,
  input  logic               refill_valid_i,
  output logic               refill_ready_o,
  input  logic [31:0]        refill_addr_i,
  output logic               refill_rsp_valid_o,
  input  logic               refill_rsp_ready_i,
  output logic               rsp_valid_o,
  input  logic               rsp_ready_i,
  output logic [CW-1:0]      rsp_core_o,
  output logic [TagW-1:0]    rsp_tag_o,
  output logic [31:0]        rsp_rdata_o,
  output logic [IdW-1:0]     axi_aw_id_o,
  output logic [31:0]        axi_aw_addr_o,
  output logic [2:0]         axi_aw_size_o,
  output logic               axi_aw_valid_o,
  input  logic               axi_aw_ready_i,
  output logic [AxiDW-1:0]   axi_w_data_o,
  output logic [AxiDW/8-1:0] axi_w_strb_o,
  output logic               axi_w_valid_o,
  input  logic               axi_w_ready_i,
  input  logic [IdW-1:0]     axi_b_id_i,
  input  logic               axi_b_valid_i,
  output logic               axi_b_ready_o,
  output logic [IdW-1:0]     axi_ar_id_o,
  output logic [31:0]        axi_ar_addr_o,
  output logic [2:0]         axi_ar_size_o,
  output logic               axi_ar_valid_o,
  input  logic               axi_ar_ready_i,
  input  logic [IdW-1:0]     axi_r_id_i,
  input  logic [AxiDW-1:0]   axi_r_data_i,
  input  logic               axi_r_valid_i,
  output logic               axi_r_ready_o
);
  // the request is taken into a register at its handshake and driven onto AXI
  // from there: AW and W may be taken in different cycles, and between them
  // neither the crossbar's grant nor a waiting core's tag is stable (TODO #141i)
  logic                       held_q;
  logic [CW-1:0]              held_core_q;
  logic [$bits(req_data_i)-1:0] held_data_q;
  logic [31:0]     addr, wdata;
  logic            write;
  logic [3:0]      be, amo;
  logic [TagW-1:0] tag;
  logic            req_v;
  logic [CW-1:0]   req_core;
  logic            held_done;
  assign {addr, write, be, wdata, amo, tag} = held_data_q;
  assign req_v    = held_q;
  assign req_core = held_core_q;

  // writes: AW and W leave together; either may be taken first
  logic aw_done_q, w_done_q, aw_ok, w_ok, wr_fire;
  assign axi_aw_valid_o = req_v && write && !aw_done_q;
  assign axi_w_valid_o  = req_v && write && !w_done_q;
  assign aw_ok   = aw_done_q || axi_aw_ready_i;
  assign w_ok    = w_done_q  || axi_w_ready_i;
  assign wr_fire = req_v && write && aw_ok && w_ok;
  assign axi_aw_id_o   = {1'b0, req_core, tag};
  assign axi_aw_addr_o = {addr[31:2], 2'b00};
  assign axi_aw_size_o = 3'd2;
  assign axi_w_data_o  = {(AxiDW/32){wdata}};
  assign axi_w_strb_o  = (AxiDW/8)'(be) << (4 * addr[OffW+1:2]);

  // reads: the cores' and the refills', round-robin
  logic       rd_core, rd_fire_core, rd_fire_refill, pick_refill_q;
  logic       pick_refill;
  assign rd_core     = req_v && !write;
  assign pick_refill = refill_valid_i && (!rd_core || pick_refill_q);
  assign axi_ar_valid_o = rd_core || refill_valid_i;
  assign axi_ar_id_o    = pick_refill ? {1'b1, {(CW+TagW){1'b0}}} : {1'b0, req_core, tag};
  assign axi_ar_addr_o  = pick_refill ? refill_addr_i : {addr[31:2], 2'b00};
  assign axi_ar_size_o  = pick_refill ? 3'd5 : 3'd2;
  assign rd_fire_core   = axi_ar_ready_i && rd_core && !pick_refill;
  assign rd_fire_refill = axi_ar_ready_i && pick_refill;
  assign refill_ready_o = rd_fire_refill;
  assign held_done   = wr_fire || rd_fire_core;
  assign req_ready_o = !held_q || held_done;

  // the word offset of each core read, by {core, tag}
  logic [(1<<(CW+TagW))-1:0][OffW-1:0] off_q;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) held_q <= 1'b0;
    else if (req_valid_i && req_ready_o) held_q <= 1'b1;
    else if (held_done) held_q <= 1'b0;
  end
  always_ff @(posedge clk_i) begin
    if (req_valid_i && req_ready_o) begin
      held_core_q <= req_core_i;
      held_data_q <= req_data_i;
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      aw_done_q     <= 1'b0;
      w_done_q      <= 1'b0;
      pick_refill_q <= 1'b0;
    end else begin
      if (wr_fire) begin
        aw_done_q <= 1'b0;
        w_done_q  <= 1'b0;
      end else begin
        if (axi_aw_valid_o && axi_aw_ready_i) aw_done_q <= 1'b1;
        if (axi_w_valid_o  && axi_w_ready_i)  w_done_q  <= 1'b1;
      end
      if (rd_fire_core)   pick_refill_q <= 1'b1;
      if (rd_fire_refill) pick_refill_q <= 1'b0;
    end
  end
  always_ff @(posedge clk_i) begin
    if (rd_fire_core) off_q[{req_core, tag}] <= addr[OffW+1:2];
  end

  // responses: a refill's R to the cache; the cores' B before their R
  logic r_refill;
  assign r_refill           = axi_r_id_i[IdW-1];
  assign refill_rsp_valid_o = axi_r_valid_i && r_refill;
  assign rsp_valid_o        = axi_b_valid_i || (axi_r_valid_i && !r_refill);
  assign axi_b_ready_o      = rsp_ready_i;
  assign axi_r_ready_o      = r_refill ? refill_rsp_ready_i : (rsp_ready_i && !axi_b_valid_i);
  always_comb begin
    if (axi_b_valid_i) begin
      rsp_core_o  = axi_b_id_i[TagW +: CW];
      rsp_tag_o   = axi_b_id_i[TagW-1:0];
      rsp_rdata_o = '0;
    end else begin
      rsp_core_o  = axi_r_id_i[TagW +: CW];
      rsp_tag_o   = axi_r_id_i[TagW-1:0];
      rsp_rdata_o = axi_r_data_i[32 * off_q[axi_r_id_i[CW+TagW-1:0]] +: 32];
    end
  end
endmodule
