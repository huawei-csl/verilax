// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSE for details.
// SPDX-License-Identifier: SHL-0.51
//
// Top-level Verilator simulation main for the native cva6ara_soc.
// Adapted from hw/vendor/ara/hardware/tb/verilator/ara_tb.cpp
// (Copyright 2021 ETH Zurich and University of Bologna, SHL-0.51,
// author Matheus Cavalcante) — the vendored file is not modified.
//
// Differences from the Ara original:
//  - two backdoor-loadable memories (ROM + RAM) instead of one DRAM. Load
//    firmware with `-E <elf>`: dpi_memutil maps each PT_LOAD segment by LMA
//    onto whichever region contains it, so a single ELF fills .text/.rodata
//    and the .data LMA copy-source (ROM) plus anything resident in RAM.
//    (`-l ram,<elf>,elf` would flatten the whole ELF into one region — wrong
//    for this split map.)
//
// Build with -DTOPLEVEL_NAME=cva6ara_tb_verilator -DNR_LANES=<n>
// (see hw/sim/Makefile, cva6ara targets).

#include <iostream>

#include "verilated_toplevel.h"
#include "verilator_memutil.h"
#include "verilator_sim_ctrl.h"

int main(int argc, char **argv) {
  // Create an instance of the DUT
  cva6ara_tb_verilator *tb = new cva6ara_tb_verilator;

  // Initialize lowRISC's verilator utilities
  VerilatorMemUtil memutil;
  VerilatorSimCtrl &simctrl = VerilatorSimCtrl::GetInstance();
  simctrl.SetTop(tb, &tb->clk_i, &tb->rst_ni,
                 VerilatorSimCtrlFlags::ResetPolarityNegative);

  // Register the backdoor-loadable memories. Bases/sizes mirror
  // cva6ara_soc_pkg (ROM 0x0001_0000 + 64 KiB, RAM 0x8000_0000 + 256 KiB);
  // the word width is the SoC's wide AXI data width, 32*NrLanes bits.
  const uint32_t width_bit = 32 * NR_LANES;
  MemAreaLoc rom_loc = {.base = 0x00010000u, .size = 0x00010000u};
  memutil.RegisterMemoryArea(
      "rom", "TOP.cva6ara_tb_verilator.dut.i_rom.i_tc_sram", width_bit,
      &rom_loc);
  MemAreaLoc ram_loc = {.base = 0x80000000u, .size = 0x00040000u};
  memutil.RegisterMemoryArea(
      "ram", "TOP.cva6ara_tb_verilator.dut.i_ram.i_tc_sram", width_bit,
      &ram_loc);
  simctrl.RegisterExtension(&memutil);

  simctrl.SetInitialResetDelay(5);
  simctrl.SetResetDuration(5);

  bool exit_app = false;
  int ret_code = simctrl.ParseCommandArgs(argc, argv, exit_app);
  if (exit_app) {
    return ret_code;
  }

  std::cout << "Simulation of cva6ara_soc" << std::endl
            << "========================" << std::endl
            << std::endl;

  simctrl.RunSimulation();

  return tb->dut().exit_o >> 1;
}
