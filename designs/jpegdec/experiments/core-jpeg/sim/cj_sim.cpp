// Verilator driver for ultraembedded's `jpeg_core` (core_jpeg) — the RTL read
// in place from the submodule, or a netlist ORFS made of it. It streams the
// JPEG files it is given into the core's 32-bit AXI-Stream input, back to
// back, accepts every output pixel the cycle it is offered, and prints what the
// core presents; every judgement is made in Python (cj_driver.py).
//
// stdin: one stream per line, as hex, in the order they are sent:
//
//     S <hex bytes>
//
// Each stream is packed little-endian into 32-bit words (byte 0 in [7:0], as
// jpeg_input.v reads them), the last word's `strb` covering only its bytes and
// `last` set on it. A word is held until `inport_accept_o`.
//
// A stream's first word waits until the core is idle: `idle_o` rises when the
// previous frame's end-of-frame token leaves jpeg_output.v, and an SOI before
// that flushes the frame still draining (measured: back-to-back frames lose
// their last blocks). The first stream goes in the first cycle after reset.
// A frame whose end never comes is cut off after CJ_IDLE_WAIT quiet cycles
// (default 100 000) and reported, so the judgement fails instead of hanging.
//
// stdout: one line per output pixel, in the order the core offers them,
//
//     <cycle> <x> <y> <r> <g> <b>
//
// `I <cycle>` each time idle_o rises, `T <cycle>` for a frame cut off, then
// `C <cycles>`: the cycle in which the core went idle after the last stream,
// i.e. every cycle from the first word to the last frame's end. Reset is two
// cycles of `rst_i` high, not counted either.
//
// RTLSIM_VCD=<path> also writes a VCD; with RTLSIM_HALF_TICKS=<n> the clock is
// written in real time, n VCD ticks per half period, both phases dumped — the
// form hdl/scripts/power.sh needs. The same contract as the aes experiment's
// sim/orfs_sim.cpp.

#include "Vjpeg_core.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

struct Word { uint32_t data; uint8_t strb; bool last; };

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    std::vector<std::vector<Word>> frames;
    std::string tag, hex;
    while (std::cin >> tag >> hex) {
        if (tag != "S" || hex.size() % 2) {
            std::fprintf(stderr, "expected S <hex>, got %s\n", tag.c_str());
            return 2;
        }
        frames.emplace_back();
        auto& words = frames.back();
        size_t n = hex.size() / 2;
        for (size_t i = 0; i < n; i += 4) {
            Word w{0, 0, false};
            for (size_t k = 0; k < 4 && i + k < n; ++k) {
                w.data |= uint32_t(std::stoul(hex.substr(2 * (i + k), 2), nullptr, 16)) << (8 * k);
                w.strb |= uint8_t(1u << k);
            }
            w.last = i + 4 >= n;
            words.push_back(w);
        }
    }

    auto* top = new Vjpeg_core;
#if VM_TRACE
    VerilatedVcdC* tfp = nullptr;
    uint64_t stamp = 0, half = 0;
    if (const char* vcd = std::getenv("RTLSIM_VCD"); vcd && *vcd) {
        if (const char* h = std::getenv("RTLSIM_HALF_TICKS"); h && *h)
            half = std::strtoull(h, nullptr, 10);
        Verilated::traceEverOn(true);
        tfp = new VerilatedVcdC;
        top->trace(tfp, 99);
        tfp->open(vcd);
    }
#endif
    top->clk_i = 0;
    top->rst_i = 1;
    top->inport_valid_i = 0;
    top->inport_data_i = 0;
    top->inport_strb_i = 0;
    top->inport_last_i = 0;
    top->outport_accept_i = 1;
    top->eval();

    size_t f = 0, next = 0;
    long cycle = -2, quiet = 0, last_busy = 0, idle_wait = 100000;
    if (const char* w = std::getenv("CJ_IDLE_WAIT"); w && *w) idle_wait = std::strtol(w, nullptr, 10);
    // A core that keeps offering pixels after its input is spent is a
    // failure, not a long picture: stop at CJ_MAX_PIXELS (default 4 M).
    const long limit = 200000000;
    long pixels = 0, max_pixels = 4000000;
    if (const char* m = std::getenv("CJ_MAX_PIXELS"); m && *m) max_pixels = std::strtol(m, nullptr, 10);
    bool waiting = false, was_idle = true;   // waiting: a frame sent, its end not seen
    while (cycle < limit) {
        bool in_reset = cycle < 0;
        top->rst_i = in_reset;
        bool idle = top->idle_o;
        if (!in_reset && idle && !was_idle) std::printf("I %ld\n", cycle);
        if (!in_reset && waiting && idle && !was_idle) { waiting = false; last_busy = cycle; }
        if (!in_reset && waiting && quiet >= idle_wait) {
            std::printf("T %ld\n", cycle); waiting = false; last_busy = cycle - quiet;
        }
        was_idle = in_reset ? true : idle;
        bool have = !in_reset && f < frames.size() && (next > 0 || !waiting);
        const Word* w = have ? &frames[f][next] : nullptr;
        top->inport_valid_i = have;
        top->inport_data_i = have ? w->data : 0;
        top->inport_strb_i = have ? w->strb : 0;
        top->inport_last_i = have ? w->last : 0;
        top->clk_i = 0;
        top->eval();
        bool took = have && top->inport_accept_o;
        bool out = !in_reset && top->outport_valid_o;
        if (out && ++pixels > max_pixels) { std::printf("X runaway\n"); break; }
        if (out)
            std::printf("%ld %d %d %d %d %d\n", cycle, int(top->outport_pixel_x_o),
                        int(top->outport_pixel_y_o), int(top->outport_pixel_r_o),
                        int(top->outport_pixel_g_o), int(top->outport_pixel_b_o));
#if VM_TRACE
        if (tfp) { tfp->dump(stamp); stamp += half ? half : 1; }
#endif
        top->clk_i = 1;
        top->eval();
#if VM_TRACE
        if (tfp && half) { tfp->dump(stamp); stamp += half; }
#endif
        if (took) {
            if (next == 0) waiting = true;
            if (++next == frames[f].size()) { ++f; next = 0; }
        }
        if (!in_reset) {
            quiet = (have || out) ? 0 : quiet + 1;
            if (f == frames.size() && !waiting) break;
        }
        ++cycle;
    }
    std::printf("C %ld\n", last_busy);
    top->clk_i = 0;
    top->eval();
#if VM_TRACE
    if (tfp) { tfp->dump(stamp); tfp->close(); delete tfp; }
#endif
    top->final();
    delete top;
    return cycle >= limit ? 3 : pixels > max_pixels ? 4 : 0;
}
