// Verilator driver for the rv32i core — the two combinational memories of
// MEM-IPORT-001 / MEM-DPORT-001 around the generated (or mapped, or routed)
// `rv32i_core`, and nothing else.
//
// stdin, one or more jobs:
//
//     JOB <nsched> <max_after> <nbytes>
//     <rst_n> x nsched                 (whitespace separated, 0 or 1)
//     <addr_hex> <byte_hex> x nbytes   (the memory image; unwritten bytes read 0)
//
// For each job the harness drives the `nsched` scheduled cycles, then keeps
// `rst_n` high for at most `max_after` more cycles, stopping after the first
// cycle in which `halt_o` is high (VER-STREAM-001: a halted stream ends there).
//
// stdout, one line per cycle, every output port of ARCH-PORT-001 in hex as the
// core presents it DURING the cycle (before the edge that ends it):
//
//     C <rst_n> <imem_addr> <dmem_req> <dmem_we> <dmem_addr> <dmem_be> <dmem_wdata> <halt> <fault>
//
// and `E` after each job. Memory is one byte array for both ports, so a store
// is visible to the next fetch of its address (MEM-ORG-001 permits a shared
// backing store); stores are applied at the edge that ends their cycle, with
// exactly the lanes `dmem_be_o` selects (MEM-DPORT-001).
//
// Reset: the pinned pyCircuit emits an active-high `rst` (ndf/open/Q-009.md);
// the job speaks ARCH-PORT-001's `rst_ni` and the harness inverts it here, in
// one place.
//
// RTLSIM_VCD=<path> in the environment also writes the common per-cycle dump
// `hdl/scripts/port_coverage.py` reads (TODO #131d): the top-level ports, one VCD
// timestamp per cycle, sampled where the `C` line is. Every model
// `hdl/scripts/rtlsim.py` builds carries `--trace`; unset, nothing is written.

#include "Vrv32i_core.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdlib>

#include <cstdint>
#include <cstdio>
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>

static std::unordered_map<uint32_t, uint8_t> mem;

static uint32_t rd32(uint32_t a) {
    uint32_t v = 0;
    for (int i = 0; i < 4; ++i) {
        auto it = mem.find(a + i);
        v |= uint32_t(it == mem.end() ? 0 : it->second) << (8 * i);
    }
    return v;
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    auto* top = new Vrv32i_core;
    top->clk = 0;
    top->rst = 1;
    top->imem_rdata_i = 0;
    top->dmem_rdata_i = 0;
    top->eval();
#if VM_TRACE
    VerilatedVcdC* tfp = nullptr;
    uint64_t stamp = 0;
    if (const char* vcd = std::getenv("RTLSIM_VCD"); vcd && *vcd) {
        Verilated::traceEverOn(true);
        tfp = new VerilatedVcdC;
        top->trace(tfp, 1);
        tfp->open(vcd);
    }
#endif

    std::string tag;
    while (std::cin >> tag) {
        if (tag != "JOB") {
            std::fprintf(stderr, "expected JOB, got %s\n", tag.c_str());
            return 2;
        }
        long nsched, max_after, nbytes;
        std::cin >> nsched >> max_after >> nbytes;
        std::vector<int> sched(nsched);
        for (auto& r : sched) std::cin >> r;
        mem.clear();
        for (long i = 0; i < nbytes; ++i) {
            uint32_t a, b;
            std::cin >> std::hex >> a >> b >> std::dec;
            mem[a] = uint8_t(b);
        }

        long total = nsched + max_after;
        for (long t = 0; t < total; ++t) {
            int rst_n = t < nsched ? sched[t] : 1;
            top->rst = rst_n ? 0 : 1;
            top->clk = 0;
            top->eval();
            // MEM-TIME-001: each memory answers combinationally in the cycle.
            top->imem_rdata_i = rd32(top->imem_addr_o);
            top->eval();
            top->dmem_rdata_i = rd32(top->dmem_addr_o);
            top->eval();

            uint32_t ia = top->imem_addr_o, da = top->dmem_addr_o, wd = top->dmem_wdata_o;
            unsigned req = top->dmem_req_o, we = top->dmem_we_o, be = top->dmem_be_o;
            unsigned halt = top->halt_o, fault = top->fault_o;
            std::printf("C %d %x %x %x %x %x %x %x %x\n", rst_n, ia, req, we, da, be, wd,
                        halt, fault);
#if VM_TRACE
            if (tfp) tfp->dump(stamp++);
#endif

            if (req && we) {
                for (int i = 0; i < 4; ++i)
                    if (be >> i & 1) mem[da + i] = uint8_t(wd >> (8 * i));
            }
            top->clk = 1;
            top->eval();
            top->clk = 0;
            top->eval();
            if (t >= nsched && halt) break;
        }
        std::printf("E\n");
        std::fflush(stdout);
    }
    top->final();
#if VM_TRACE
    if (tfp) { tfp->close(); delete tfp; }
#endif
    delete top;
    return 0;
}
