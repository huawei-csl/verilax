// Verilator driver for ORFS's `aes_cipher_top` — the reference RTL read in place
// from the ORFS submodule, or a netlist ORFS made of it. It drives what it is
// told, one clock cycle per line, and prints what the core presents; every
// judgement is made in Python (orfs_driver.py, against designs/aes/tests'
// golden model).
//
// stdin, one or more programs:
//
//     P <ncycles>
//     <rst> <ld> <key_hex> <text_in_hex>        x ncycles
//
// `rst` is the port's own level: the core's reset is ACTIVE LOW (`if(!rst)`).
//
// stdout, per cycle, the outputs as the core presents them during the cycle,
// after this cycle's inputs are applied and before the edge that ends it:
//
//     <done> <text_out_hex>
//
// and `E` after each program.
//
// RTLSIM_VCD=<path> also writes a VCD; with RTLSIM_HALF_TICKS=<n> the clock is
// written in real time, n VCD ticks per half period, both phases dumped — the
// form hdl/scripts/power.sh needs (THE TIME BASE there). The same contract as
// designs/aes/tests/sim/aes_sim.cpp, whose shape this copies.

#include "Vaes_cipher_top.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>

// A 128-bit port is four 32-bit words, word 0 the least significant.
static void set128(VlWide<4>& w, const std::string& hex) {
    char buf[33];
    std::snprintf(buf, sizeof buf, "%032s", hex.c_str());
    for (int i = 0; i < 32; ++i) if (buf[i] == ' ') buf[i] = '0';
    for (int k = 0; k < 4; ++k) {
        char word[9];
        std::memcpy(word, buf + 8 * (3 - k), 8);
        word[8] = 0;
        w[k] = static_cast<uint32_t>(std::strtoul(word, nullptr, 16));
    }
}

static void put128(const VlWide<4>& w, char* out) {
    std::snprintf(out, 33, "%08x%08x%08x%08x", w[3], w[2], w[1], w[0]);
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    auto* top = new Vaes_cipher_top;
    top->clk = 0;
    top->rst = 0;
    top->ld = 0;
    top->eval();
#if VM_TRACE
    VerilatedVcdC* tfp = nullptr;
    uint64_t stamp = 0;
    uint64_t half = 0;
    if (const char* vcd = std::getenv("RTLSIM_VCD"); vcd && *vcd) {
        if (const char* h = std::getenv("RTLSIM_HALF_TICKS"); h && *h)
            half = std::strtoull(h, nullptr, 10);
        Verilated::traceEverOn(true);
        tfp = new VerilatedVcdC;
        top->trace(tfp, 99);
        tfp->open(vcd);
    }
#endif

    std::string tag;
    char ct[33];
    while (std::cin >> tag) {
        if (tag != "P") {
            std::fprintf(stderr, "expected P, got %s\n", tag.c_str());
            return 2;
        }
        long n;
        std::cin >> n;
        for (long t = 0; t < n; ++t) {
            int rst, ld;
            std::string key, pt;
            if (!(std::cin >> rst >> ld >> key >> pt)) {
                std::fprintf(stderr, "short program at cycle %ld\n", t);
                return 2;
            }
            top->rst = rst;
            top->ld = ld;
            set128(top->key, key);
            set128(top->text_in, pt);
            top->clk = 0;
            top->eval();
            put128(top->text_out, ct);
            std::printf("%d %s\n", int(top->done), ct);
#if VM_TRACE
            if (tfp) { tfp->dump(stamp); stamp += half ? half : 1; }
#endif
            top->clk = 1;
            top->eval();
#if VM_TRACE
            if (tfp && half) { tfp->dump(stamp); stamp += half; }
#endif
        }
        std::printf("E\n");
        std::fflush(stdout);
    }
    top->clk = 0;
    top->eval();
#if VM_TRACE
    if (tfp) { tfp->dump(stamp); tfp->close(); delete tfp; }
#endif
    top->final();
    delete top;
    return 0;
}
