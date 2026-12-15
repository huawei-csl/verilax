// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// CVA6-Ara SoC top: CVA6 + Ara complex, ROM, RAM, UART and CSR on a single
// AXI crossbar. Implements the generated contract in
// hw/rtl/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv; reference design is the
// vendored ara_soc (hw/vendor/ara). See docs/architecture/cva6ara-soc-top.md.
//
// Memory map (from cva6ara_soc_pkg, never literal):
//   ROM  0x0001_0000 + 64 KiB   (reset vector; bus writes dropped)
//   CSR  0x4000_0000 + 4 KiB    (incl. EXIT end-of-computation register)
//   UART 0x4000_1000 + 4 KiB
//   RAM  0x8000_0000 + 256 KiB
//
// Lint (reproduce; see hw/rtl/soc/lint.f for the file list and the full
// command). From the repo root:
//   $ make -C hw/sim flist   # bender flist for the vendored Ara/CVA6 RTL
//   $ verilator --lint-only -f hw/rtl/soc/lint.f -f hw/sim/build/flist.f \
//       -f hw/rtl/soc/cva6ara_rtl.f \
//       <hw/sim waiver -Wno set> --top-module cva6ara_soc
// File-list order matters; see the lint.f header for why.

module cva6ara_soc import axi_pkg::*; import ara_pkg::*; #(
    // RVV Parameters
    parameter  int           unsigned NrLanes      = 2,    // Number of parallel vector lanes
    parameter  int           unsigned VLEN         = 2048, // VLEN [bit]
    parameter  int           unsigned OSSupport    = 1,    // Support for OS
    // Support for floating-point data types
    parameter  fpu_support_e          FPUSupport   = FPUSupportHalfSingleDouble,
    // External support for vfrec7, vfrsqrt7
    parameter  fpext_support_e        FPExtSupport = FPExtSupportEnable,
    // Support for fixed-point data types
    parameter  fixpt_support_e        FixPtSupport = FixedPointEnable,
    // Support for segment memory operations
    parameter  seg_support_e          SegSupport   = SegSupportEnable,
    // AXI Interface
    parameter  int           unsigned AxiDataWidth = 32*NrLanes, // "wide" = Ara port & xbar width
    parameter  int           unsigned AxiAddrWidth = 64,
    parameter  int           unsigned AxiUserWidth = 1,
    parameter  int           unsigned AxiIdWidth   = 5,
    // Dependent parameters. DO NOT CHANGE!
    localparam type                   axi_data_t   = logic [AxiDataWidth-1:0],
    localparam type                   axi_strb_t   = logic [AxiDataWidth/8-1:0],
    localparam type                   axi_addr_t   = logic [AxiAddrWidth-1:0],
    localparam type                   axi_user_t   = logic [AxiUserWidth-1:0],
    localparam type                   axi_id_t     = logic [AxiIdWidth-1:0]
  ) (
    input  logic        clk_i,
    input  logic        rst_ni,
    // End of computation: bit 0 = valid, bits 63:1 = exit code.
    output logic [63:0] exit_o,
    // UART byte streams (no serial line: the testbench is the transceiver).
    output logic  [7:0] uart_tx_byte_o,
    output logic        uart_tx_valid_o,
    input  logic        uart_tx_ready_i,
    input  logic  [7:0] uart_rx_byte_i,
    input  logic        uart_rx_valid_i
  );

  `include "axi/typedef.svh"
  `include "ara/intf_typedef.svh"

  //////////////////////
  //  Memory Regions  //
  //////////////////////

  localparam int unsigned NrAXIMasters = 1; // Actually masters, but slaves on the crossbar

  typedef enum int unsigned {
    ROM  = 0,
    RAM  = 1,
    CSR  = 2,
    UART = 3
  } axi_slaves_e;
  localparam int unsigned NrAXISlaves = UART + 1;

  ///////////
  //  AXI  //
  ///////////

  // Ariane's AXI port data width
  localparam int unsigned AxiNarrowDataWidth = 64;
  localparam int unsigned AxiNarrowStrbWidth = AxiNarrowDataWidth / 8;
  // Ara's AXI port data width
  localparam int unsigned AxiWideDataWidth   = AxiDataWidth;

  localparam int unsigned AxiSocIdWidth  = AxiIdWidth - $clog2(NrAXIMasters);
  localparam int unsigned AxiCoreIdWidth = AxiSocIdWidth - 1;

  // Internal types
  typedef logic [AxiNarrowDataWidth-1:0] axi_narrow_data_t;
  typedef logic [AxiNarrowStrbWidth-1:0] axi_narrow_strb_t;
  typedef logic [AxiSocIdWidth-1:0]      axi_soc_id_t;
  typedef logic [AxiCoreIdWidth-1:0]     axi_core_id_t;

  // AXI Typedefs
  `AXI_TYPEDEF_ALL(system, axi_addr_t, axi_id_t, axi_data_t, axi_strb_t, axi_user_t)
  `AXI_TYPEDEF_ALL(ara_axi, axi_addr_t, axi_core_id_t, axi_data_t, axi_strb_t, axi_user_t)
  `AXI_TYPEDEF_ALL(ariane_axi, axi_addr_t, axi_core_id_t, axi_narrow_data_t, axi_narrow_strb_t,
    axi_user_t)
  `AXI_TYPEDEF_ALL(soc_wide, axi_addr_t, axi_soc_id_t, axi_data_t, axi_strb_t, axi_user_t)

  // Buses
  system_req_t  system_axi_req;
  system_resp_t system_axi_resp;

  soc_wide_req_t  [NrAXISlaves-1:0] periph_wide_axi_req;
  soc_wide_resp_t [NrAXISlaves-1:0] periph_wide_axi_resp;

  ////////////////
  //  Crossbar  //
  ////////////////

  localparam axi_pkg::xbar_cfg_t XBarCfg = '{
    NoSlvPorts        : NrAXIMasters,
    NoMstPorts        : NrAXISlaves,
    MaxMstTrans       : 4,
    MaxSlvTrans       : 4,
    FallThrough       : 1'b0,
    LatencyMode       : axi_pkg::CUT_MST_PORTS,
    PipelineStages    : 0,
    AxiIdWidthSlvPorts: AxiSocIdWidth,
    AxiIdUsedSlvPorts : AxiSocIdWidth,
    UniqueIds         : 1'b0,
    AxiAddrWidth      : AxiAddrWidth,
    AxiDataWidth      : AxiWideDataWidth,
    NoAddrRules       : NrAXISlaves,
    default           : '0
  };

  // Routing rules from the generated memory map; end address is exclusive.
  axi_pkg::xbar_rule_64_t [NrAXISlaves-1:0] routing_rules;
  assign routing_rules = '{
    '{idx: UART,
      start_addr: 64'(cva6ara_soc_pkg::UART_BASE),
      end_addr:   64'(cva6ara_soc_pkg::UART_BASE) + 64'(cva6ara_soc_pkg::UART_SIZE)},
    '{idx: CSR,
      start_addr: 64'(cva6ara_soc_pkg::CSR_BASE),
      end_addr:   64'(cva6ara_soc_pkg::CSR_BASE) + 64'(cva6ara_soc_pkg::CSR_SIZE)},
    '{idx: RAM,
      start_addr: 64'(cva6ara_soc_pkg::RAM_BASE),
      end_addr:   64'(cva6ara_soc_pkg::RAM_BASE) + 64'(cva6ara_soc_pkg::RAM_SIZE)},
    '{idx: ROM,
      start_addr: 64'(cva6ara_soc_pkg::ROM_BASE),
      end_addr:   64'(cva6ara_soc_pkg::ROM_BASE) + 64'(cva6ara_soc_pkg::ROM_SIZE)}
  };

  axi_xbar #(
    .Cfg          (XBarCfg                ),
    .slv_aw_chan_t(system_aw_chan_t       ),
    .mst_aw_chan_t(soc_wide_aw_chan_t     ),
    .w_chan_t     (system_w_chan_t        ),
    .slv_b_chan_t (system_b_chan_t        ),
    .mst_b_chan_t (soc_wide_b_chan_t      ),
    .slv_ar_chan_t(system_ar_chan_t       ),
    .mst_ar_chan_t(soc_wide_ar_chan_t     ),
    .slv_r_chan_t (system_r_chan_t        ),
    .mst_r_chan_t (soc_wide_r_chan_t      ),
    .slv_req_t    (system_req_t           ),
    .slv_resp_t   (system_resp_t          ),
    .mst_req_t    (soc_wide_req_t         ),
    .mst_resp_t   (soc_wide_resp_t        ),
    .rule_t       (axi_pkg::xbar_rule_64_t)
  ) i_soc_xbar (
    .clk_i                (clk_i               ),
    .rst_ni               (rst_ni              ),
    .test_i               (1'b0                ),
    .slv_ports_req_i      (system_axi_req      ),
    .slv_ports_resp_o     (system_axi_resp     ),
    .mst_ports_req_o      (periph_wide_axi_req ),
    .mst_ports_resp_i     (periph_wide_axi_resp),
    .addr_map_i           (routing_rules       ),
    .en_default_mst_port_i('0                  ), // out-of-map access -> DECERR
    .default_mst_port_i   ('0                  )
  );

  /////////////////////
  //  ROM and RAM    //
  /////////////////////

  cva6ara_axi_sram #(
    .READ_ONLY   (1'b1                                  ),
    .SizeBytes   (32'(cva6ara_soc_pkg::ROM_SIZE)         ),
    .AxiAddrWidth(AxiAddrWidth                          ),
    .AxiDataWidth(AxiWideDataWidth                      ),
    .AxiIdWidth  (AxiSocIdWidth                         ),
    .axi_req_t   (soc_wide_req_t                        ),
    .axi_resp_t  (soc_wide_resp_t                       )
  ) i_rom (
    .clk_i     (clk_i                    ),
    .rst_ni    (rst_ni                   ),
    .axi_req_i (periph_wide_axi_req[ROM] ),
    .axi_resp_o(periph_wide_axi_resp[ROM])
  );

  cva6ara_axi_sram #(
    .READ_ONLY   (1'b0                                  ),
    .SizeBytes   (32'(cva6ara_soc_pkg::RAM_SIZE)         ),
    .AxiAddrWidth(AxiAddrWidth                          ),
    .AxiDataWidth(AxiWideDataWidth                      ),
    .AxiIdWidth  (AxiSocIdWidth                         ),
    .axi_req_t   (soc_wide_req_t                        ),
    .axi_resp_t  (soc_wide_resp_t                       )
  ) i_ram (
    .clk_i     (clk_i                    ),
    .rst_ni    (rst_ni                   ),
    .axi_req_i (periph_wide_axi_req[RAM] ),
    .axi_resp_o(periph_wide_axi_resp[RAM])
  );

  ///////////
  //  CSR  //
  ///////////

  tlul_pkg::tl_h2d_t csr_tl_h2d;
  tlul_pkg::tl_d2h_t csr_tl_d2h;

  cva6ara_axi_to_tlul #(
    .AxiAddrWidth       (AxiAddrWidth      ),
    .AxiSlvPortDataWidth(AxiWideDataWidth  ),
    .AxiIdWidth         (AxiSocIdWidth     ),
    .AxiUserWidth       (AxiUserWidth      ),
    .axi_req_t          (soc_wide_req_t    ),
    .axi_resp_t         (soc_wide_resp_t   ),
    .axi_ar_chan_t      (soc_wide_ar_chan_t),
    .axi_r_chan_t       (soc_wide_r_chan_t ),
    .axi_aw_chan_t      (soc_wide_aw_chan_t),
    .axi_w_chan_t       (soc_wide_w_chan_t ),
    .axi_b_chan_t       (soc_wide_b_chan_t )
  ) i_csr_bridge (
    .clk_i     (clk_i                    ),
    .rst_ni    (rst_ni                   ),
    .axi_req_i (periph_wide_axi_req[CSR] ),
    .axi_resp_o(periph_wide_axi_resp[CSR]),
    .tl_o      (csr_tl_h2d               ),
    .tl_i      (csr_tl_d2h               )
  );

  (* vlx_anchor *) logic exit_valid;  // an EC cut-point; read back by scripts/lint.py
  logic [31:0] exit_code;

  cva6ara_csr i_csr (
    .clk_i       (clk_i     ),
    .rst_ni      (rst_ni    ),
    .tl_i        (csr_tl_h2d),
    .tl_o        (csr_tl_d2h),
    .exit_valid_o(exit_valid),
    .exit_code_o (exit_code )
  );

  // EOC, ara_soc convention: the testbench does `if (exit_o[0]) $finish(exit_o >> 1)`.
  assign exit_o = {31'b0, exit_code, exit_valid};

  ////////////
  //  UART  //
  ////////////

  tlul_pkg::tl_h2d_t uart_tl_h2d;
  tlul_pkg::tl_d2h_t uart_tl_d2h;

  cva6ara_axi_to_tlul #(
    .AxiAddrWidth       (AxiAddrWidth      ),
    .AxiSlvPortDataWidth(AxiWideDataWidth  ),
    .AxiIdWidth         (AxiSocIdWidth     ),
    .AxiUserWidth       (AxiUserWidth      ),
    .axi_req_t          (soc_wide_req_t    ),
    .axi_resp_t         (soc_wide_resp_t   ),
    .axi_ar_chan_t      (soc_wide_ar_chan_t),
    .axi_r_chan_t       (soc_wide_r_chan_t ),
    .axi_aw_chan_t      (soc_wide_aw_chan_t),
    .axi_w_chan_t       (soc_wide_w_chan_t ),
    .axi_b_chan_t       (soc_wide_b_chan_t )
  ) i_uart_bridge (
    .clk_i     (clk_i                     ),
    .rst_ni    (rst_ni                    ),
    .axi_req_i (periph_wide_axi_req[UART] ),
    .axi_resp_o(periph_wide_axi_resp[UART]),
    .tl_o      (uart_tl_h2d               ),
    .tl_i      (uart_tl_d2h               )
  );

  logic intr_tx_watermark, intr_rx_watermark;

  cva6ara_uart i_uart (
    .clk_i              (clk_i            ),
    .rst_ni             (rst_ni           ),
    .tl_i               (uart_tl_h2d      ),
    .tl_o               (uart_tl_d2h      ),
    .tx_byte_o          (uart_tx_byte_o   ),
    .tx_valid_o         (uart_tx_valid_o  ),
    .tx_ready_i         (uart_tx_ready_i  ),
    .rx_byte_i          (uart_rx_byte_i   ),
    .rx_valid_i         (uart_rx_valid_i  ),
    .intr_tx_watermark_o(intr_tx_watermark),
    .intr_rx_watermark_o(intr_rx_watermark)
  );

  // Flat IRQ vector per cva6ara_soc_pkg; no PLIC — OR into CVA6's M-mode
  // external interrupt, S-mode tied off. Firmware disambiguates via
  // UART_INTR_STATE when it starts using interrupts.
  logic [cva6ara_soc_pkg::NUM_IRQS-1:0] irq;
  assign irq[cva6ara_soc_pkg::IRQ_UART_TX_WATERMARK] = intr_tx_watermark;
  assign irq[cva6ara_soc_pkg::IRQ_UART_RX_WATERMARK] = intr_rx_watermark;

  //////////////
  //  System  //
  //////////////

  // Modify configuration parameters (copy of ara_soc's gen_usr_cva6_config
  // with the cva6ara memory map).
  function automatic config_pkg::cva6_user_cfg_t gen_usr_cva6_config(
      config_pkg::cva6_user_cfg_t cfg);
    cfg.AxiAddrWidth          = AxiAddrWidth;
    cfg.AxiDataWidth          = AxiNarrowDataWidth;
    cfg.AxiIdWidth            = AxiIdWidth;
    cfg.AxiUserWidth          = AxiUserWidth;
    cfg.XF16                  = FPUSupport[3];
    cfg.RVF                   = FPUSupport[4];
    cfg.RVD                   = FPUSupport[5];
    cfg.XF16ALT               = FPUSupport[2];
    cfg.XF8                   = FPUSupport[1];
//  cfg.XF8ALT                = FPUSupport[0]; // Not supported by OpenHW Group's CVFPU
    cfg.NrPMPEntries          = 0;
    // MMIO: keep speculative/atomic traffic off the peripherals
    cfg.NrNonIdempotentRules     = 2;
    cfg.NonIdempotentAddrBase    = '0;
    cfg.NonIdempotentAddrBase[0] = 64'(cva6ara_soc_pkg::CSR_BASE);
    cfg.NonIdempotentAddrBase[1] = 64'(cva6ara_soc_pkg::UART_BASE);
    cfg.NonIdempotentLength      = '0;
    cfg.NonIdempotentLength[0]   = 64'(cva6ara_soc_pkg::CSR_SIZE);
    cfg.NonIdempotentLength[1]   = 64'(cva6ara_soc_pkg::UART_SIZE);
    // Executable regions: RAM and boot ROM (no debug module exists)
    cfg.NrExecuteRegionRules     = 2;
    cfg.ExecuteRegionAddrBase    = '0;
    cfg.ExecuteRegionAddrBase[0] = 64'(cva6ara_soc_pkg::ROM_BASE);
    cfg.ExecuteRegionAddrBase[1] = 64'(cva6ara_soc_pkg::RAM_BASE);
    cfg.ExecuteRegionLength      = '0;
    cfg.ExecuteRegionLength[0]   = 64'(cva6ara_soc_pkg::ROM_SIZE);
    cfg.ExecuteRegionLength[1]   = 64'(cva6ara_soc_pkg::RAM_SIZE);
    // Cached regions: boot ROM and RAM. ROM is added so ROM-resident code
    // (hello_world, future firmware) is fetched through the I$ instead of
    // uncached — otherwise every ROM instruction fetch bypasses the cache
    // (a 5.6x CoreMark slowdown, see #H47/#H57 and docs/benchmarks).
    cfg.NrCachedRegionRules      = 2;
    cfg.CachedRegionAddrBase     = '0;
    cfg.CachedRegionAddrBase[0]  = 64'(cva6ara_soc_pkg::ROM_BASE);
    cfg.CachedRegionAddrBase[1]  = 64'(cva6ara_soc_pkg::RAM_BASE);
    cfg.CachedRegionLength       = '0;
    cfg.CachedRegionLength[0]    = 64'(cva6ara_soc_pkg::ROM_SIZE);
    cfg.CachedRegionLength[1]    = 64'(cva6ara_soc_pkg::RAM_SIZE);
    // Return modified config
    return cfg;
  endfunction

  // Generate the user defined package, starting from the template one for RVV
  localparam config_pkg::cva6_user_cfg_t CVA6AraConfig_user =
    gen_usr_cva6_config(cva6_config_pkg::cva6_cfg);
  // Build the package
  localparam config_pkg::cva6_cfg_t CVA6AraConfig =
    build_config_pkg::build_config(CVA6AraConfig_user);

  // Define the exception type
  `CVA6_TYPEDEF_EXCEPTION(exception_t, CVA6AraConfig);

  // Standard interface
  `CVA6_INTF_TYPEDEF_ACC_REQ(accelerator_req_t, CVA6AraConfig, fpnew_pkg::roundmode_e);
  `CVA6_INTF_TYPEDEF_ACC_RESP(accelerator_resp_t, CVA6AraConfig, exception_t);
  // MMU interface
  `CVA6_INTF_TYPEDEF_MMU_REQ(acc_mmu_req_t, CVA6AraConfig);
  `CVA6_INTF_TYPEDEF_MMU_RESP(acc_mmu_resp_t, CVA6AraConfig, exception_t);
  // Accelerator - CVA6's top-level interface
  `CVA6_INTF_TYPEDEF_CVA6_TO_ACC(cva6_to_acc_t, accelerator_req_t, acc_mmu_resp_t);
  `CVA6_INTF_TYPEDEF_ACC_TO_CVA6(acc_to_cva6_t, accelerator_resp_t, acc_mmu_req_t);

  cva6ara_system #(
    .NrLanes           (NrLanes              ),
    .VLEN              (VLEN                 ),
    .OSSupport         (OSSupport            ),
    .FPUSupport        (FPUSupport           ),
    .FPExtSupport      (FPExtSupport         ),
    .FixPtSupport      (FixPtSupport         ),
    .SegSupport        (SegSupport           ),
    .CVA6Cfg           (CVA6AraConfig        ),
    .exception_t       (exception_t          ),
    .accelerator_req_t (accelerator_req_t    ),
    .accelerator_resp_t(accelerator_resp_t   ),
    .acc_mmu_req_t     (acc_mmu_req_t        ),
    .acc_mmu_resp_t    (acc_mmu_resp_t       ),
    .cva6_to_acc_t     (cva6_to_acc_t        ),
    .acc_to_cva6_t     (acc_to_cva6_t        ),
    .AxiAddrWidth      (AxiAddrWidth         ),
    .AxiIdWidth        (AxiCoreIdWidth       ),
    .AxiNarrowDataWidth(AxiNarrowDataWidth   ),
    .AxiWideDataWidth  (AxiWideDataWidth     ),
    .ara_axi_ar_t      (ara_axi_ar_chan_t    ),
    .ara_axi_aw_t      (ara_axi_aw_chan_t    ),
    .ara_axi_b_t       (ara_axi_b_chan_t     ),
    .ara_axi_r_t       (ara_axi_r_chan_t     ),
    .ara_axi_w_t       (ara_axi_w_chan_t     ),
    .ara_axi_req_t     (ara_axi_req_t        ),
    .ara_axi_resp_t    (ara_axi_resp_t       ),
    .ariane_axi_ar_t   (ariane_axi_ar_chan_t ),
    .ariane_axi_aw_t   (ariane_axi_aw_chan_t ),
    .ariane_axi_b_t    (ariane_axi_b_chan_t  ),
    .ariane_axi_r_t    (ariane_axi_r_chan_t  ),
    .ariane_axi_w_t    (ariane_axi_w_chan_t  ),
    .ariane_axi_req_t  (ariane_axi_req_t     ),
    .ariane_axi_resp_t (ariane_axi_resp_t    ),
    .system_axi_ar_t   (system_ar_chan_t     ),
    .system_axi_aw_t   (system_aw_chan_t     ),
    .system_axi_b_t    (system_b_chan_t      ),
    .system_axi_r_t    (system_r_chan_t      ),
    .system_axi_w_t    (system_w_chan_t      ),
    .system_axi_req_t  (system_req_t         ),
    .system_axi_resp_t (system_resp_t        )
  ) i_system (
    .clk_i      (clk_i                                ),
    .rst_ni     (rst_ni                               ),
    .boot_addr_i(64'(cva6ara_soc_pkg::RESET_VECTOR)    ),
    .hart_id_i  ('0                                   ),
    .irq_i      ({1'b0, |irq}                         ), // {S-mode, M-mode}
    .axi_req_o  (system_axi_req                       ),
    .axi_resp_i (system_axi_resp                      )
  );

  //////////////////
  //  Assertions  //
  //////////////////

  if (NrLanes == 0)
    $error("[cva6ara_soc] Ara needs to have at least one lane.");

  if (AxiDataWidth == 0)
    $error("[cva6ara_soc] The AXI data width must be greater than zero.");

  if (RVVD(FPUSupport) && !CVA6AraConfig.RVD)
    $error("[cva6ara_soc] Cannot support double-precision FP on Ara if CVA6 does not.");

  if (RVVF(FPUSupport) && !CVA6AraConfig.RVF)
    $error("[cva6ara_soc] Cannot support single-precision FP on Ara if CVA6 does not.");

  if (RVVH(FPUSupport) && !CVA6AraConfig.XF16)
    $error("[cva6ara_soc] Cannot support half-precision FP on Ara if CVA6 does not.");

endmodule : cva6ara_soc
