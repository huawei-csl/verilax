// One SPM bank and its controller (BANK-001, BANK-AMO-001, BANK-LRSC-001).
//
// A single-port 256x32 SRAM macro with a byte mask, one access per cycle, read
// data the cycle after the request — the 1-cycle local latency of
// ICN-LAT-001. The controller adds:
//   * the AMO ALU: an AMO reads in its request cycle and writes the result in
//     the next, during which the bank takes no request (BANK-AMO-001);
//   * one reservation register owned by the core that placed it (Q-009
//     reading 2, D-0008): an lr.w replaces it, a write to its word clears it,
//     an sc.w succeeds only for its owner and only while it stands;
//   * a two-entry hold queue, so a response the interconnect cannot take at
//     once is kept rather than lost — the macro's output does not survive a
//     cycle with its enable low — and so that whether the bank takes a request
//     never depends on whether its last response was taken this cycle: no
//     ready travels combinationally from the response side to the request
//     side, which is what keeps a tile's ports free of feedthrough (D-0008).
// Every request is answered, stores with a zero word (D-0007).
module mp_bank #(
  parameter int unsigned RowW   = 8,     // log2 of the bank's words (PRM-BANKSZ-001)
  parameter int unsigned MetaW  = 8,     // carried, never interpreted here
  parameter int unsigned OwnerW = 8,     // global core ID of the requester
  parameter int unsigned IniW   = 4      // which tile-crossbar requester asked
) (
  input  logic              clk_i,
  input  logic              rst_ni,
  input  logic              req_valid_i,
  output logic              req_ready_o,
  input  logic [RowW-1:0]   req_row_i,
  input  logic              req_write_i,
  input  logic [3:0]        req_be_i,
  input  logic [31:0]       req_wdata_i,
  input  logic [3:0]        req_amo_i,
  input  logic [MetaW-1:0]  req_meta_i,
  input  logic [OwnerW-1:0] req_owner_i,
  input  logic [IniW-1:0]   req_ini_i,
  output logic              rsp_valid_o,
  input  logic              rsp_ready_i,
  output logic [31:0]       rsp_rdata_o,
  output logic [MetaW-1:0]  rsp_meta_o,
  output logic [IniW-1:0]   rsp_ini_o
);
  import mempool_pkg::*;

  // the access in flight: issued last cycle, answered this one
  logic             acc_valid_q, acc_store_q, acc_sc_q, acc_rmw_q, acc_sc_fail_q;
  logic [3:0]       acc_amo_q;
  logic [31:0]      acc_operand_q;
  logic [RowW-1:0]  acc_row_q;
  logic [MetaW-1:0] acc_meta_q;
  logic [IniW-1:0]  acc_ini_q;
  // responses the interconnect has not taken yet, oldest in entry 0
  logic [1:0]             hold_valid_q;
  logic [1:0][31:0]       hold_data_q;
  logic [1:0][MetaW-1:0]  hold_meta_q;
  logic [1:0][IniW-1:0]   hold_ini_q;
  // the reservation
  logic              res_valid_q;
  logic [RowW-1:0]   res_row_q;
  logic [OwnerW-1:0] res_owner_q;

  logic [31:0] sram_rdata;
  logic        accept, is_amo_rmw, is_lr, is_sc, sc_ok;

  assign is_lr      = (req_amo_i == AmoLr);
  assign is_sc      = (req_amo_i == AmoSc);
  assign is_amo_rmw = (req_amo_i != AmoNone) && !is_lr && !is_sc;
  assign sc_ok      = res_valid_q && res_row_q == req_row_i && res_owner_q == req_owner_i;

  assign req_ready_o = !(acc_valid_q && acc_rmw_q) && !hold_valid_q[0];
  assign accept = req_valid_i && req_ready_o;

  // the AMO ALU, on the word read last cycle
  logic [31:0] amo_result;
  always_comb begin
    unique case (acc_amo_q)
      AmoSwap: amo_result = acc_operand_q;
      AmoAdd:  amo_result = sram_rdata + acc_operand_q;
      AmoXor:  amo_result = sram_rdata ^ acc_operand_q;
      AmoAnd:  amo_result = sram_rdata & acc_operand_q;
      AmoOr:   amo_result = sram_rdata | acc_operand_q;
      AmoMin:  amo_result = ($signed(sram_rdata) < $signed(acc_operand_q)) ? sram_rdata : acc_operand_q;
      AmoMax:  amo_result = ($signed(sram_rdata) > $signed(acc_operand_q)) ? sram_rdata : acc_operand_q;
      AmoMinu: amo_result = (sram_rdata < acc_operand_q) ? sram_rdata : acc_operand_q;
      AmoMaxu: amo_result = (sram_rdata > acc_operand_q) ? sram_rdata : acc_operand_q;
      default: amo_result = sram_rdata;
    endcase
  end

  // the macro: the AMO write-back cycle, else the accepted request
  logic            sram_ce, sram_we;
  logic [RowW-1:0] sram_addr;
  logic [31:0]     sram_wdata;
  logic [3:0]      sram_mask;
  always_comb begin
    if (acc_valid_q && acc_rmw_q) begin
      sram_ce    = 1'b1;
      sram_we    = 1'b1;
      sram_addr  = acc_row_q;
      sram_wdata = amo_result;
      sram_mask  = 4'hF;
    end else begin
      sram_ce    = accept;
      sram_we    = accept && ((req_write_i && req_amo_i == AmoNone) || (is_sc && sc_ok));
      sram_addr  = req_row_i;
      sram_wdata = req_wdata_i;
      sram_mask  = is_sc ? 4'hF : req_be_i;
    end
  end

  mp_sram #(.Words(1 << RowW), .Width(32)) i_sram (
    .clk_i,
    .ce_i    (sram_ce),
    .we_i    (sram_we),
    .addr_i  (sram_addr),
    .wdata_i (sram_wdata),
    .be_i    (sram_mask),
    .rdata_o (sram_rdata)
  );

  logic [31:0] acc_data;
  assign acc_data = acc_sc_q    ? {31'b0, acc_sc_fail_q} :
                    acc_store_q ? 32'b0 : sram_rdata;

  assign rsp_valid_o = acc_valid_q || hold_valid_q[0];
  assign rsp_rdata_o = hold_valid_q[0] ? hold_data_q[0] : acc_data;
  assign rsp_meta_o  = hold_valid_q[0] ? hold_meta_q[0] : acc_meta_q;
  assign rsp_ini_o   = hold_valid_q[0] ? hold_ini_q[0]  : acc_ini_q;

  // the hold queue: shift out what was taken, then park the access in flight
  // if it was not the response that went
  logic       pop, push;
  logic [1:0] after_pop;
  assign pop       = hold_valid_q[0] && rsp_ready_i;
  assign push      = acc_valid_q && (hold_valid_q[0] || !rsp_ready_i);
  assign after_pop = pop ? {1'b0, hold_valid_q[1]} : hold_valid_q;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      acc_valid_q  <= 1'b0;
      hold_valid_q <= '0;
      res_valid_q  <= 1'b0;
    end else begin
      acc_valid_q <= accept;
      if (push) hold_valid_q <= after_pop[0] ? 2'b11 : 2'b01;
      else      hold_valid_q <= after_pop;

      if (accept) begin
        if (is_lr)
          res_valid_q <= 1'b1;
        else if (is_sc && (sc_ok || res_owner_q == req_owner_i))
          res_valid_q <= 1'b0;             // the location changes, or its owner gives it up
        else if ((req_write_i || is_amo_rmw) && res_row_q == req_row_i)
          res_valid_q <= 1'b0;             // a write to the reserved word
      end
    end
  end

  always_ff @(posedge clk_i) begin
    if (pop) begin
      hold_data_q[0] <= hold_data_q[1];
      hold_meta_q[0] <= hold_meta_q[1];
      hold_ini_q[0]  <= hold_ini_q[1];
    end
    if (push) begin
      hold_data_q[after_pop[0]] <= acc_data;
      hold_meta_q[after_pop[0]] <= acc_meta_q;
      hold_ini_q[after_pop[0]]  <= acc_ini_q;
    end
  end

  always_ff @(posedge clk_i) begin
    if (accept) begin
      acc_store_q   <= req_write_i && req_amo_i == AmoNone;
      acc_sc_q      <= is_sc;
      acc_sc_fail_q <= !sc_ok;
      acc_rmw_q     <= is_amo_rmw;
      acc_amo_q     <= req_amo_i;
      acc_operand_q <= req_wdata_i;
      acc_row_q     <= req_row_i;
      acc_meta_q    <= req_meta_i;
      acc_ini_q     <= req_ini_i;
      if (is_lr) begin
        res_row_q   <= req_row_i;
        res_owner_q <= req_owner_i;
      end
    end
  end
endmodule

// The SRAM, behind one name: the ASAP7 macro when it exists for the geometry
// (synthesis and P&R, D-0006), else a behavioural array (any other
// configuration, and simulation without the macro models).
module mp_sram #(
  parameter int unsigned Words = 256,
  parameter int unsigned Width = 32,
  localparam int unsigned AW = (Words > 1) ? $clog2(Words) : 1
) (
  input  logic             clk_i,
  input  logic             ce_i,
  input  logic             we_i,
  input  logic [AW-1:0]    addr_i,
  input  logic [Width-1:0] wdata_i,
  input  logic [Width/8-1:0] be_i,
  output logic [Width-1:0] rdata_o
);
`ifdef MP_BEHAV_SRAM
  localparam bit Behav = 1'b1;
`else
  localparam bit Behav = 1'b0;
`endif
  if (!Behav && Words == 256 && Width == 32) begin : g_bank
    fakeram7_256x32m i_macro (
      .clk (clk_i), .ce_in (ce_i), .we_in (we_i), .addr_in (addr_i),
      .wd_in (wdata_i), .w_mask_in (be_i), .rd_out (rdata_o)
    );
  end else if (!Behav && Words == 64 && Width == 256) begin : g_icache
    fakeram7_64x256m i_macro (
      .clk (clk_i), .ce_in (ce_i), .we_in (we_i), .addr_in (addr_i),
      .wd_in (wdata_i), .w_mask_in (be_i), .rd_out (rdata_o)
    );
  end else if (!Behav && Words == 128 && Width == 512) begin : g_roc
    // The group RO cache's data array (mp_roc, D-0036), a macro of the group.
    fakeram7_128x512m i_macro (
      .clk (clk_i), .ce_in (ce_i), .we_in (we_i), .addr_in (addr_i),
      .wd_in (wdata_i), .w_mask_in (be_i), .rd_out (rdata_o)
    );
  end else begin : g_behav
    logic [Width-1:0] mem_q [Words];
    always_ff @(posedge clk_i) begin
      if (ce_i) begin
        if (we_i)
          for (int unsigned i = 0; i < Width/8; i++)
            if (be_i[i]) mem_q[addr_i][8*i +: 8] <= wdata_i[8*i +: 8];
        rdata_o <= mem_q[addr_i];
      end
    end
  end
endmodule
