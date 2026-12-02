// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// AXI-attached, simulation-loadable SRAM bank (ROM or RAM).
//
// Mirrors the L2 chain of the reference ara_soc (hw/vendor/ara):
//   axi_atop_filter -> axi_to_mem -> tc_sram
// The tc_sram is the ara-patches flavor with the simutil_memload/simutil_set_mem
// DPI backdoor, so the testbench ELF loader can fill it directly (this is also
// how the ROM gets its contents: bus writes to a READ_ONLY instance are
// silently dropped, the B response still completes).
//
// See docs/architecture/cva6ara-soc-top.md §3.

module cva6ara_axi_sram #(
  // 1 = ROM behavior: drop bus writes (the DPI backdoor still loads it).
  parameter bit          READ_ONLY    = 1'b0,
  // Capacity in bytes; must be a multiple of AxiDataWidth/8 and the base
  // address this instance is mapped at must be SizeBytes-aligned (the word
  // address is a plain slice of the bus address).
  parameter int unsigned SizeBytes    = 0,
  parameter int unsigned AxiAddrWidth = 64,
  parameter int unsigned AxiDataWidth = 64,
  parameter int unsigned AxiIdWidth   = 5,
  parameter int unsigned AxiMaxWriteTxns = 4,
  parameter type         axi_req_t    = logic,
  parameter type         axi_resp_t   = logic,
  // Dependent parameters. DO NOT CHANGE!
  localparam int unsigned NumWords    = SizeBytes / (AxiDataWidth / 8)
) (
  input  logic      clk_i,
  input  logic      rst_ni,
  input  axi_req_t  axi_req_i,
  output axi_resp_t axi_resp_o
);

  `include "common_cells/registers.svh"

  // The memory does not support atomics: filter them out up front.
  axi_req_t  axi_req_wo_atomics;
  axi_resp_t axi_resp_wo_atomics;

  axi_atop_filter #(
    .AxiIdWidth     (AxiIdWidth     ),
    .AxiMaxWriteTxns(AxiMaxWriteTxns),
    .axi_req_t      (axi_req_t      ),
    .axi_resp_t     (axi_resp_t     )
  ) i_atop_filter (
    .clk_i     (clk_i              ),
    .rst_ni    (rst_ni             ),
    .slv_req_i (axi_req_i          ),
    .slv_resp_o(axi_resp_o         ),
    .mst_req_o (axi_req_wo_atomics ),
    .mst_resp_i(axi_resp_wo_atomics)
  );

  logic                        mem_req;
  logic                        mem_we;
  logic [AxiAddrWidth-1:0]     mem_addr;
  logic [AxiDataWidth/8-1:0]   mem_be;
  logic [AxiDataWidth-1:0]     mem_wdata;
  logic [AxiDataWidth-1:0]     mem_rdata;
  logic                        mem_rvalid;
  logic [5:0]                  mem_atop;
  logic                        mem_busy;

  axi_to_mem #(
    .AddrWidth (AxiAddrWidth),
    .DataWidth (AxiDataWidth),
    .IdWidth   (AxiIdWidth  ),
    .NumBanks  (1           ),
    .axi_req_t (axi_req_t   ),
    .axi_resp_t(axi_resp_t  )
  ) i_axi_to_mem (
    .clk_i       (clk_i              ),
    .rst_ni      (rst_ni             ),
    .axi_req_i   (axi_req_wo_atomics ),
    .axi_resp_o  (axi_resp_wo_atomics),
    .mem_req_o   (mem_req            ),
    .mem_gnt_i   (mem_req            ), // memory is always available
    .mem_we_o    (mem_we             ),
    .mem_addr_o  (mem_addr           ),
    .mem_strb_o  (mem_be             ),
    .mem_wdata_o (mem_wdata          ),
    .mem_rdata_i (mem_rdata          ),
    .mem_rvalid_i(mem_rvalid         ),
    .mem_atop_o  (mem_atop           ),
    .busy_o      (mem_busy           )
  );

  // Word-address slice; valid because the mapped base is SizeBytes-aligned.
  localparam int unsigned WordOffsetW = $clog2(AxiDataWidth / 8);
  localparam int unsigned WordAddrW   = $clog2(NumWords);

  tc_sram #(
    .NumWords (NumWords    ),
    .NumPorts (1           ),
    .DataWidth(AxiDataWidth),
    .SimInit  ("random"    )
  ) i_tc_sram (
    .clk_i  (clk_i                                          ),
    .rst_ni (rst_ni                                         ),
    .req_i  (mem_req                                        ),
    .we_i   (mem_we && !READ_ONLY                           ),
    .addr_i (mem_addr[WordAddrW-1+WordOffsetW : WordOffsetW]),
    .wdata_i(mem_wdata                                      ),
    .be_i   (mem_be                                         ),
    .rdata_o(mem_rdata                                      )
  );

  // One-cycle read latency, as in ara_soc.
  `FF(mem_rvalid, mem_req, 1'b0)

  // Tie off / consume unused signals (atomics filtered, upper address bits
  // decoded away by the crossbar).
  logic unused_signals;
  assign unused_signals = &{1'b1, mem_busy, mem_atop,
                            mem_addr[AxiAddrWidth-1 : WordAddrW+WordOffsetW]};

endmodule : cva6ara_axi_sram
