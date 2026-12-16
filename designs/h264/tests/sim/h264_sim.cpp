// Verilator harness for the generated h264_top Verilog — what the implementation
// tests in designs/h264/tests/ drive (VER-GOLD-001, VER-ERR-001, VER-FUZZ-001,
// VER-RATE-001) and what `coverage` traces.
//
// It simulates the artifact `gen-rtl.sh` emits (or a gate netlist with the
// ASAP7 cell models, for the conform-synth and conform-pnr legs), never a
// Python re-description of the source. It is the C++ form of top_sim.py's
// bench: what lies outside the block (IO-SIG-002) — a producer, a memory
// behind the port and a consumer of the announcements, each at its own rate.
//
//   h264_sim run <stim> <events> <frames> [<vcd> <ticks-per-half-cycle>]
//
// <stim> is binary, little-endian:
//
//   u32 k            the streams, one after another (IO-IN-001): each
//   k x { u64 n; u8 bytes[n] }   offered on in_data in order, its last byte with in_last
//   u32 seed         the generator of every rate below
//   u8  p_in         percent of cycles in which a byte is offered
//   u8  p_mem        percent of cycles in which mem_req_ready is high
//   u8  p_pic        percent of cycles in which pic_ready is high
//   u8  lat_min      a read is returned lat_min .. lat_max cycles after it is taken,
//   u8  lat_max      in order (IO-MEM-001); 32 32 is VER-RATE-001's memory
//   u8  long_stalls  1: mem_req_ready and pic_ready now and then low for long
//   u64 max_cycles   a run that has not gone quiet by then stops, and says so
//   u32 quiet        the run ends after this many cycles with nothing offered,
//                    taken, returned or reported
//
// <events> is text, one line per event, in cycle order:
//
//   B <cycle>                                    the stream's first byte taken
//   P <cycle> <store> <W> <H> <crop l r t b> <poc> <idr> <offset> <len>
//     <unwritten> <rewritten> <outside>          an announcement taken; its frame is
//                                                frames[offset .. offset+len): luma,
//                                                then Cb, then Cr, as top_sim reads it;
//                                                then the store's words since its last
//                                                announcement: of the frame, never
//                                                written and written more than once;
//                                                outside it, written
//   E <cycle> <code>                             err_valid
//   V <cycle> <what>                             the port broke IO-MEM-001 / IO-PIC-001
//   END <cycles> <bytes taken> <quiet|timeout>
//
// Cycle protocol, IO-SIG-002's "synchronous to clk": inputs are presented with
// clk low, the outputs of that cycle are sampled and the handshakes decided on
// them, then the rising edge applies everything. Two reset cycles come first
// (ARCH-RESET-001) and are not counted.

#include "Vh264_top.h"
#include "verilated.h"
#if VM_TRACE
#include "verilated_vcd_c.h"
#endif

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int STORES = 6;                     // ARCH-FS-001
constexpr uint32_t STORE_WORDS = 1u << 19;    // 4 MiB of 64-bit words
constexpr uint32_t CHROMA_WORD = 0x220000 >> 3;
constexpr uint32_t ROW_WORDS = 2048 >> 3;

