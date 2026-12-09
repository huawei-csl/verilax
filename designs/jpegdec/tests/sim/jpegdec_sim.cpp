// Verilator harness for the generated jpegdec_top Verilog — what every
// implementation test in designs/jpegdec/tests/ drives (VER-GOLD-001,
// VER-ERR-001, VER-RATE-001), and what `power` and `coverage` trace.
//
// It simulates the artifact `gen-rtl.sh` emits (or a gate netlist with the
// ASAP7 cell models, for the conform-synth and conform-pnr legs), never a
// Python re-description of the source.
//
//   jpegdec_sim run <stim> <events> [<vcd> <ticks-per-half-cycle>]
//
// <stim> is binary, little-endian:
//
//   u64 n            the bytes offered on in_data, in order
//   u8  bytes[n]
//   u32 seed         the stall pattern's generator
//   u8  in_low       percent of cycles in which in_valid is held low
//   u8  out_low      percent of cycles in which out_ready is held low
//   u64 max_cycles   a run that has not gone quiet by then stops, and says so
//   u32 n_marks      byte indices whose acceptance cycle is reported
//   u64 marks[n_marks]
//
// <events> is text, one line per event, in cycle order:
//
//   R <cycle> <comp> <x> <y> <mask> <data, 16 hex digits>   a row taken
//   D <cycle> <width> <height> <ncomp> <h0> <v0>             frame_done
//   E <cycle> <code>                                         frame_error
//   M <index> <cycle>                                        a marked byte taken
//   END <cycles> <bytes taken> <quiet|timeout>
//
// Cycle protocol, IO-SIG-001's "synchronous to clk": inputs are presented with
// clk low, the outputs of that cycle are sampled and the handshakes decided on
// them, and then the rising edge applies everything. Two reset cycles come
// first (ARCH-RESET-001) and are not counted.
//
// The run ends when every byte has been taken and the decoder has shown
// in_ready high with no row presented for 64 cycles in a row: it is then
// looking for the next SOI, with nothing left inside it.

#include "Vjpegdec_top.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {

uint64_t sm64(uint64_t &s) {
    uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

template <typename T> bool get(FILE *f, T *v) { return std::fread(v, sizeof(T), 1, f) == 1; }

int run(const char *stim_path, const char *events_path, const char *vcd_path, uint64_t half) {
    FILE *f = std::fopen(stim_path, "rb");
    if (!f) { std::perror(stim_path); return 2; }
    uint64_t n = 0;
    if (!get(f, &n)) { std::fprintf(stderr, "short stimulus\n"); return 2; }
    std::vector<uint8_t> bytes(n);
    if (n && std::fread(bytes.data(), 1, n, f) != n) { std::fprintf(stderr, "short stimulus\n"); return 2; }
    uint32_t seed = 0;
    uint8_t in_low = 0, out_low = 0;
    uint64_t max_cycles = 0;
    uint32_t n_marks = 0;
    if (!get(f, &seed) || !get(f, &in_low) || !get(f, &out_low) || !get(f, &max_cycles)
        || !get(f, &n_marks)) { std::fprintf(stderr, "short stimulus\n"); return 2; }
    std::vector<uint64_t> marks(n_marks);
    for (auto &m : marks) if (!get(f, &m)) { std::fprintf(stderr, "short stimulus\n"); return 2; }
    std::fclose(f);
    std::vector<uint8_t> marked(n + 1, 0);
    for (auto m : marks) if (m < n) marked[m] = 1;

    FILE *out = std::fopen(events_path, "w");
    if (!out) { std::perror(events_path); return 2; }

    Vjpegdec_top top;
#if VM_TRACE
    VerilatedVcdC *tfp = nullptr;
    uint64_t stamp = 0;
    if (vcd_path) {
        Verilated::traceEverOn(true);
        tfp = new VerilatedVcdC;
        top.trace(tfp, 99);
        tfp->open(vcd_path);
    }
#else
    (void)vcd_path; (void)half;
#endif
    auto edge = [&](int clk) {
        top.clk = clk;
        top.eval();
#if VM_TRACE
        if (tfp) { tfp->dump(stamp); stamp += half; }
#endif
    };

    top.in_valid = 0; top.in_data = 0; top.out_ready = 0;
    for (int i = 0; i < 2; ++i) { top.rst = 1; edge(0); edge(1); }
    top.rst = 0;

    uint64_t rng = 0x6A706567ULL ^ (static_cast<uint64_t>(seed) << 17);
    uint64_t pos = 0, cycle = 0, quiet = 0;
    bool timeout = false;
    while (true) {
        if (cycle >= max_cycles) { timeout = true; break; }
        const bool in_stall = in_low && (sm64(rng) % 100) < in_low;
        const bool out_stall = out_low && (sm64(rng) % 100) < out_low;
        top.in_valid = (pos < n && !in_stall) ? 1 : 0;
        top.in_data = pos < n ? bytes[pos] : 0;
        top.out_ready = out_stall ? 0 : 1;
        edge(0);
        if (top.out_valid && top.out_ready) {
            std::fprintf(out, "R %llu %u %u %u %u %016llx\n",
                         (unsigned long long)cycle, (unsigned)top.out_comp, (unsigned)top.out_x,
                         (unsigned)top.out_y, (unsigned)top.out_mask,
                         (unsigned long long)top.out_data);
        }
        if (top.frame_done) {
            std::fprintf(out, "D %llu %u %u %u %u %u\n", (unsigned long long)cycle,
                         (unsigned)top.frame_width, (unsigned)top.frame_height,
                         (unsigned)top.frame_ncomp, (unsigned)top.frame_h0, (unsigned)top.frame_v0);
        }
        if (top.frame_error) {
            std::fprintf(out, "E %llu %u\n", (unsigned long long)cycle, (unsigned)top.error_code);
        }
        if (top.in_valid && top.in_ready) {
            if (marked[pos]) std::fprintf(out, "M %llu %llu\n", (unsigned long long)pos,
                                          (unsigned long long)cycle);
            ++pos;
        }
        quiet = (pos >= n && top.in_ready && !top.out_valid) ? quiet + 1 : 0;
        edge(1);
        ++cycle;
        if (quiet >= 64) break;
    }
    std::fprintf(out, "END %llu %llu %s\n", (unsigned long long)cycle,
                 (unsigned long long)pos, timeout ? "timeout" : "quiet");
    std::fclose(out);
#if VM_TRACE
    if (tfp) { tfp->close(); delete tfp; }
#endif
    top.final();
    return 0;
}

}  // namespace

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    if (argc >= 4 && std::strcmp(argv[1], "run") == 0) {
        const char *vcd = argc >= 6 ? argv[4] : nullptr;
        const uint64_t half = argc >= 6 ? std::strtoull(argv[5], nullptr, 10) : 1;
        return run(argv[2], argv[3], vcd, half ? half : 1);
    }
    std::fprintf(stderr, "usage: jpegdec_sim run <stim> <events> [<vcd> <ticks-per-half-cycle>]\n");
    return 2;
}
