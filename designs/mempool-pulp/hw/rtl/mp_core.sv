// The processing element: a single-stage, single-issue RV32IMA + Xpulpimg
// core with a scoreboard, an eight-entry out-of-order load-store unit, a
// 3-read/2-write register file and a pipelined integer processing unit on its
// accelerator path (CORE-PE-001, CORE-SB-001, CORE-OOO-001, CORE-RF-001,
// CORE-IPU-001).
//
// Designed fresh from those clauses, with no source beyond the paper's
// properties and the RISC-V specifications (Q-001 reading 1, D-0007). Its
// Xpulpimg is this tree's ISA-XPULP-001: the CORE-V memory, MAC and ALU groups
// with the CV32E40P manual's encodings (D-0003, D-0006). What D-0007 fixes
// that the paper does not:
//   * write port 0 belongs to everything that retires at issue (ALU, jumps,
//     CSRs, the post-increment base update); write port 1 to everything that
//     retires later. On port 1 a memory response always wins and the IPU's
//     last stage waits — the network never has to hold a response for a core;
//   * no forwarding: an instruction whose operand is pending waits until the
//     register is written;
//   * M runs in the IPU: multiplies and MACs in two pipelined stages, divide
//     and remainder bit-serially from the dividend's leading one, at most 32
//     cycles (D-0002, the one delta from the mempool tree's core), which is
//     the one IPU operation that does not accept one instruction per cycle;
//   * every memory request is answered, stores included, so `fence` can wait
//     for its stores to take effect (SYNC-MM-001);
//   * `wfi` is the sleep instruction, with a sticky wake-up (SYNC-WAKE-001);
//   * an illegal instruction halts the core and raises illegal_o.
module mp_core #(
  parameter int unsigned NumOutstanding = 8,          // PRM-OUTST-001
  parameter logic [31:0] BootAddr       = 32'h4001_0000,
  localparam int unsigned TagW = (NumOutstanding > 1) ? $clog2(NumOutstanding) : 1
) (
  input  logic            clk_i,
  input  logic            rst_ni,
  input  logic [31:0]     hart_id_i,
  input  logic            wake_i,
  // instruction fetch: a combinational lookup in the L0 (IC-L0-001)
  output logic [31:0]     inst_addr_o,
  output logic            inst_req_o,
  input  logic [31:0]     inst_data_i,
  input  logic            inst_valid_i,
  // data: one request per cycle, responses in any order (ICN-ORD-001)
  output logic            data_req_valid_o,
  input  logic            data_req_ready_i,
  output logic [31:0]     data_req_addr_o,
  output logic            data_req_write_o,
  output logic [3:0]      data_req_be_o,
  output logic [31:0]     data_req_wdata_o,
  output logic [3:0]      data_req_amo_o,
  output logic [TagW-1:0] data_req_tag_o,
  input  logic            data_rsp_valid_i,
  input  logic [31:0]     data_rsp_rdata_i,
  input  logic [TagW-1:0] data_rsp_tag_i,
  // status
  output logic            sleeping_o,
  output logic            illegal_o
);
  import mempool_pkg::*;

  // ---------------------------------------------------------------- opcodes
  localparam logic [6:0] OpLoad   = 7'b0000011;
  localparam logic [6:0] OpCust0  = 7'b0001011;  // cv.lX rD, (rs1), Imm  post-increment load
  localparam logic [6:0] OpMiscM  = 7'b0001111;  // fence, fence.i
  localparam logic [6:0] OpImm    = 7'b0010011;
  localparam logic [6:0] OpAuipc  = 7'b0010111;
  localparam logic [6:0] OpStore  = 7'b0100011;
  localparam logic [6:0] OpCust1  = 7'b0101011;  // cv.sX rs2, (rs1), Imm; funct3 011: reg-reg
                                                 // and indexed loads/stores, cv.mac/msu, ALU
  localparam logic [6:0] OpAmo    = 7'b0101111;
  localparam logic [6:0] OpReg    = 7'b0110011;
  localparam logic [6:0] OpLui    = 7'b0110111;
  localparam logic [6:0] OpCust2  = 7'b1011011;  // cv.{mul,mac}{s,hhs,u,hhu}[R]N, funct3 1xx
  localparam logic [6:0] OpBranch = 7'b1100011;
  localparam logic [6:0] OpJalr   = 7'b1100111;
  localparam logic [6:0] OpJal    = 7'b1101111;
  localparam logic [6:0] OpSystem = 7'b1110011;

  // ------------------------------------------------------------ core state
  logic [31:0] pc_q, pc_d;
  logic        sleeping_q, wake_pending_q, halted_q;
  logic [63:0] cycle_q, instret_q;

  logic [31:0][31:0] rf_q;
  logic [31:0]       sb_q;            // the scoreboard: register has a write in flight

  // ------------------------------------------------------------- decode
  logic [31:0] inst;
  logic [6:0]  opcode;
  logic [4:0]  rd, rs1, rs2;
  logic [2:0]  funct3;
  logic [6:0]  funct7;
  logic [31:0] imm_i, imm_s, imm_b, imm_u, imm_j;

  assign inst   = inst_data_i;
  assign opcode = inst[6:0];
  assign rd     = inst[11:7];
  assign funct3 = inst[14:12];
  assign rs1    = inst[19:15];
  assign rs2    = inst[24:20];
  assign funct7 = inst[31:25];
  assign imm_i  = {{20{inst[31]}}, inst[31:20]};
  assign imm_s  = {{20{inst[31]}}, inst[31:25], inst[11:7]};
  assign imm_b  = {{19{inst[31]}}, inst[31], inst[7], inst[30:25], inst[11:8], 1'b0};
  assign imm_u  = {inst[31:12], 12'b0};
  assign imm_j  = {{11{inst[31]}}, inst[31], inst[19:12], inst[20], inst[30:21], 1'b0};

  typedef enum logic [3:0] {
    ClsAlu, ClsBranch, ClsJal, ClsJalr, ClsLoad, ClsStore, ClsAmo,
    ClsIpu, ClsCsr, ClsFence, ClsWfi, ClsIllegal
  } cls_e;

  cls_e        cls;
  logic        use_rs1, use_rs2, use_rs3, wr_rd, post_inc;
  logic [31:0] alu_a, alu_b;
  logic [4:0]  alu_op;            // see the ALU below
  logic [3:0]  ipu_op;
  logic [3:0]  amo_op;
  logic [31:0] mem_imm;           // the address offset, or the post-increment
  logic [1:0]  mem_size;          // 0 byte, 1 half, 2 word
  logic        mem_sext;

  localparam logic [4:0] AluAdd = 5'd0, AluSub = 5'd1, AluSll = 5'd2, AluSlt = 5'd3,
                         AluSltu = 5'd4, AluXor = 5'd5, AluSrl = 5'd6, AluSra = 5'd7,
                         AluOr = 5'd8, AluAnd = 5'd9, AluB = 5'd10,
                         // Xpulpimg's ALU group (ISA-XPULP-001)
                         AluAbs = 5'd11, AluSle = 5'd12, AluSleu = 5'd13, AluMin = 5'd14,
                         AluMinu = 5'd15, AluMax = 5'd16, AluMaxu = 5'd17, AluExths = 5'd18,
                         AluExthz = 5'd19, AluExtbs = 5'd20, AluExtbz = 5'd21, AluClip = 5'd22,
                         AluClipu = 5'd23, AluClipr = 5'd24, AluClipur = 5'd25;
  localparam logic [3:0] IpuMul = 4'd0, IpuMulh = 4'd1, IpuMulhsu = 4'd2, IpuMulhu = 4'd3,
                         IpuDiv = 4'd4, IpuDivu = 4'd5, IpuRem = 4'd6, IpuRemu = 4'd7,
                         IpuMac = 4'd8, IpuMsu = 4'd9, IpuMul16 = 4'd10;

  logic [31:0] rs1_val, rs2_val, rs3_val;
  assign rs1_val = (rs1 == 5'd0) ? 32'd0 : rf_q[rs1];
  assign rs2_val = (rs2 == 5'd0) ? 32'd0 : rf_q[rs2];
  assign rs3_val = (rd  == 5'd0) ? 32'd0 : rf_q[rd];

  always_comb begin
    cls      = ClsIllegal;
    use_rs1  = 1'b0;
    use_rs2  = 1'b0;
    use_rs3  = 1'b0;
    wr_rd    = 1'b0;
    post_inc = 1'b0;
    alu_a    = rs1_val;
    alu_b    = imm_i;
    alu_op   = AluAdd;
    ipu_op   = IpuMul;
    amo_op   = AmoNone;
    mem_imm  = imm_i;
    mem_size = funct3[1:0];
    mem_sext = !funct3[2];
    unique case (opcode)
      OpLui: begin
        cls = ClsAlu; wr_rd = 1'b1; alu_b = imm_u; alu_op = AluB;
      end
      OpAuipc: begin
        cls = ClsAlu; wr_rd = 1'b1; alu_a = pc_q; alu_b = imm_u;
      end
      OpJal: begin
        cls = ClsJal; wr_rd = 1'b1;
      end
      OpJalr: if (funct3 == 3'b000) begin
        cls = ClsJalr; wr_rd = 1'b1; use_rs1 = 1'b1;
      end
      OpBranch: if (funct3 != 3'b010 && funct3 != 3'b011) begin
        cls = ClsBranch; use_rs1 = 1'b1; use_rs2 = 1'b1;
      end
      OpLoad, OpCust0: if (funct3 inside {3'b000, 3'b001, 3'b010, 3'b100, 3'b101}) begin
        cls = ClsLoad; use_rs1 = 1'b1; wr_rd = 1'b1; mem_imm = imm_i;
        post_inc = (opcode == OpCust0);
      end
      OpStore: if (funct3 inside {3'b000, 3'b001, 3'b010}) begin
        cls = ClsStore; use_rs1 = 1'b1; use_rs2 = 1'b1; mem_imm = imm_s;
      end
      OpCust1: if (funct3 inside {3'b000, 3'b001, 3'b010}) begin
        cls = ClsStore; use_rs1 = 1'b1; use_rs2 = 1'b1; mem_imm = imm_s; post_inc = 1'b1;
      end else if (funct3 == 3'b011) begin
        // funct7: 000_uixs loads (u unsigned, i indexed, s size), 001_0ixs
        // stores whose offset is rs3 in the rd field, 100_100m cv.mac/msu,
        // 010_1xxx / 011_00xx / 011_10xx the ALU group (ISA-XPULP-001)
        unique casez (funct7)
          7'b000_????: if (funct7[1:0] != 2'b11 && !(funct7[1] && funct7[3])) begin
            cls = ClsLoad; use_rs1 = 1'b1; use_rs2 = 1'b1; wr_rd = 1'b1; mem_imm = rs2_val;
            post_inc = !funct7[2]; mem_size = funct7[1:0]; mem_sext = !funct7[3];
          end
          7'b001_0???: if (funct7[1:0] != 2'b11) begin
            cls = ClsStore; use_rs1 = 1'b1; use_rs2 = 1'b1; use_rs3 = 1'b1; mem_imm = rs3_val;
            post_inc = !funct7[2]; mem_size = funct7[1:0];
          end
          7'b100_100?: begin
            cls = ClsIpu; use_rs1 = 1'b1; use_rs2 = 1'b1; use_rs3 = 1'b1; wr_rd = 1'b1;
            ipu_op = funct7[0] ? IpuMsu : IpuMac;
          end
          7'b010_1???, 7'b011_00??, 7'b011_10??: begin
            cls = ClsAlu; use_rs1 = 1'b1; wr_rd = 1'b1; alu_b = rs2_val;
            unique case (funct7)
              7'b010_1000: alu_op = AluAbs;
              7'b010_1001: alu_op = AluSle;
              7'b010_1010: alu_op = AluSleu;
              7'b010_1011: alu_op = AluMin;
              7'b010_1100: alu_op = AluMinu;
              7'b010_1101: alu_op = AluMax;
              7'b010_1110: alu_op = AluMaxu;
              7'b011_0000: alu_op = AluExths;
              7'b011_0001: alu_op = AluExthz;
              7'b011_0010: alu_op = AluExtbs;
              7'b011_0011: alu_op = AluExtbz;
              7'b011_1000: alu_op = AluClip;
              7'b011_1001: alu_op = AluClipu;
              7'b011_1010: alu_op = AluClipr;
              7'b011_1011: alu_op = AluClipur;
              default:     cls = ClsIllegal;
            endcase
            // two-register forms read rs2; cv.clip[u] takes Is2 in its place,
            // and the one-operand forms hold zero there
            if (alu_op inside {AluSle, AluSleu, AluMin, AluMinu, AluMax, AluMaxu,
                               AluClipr, AluClipur}) use_rs2 = 1'b1;
            else if (alu_op inside {AluClip, AluClipu}) alu_b = {27'b0, rs2};
            else if (rs2 != 5'd0) cls = ClsIllegal;
          end
          default: ;
        endcase
      end
      OpAmo: if (funct3 == 3'b010) begin
        cls = ClsAmo; use_rs1 = 1'b1; wr_rd = 1'b1; use_rs2 = 1'b1; mem_imm = '0; mem_size = 2'd2;
        unique case (inst[31:27])
          5'b00010: begin amo_op = AmoLr; use_rs2 = 1'b0; if (rs2 != 5'd0) cls = ClsIllegal; end
          5'b00011: amo_op = AmoSc;
          5'b00001: amo_op = AmoSwap;
          5'b00000: amo_op = AmoAdd;
          5'b00100: amo_op = AmoXor;
          5'b01100: amo_op = AmoAnd;
          5'b01000: amo_op = AmoOr;
          5'b10000: amo_op = AmoMin;
          5'b10100: amo_op = AmoMax;
          5'b11000: amo_op = AmoMinu;
          5'b11100: amo_op = AmoMaxu;
          default:  cls = ClsIllegal;
        endcase
      end
      OpImm: begin
        cls = ClsAlu; use_rs1 = 1'b1; wr_rd = 1'b1; alu_b = imm_i;
        unique case (funct3)
          3'b000: alu_op = AluAdd;
          3'b010: alu_op = AluSlt;
          3'b011: alu_op = AluSltu;
          3'b100: alu_op = AluXor;
          3'b110: alu_op = AluOr;
          3'b111: alu_op = AluAnd;
          3'b001: begin alu_op = AluSll; if (funct7 != 7'b0) cls = ClsIllegal; end
          3'b101: begin
            alu_op = funct7[5] ? AluSra : AluSrl;
            if (funct7 != 7'b0 && funct7 != 7'b0100000) cls = ClsIllegal;
          end
          default: ;
        endcase
      end
      OpReg: begin
        use_rs1 = 1'b1; use_rs2 = 1'b1; wr_rd = 1'b1; alu_b = rs2_val;
        if (funct7 == 7'b0000001) begin
          cls    = ClsIpu;
          ipu_op = {1'b0, funct3};       // mul, mulh, mulhsu, mulhu, div, divu, rem, remu
        end else if (funct7 == 7'b0000000 || funct7 == 7'b0100000) begin
          cls = ClsAlu;
          unique case (funct3)
            3'b000: alu_op = funct7[5] ? AluSub : AluAdd;
            3'b001: alu_op = AluSll;
            3'b010: alu_op = AluSlt;
            3'b011: alu_op = AluSltu;
            3'b100: alu_op = AluXor;
            3'b101: alu_op = funct7[5] ? AluSra : AluSrl;
            3'b110: alu_op = AluOr;
            3'b111: alu_op = AluAnd;
            default: ;
          endcase
          if (funct7[5] && !(funct3 == 3'b000 || funct3 == 3'b101)) cls = ClsIllegal;
        end
      end
      // the 16 x 16 multiplies (funct3 10u) and MACs (11u), f2 and Is3 in
      // funct7's place, decoded by the IPU (ISA-XPULP-001, D-0006)
      OpCust2: if (funct3[2]) begin
        cls = ClsIpu; use_rs1 = 1'b1; use_rs2 = 1'b1; use_rs3 = funct3[1]; wr_rd = 1'b1;
        ipu_op = IpuMul16;
      end
      OpMiscM: if (funct3 == 3'b000 || funct3 == 3'b001) begin
        cls = ClsFence;
      end
      OpSystem: begin
        if (inst == 32'h1050_0073) cls = ClsWfi;
        else if (funct3 inside {3'b001, 3'b010, 3'b011}) begin
          cls = ClsCsr; use_rs1 = 1'b1; wr_rd = 1'b1;
        end else if (funct3 inside {3'b101, 3'b110, 3'b111}) begin
          cls = ClsCsr; wr_rd = 1'b1;
        end
      end
      default: ;
    endcase
    if (cls == ClsIllegal) begin
      use_rs1 = 1'b0; use_rs2 = 1'b0; use_rs3 = 1'b0; wr_rd = 1'b0; post_inc = 1'b0;
    end
  end

  // ------------------------------------------------------------------ ALU
  // The clips' bounds: hi = 2^(Is2-1) - 1 (0 for Is2 = 0) or rs2 & 0x7FFFFFFF,
  // lo = -(hi + 1) = ~hi for cv.clip[r] and 0 for the unsigned forms -- the
  // manual's values, its Is2 = 0 note included.
  logic [31:0] alu_res, clip_hi, clip_lo;
  always_comb begin
    if (alu_op == AluClip || alu_op == AluClipu)
      clip_hi = (alu_b[4:0] == 5'd0) ? 32'd0 : (32'd1 << (alu_b[4:0] - 5'd1)) - 32'd1;
    else
      clip_hi = {1'b0, alu_b[30:0]};
    clip_lo = (alu_op == AluClipu || alu_op == AluClipur) ? 32'd0 : ~clip_hi;
  end
  always_comb begin
    unique case (alu_op)
      AluAdd:  alu_res = alu_a + alu_b;
      AluSub:  alu_res = alu_a - alu_b;
      AluSll:  alu_res = alu_a << alu_b[4:0];
      AluSlt:  alu_res = {31'b0, $signed(alu_a) < $signed(alu_b)};
      AluSltu: alu_res = {31'b0, alu_a < alu_b};
      AluXor:  alu_res = alu_a ^ alu_b;
      AluSrl:  alu_res = alu_a >> alu_b[4:0];
      AluSra:  alu_res = $unsigned($signed(alu_a) >>> alu_b[4:0]);
      AluOr:   alu_res = alu_a | alu_b;
      AluAnd:  alu_res = alu_a & alu_b;
      AluB:    alu_res = alu_b;
      AluAbs:  alu_res = alu_a[31] ? -alu_a : alu_a;
      AluSle:  alu_res = {31'b0, $signed(alu_a) <= $signed(alu_b)};
      AluSleu: alu_res = {31'b0, alu_a <= alu_b};
      AluMin:  alu_res = ($signed(alu_a) < $signed(alu_b)) ? alu_a : alu_b;
      AluMinu: alu_res = (alu_a < alu_b) ? alu_a : alu_b;
      AluMax:  alu_res = ($signed(alu_a) < $signed(alu_b)) ? alu_b : alu_a;
      AluMaxu: alu_res = (alu_a < alu_b) ? alu_b : alu_a;
      AluExths: alu_res = {{16{alu_a[15]}}, alu_a[15:0]};
      AluExthz: alu_res = {16'b0, alu_a[15:0]};
      AluExtbs: alu_res = {{24{alu_a[7]}}, alu_a[7:0]};
      AluExtbz: alu_res = {24'b0, alu_a[7:0]};
      AluClip, AluClipu, AluClipr, AluClipur:
        alu_res = ($signed(alu_a) <= $signed(clip_lo)) ? clip_lo
                : ($signed(alu_a) >= $signed(clip_hi)) ? clip_hi : alu_a;
      default: alu_res = '0;
    endcase
  end

  logic br_taken;
  always_comb begin
    unique case (funct3)
      3'b000:  br_taken = (rs1_val == rs2_val);
      3'b001:  br_taken = (rs1_val != rs2_val);
      3'b100:  br_taken = ($signed(rs1_val) <  $signed(rs2_val));
      3'b101:  br_taken = ($signed(rs1_val) >= $signed(rs2_val));
      3'b110:  br_taken = (rs1_val <  rs2_val);
      3'b111:  br_taken = (rs1_val >= rs2_val);
      default: br_taken = 1'b0;
    endcase
  end

  // ------------------------------------------------------------------ CSRs
  // Read-only counters and the hart ID (Q-001; D-0007): mhartid is how a core
  // learns its index. Writes are accepted and ignored.
  logic [11:0] csr_addr;
  logic [31:0] csr_rdata;
  assign csr_addr = inst[31:20];
  always_comb begin
    unique case (csr_addr)
      12'hF14:          csr_rdata = hart_id_i;
      12'hB00, 12'hC00: csr_rdata = cycle_q[31:0];
      12'hB80, 12'hC80: csr_rdata = cycle_q[63:32];
      12'hB02, 12'hC02: csr_rdata = instret_q[31:0];
      12'hB82, 12'hC82: csr_rdata = instret_q[63:32];
      default:          csr_rdata = '0;
    endcase
  end

  // ------------------------------------------------------- load-store unit
  // Eight slots (PRM-OUTST-001); the slot index is the tag the request carries
  // and the response returns, so responses may come back in any order.
  typedef struct packed {
    logic       valid;
    logic       wb;        // writes rd when it returns
    logic [4:0] rd;
    logic [1:0] size;      // 0 byte, 1 half, 2 word
    logic       sext;
    logic [1:0] offset;
  } lsu_slot_t;

  lsu_slot_t [NumOutstanding-1:0] slot_q;
  logic [TagW-1:0] free_tag;
  logic            slot_free;
  always_comb begin
    free_tag  = '0;
    slot_free = 1'b0;
    for (int i = NumOutstanding-1; i >= 0; i--) begin
      if (!slot_q[i].valid) begin
        free_tag  = TagW'(i);
        slot_free = 1'b1;
      end
    end
  end
  logic lsu_empty;
  always_comb begin
    lsu_empty = 1'b1;
    for (int i = 0; i < NumOutstanding; i++) if (slot_q[i].valid) lsu_empty = 1'b0;
  end

  logic [31:0] mem_addr;
  assign mem_addr = rs1_val + (post_inc ? 32'd0 : mem_imm);

  logic [3:0]  st_be;
  logic [31:0] st_data;
  always_comb begin
    unique case (mem_size)
      2'd0:    st_be = 4'b0001 << mem_addr[1:0];
      2'd1:    st_be = 4'b0011 << mem_addr[1:0];
      default: st_be = 4'b1111;
    endcase
    st_data = rs2_val << (8 * mem_addr[1:0]);
  end

  // ------------------------------------------------------------------ IPU
  logic        ipu_in_valid, ipu_in_ready;
  logic        ipu_out_valid, ipu_out_ready;
  logic [4:0]  ipu_out_rd;
  logic [31:0] ipu_out_data;

  mp_ipu i_ipu (
    .clk_i, .rst_ni,
    .in_valid_i  (ipu_in_valid),
    .in_ready_o  (ipu_in_ready),
    .in_op_i     (ipu_op),
    .in_a_i      (rs1_val),
    .in_b_i      (rs2_val),
    .in_c_i      (rs3_val),
    .in_mode_i   ({inst[31:30], funct3[1:0], inst[29:25]}),
    .in_rd_i     (rd),
    .out_valid_o (ipu_out_valid),
    .out_ready_i (ipu_out_ready),
    .out_rd_o    (ipu_out_rd),
    .out_data_o  (ipu_out_data)
  );

  // ----------------------------------------------------------------- issue
  logic inst_ok, hazard, can_issue, issue;
  assign inst_ok = inst_valid_i && !sleeping_q && !halted_q;
  assign hazard  = (use_rs1 && sb_q[rs1]) || (use_rs2 && sb_q[rs2])
                || (use_rs3 && sb_q[rd])  || (wr_rd && sb_q[rd]);

  always_comb begin
    can_issue = 1'b0;
    unique case (cls)
      ClsLoad, ClsStore, ClsAmo: can_issue = slot_free && data_req_ready_i;
      ClsIpu:                    can_issue = ipu_in_ready;
      ClsFence:                  can_issue = lsu_empty;
      default:                   can_issue = 1'b1;
    endcase
  end
  assign issue = inst_ok && !hazard && can_issue;

  assign inst_addr_o = pc_q;
  assign inst_req_o  = !sleeping_q && !halted_q;

  logic is_mem;
  assign is_mem = (cls == ClsLoad) || (cls == ClsStore) || (cls == ClsAmo);
  assign data_req_valid_o = inst_ok && !hazard && is_mem && slot_free;
  assign data_req_addr_o  = {mem_addr[31:2], 2'b00};
  assign data_req_write_o = (cls == ClsStore);
  assign data_req_be_o    = (cls == ClsStore) ? st_be : 4'b1111;
  assign data_req_wdata_o = (cls == ClsStore) ? st_data : rs2_val;
  assign data_req_amo_o   = amo_op;
  assign data_req_tag_o   = free_tag;

  assign ipu_in_valid = inst_ok && !hazard && (cls == ClsIpu);

  // ------------------------------------------------------- write ports
  // Port 0: what retires at issue. Port 1: a memory response, else the IPU.
  logic        wp0_en;
  logic [4:0]  wp0_rd;
  logic [31:0] wp0_data;
  always_comb begin
    wp0_en   = 1'b0;
    wp0_rd   = rd;
    wp0_data = alu_res;
    if (issue) begin
      unique case (cls)
        ClsAlu:          begin wp0_en = 1'b1; wp0_data = alu_res; end
        ClsJal, ClsJalr: begin wp0_en = 1'b1; wp0_data = pc_q + 32'd4; end
        ClsCsr:          begin wp0_en = 1'b1; wp0_data = csr_rdata; end
        ClsLoad, ClsStore: if (post_inc) begin
          wp0_en = 1'b1; wp0_rd = rs1; wp0_data = rs1_val + mem_imm;
        end
        default: ;
      endcase
    end
  end

  lsu_slot_t   rsp_slot;
  logic [31:0] rsp_shifted, rsp_value;
  assign rsp_slot    = slot_q[data_rsp_tag_i];
  assign rsp_shifted = data_rsp_rdata_i >> (8 * rsp_slot.offset);
  always_comb begin
    unique case (rsp_slot.size)
      2'd0:    rsp_value = rsp_slot.sext ? {{24{rsp_shifted[7]}},  rsp_shifted[7:0]}
                                         : {24'b0, rsp_shifted[7:0]};
      2'd1:    rsp_value = rsp_slot.sext ? {{16{rsp_shifted[15]}}, rsp_shifted[15:0]}
                                         : {16'b0, rsp_shifted[15:0]};
      default: rsp_value = data_rsp_rdata_i;
    endcase
  end

  logic        wp1_en;
  logic [4:0]  wp1_rd;
  logic [31:0] wp1_data;
  logic        rsp_wb;
  assign rsp_wb        = data_rsp_valid_i && rsp_slot.wb;
  assign ipu_out_ready = !rsp_wb;
  always_comb begin
    wp1_en   = 1'b0;
    wp1_rd   = rsp_slot.rd;
    wp1_data = rsp_value;
    if (rsp_wb) begin
      wp1_en = 1'b1;
    end else if (ipu_out_valid) begin
      wp1_en = 1'b1; wp1_rd = ipu_out_rd; wp1_data = ipu_out_data;
    end
  end

  always_ff @(posedge clk_i) begin
    if (wp0_en && wp0_rd != 5'd0) rf_q[wp0_rd] <= wp0_data;
    if (wp1_en && wp1_rd != 5'd0) rf_q[wp1_rd] <= wp1_data;
  end

  // -------------------------------------------------- sequential state
  always_comb begin
    pc_d = pc_q;
    if (issue) begin
      unique case (cls)
        ClsJal:    pc_d = pc_q + imm_j;
        ClsJalr:   pc_d = (rs1_val + imm_i) & ~32'd1;
        ClsBranch: pc_d = br_taken ? pc_q + imm_b : pc_q + 32'd4;
        default:   pc_d = pc_q + 32'd4;
      endcase
    end
  end

  logic sb_set, sb_clr;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      pc_q           <= BootAddr;
      sleeping_q     <= 1'b0;
      wake_pending_q <= 1'b0;
      halted_q       <= 1'b0;
      cycle_q        <= '0;
      instret_q      <= '0;
      sb_q           <= '0;
      slot_q         <= '0;
    end else begin
      pc_q    <= pc_d;
      cycle_q <= cycle_q + 64'd1;
      if (issue) instret_q <= instret_q + 64'd1;

      // illegal instruction: halt (D-0007)
      if (inst_ok && cls == ClsIllegal) halted_q <= 1'b1;

      // sleep and wake-up (SYNC-WAKE-001): a wake-up that finds the core
      // awake is kept, and the next wfi returns at once
      if (issue && cls == ClsWfi) begin
        if (wake_pending_q || wake_i) wake_pending_q <= 1'b0;
        else                          sleeping_q     <= 1'b1;
      end else if (wake_i) begin
        if (sleeping_q) sleeping_q     <= 1'b0;
        else            wake_pending_q <= 1'b1;
      end

      // scoreboard: clear what retires on port 1, set what issues to retire later
      if (wp1_en) sb_q[wp1_rd] <= 1'b0;
      if (issue && wr_rd && rd != 5'd0 && (cls == ClsLoad || cls == ClsAmo || cls == ClsIpu))
        sb_q[rd] <= 1'b1;

      // LSU slots
      if (data_rsp_valid_i) slot_q[data_rsp_tag_i].valid <= 1'b0;
      if (issue && is_mem) begin
        slot_q[free_tag].valid  <= 1'b1;
        slot_q[free_tag].wb     <= (cls != ClsStore) && (rd != 5'd0);
        slot_q[free_tag].rd     <= rd;
        slot_q[free_tag].size   <= mem_size;
        slot_q[free_tag].sext   <= mem_sext;
        slot_q[free_tag].offset <= (cls == ClsLoad) ? mem_addr[1:0] : 2'b00;
      end
    end
  end

  assign sleeping_o = sleeping_q;
  assign illegal_o  = halted_q;

endmodule

// The integer processing unit (CORE-IPU-001): M's multiplies and the
// Xpulpimg MACs in two pipelined stages, one instruction per cycle; divide and
// remainder bit-serially in the first stage, holding the pipe. The dividend's
// magnitude is pre-shifted past its leading zeros, which would only shift
// zeros through a zero remainder, so a divide takes one cycle per significant
// dividend bit: at most 32, none for a zero dividend (D-0002 item 1).
module mp_ipu (
  input  logic        clk_i,
  input  logic        rst_ni,
  input  logic        in_valid_i,
  output logic        in_ready_o,
  input  logic [3:0]  in_op_i,
  input  logic [31:0] in_a_i,
  input  logic [31:0] in_b_i,
  input  logic [31:0] in_c_i,
  input  logic [8:0]  in_mode_i,   // IpuMul16: {f2 (round, high halves), mac, unsigned, Is3}
  input  logic [4:0]  in_rd_i,
  output logic        out_valid_o,
  input  logic        out_ready_i,
  output logic [4:0]  out_rd_o,
  output logic [31:0] out_data_o
);
  // stage 1: operands
  logic        s1_valid_q;
  logic [3:0]  s1_op_q;
  logic [31:0] s1_a_q, s1_b_q, s1_c_q;
  logic [8:0]  s1_mode_q;
  logic [4:0]  s1_rd_q;
  // stage 2: result
  logic        s2_valid_q;
  logic [4:0]  s2_rd_q;
  logic [31:0] s2_data_q;

  logic s1_is_div, s1_done, s1_adv, s2_ready;
  assign s1_is_div = (s1_op_q[3:2] == 2'b01);
  assign s2_ready  = !s2_valid_q || out_ready_i;

  // multiplier: 33x33 signed covers all four multiplies, and the 16 x 16
  // forms on the halves f2[0] selects, sign- or zero-extended
  logic        a_sgn, b_sgn;
  logic signed [32:0] ma, mb;
  logic signed [65:0] prod;
  logic        m16, m16_sgn, m16_hh, m16_rnd, m16_acc;
  logic [4:0]  m16_sh;
  logic [15:0] a16, b16;
  assign m16     = (s1_op_q == 4'd10);
  assign {m16_rnd, m16_hh, m16_acc} = {s1_mode_q[8], s1_mode_q[7], s1_mode_q[6]};
  assign m16_sgn = !s1_mode_q[5];
  assign m16_sh  = s1_mode_q[4:0];
  assign a16     = m16_hh ? s1_a_q[31:16] : s1_a_q[15:0];
  assign b16     = m16_hh ? s1_b_q[31:16] : s1_b_q[15:0];
  assign a_sgn = (s1_op_q == 4'd1) || (s1_op_q == 4'd2);
  assign b_sgn = (s1_op_q == 4'd1);
  assign ma    = m16 ? {{17{m16_sgn & a16[15]}}, a16} : {a_sgn & s1_a_q[31], s1_a_q};
  assign mb    = m16 ? {{17{m16_sgn & b16[15]}}, b16} : {b_sgn & s1_b_q[31], s1_b_q};
  assign prod  = ma * mb;

  // the 16 x 16 result: product, rD and the rounding term 2^(Is3-1) (none for
  // Is3 = 0) summed exactly in 34 bits, then shifted, arithmetically for the
  // signed forms (D-0006)
  logic [33:0] m16_sum, m16_c, m16_r, m16_shifted;
  assign m16_c       = !m16_acc ? 34'd0 : {{2{m16_sgn & s1_c_q[31]}}, s1_c_q};
  assign m16_r       = (m16_rnd && m16_sh != 5'd0) ? (34'd1 << (m16_sh - 5'd1)) : 34'd0;
  assign m16_sum     = prod[33:0] + m16_c + m16_r;
  assign m16_shifted = m16_sgn ? 34'($signed(m16_sum) >>> m16_sh) : (m16_sum >> m16_sh);

  logic [31:0] mul_res;
  always_comb begin
    unique case (s1_op_q)
      4'd0:    mul_res = prod[31:0];
      4'd1, 4'd2, 4'd3: mul_res = prod[63:32];
      4'd8:    mul_res = s1_c_q + prod[31:0];
      4'd9:    mul_res = s1_c_q - prod[31:0];
      4'd10:   mul_res = m16_shifted[31:0];
      default: mul_res = prod[31:0];
    endcase
  end

  // bit-serial restoring divider on magnitudes, with early exit
  logic        div_busy_q, div_done_q;
  logic [5:0]  div_cnt_q;
  logic [31:0] div_q_q, div_r_q, div_d_q;
  logic        div_neg_q, div_neg_r_q;
  logic        div_signed, div_zero;
  logic [31:0] div_res;
  assign div_signed = !s1_op_q[0];                     // div, rem
  assign div_zero   = (s1_b_q == 32'd0);

  logic [32:0] div_trial;
  assign div_trial = {div_r_q, div_q_q[31]} - {1'b0, div_d_q};

  // the dividend's magnitude and its leading zeros (32 for zero)
  logic [31:0] div_a_mag;
  logic [5:0]  div_lz;
  assign div_a_mag = (div_signed && s1_a_q[31]) ? -s1_a_q : s1_a_q;
  always_comb begin
    div_lz = 6'd32;
    for (int i = 0; i < 32; i++)
      if (div_a_mag[i]) div_lz = 6'(31 - i);
  end

  always_comb begin
    if (div_zero)
      div_res = s1_op_q[1] ? s1_a_q : 32'hFFFF_FFFF;
    else if (s1_op_q[1])
      div_res = div_neg_r_q ? -div_r_q : div_r_q;
    else
      div_res = div_neg_q ? -div_q_q : div_q_q;
  end

  assign s1_done   = !s1_is_div || div_zero || div_done_q;
  assign s1_adv    = s1_valid_q && s1_done && s2_ready;
  assign in_ready_o = !s1_valid_q || s1_adv;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      s1_valid_q <= 1'b0;
      s2_valid_q <= 1'b0;
      div_busy_q <= 1'b0;
      div_done_q <= 1'b0;
      div_cnt_q  <= '0;
    end else begin
      if (in_ready_o) s1_valid_q <= in_valid_i;
      if (s2_ready)   s2_valid_q <= s1_adv;

      // the divider starts when a divide lands in stage 1
      if (s1_adv) begin
        div_busy_q <= 1'b0;
        div_done_q <= 1'b0;
      end else if (s1_valid_q && s1_is_div && !div_zero && !div_busy_q && !div_done_q) begin
        div_busy_q <= (div_lz != 6'd32);
        div_done_q <= (div_lz == 6'd32);
        div_cnt_q  <= 6'd32 - div_lz;
      end else if (div_busy_q) begin
        if (div_cnt_q == 6'd1) begin
          div_busy_q <= 1'b0;
          div_done_q <= 1'b1;
        end
        div_cnt_q <= div_cnt_q - 6'd1;
      end
    end
  end

  always_ff @(posedge clk_i) begin
    if (in_ready_o && in_valid_i) begin
      s1_op_q <= in_op_i;
      s1_a_q  <= in_a_i;
      s1_b_q  <= in_b_i;
      s1_c_q  <= in_c_i;
      s1_mode_q <= in_mode_i;
      s1_rd_q <= in_rd_i;
    end
    if (s1_adv && s2_ready) begin
      s2_rd_q   <= s1_rd_q;
      s2_data_q <= s1_is_div ? div_res : mul_res;
    end
    if (s1_valid_q && s1_is_div && !div_zero && !div_busy_q && !div_done_q) begin
      div_q_q     <= div_a_mag << div_lz;
      div_d_q     <= (div_signed && s1_b_q[31]) ? -s1_b_q : s1_b_q;
      div_r_q     <= '0;
      div_neg_q   <= div_signed && (s1_a_q[31] ^ s1_b_q[31]);
      div_neg_r_q <= div_signed && s1_a_q[31];
    end else if (div_busy_q) begin
      if (!div_trial[32]) begin
        div_r_q <= div_trial[31:0];
        div_q_q <= {div_q_q[30:0], 1'b1};
      end else begin
        div_r_q <= {div_r_q[30:0], div_q_q[31]};
        div_q_q <= {div_q_q[30:0], 1'b0};
      end
    end
  end

  assign out_valid_o = s2_valid_q;
  assign out_rd_o    = s2_rd_q;
  assign out_data_o  = s2_data_q;
endmodule
