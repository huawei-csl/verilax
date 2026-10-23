// One mp_tile, tile 0 of group 0, and a behavioural model of everything its
// remote ports reach: the other tiles' banks of the design point's address
// map, with their AMOs and LR/SC (BANK-AMO-001, BANK-LRSC-001).
//
// The tile is instantiated with NO parameters, so a gate netlist named mp_tile
// drops in for the RTL. The parameters here only size the ports; they must be
// the tile's defaults.
//
// Latencies match the cluster's (ICN-LAT-001, D-0008): a request leaves the
// tile's outgoing register in cycle t+1 of a core's issue; the model answers on
// the incoming response port in t+2 for direction L (3 cycles round trip) and
// in t+4 for the other groups (5 cycles).
module mp_tile_world
  import mempool_pkg::*;
#(
  parameter int unsigned NumCoresPerTile  = 4,
  parameter int unsigned NumBanksPerTile  = 16,
  parameter int unsigned NumTilesPerGroup = 16,
  parameter int unsigned NumGroups        = 4,
  parameter int unsigned BankWords        = 256,
  parameter int unsigned NumOutstanding   = 8,
  parameter int unsigned AxiDW            = 512,
  localparam int unsigned N     = NumCoresPerTile,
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
  input  logic                 clk_i,
  input  logic                 rst_ni,
  input  logic [N-1:0]         wake_i,
  output logic [N-1:0]         sleeping_o,
  output logic [N-1:0]         illegal_o,
  output logic [0:0][IdW-1:0]  axi_aw_id_o,
  output logic [0:0][31:0]     axi_aw_addr_o,
  output logic [0:0][2:0]      axi_aw_size_o,
  output logic [0:0]           axi_aw_valid_o,
  input  logic [0:0]           axi_aw_ready_i,
  output logic [0:0][AxiDW-1:0] axi_w_data_o,
  output logic [0:0][AxiDW/8-1:0] axi_w_strb_o,
  output logic [0:0]           axi_w_valid_o,
  input  logic [0:0]           axi_w_ready_i,
  input  logic [0:0][IdW-1:0]  axi_b_id_i,
  input  logic [0:0]           axi_b_valid_i,
  output logic [0:0]           axi_b_ready_o,
  output logic [0:0][IdW-1:0]  axi_ar_id_o,
  output logic [0:0][31:0]     axi_ar_addr_o,
  output logic [0:0][2:0]      axi_ar_size_o,
  output logic [0:0]           axi_ar_valid_o,
  input  logic [0:0]           axi_ar_ready_i,
  input  logic [0:0][IdW-1:0]  axi_r_id_i,
  input  logic [0:0][AxiDW-1:0] axi_r_data_i,
  input  logic [0:0]           axi_r_valid_i,
  output logic [0:0]           axi_r_ready_o
);
  logic [NumDirs-1:0]           rqo_valid, rqo_ready, rqi_valid, rqi_ready;
  logic [NumDirs-1:0]           rso_valid, rso_ready, rsi_valid, rsi_ready;
  logic [NumDirs-1:0][ReqW-1:0] rqo_data, rqi_data;
  logic [NumDirs-1:0][RspW-1:0] rso_data, rsi_data;

  mp_tile i_tile (
    .clk_i, .rst_ni,
    .group_id_i      ('0),
    .tile_id_i       ('0),
    .wake_i, .sleeping_o, .illegal_o,
    .req_out_valid_o (rqo_valid), .req_out_ready_i (rqo_ready), .req_out_data_o (rqo_data),
    .req_in_valid_i  (rqi_valid), .req_in_ready_o  (rqi_ready), .req_in_data_i  (rqi_data),
    .rsp_out_valid_o (rso_valid), .rsp_out_ready_i (rso_ready), .rsp_out_data_o (rso_data),
    .rsp_in_valid_i  (rsi_valid), .rsp_in_ready_o  (rsi_ready), .rsp_in_data_i  (rsi_data),
    .dma_req_valid_i (1'b0), .dma_req_ready_o (), .dma_req_data_i ('0),
    .dma_rsp_valid_o (),     .dma_rsp_ready_i (1'b1), .dma_rsp_data_o (),
    .axi_aw_id_o    (axi_aw_id_o[0]),   .axi_aw_addr_o (axi_aw_addr_o[0]),
    .axi_aw_size_o  (axi_aw_size_o[0]), .axi_aw_valid_o (axi_aw_valid_o[0]),
    .axi_aw_ready_i (axi_aw_ready_i[0]),
    .axi_w_data_o   (axi_w_data_o[0]),  .axi_w_strb_o (axi_w_strb_o[0]),
    .axi_w_valid_o  (axi_w_valid_o[0]), .axi_w_ready_i (axi_w_ready_i[0]),
    .axi_b_id_i     (axi_b_id_i[0]),    .axi_b_valid_i (axi_b_valid_i[0]),
    .axi_b_ready_o  (axi_b_ready_o[0]),
    .axi_ar_id_o    (axi_ar_id_o[0]),   .axi_ar_addr_o (axi_ar_addr_o[0]),
    .axi_ar_size_o  (axi_ar_size_o[0]), .axi_ar_valid_o (axi_ar_valid_o[0]),
    .axi_ar_ready_i (axi_ar_ready_i[0]),
    .axi_r_id_i     (axi_r_id_i[0]),    .axi_r_data_i (axi_r_data_i[0]),
    .axi_r_valid_i  (axi_r_valid_i[0]), .axi_r_ready_o (axi_r_ready_o[0])
  );

  // nobody else's cores: nothing arrives on the incoming request ports
  assign rqi_valid = '0;
  assign rqi_data  = '0;
  assign rso_ready = '1;

  // the other tiles' banks, by {group, tile, bank, row}
  logic [31:0] mem [bit [31:0]];
  bit   [31:0] res_owner [bit [31:0]];      // a reservation, by word: owner + 1
  longint unsigned now = 0;

  typedef struct { longint unsigned due; logic [RspW-1:0] data; } rq_t;
  localparam int unsigned QD = 64;
  rq_t q [NumDirs][QD];
  int unsigned qh [NumDirs], qt [NumDirs];

  function automatic logic [31:0] amo(input logic [3:0] op, input logic [31:0] old, input logic [31:0] v);
    unique case (op)
      AmoSwap: return v;
      AmoAdd:  return old + v;
      AmoXor:  return old ^ v;
      AmoAnd:  return old & v;
      AmoOr:   return old | v;
      AmoMin:  return ($signed(old) < $signed(v)) ? old : v;
      AmoMax:  return ($signed(old) > $signed(v)) ? old : v;
      AmoMinu: return (old < v) ? old : v;
      AmoMaxu: return (old > v) ? old : v;
      default: return old;
    endcase
  endfunction

  assign rqo_ready = '1;
  initial for (int d = 0; d < NumDirs; d++) begin qh[d] = 0; qt[d] = 0; end

  always_ff @(posedge clk_i) begin
    now <= now + 1;
    for (int d = 0; d < NumDirs; d++) begin
      if (rsi_valid[d] && rsi_ready[d]) qh[d] = (qh[d] + 1) % QD;
      if (rst_ni && rqo_valid[d]) begin
        logic [TW-1:0]    ttile;
        logic [RowW-1:0]  row;
        logic [BW-1:0]    bank;
        logic             write;
        logic [3:0]       be, op;
        logic [31:0]      wdata, old, rdata, key, owner;
        logic [MetaW-1:0] meta;
        rq_t r;
        {ttile, row, bank, write, be, wdata, op, meta} = rqo_data[d];
        key   = {GW'(d), ttile, bank, row};
        owner = 32'(meta >> TagW) + 1;
        old   = mem.exists(key) ? mem[key] : 32'h0;
        rdata = old;
        if (op == AmoLr) begin
          res_owner[key] = owner;
        end else if (op == AmoSc) begin
          if (res_owner.exists(key) && res_owner[key] == owner) begin
            mem[key] = wdata; rdata = 0; res_owner.delete(key);
          end else begin
            rdata = 1;
            if (res_owner.exists(key) && res_owner[key] == owner) res_owner.delete(key);
          end
        end else if (op != AmoNone) begin
          mem[key] = amo(op, old, wdata);
          if (res_owner.exists(key)) res_owner.delete(key);
        end else if (write) begin
          for (int b = 0; b < 4; b++) if (be[b]) old[8*b +: 8] = wdata[8*b +: 8];
          mem[key] = old; rdata = 0;
          if (res_owner.exists(key)) res_owner.delete(key);
        end
        r.due  = now + ((d == DirL) ? 1 : 3);
        r.data = {rdata, meta};
        q[d][qt[d]] = r; qt[d] = (qt[d] + 1) % QD;
      end
      rsi_valid[d] <= qh[d] != qt[d] && q[d][qh[d]].due <= now + 1;
      rsi_data[d]  <= q[d][qh[d]].data;
    end
    if (!rst_ni) rsi_valid <= '0;
  end
endmodule
