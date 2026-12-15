// The Verilator driver for ringnoc_top: 24 agents on IO-NI-001's node interfaces.
//
// Two modes, one per line of stdin's first word:
//
//   R <cycles> <tdrain>         REPLAY a trace of the cycle-level model
//   O <t> <agent> <dst> <src> <payload> <acc>   (designs/ringnoc/model, VER-MODEL-001)
//   D <t> <agent> <dst> <src> <payload>
//
//     A payload of at most 16 hex digits is one of the model's 64-bit payloads,
//     expanded to 512 bits the same way on both sides (`expand`); a longer one is
//     the 512-bit payload itself (VER-DELIV-001's all-zeros, all-ones, alternating).
//   ...
//   E
//
//     The agents offer exactly what the model's agents offered, cycle by cycle,
//     and drain by IO-NI-001's rule at the trace's Tdrain. Every cycle, every
//     agent: the network must accept what the model accepted and hand over what
//     the model delivered, bit for bit. Prints `replay <cycles> <compared>
//     <mismatches>` and up to 20 `diff` lines.
//
//   C <seed> <cycles> <kout> <tdrain> <stall>
//
//     A CLOSED-LOOP campaign (VER-OUT-001): every requester keeps at most <kout>
//     requests outstanding, each to a random responder with a random payload;
//     every responder answers each request it takes with one response; every
//     agent drains within <tdrain> (IO-NI-001). Delivery is judged by a multiset
//     scoreboard per destination (VER-MODEL-001). A run in which some accepted
//     flit is older than <stall> cycles stops there and reports `stall`. After
//     <cycles> no new request is issued and the run continues until the network
//     is empty, so a run that ends without a stall ends with an empty scoreboard.
//     Prints `campaign <seed> <cycles run> <accepted> <delivered> <in flight>
//     <stall cycle or -1> <max latency> <scoreboard errors>`.
//
// The flit is the network's 524-bit word: dst[523:518] (ring, station),
// src[517:512], payload[511:0] (IO-FLIT-001). The top's ports are the 24 node
// interfaces as one Table each way, element 0 in the most significant bits; a
// NiIn is {push, flit, take}, a NiOut {ready, ej_valid, ej_flit}, first field
// most significant.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <cstring>
#include <deque>
#include <iostream>
#include <map>
#include <memory>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

#include "Vringnoc_top.h"
#include "verilated.h"
#include "verilated_vcd_c.h"

