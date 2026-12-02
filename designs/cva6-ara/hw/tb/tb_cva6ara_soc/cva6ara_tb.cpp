// Copyright 2021 ETH Zurich and University of Bologna.
// Copyright 2026 Huawei Technologies Switzerland AG.
// Solderpad Hardware License, Version 0.51, see LICENSES/SHL-0.51.txt for details.
// SPDX-License-Identifier: SHL-0.51
//
// Top-level Verilator simulation main for the native cva6ara_soc.
// Adapted from hw/vendor/ara/hardware/tb/verilator/ara_tb.cpp
// (SHL-0.51, author Matheus Cavalcante) — the vendored file is not modified.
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

#include <cstdlib>   // getenv, for the overridable memory scopes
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
  //
  // THE SCOPES ARE OVERRIDABLE, and the defaults are the RTL ones this always
  // had, so an ordinary run is unchanged. A gate-level run needs different ones:
  // memutil resolves these with svGetScopeFromName and then calls DPI functions
  // exported from that scope, and after synthesis `tc_sram` no longer exists --
  // the array is inside the SRAM macro it mapped to. The RTL hierarchy survives
  // into the netlist as the macro's instance name, so the gate path is this one
  // plus the generate block and the macro instance, and it is the same string
  // for the synth and the routed netlist.
  //
  // Environment rather than a -D: getting a hierarchical path wrong is the
  // expected first outcome, and a wrong guess should cost a re-run and not a
  // fifteen-minute recompile. hdl/scripts/rtlsim.sh --leg sets them.
  const char *rom_scope = getenv("CVA6ARA_ROM_SCOPE");
  const char *ram_scope = getenv("CVA6ARA_RAM_SCOPE");
  if (!rom_scope) rom_scope = "TOP.cva6ara_tb_verilator.dut.i_rom.i_tc_sram";
  if (!ram_scope) ram_scope = "TOP.cva6ara_tb_verilator.dut.i_ram.i_tc_sram";

  const uint32_t width_bit = 32 * NR_LANES;
  MemAreaLoc rom_loc = {.base = 0x00010000u, .size = 0x00010000u};
  memutil.RegisterMemoryArea("rom", rom_scope, width_bit, &rom_loc);
  MemAreaLoc ram_loc = {.base = 0x80000000u, .size = 0x00040000u};
  memutil.RegisterMemoryArea("ram", ram_scope, width_bit, &ram_loc);
  simctrl.RegisterExtension(&memutil);

  // RESET FROM THE FIRST EDGE, OR AFTER A DELAY. The simulator releases reset
  // before the loop starts and only asserts it at this cycle, so the design free
  // runs until then. At RTL that is harmless — Verilator powers every register
  // up at zero. A GATE netlist has no such zero: ASAP7 flops present QN, so the
  // design comes up with `exit_o` all ones, and the end-of-test watcher read
  // that as the program finishing on cycle 0 with code 0x7fff_ffff.
  //
  // Real silicon gets its power-on reset asserted BEFORE the clock runs, which
  // is what a delay of 0 models. Overridable rather than simply changed: the
  // RTL leg's 15 198-cycle figure (the `fwsim` stage's, now conform-rtl's) is published,
  // and moving reset five cycles earlier would move it for no reason anyone
  // reading that report asked for.
  const char *reset_delay = getenv("CVA6ARA_RESET_DELAY");
  simctrl.SetInitialResetDelay(reset_delay ? atoi(reset_delay) : 5);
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
