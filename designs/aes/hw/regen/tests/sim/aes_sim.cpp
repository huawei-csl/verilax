// A cycle driver for the emitted `aes128_top`, verilated: one line in, one line out, per cycle.
//
//   stdin   rst in_valid out_ready key pt          (key, pt: 32 hex digits, port order)
//   stdout  in_ready out_valid ct                  (ct: 32 hex digits)
//
// Each input line is one clock cycle. The inputs are applied with the clock low
// and the design evaluated, then the outputs are sampled -- so `in_ready`, which
// depends on `out_ready` combinationally (IO-IN-001, D-0004), is the value for
// this cycle's `out_ready` -- and then the rising edge is applied. The sampled
// line therefore shows every port as it stood in the cycle, before the edge at
// its end, which is the timing every VER-* clause is written in.
//
// It decides nothing: the Python side (`aes_sim.py`) builds the stimulus and
// judges the trace against the golden model and the port clauses.
//
// Written by scripts/ndf2rtl.py's clean-room regeneration of `aes` from
// designs/aes/ndf/ alone. Committed source, not a build artifact: the model
// verilated from it lives under designs/aes/build/.

#include "Vaes128_top.h"
#include "verilated.h"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <memory>
#include <string>

namespace {

// 32 hex digits, most significant first, into Verilator's four 32-bit words,
// word 0 least significant.
bool parse128(const std::string& hex, VlWide<4>& out) {
    if (hex.size() != 32) return false;
    for (int w = 0; w < 4; ++w) {
        const std::string chunk = hex.substr(32 - 8 * (w + 1), 8);
        out[w] = static_cast<uint32_t>(std::stoul(chunk, nullptr, 16));
    }
    return true;
}

void print128(const VlWide<4>& v, char* buf) {
    std::snprintf(buf, 33, "%08x%08x%08x%08x", v[3], v[2], v[1], v[0]);
}

}  // namespace

int main(int argc, char** argv) {
    auto ctx = std::make_unique<VerilatedContext>();
    ctx->commandArgs(argc, argv);
    auto top = std::make_unique<Vaes128_top>(ctx.get());

    std::ios::sync_with_stdio(false);
    top->clk = 0;
    top->eval();

    unsigned rst, in_valid, out_ready;
    std::string key_hex, pt_hex;
    char ct_buf[40];
    unsigned long line = 0;
    while (std::cin >> rst >> in_valid >> out_ready >> key_hex >> pt_hex) {
        ++line;
        top->rst = rst & 1;
        top->in_valid = in_valid & 1;
        top->out_ready = out_ready & 1;
        if (!parse128(key_hex, top->key) || !parse128(pt_hex, top->pt)) {
            std::fprintf(stderr, "aes_sim: line %lu: key and pt must be 32 hex digits\n", line);
            return 2;
        }
        top->clk = 0;
        top->eval();
        print128(top->ct, ct_buf);
        std::printf("%u %u %s\n", static_cast<unsigned>(top->in_ready),
                    static_cast<unsigned>(top->out_valid), ct_buf);
        top->clk = 1;
        top->eval();
        ctx->timeInc(1);
    }
    top->final();
    return 0;
}