namespace {

constexpr int NA = 24;          // ARCH-REF-001: 16 requesters, 8 responders
constexpr int NREQ = 16;
constexpr int NIW = 526;        // one node interface each way
constexpr int FLITW = 524;
constexpr int PWORDS = 16;      // 512-bit payload

struct Flit {
    int dst = 0, src = 0;       // 6-bit addresses: ring << 3 | station
    uint32_t p[PWORDS] = {};
    bool operator==(const Flit &o) const {
        return dst == o.dst && src == o.src && std::memcmp(p, o.p, sizeof p) == 0;
    }
    std::string key() const {
        std::string k(reinterpret_cast<const char *>(p), sizeof p);
        k.push_back(char(src));
        return k;
    }
};

// ARCH-REF-001 and the bridge placement of D-0007: requester k sits on vertical
// ring k/4 (ring id 2 + k/4) at station {1,2,4,5}[k%4]; responder k-16 on
// horizontal ring (k-16)/4 at station {1,3,5,7}[(k-16)%4].
int addr_of(int a) {
    static const int vs[4] = {1, 2, 4, 5}, hs[4] = {1, 3, 5, 7};
    if (a < NREQ) return ((2 + a / 4) << 3) | vs[a % 4];
    int r = a - NREQ;
    return ((r / 4) << 3) | hs[r % 4];
}
int agent_of(int addr) {
    for (int a = 0; a < NA; ++a)
        if (addr_of(a) == addr) return a;
    return -1;
}

template <class W>
void put_bit(W &w, int bit, bool v) {
    uint32_t &word = w[bit >> 5];
    uint32_t m = 1u << (bit & 31);
    word = v ? (word | m) : (word & ~m);
}
template <class W>
bool get_bit(const W &w, int bit) { return (w[bit >> 5] >> (bit & 31)) & 1u; }
template <class W>
void put_bits(W &w, int lsb, int width, uint32_t v) {
    for (int i = 0; i < width; ++i) put_bit(w, lsb + i, (v >> i) & 1u);
}
template <class W>
uint32_t get_bits(const W &w, int lsb, int width) {
    uint32_t v = 0;
    for (int i = 0; i < width; ++i) v |= uint32_t(get_bit(w, lsb + i)) << i;
    return v;
}
template <class W>
void put_flit(W &w, int lsb, const Flit &f) {
    for (int k = 0; k < PWORDS; ++k) put_bits(w, lsb + 32 * k, 32, f.p[k]);
    put_bits(w, lsb + 512, 6, f.src);
    put_bits(w, lsb + 518, 6, f.dst);
}
template <class W>
Flit get_flit(const W &w, int lsb) {
    Flit f;
    for (int k = 0; k < PWORDS; ++k) f.p[k] = get_bits(w, lsb + 32 * k, 32);
    f.src = get_bits(w, lsb + 512, 6);
    f.dst = get_bits(w, lsb + 518, 6);
    return f;
}

uint64_t splitmix(uint64_t &s) {
    uint64_t z = (s += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

// The model's payloads are 64-bit; the network's are 512. Both sides of a replay
// expand the same 64 bits the same way, so every payload bit is still compared.
void expand(Flit &f, uint64_t p64) {
    uint64_t s = p64;
    for (int k = 0; k < PWORDS; k += 2) {
        uint64_t z = splitmix(s);
        f.p[k] = uint32_t(z);
        f.p[k + 1] = uint32_t(z >> 32);
    }
}

struct Dut {
    std::unique_ptr<VerilatedContext> ctx;
    std::unique_ptr<Vringnoc_top> top;
    std::unique_ptr<VerilatedVcdC> vcd;
    uint64_t ticks = 0, half = 1;
    bool ready[NA], ej_valid[NA];

    Dut() : ctx(new VerilatedContext), top(new Vringnoc_top(ctx.get())) {
        if (const char *p = std::getenv("RTLSIM_VCD")) {
            ctx->traceEverOn(true);
            vcd.reset(new VerilatedVcdC);
            top->trace(vcd.get(), 99);
            vcd->open(p);
            if (const char *h = std::getenv("RTLSIM_HALF_TICKS")) half = std::strtoull(h, nullptr, 10);
        }
        for (int i = 0; i < int(sizeof(top->ni_in) / sizeof(top->ni_in[0])); ++i) top->ni_in[i] = 0;
        top->clk = 0;
        top->rst = 1;
        eval();
        edge();
        edge();
        top->rst = 0;
        eval();
        sample();
    }
    ~Dut() {
        if (vcd) vcd->close();
        top->final();
    }
    void eval() {
        top->eval();
        if (vcd) vcd->dump(ticks * half);
        ++ticks;
    }
    void edge() {
        top->clk = 1;
        eval();
        top->clk = 0;
        eval();
    }
    int base(int a) const { return (NA - 1 - a) * NIW; }
    void sample() {
        for (int a = 0; a < NA; ++a) {
            ready[a] = get_bit(top->ni_out, base(a) + 525);
            ej_valid[a] = get_bit(top->ni_out, base(a) + 524);
        }
    }
    Flit ej_flit(int a) const { return get_flit(top->ni_out, base(a)); }
    void drive(int a, bool push, const Flit *f, bool take) {
        put_bit(top->ni_in, base(a) + 525, push);
        if (f) put_flit(top->ni_in, base(a) + 1, *f);
        put_bit(top->ni_in, base(a), take);
    }
    // inputs are set: settle, clock, and read the next cycle's registered outputs
    void step() {
        eval();
        edge();
        sample();
    }
};

// IO-NI-001's drain at its slowest: an agent takes the head of its eject queue
// once the head has been there <tdrain> cycles.
struct Drain {
    int tdrain;
    long since[NA];
    bool prev_valid[NA] = {}, prev_pop[NA] = {};
    explicit Drain(int t) : tdrain(t) {
        for (auto &s : since) s = 0;
    }
    bool take(int a, long t, bool valid) {
        if (valid && (!prev_valid[a] || prev_pop[a])) since[a] = t;
        bool k = valid && t - since[a] >= tdrain;
        prev_valid[a] = valid;
        prev_pop[a] = k;
        return k;
    }
};

std::string hex(const Flit &f) {
    char b[160];
    int n = std::snprintf(b, sizeof b, "%02x<-%02x:", f.dst, f.src);
    for (int k = PWORDS - 1; k >= 12; --k) n += std::snprintf(b + n, sizeof b - n, "%08x", f.p[k]);
    std::snprintf(b + n, sizeof b - n, "...");
    return b;
}

int replay(std::istream &in, long cycles, int tdrain) {
    struct Off { int agent; Flit f; bool acc; };
    struct Del { int agent; Flit f; };
    std::map<long, std::vector<Off>> offers;
    std::map<long, std::vector<Del>> dels;
    std::string tok;
    while (in >> tok && tok != "E") {
        long t; int a, dst, src; std::string ph;
        in >> t >> a >> dst >> src >> ph;
        Flit f;
        f.dst = dst;
        f.src = src;
        if (ph.size() <= 16) {
            expand(f, std::strtoull(ph.c_str(), nullptr, 16));
        } else {                       // a literal payload, 128 hex digits, most significant first
            ph = std::string(128 - std::min<size_t>(ph.size(), 128), '0') + ph.substr(ph.size() > 128 ? ph.size() - 128 : 0);
            for (int k = 0; k < PWORDS; ++k)
                f.p[k] = uint32_t(std::strtoul(ph.substr(128 - 8 * (k + 1), 8).c_str(), nullptr, 16));
        }
        if (tok == "O") {
            int acc; in >> acc;
            offers[t].push_back({a, f, acc != 0});
        } else {
            dels[t].push_back({a, f});
        }
    }
    Dut dut;
    Drain drain(tdrain);
    long compared = 0, bad = 0;
    std::vector<std::string> diffs;
    auto diff = [&](const std::string &s) { ++bad; if (diffs.size() < 20) diffs.push_back(s); };
    for (long t = 0; t < cycles; ++t) {
        bool take[NA];
        const Del *want[NA] = {};
        if (auto it = dels.find(t); it != dels.end())
            for (auto &d : it->second) want[d.agent] = &d;
        for (int a = 0; a < NA; ++a) {
            take[a] = drain.take(a, t, dut.ej_valid[a]);
            ++compared;
            if (take[a] != (want[a] != nullptr)) {
                diff("cycle " + std::to_string(t) + " agent " + std::to_string(a) + ": network " +
                     (take[a] ? "delivered " + hex(dut.ej_flit(a)) : std::string("delivered nothing")) +
                     ", model " + (want[a] ? "delivered " + hex(want[a]->f) : std::string("nothing")));
            } else if (take[a] && !(dut.ej_flit(a) == want[a]->f)) {
                diff("cycle " + std::to_string(t) + " agent " + std::to_string(a) + ": network delivered " +
                     hex(dut.ej_flit(a)) + ", model " + hex(want[a]->f));
            }
        }
        const Off *off[NA] = {};
        if (auto it = offers.find(t); it != offers.end())
            for (auto &o : it->second) off[o.agent] = &o;
        for (int a = 0; a < NA; ++a) {
            dut.drive(a, off[a] != nullptr, off[a] ? &off[a]->f : nullptr, take[a]);
            if (off[a]) {
                ++compared;
                if (dut.ready[a] != off[a]->acc)
                    diff("cycle " + std::to_string(t) + " agent " + std::to_string(a) + ": network " +
                         (dut.ready[a] ? "accepted" : "refused") + " " + hex(off[a]->f) + ", model " +
                         (off[a]->acc ? "accepted" : "refused"));
            }
        }
        dut.step();
    }
    std::printf("replay %ld %ld %ld\n", cycles, compared, bad);
    for (auto &d : diffs) std::printf("diff %s\n", d.c_str());
    return 0;
}

int campaign(uint64_t seed, long cycles, int kout, int tdrain, long stall) {
    Dut dut;
    Drain drain(tdrain);
    uint64_t rng = seed * 0x2545F4914F6CDD1Dull + 1;
    std::deque<Flit> source[NA];
    int outstanding[NREQ] = {};
    std::unordered_map<std::string, long> board[NA];   // VER-MODEL-001: a multiset per destination
    std::deque<std::pair<long, long>> ages;             // (accept cycle, serial), oldest first
    std::unordered_map<std::string, std::deque<long>> born[NA];
    long accepted = 0, delivered = 0, inflight = 0, errors = 0, max_lat = 0, stall_at = -1;
    long t = 0;
    std::map<long, long> live;                           // accept cycle -> flits still in flight
    // Past <cycles> no requester issues a new request, and the run goes on until
    // every flit is delivered, so the scoreboard must end empty (VER-MODEL-001).
    auto busy = [&] {
        if (inflight) return true;
        for (auto &q : source) if (!q.empty()) return true;
        return false;
    };
    for (; t < cycles || busy(); ++t) {
        bool take[NA];
        for (int a = 0; a < NA; ++a) {
            take[a] = drain.take(a, t, dut.ej_valid[a]);
            if (!take[a]) continue;
            Flit f = dut.ej_flit(a);
            auto &b = board[a];
            auto it = b.find(f.key());
            if (f.dst != addr_of(a) || it == b.end()) {
                ++errors;
                if (errors <= 5)
                    std::printf("error cycle %ld agent %d delivered %s not in its multiset\n", t, a, hex(f).c_str());
                continue;
            }
            if (--it->second == 0) b.erase(it);
            auto &q = born[a][f.key()];
            long acc = q.front();
            q.pop_front();
            if (q.empty()) born[a].erase(f.key());
            if (--live[acc] == 0) live.erase(acc);
            if (t - acc > max_lat) max_lat = t - acc;
            ++delivered;
            --inflight;
            int s = agent_of(f.src);
            if (a >= NREQ) {                       // a request: answer it
                Flit r;
                r.dst = f.src;
                r.src = addr_of(a);
                for (auto &w : r.p) w = uint32_t(splitmix(rng));
                source[a].push_back(r);
            } else if (s >= NREQ) {
                --outstanding[a];                  // a response
            }
        }
        for (int a = 0; a < NA; ++a) {
            if (a < NREQ && t < cycles && outstanding[a] < kout && source[a].empty()) {
                Flit r;
                r.dst = addr_of(NREQ + int(splitmix(rng) % (NA - NREQ)));
                r.src = addr_of(a);
                for (auto &w : r.p) w = uint32_t(splitmix(rng));
                source[a].push_back(r);
                ++outstanding[a];
            }
            bool push = !source[a].empty();
            dut.drive(a, push, push ? &source[a].front() : nullptr, take[a]);
            if (push && dut.ready[a]) {
                const Flit &f = source[a].front();
                int d = agent_of(f.dst);
                ++board[d][f.key()];
                born[d][f.key()].push_back(t);
                ++live[t];
                ++accepted;
                ++inflight;
                source[a].pop_front();
            }
        }
        dut.step();
        if (!live.empty() && t - live.begin()->first > stall) {
            stall_at = t;
            ++t;
            break;
        }
    }
    std::printf("campaign %llu %ld %ld %ld %ld %ld %ld %ld\n", (unsigned long long)seed, t, accepted,
                delivered, inflight, stall_at, max_lat, errors);
    return 0;
}

}  // namespace

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    std::string mode;
    while (std::cin >> mode) {
        if (mode == "R") {
            long cycles; int tdrain;
            std::cin >> cycles >> tdrain;
            replay(std::cin, cycles, tdrain);
        } else if (mode == "C") {
            unsigned long long seed; long cycles, stall; int kout, tdrain;
            std::cin >> seed >> cycles >> kout >> tdrain >> stall;
            campaign(seed, cycles, kout, tdrain, stall);
        } else {
            std::fprintf(stderr, "unknown mode %s\n", mode.c_str());
            return 2;
        }
        std::fflush(stdout);
    }
    return 0;
}
