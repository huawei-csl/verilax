// MemPool — shared encodings. Configuration-independent only: every count and
// width is a module parameter (PRM-*), so one source elaborates every
// configuration from the paper's 256 cores down to the single tile the flow
// hardens (D-0006).
package mempool_pkg;

  // Memory operations a request carries to its bank (BANK-AMO-001,
  // BANK-LRSC-001). Plain loads and stores are AmoNone with write=0/1.
  typedef enum logic [3:0] {
    AmoNone = 4'd0,
    AmoSwap = 4'd1,
    AmoAdd  = 4'd2,
    AmoXor  = 4'd3,
    AmoAnd  = 4'd4,
    AmoOr   = 4'd5,
    AmoMin  = 4'd6,
    AmoMax  = 4'd7,
    AmoMinu = 4'd8,
    AmoMaxu = 4'd9,
    AmoLr   = 4'd10,
    AmoSc   = 4'd11
  } amo_e;

  // Direction of a remote port, by the xor that separates the two groups
  // (ICN-DIR-001): east = g^1, north = g^2, northeast = g^3, local = g^0.
  localparam int unsigned DirL  = 0;
  localparam int unsigned DirE  = 1;
  localparam int unsigned DirN  = 2;
  localparam int unsigned DirNE = 3;
  localparam int unsigned NumDirs = 4;

  function automatic int unsigned cl2(input int unsigned n);
    return (n > 1) ? $clog2(n) : 1;
  endfunction

endpackage
