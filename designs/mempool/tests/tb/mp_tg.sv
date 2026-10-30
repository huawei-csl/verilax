// The traffic generator of the network study (VER-TG-001, D-0014 item 5,
// D-0032): a behavioural model that takes a core's place in the tile, on
// mp_core's ports and as `i_core`, when the tile is compiled with
// +define+MP_TRAFFIC_GEN. It drives only the data port; it never fetches,
// sleeps or traps. Simulation only; never in mempool.f, never hardened.
//
// Requests arrive by a Poisson process of rate λ req/cycle: exponential
// inter-arrival times drawn from the generator's own xorshift stream, an
// arrival at time a belonging to cycle ceil(a). Arrivals queue without bound
// and independently of acceptance; since they are a function of the stream
// alone, the queue is held as the next arrival's time, never as storage. The
// queue's head is offered until the port takes it (a refused request is
// offered again the next cycle), with at most NumOutstanding in flight, as on
// the core (PRM-OUTST-001). Every request is a word load.
//
// Destinations: uniform over the whole SPM, so a uniformly random bank; or,
// with +plocal=p, with probability p uniform over this tile's sequential
// region (ADDR-HYB-001) and otherwise uniform over every other SPM word.
//
// Plusargs: +lambda=<real> (req/cycle), +plocal=<real>, +seed=<n>,
// +tg_warmup=<cycles> (default 1000). After the warmup it counts the arrivals
// that reached the queue's head (gen), the requests issued (iss), and the
// responses (done) with their two latencies (D-0014): from generation, which
// counts the queue, and from issue. Each generator prints one line at the end:
//   MP_TG <hart> gen <n> iss <n> done <n> lat_gen <sum> lat_iss <sum> cyc <n>
module mp_tg #(
  parameter int unsigned NumOutstanding = 8,
  parameter logic [31:0] BootAddr       = 32'h4001_0000,   // unused; mp_core's
  parameter int unsigned CoresPerTile   = 4,
  parameter int unsigned SpmBytes       = 1 << 20,
  parameter int unsigned SeqBytes       = 4096,   // per tile; 0: no sequential region
  localparam int unsigned TagW = (NumOutstanding > 1) ? $clog2(NumOutstanding) : 1
) (
  input  logic            clk_i,
  input  logic            rst_ni,
  input  logic [31:0]     hart_id_i,
  input  logic            wake_i,
  output logic [31:0]     inst_addr_o,
  output logic            inst_req_o,
  input  logic [31:0]     inst_data_i,
  input  logic            inst_valid_i,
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
  output logic            sleeping_o,
  output logic            illegal_o
);
  assign inst_addr_o = '0;
  assign inst_req_o  = 1'b0;
  assign sleeping_o  = 1'b0;
  assign illegal_o   = 1'b0;
  logic [31:0] tile_i;                        // the global tile index
  assign tile_i = hart_id_i / CoresPerTile;

  real         lambda, plocal;
  longint      warmup;
  longint unsigned rng;

  longint      cycle;                         // the cycle now, from reset
  real         next_arrival;                  // the queue's head, if it is <= cycle
  longint      head_gen;                      // its cycle of generation
  logic [31:0] head_addr;
  logic        head_drawn;
  logic [NumOutstanding-1:0] busy;
  longint      gen_at [NumOutstanding];
  longint      iss_at [NumOutstanding];
  longint      n_gen, n_iss, n_done, sum_gen, sum_iss;

  function automatic real uniform();
    // xorshift64*, top 53 bits -> [0, 1)
    rng ^= rng >> 12;
    rng ^= rng << 25;
    rng ^= rng >> 27;
    return real'((rng * 64'h2545F4914F6CDD1D) >> 11) / 9007199254740992.0;
  endfunction

  function automatic real exp_draw();
    real u;
    u = uniform();
    return -$ln(1.0 - u) / lambda;
  endfunction

  function automatic logic [31:0] draw_addr();
    longint unsigned words, seq_words, w, base;
    words     = SpmBytes / 4;
    seq_words = SeqBytes / 4;
    base      = longint'(tile_i) * seq_words;
    if (seq_words > 0 && plocal > 0.0 && uniform() < plocal) begin
      w = base + longint'($rtoi(uniform() * real'(seq_words)));
    end else if (seq_words > 0 && plocal > 0.0) begin
      // uniform over every word outside this tile's sequential region
      w = longint'($rtoi(uniform() * real'(words - seq_words)));
      if (w >= base) w += seq_words;
    end else begin
      w = longint'($rtoi(uniform() * real'(words)));
    end
    return 32'(w << 2);
  endfunction

  initial begin
    longint unsigned seed;
    if (!$value$plusargs("lambda=%f", lambda)) lambda = 0.0;
    if (!$value$plusargs("plocal=%f", plocal)) plocal = 0.0;
    if (!$value$plusargs("tg_warmup=%d", warmup)) warmup = 1000;
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    rng = (seed * 64'h9E3779B97F4A7C15) ^ (64'(hart_id_i + 1) * 64'hD1B54A32D192ED03);
    if (rng == 0) rng = 1;
  end

  // the free tag with the lowest index
  logic            free;
  logic [TagW-1:0] free_tag;
  always_comb begin
    free     = 1'b0;
    free_tag = '0;
    for (int i = NumOutstanding - 1; i >= 0; i--)
      if (!busy[i]) begin
        free     = 1'b1;
        free_tag = TagW'(i);
      end
  end

  assign data_req_valid_o = rst_ni && head_drawn && free;
  assign data_req_addr_o  = head_addr;
  assign data_req_write_o = 1'b0;
  assign data_req_be_o    = 4'hf;
  assign data_req_wdata_o = '0;
  assign data_req_amo_o   = '0;
  assign data_req_tag_o   = free_tag;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      cycle        <= 0;
      busy         <= '0;
      head_drawn   <= 1'b0;
      n_gen <= 0; n_iss <= 0; n_done <= 0; sum_gen <= 0; sum_iss <= 0;
      next_arrival <= (lambda > 0.0) ? exp_draw() : 1.0e30;
    end else begin
      automatic logic [NumOutstanding-1:0] b = busy;
      automatic real    na = next_arrival;
      automatic logic   hd = head_drawn;
      automatic longint hg = head_gen;
      // a response: this cycle's
      if (data_rsp_valid_i) begin
        b[data_rsp_tag_i] = 1'b0;
        if (cycle >= warmup) begin
          n_done  <= n_done + 1;
          sum_gen <= sum_gen + (cycle - gen_at[data_rsp_tag_i]);
          sum_iss <= sum_iss + (cycle - iss_at[data_rsp_tag_i]);
        end
      end
      // the head leaves
      if (data_req_valid_o && data_req_ready_i) begin
        b[free_tag]      = 1'b1;
        gen_at[free_tag] <= head_gen;
        iss_at[free_tag] <= cycle;
        if (cycle >= warmup) n_iss <= n_iss + 1;
        hd = 1'b0;
      end
      // the next head, if it has been generated by the next cycle; each
      // arrival is counted once, when it becomes the head
      if (!hd && na <= real'(cycle + 1)) begin
        hd = 1'b1;
        hg = longint'($ceil(na));
        head_addr <= draw_addr();
        if (cycle >= warmup) n_gen <= n_gen + 1;
        na = na + exp_draw();
      end
      busy         <= b;
      next_arrival <= na;
      head_drawn   <= hd;
      head_gen     <= hg;
      cycle        <= cycle + 1;
    end
  end

  final $display("MP_TG %0d gen %0d iss %0d done %0d lat_gen %0d lat_iss %0d cyc %0d",
                 hart_id_i, n_gen, n_iss, n_done, sum_gen, sum_iss, cycle - warmup);
endmodule