uint64_t sm64(uint64_t &s) {
    uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

template <typename T> bool get(FILE *f, T *v) { return std::fread(v, sizeof(T), 1, f) == 1; }

// Is word `w` of a store inside a W x H frame (luma rows, or the interleaved chroma)?
bool in_frame(uint32_t w, unsigned W, unsigned H) {
    if (w < CHROMA_WORD) return (w / ROW_WORDS) < 16 * H && (w % ROW_WORDS) < 2 * W;
    w -= CHROMA_WORD;
    return (w / ROW_WORDS) < 8 * H && (w % ROW_WORDS) < 2 * W;
}

int run(const char *stim_path, const char *events_path, const char *frames_path,
        const char *vcd_path, uint64_t half) {
    FILE *f = std::fopen(stim_path, "rb");
    if (!f) { std::perror(stim_path); return 2; }
    uint32_t k = 0;
    if (!get(f, &k)) { std::fprintf(stderr, "short stimulus\n"); return 2; }
    std::vector<uint8_t> bytes, last;
    for (uint32_t i = 0; i < k; ++i) {
        uint64_t m = 0;
        if (!get(f, &m)) { std::fprintf(stderr, "short stimulus\n"); return 2; }
        const size_t at = bytes.size();
        bytes.resize(at + m);
        last.resize(at + m, 0);
        if (m && std::fread(bytes.data() + at, 1, m, f) != m) { std::fprintf(stderr, "short stimulus\n"); return 2; }
        if (m) last[at + m - 1] = 1;
    }
    const uint64_t n = bytes.size();
    uint32_t seed = 0, quiet_limit = 0;
    uint8_t p_in = 100, p_mem = 100, p_pic = 100, lat_min = 1, lat_max = 1, long_stalls = 0;
    uint64_t max_cycles = 0;
    if (!get(f, &seed) || !get(f, &p_in) || !get(f, &p_mem) || !get(f, &p_pic) || !get(f, &lat_min)
        || !get(f, &lat_max) || !get(f, &long_stalls) || !get(f, &max_cycles) || !get(f, &quiet_limit)) {
        std::fprintf(stderr, "short stimulus\n"); return 2;
    }
    std::fclose(f);
    if (lat_min < 1) lat_min = 1;
    if (lat_max < lat_min) lat_max = lat_min;

    FILE *out = std::fopen(events_path, "w");
    if (!out) { std::perror(events_path); return 2; }
    FILE *frames = std::fopen(frames_path, "wb");
    if (!frames) { std::perror(frames_path); return 2; }
    uint64_t frames_at = 0;

    std::vector<uint64_t> mem(static_cast<size_t>(STORES) * STORE_WORDS, 0);
    std::vector<uint8_t> writes(static_cast<size_t>(STORES) * STORE_WORDS, 0);
    unsigned frame_w[STORES] = {0}, frame_h[STORES] = {0};    // the store's last announced frame
    unsigned violations = 0;
    auto violate = [&](uint64_t cyc, const std::string &what) {
        if (violations++ < 20) std::fprintf(out, "V %llu %s\n", (unsigned long long)cyc, what.c_str());
    };

    Vh264_top top;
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

    top.in_valid = 0; top.in_data = 0; top.in_last = 0;
    top.mem_req_ready = 0; top.mem_rsp_valid = 0; top.mem_rsp_data = 0; top.pic_ready = 0;
    for (int i = 0; i < 2; ++i) { top.rst = 1; edge(0); edge(1); }
    top.rst = 0;

    uint64_t rng = 0x68323634ULL ^ (static_cast<uint64_t>(seed) << 17);
    auto pct = [&](uint8_t p) { return p >= 100 || (sm64(rng) % 100) < p; };
    std::deque<std::pair<uint64_t, uint64_t>> rsp;           // (due cycle, word)
    bool held = false;
    uint32_t held_addr = 0; uint64_t held_data = 0; uint32_t held_we = 0, held_mask = 0;
    uint64_t pos = 0, cycle = 0, quiet = 0, stall_m = 0, stall_p = 0;
    bool timeout = false;
    while (true) {
        if (cycle >= max_cycles) { timeout = true; break; }
        const bool offer = pos < n && pct(p_in);
        top.in_valid = offer;
        top.in_data = offer ? bytes[pos] : 0;
        top.in_last = offer && last[pos];
        if (long_stalls) {
            stall_m = stall_m ? stall_m - 1 : ((sm64(rng) % 1000) < 2 ? 20 + sm64(rng) % 180 : 0);
            stall_p = stall_p ? stall_p - 1 : ((sm64(rng) % 1000) < 1 ? 50 + sm64(rng) % 950 : 0);
        }
        const bool m_ready = !stall_m && pct(p_mem);
        const bool p_ready = !stall_p && pct(p_pic);
        top.mem_req_ready = m_ready;
        top.pic_ready = p_ready;
        const bool due = !rsp.empty() && rsp.front().first <= cycle;
        top.mem_rsp_valid = due;
        top.mem_rsp_data = due ? rsp.front().second : 0;
        if (due) rsp.pop_front();
        bool busy = offer || due;
        edge(0);

        if (offer && top.in_ready) {
            if (pos == 0) std::fprintf(out, "B %llu\n", (unsigned long long)cycle);
            ++pos;
        }
        const int pending = top.pic_valid ? static_cast<int>(top.pic_store) : -1;
        if (top.mem_req_valid) {
            busy = true;
            const uint32_t we = top.mem_req_we, addr = top.mem_req_addr, mask = top.mem_req_wmask;
            const uint64_t data = top.mem_req_wdata;
            if (held && (we != held_we || addr != held_addr || mask != held_mask || (we && data != held_data)))
                violate(cycle, "a request changed before it was taken");
            const uint32_t s = addr >> 19, w = addr & (STORE_WORDS - 1);
            if (s >= STORES) {
                violate(cycle, "a request outside the stores: " + std::to_string(addr));
            } else if (m_ready) {
                const size_t at = static_cast<size_t>(s) * STORE_WORDS + w;
                if (we) {
                    if (mask != 0xFF) violate(cycle, "a write with mask " + std::to_string(mask));
                    uint64_t v = mem[at];
                    for (int i = 0; i < 8; ++i)
                        if (mask >> i & 1) v = (v & ~(0xFFULL << (8 * i))) | (data & (0xFFULL << (8 * i)));
                    mem[at] = v;
                    if (writes[at] < 255) ++writes[at];
                    if (pending == static_cast<int>(s))
                        violate(cycle, "a write to store " + std::to_string(s) + ", announced and not taken");
                } else {
                    if (!frame_w[s])
                        violate(cycle, "a read of store " + std::to_string(s) + ", which holds no frame");
                    else if (!in_frame(w, frame_w[s], frame_h[s]))
                        violate(cycle, "a read outside store " + std::to_string(s) + "'s frame: word " +
                                       std::to_string(w));
                    const uint64_t lat = lat_min + sm64(rng) % (lat_max - lat_min + 1);
                    uint64_t at_cycle = cycle + lat;
                    if (!rsp.empty() && rsp.back().first >= at_cycle) at_cycle = rsp.back().first + 1;
                    rsp.emplace_back(at_cycle, mem[at]);
                }
            }
            held = !m_ready;
            held_we = we; held_addr = addr; held_mask = mask; held_data = data;
        } else {
            if (held) violate(cycle, "a request withdrawn before it was taken");
            held = false;
        }
        // A frame is in its store once its announcement is raised (IO-PIC-001: after
        // every write of it is taken), and a later picture may read it as a
        // reference from then on, taken or not.
        if (top.pic_valid && top.pic_store < STORES) {
            frame_w[top.pic_store] = top.pic_width;
            frame_h[top.pic_store] = top.pic_height;
        }
        if (top.err_valid) {
            busy = true;
            std::fprintf(out, "E %llu %u\n", (unsigned long long)cycle, (unsigned)top.err_code);
        }
        if (top.pic_valid && p_ready) {
            busy = true;
            const unsigned s = top.pic_store, W = top.pic_width, H = top.pic_height;
            uint64_t unwritten = 0, rewritten = 0, outside = 0, len = 0;
            if (s < STORES) {
                const size_t base = static_cast<size_t>(s) * STORE_WORDS;
                auto byte = [&](uint32_t b) { return static_cast<uint8_t>(mem[base + (b >> 3)] >> (8 * (b & 7))); };
                std::vector<uint8_t> y, cb, cr;
                for (unsigned r = 0; r < 16 * H; ++r)
                    for (unsigned c = 0; c < 16 * W; ++c) y.push_back(byte(2048 * r + c));
                for (unsigned r = 0; r < 8 * H; ++r)
                    for (unsigned c = 0; c < 8 * W; ++c) {
                        cb.push_back(byte(0x220000 + 2048 * r + 2 * c));
                        cr.push_back(byte(0x220000 + 2048 * r + 2 * c + 1));
                    }
                for (auto *p : {&y, &cb, &cr}) {
                    std::fwrite(p->data(), 1, p->size(), frames);
                    len += p->size();
                }
                for (uint32_t w = 0; w < STORE_WORDS; ++w) {
                    const uint8_t k = writes[base + w];
                    if (in_frame(w, W, H)) { unwritten += k == 0; rewritten += k > 1; }
                    else outside += k;
                    writes[base + w] = 0;
                }
            } else {
                violate(cycle, "an announcement of store " + std::to_string(s));
            }
            std::fprintf(out, "P %llu %u %u %u %u %u %u %u %lld %u %llu %llu %llu %llu %llu\n",
                         (unsigned long long)cycle, s, W, H, (unsigned)top.pic_crop_left,
                         (unsigned)top.pic_crop_right, (unsigned)top.pic_crop_top,
                         (unsigned)top.pic_crop_bottom, (long long)(int32_t)top.pic_poc,
                         (unsigned)top.pic_idr, (unsigned long long)frames_at,
                         (unsigned long long)len, (unsigned long long)unwritten,
                         (unsigned long long)rewritten, (unsigned long long)outside);
            frames_at += len;
        }
        edge(1);
        ++cycle;
        quiet = busy || !rsp.empty() ? 0 : quiet + 1;
        if (pos >= n && quiet >= quiet_limit) break;
    }
    std::fprintf(out, "END %llu %llu %s\n", (unsigned long long)cycle, (unsigned long long)pos,
                 timeout ? "timeout" : "quiet");
    std::fclose(out);
    std::fclose(frames);
#if VM_TRACE
    if (tfp) { tfp->close(); delete tfp; }
#endif
    top.final();
    return 0;
}

}  // namespace

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    if (argc >= 5 && std::strcmp(argv[1], "run") == 0) {
        const char *vcd = argc >= 7 ? argv[5] : nullptr;
        const uint64_t half = argc >= 7 ? std::strtoull(argv[6], nullptr, 10) : 1;
        return run(argv[2], argv[3], argv[4], vcd, half ? half : 1);
    }
    std::fprintf(stderr, "usage: h264_sim run <stim> <events> <frames> [<vcd> <ticks-per-half-cycle>]\n");
    return 2;
}
