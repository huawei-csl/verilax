// Verilator driver for the AES-128 block — the generated (or mapped, or routed)
// `aes128_top` and nothing else. It drives what it is told, one clock cycle per
// line, and prints what the block presents; every judgement is made in Python
// (designs/aes/tests/aes_sim.py, against aes_cycle.py and the golden model).
//
// stdin, one or more programs:
//
//     P <ncycles>
//     <rst> <in_valid> <out_ready> <key_hex> <pt_hex>     x ncycles
//
// stdout, per cycle, the outputs as the block presents them DURING the cycle,
// after this cycle's inputs are applied and before the edge that ends it —
// `in_ready` depends on `out_ready` combinationally (IO-IN-001), so it is read
// only once `out_ready` is on the port:
//
//     <in_ready> <out_valid> <ct_hex>
//
// and `E` after each program. A program's first cycle is its reset; outputs in
// that cycle are printed like any other and are the caller's to ignore (a gate
// netlist's flip-flops start unknown, and nothing is defined before the first
// edge).
//
// RTLSIM_VCD=<path> also writes a VCD of the model (every model
// hdl/scripts/rtlsim.py builds carries --trace). With RTLSIM_HALF_TICKS=<n>
// the clock is written in real time, n VCD ticks per half period, both phases
// dumped — the form a power annotation needs, whose tool reads the period off
// the trace's own edges (hdl/scripts/power.sh, THE TIME BASE). Without it, one
// timestamp per cycle, sampled where the output line is — the common per-cycle
// dump hdl/scripts/port_coverage.py reads.

#include "Vaes128_top.h"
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
    auto* top = new Vaes128_top;
    top->clk = 0;
    top->rst = 1;
    top->in_valid = 0;
    top->out_ready = 0;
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
            int rst, in_valid, out_ready;
            std::string key, pt;
            if (!(std::cin >> rst >> in_valid >> out_ready >> key >> pt)) {
                std::fprintf(stderr, "short program at cycle %ld\n", t);
                return 2;
            }
            top->rst = rst;
            top->in_valid = in_valid;
            top->out_ready = out_ready;
            set128(top->key, key);
            set128(top->pt, pt);
            top->clk = 0;
            top->eval();
            put128(top->ct, ct);
            std::printf("%d %d %s\n", int(top->in_ready), int(top->out_valid), ct);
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
