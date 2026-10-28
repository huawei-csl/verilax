// Verilator harness for the generated fir6_top Verilog — the thing every test
// in designs/fir10ghz/tests/ actually drives.
//
// It simulates designs/fir10ghz/build/fir6_top.v, the artifact `gen-rtl.sh` produces and
// `yosys` elaborates, rather than a Python re-description of it: a golden-model
// comparison against a second model of the same source would establish nothing.
//
// Four modes, all speaking binary files so Python owns the stimulus and the
// checking wherever it can afford to:
//
//   run       <stim> <out>                          drive a cycle vector, report y
//   stimulus  <seed> <streams> <min> <max> <out>    emit the PRNG's streams, no DUT
//   golden    <seed> <streams> <min> <max> <fail>   drive AND check, in C++
//   activity  <seed> <streams> <min> <max> <vcd> <ps>  drive and record a VCD
//
// `golden` exists because VER-GOLD-001 requires 10^6 random streams and the
// interpreter this repository's flows use (.venv, see hdl/scripts/local.env) has
// no numpy — 10^7-odd samples of stimulus construction and convolution in pure
// Python is minutes, not seconds. The convolution in `fir6_golden_stream` below
// is the same six-term integer sum as `designs/fir10ghz/tests/fir6_model.py`, and
// `test_golden.py` proves the two agree, stimulus and result, over the first
// few thousand streams of the same seed before trusting this one for the bulk.
//
// Cycle protocol, matching IO-SIG-001's "every signal is synchronous to clk":
// inputs are presented, the outputs visible in that cycle are sampled, and only
// then does the rising edge apply the inputs to the state. So `y_valid`/`y_data`
// read at cycle t are the registered state entering cycle t, which is what
// FIR-LAT-001 means by "in cycle t+L".

#include "Vfir6_top.h"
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

constexpr int MAX_TAPS = 6;   // PRM-TAPS-001: tap count N, default=6
constexpr int LATENCY = 15;   // FIR-LAT-001: latency L, 15 cycles since D-0031 (6 since D-0021, 5 since D-0017, 3 since D-0015, 1 before)
constexpr int PROLOGUE = MAX_TAPS - 1;  // DEF-DRAIN-001: the drain after every load, FIR-RESET-001 since D-0028
constexpr int RESET_CYCLES = 2;  // IO-RST-001: rst held N = 2 cycles, then N cycles with x_valid and c_shift low (D-0026)

// ── The device ────────────────────────────────────────────────────────────

struct Dut {
    Vfir6_top top;
    // Every clock edge this DUT has been driven through. Counted here rather
    // than derived by a caller from `7 + L + len`, because a count of cycles is a
    // property of the driving and the flow reports it as evidence
    // (VER-BULK-001): a figure re-derived from the stream count would keep
    // agreeing with the clause after the driving had stopped matching it.
    int64_t clocks = 0;

#if VM_TRACE
    // Only ever set by `activity`. A VCD is written from the SAME cycle
    // protocol every other mode drives, so the switching the power run
    // annotates is the switching the oracle checked -- see mode_activity.
    VerilatedVcdC *tfp = nullptr;
    uint64_t stamp = 0;
    // VCD ticks per half clock period. A VCD carries no notion of the SDC's
    // clock, so the power tool infers the period from the trace's own edges:
    // dump one tick per half cycle and it reads a 2-tick period, computes every
    // toggle RATE against that, and reports a power figure scaled by the ratio
    // to the real period. Measured: at 10 ps/tick against a 500 ps clock,
    // OpenSTA warned `vcd period 20.000 differs from SDC clock period 500.000`
    // and reported 60.6 mW where the annotated answer is a twenty-fifth of it.
    // So the driver is told the period and the trace is written in real time.
    uint64_t half = 1;
#endif

    void cycle(uint8_t rst, uint8_t x_valid, int8_t x_data,
               uint8_t c_shift, int8_t c_in,
               uint8_t *y_valid_out, int32_t *y_data_out) {
        top.rst     = rst;
        top.x_valid = x_valid;
        top.x_data  = static_cast<uint8_t>(x_data);
        top.c_shift = c_shift;
        top.c_in    = static_cast<uint8_t>(c_in);
        top.clk = 0;
        top.eval();
#if VM_TRACE
        if (tfp) { tfp->dump(stamp); stamp += half; }
#endif
        if (y_valid_out) *y_valid_out = static_cast<uint8_t>(top.y_valid);
        if (y_data_out)  *y_data_out  = static_cast<int32_t>(top.y_data);
        top.clk = 1;
        top.eval();
#if VM_TRACE
        if (tfp) { tfp->dump(stamp); stamp += half; }
#endif
        ++clocks;
    }
};

// ── splitmix64 ────────────────────────────────────────────────────────────
// Reproduced bit for bit in fir6_model.py, so Python can regenerate any stream
// this file drives. Chosen for that reason alone: it is four lines in both
// languages with no library behind it to disagree about.

inline uint64_t sm64(uint64_t &s) {
    uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

// One draw per value: uniform over the whole signed 8-bit alphabet, -128..+127
// inclusive, which is the alphabet FIR-RANGE-001's bound is stated over.
inline int8_t draw_i8(uint64_t &s) { return static_cast<int8_t>(sm64(s) & 0xFF); }

// Draw one stream: length, then the six coefficients in load order (tap 0
// first, IO-COEF-001), then the samples. fir6_model.py draws in this order.
inline int draw_stream(uint64_t &s, int min_len, int max_len,
                       int8_t *coefs, int8_t *xs) {
    const int span = max_len - min_len + 1;
    const int len = min_len + static_cast<int>(sm64(s) % static_cast<uint64_t>(span));
    for (int k = 0; k < MAX_TAPS; ++k) coefs[k] = draw_i8(s);
    for (int n = 0; n < len; ++n) xs[n] = draw_i8(s);
    return len;
}

// ── The golden model, FIR-TF-001 ──────────────────────────────────────────
// y[n] = SUM over k = 0..5 of c[k] * x[n-k], with x[m] = 0 for m < 0. int64
// rather than int32 on purpose: an exact-arithmetic reference must not be able
// to wrap where the hardware would, or it would agree with a broken DUT.

void fir6_golden_stream(const int8_t *c, const int8_t *x, int len, int64_t *y) {
    for (int n = 0; n < len; ++n) {
        int64_t acc = 0;
        for (int k = 0; k < MAX_TAPS && k <= n; ++k)
            acc += static_cast<int64_t>(c[k]) * static_cast<int64_t>(x[n - k]);
        y[n] = acc;
    }
}

// ── VER-STIM-001's `reset`, under IO-RST-001's protocol ──────────────────
// N cycles of rst, then N cycles with x_valid and c_shift low: the reset tree
// is timed as an N-cycle path (D-0026), so a register may leave reset up to
// N - 1 cycles after its neighbour, and nothing may be presented until every
// one of them has. fir6_model.reset_cycles() is the same pattern.
template <class D>
void reset(D &dut, uint8_t *yv, int32_t *yd) {
    for (int i = 0; i < RESET_CYCLES; ++i) dut.cycle(1, 0, 0, 0, 0, yv, yd);
    for (int i = 0; i < RESET_CYCLES; ++i) dut.cycle(0, 0, 0, 0, 0, yv, yd);
}

// ── Modes ─────────────────────────────────────────────────────────────────

int die(const char *what) { std::fprintf(stderr, "fir6_sim: %s\n", what); return 2; }

// `run`: <int64 n> then n records of {rst, x_valid, x_data, c_shift, c_in}.
// Writes <int64 protocol_violations>, n bytes of y_valid, n*4 bytes of int32
// y_data. A protocol violation is c_shift and x_valid high together outside
// reset, which IO-COEF-003 forbids — counted rather than resolved, because
// that clause says a violation must be flagged and not given a defined result.
int mode_run(const char *stim_path, const char *out_path) {
    std::FILE *fi = std::fopen(stim_path, "rb");
    if (!fi) return die("cannot open stimulus file");
    int64_t n = 0;
    if (std::fread(&n, sizeof n, 1, fi) != 1 || n < 0) { std::fclose(fi); return die("bad stimulus header"); }

    std::vector<uint8_t> rec(static_cast<size_t>(n) * 5);
    if (n && std::fread(rec.data(), 1, rec.size(), fi) != rec.size()) { std::fclose(fi); return die("short stimulus"); }
    std::fclose(fi);

    std::vector<uint8_t> y_valid(static_cast<size_t>(n));
    std::vector<int32_t> y_data(static_cast<size_t>(n));
    int64_t violations = 0;

    Dut dut;
    for (int64_t i = 0; i < n; ++i) {
        const uint8_t *r = &rec[static_cast<size_t>(i) * 5];
        if (r[1] && r[3] && !r[0]) ++violations;              // IO-COEF-003
        dut.cycle(r[0], r[1], static_cast<int8_t>(r[2]), r[3], static_cast<int8_t>(r[4]),
                  &y_valid[static_cast<size_t>(i)], &y_data[static_cast<size_t>(i)]);
    }

    std::FILE *fo = std::fopen(out_path, "wb");
    if (!fo) return die("cannot open result file");
    std::fwrite(&violations, sizeof violations, 1, fo);
    if (n) {
        std::fwrite(y_valid.data(), 1, y_valid.size(), fo);
        std::fwrite(y_data.data(), sizeof(int32_t), y_data.size(), fo);
    }
    std::fclose(fo);
    return 0;
}

// `stimulus`: the PRNG's own output, so Python can check its transcription of
// splitmix64 against this one before believing anything `golden` reports.
// Writes <int64 streams> then, per stream, <int32 len><6 coef bytes><len samples>.
int mode_stimulus(uint64_t seed, int64_t streams, int min_len, int max_len,
                  const char *out_path) {
    std::FILE *fo = std::fopen(out_path, "wb");
    if (!fo) return die("cannot open stimulus output");
    std::fwrite(&streams, sizeof streams, 1, fo);

    uint64_t s = seed;
    std::vector<int8_t> xs(static_cast<size_t>(max_len));
    int8_t coefs[MAX_TAPS];
    for (int64_t i = 0; i < streams; ++i) {
        int32_t len = draw_stream(s, min_len, max_len, coefs, xs.data());
        std::fwrite(&len, sizeof len, 1, fo);
        std::fwrite(coefs, 1, MAX_TAPS, fo);
        std::fwrite(xs.data(), 1, static_cast<size_t>(len), fo);
    }
    std::fclose(fo);
    return 0;
}

// `golden`: VER-GOLD-001 at its stated scale. Each stream is the protocol's
// reset (IO-RST-001: N cycles of rst and N idle, 2N = 4 cycles since D-0026,
// one cycle of rst before it), six c_shift cycles carrying c[0]..c[5]
// (IO-COEF-001), a drain of PROLOGUE accepted zero samples (DEF-DRAIN-001,
// since D-0028), `len` accepted samples, and LATENCY tail cycles to observe the
// last results (FIR-LAT-001, VER-BULK-001): 2N + 6 + 5 + L + len cycles,
// 21 + len since D-0028 (16 + len since D-0026, 7 + L + len before it).
//
// Reset and drain before every stream are what make each stream independent and
// put the zero-padded start-up of FIR-RESET-001 in every one of them. The reset
// clears the coefficients and the valid pipeline; since D-0028 it leaves the
// accumulators holding the previous stream's partial sums, and the drain is
// what walks them out. Its results carry y_valid and are checked for it, and
// their values are not compared; y[0] of the stream is compared like any other.
int mode_golden(uint64_t seed, int64_t streams, int min_len, int max_len,
                const char *fail_path) {
    uint64_t s = seed;
    Dut dut;

    std::vector<int8_t>  xs(static_cast<size_t>(max_len));
    std::vector<int64_t> want(static_cast<size_t>(max_len));
    std::vector<int32_t> got(static_cast<size_t>(max_len + PROLOGUE));
    int8_t coefs[MAX_TAPS];

    int64_t results = 0, mismatches = 0, valid_errors = 0;
    int64_t fail_stream = -1;
    int fail_len = 0;
    int8_t fail_coefs[MAX_TAPS] = {0};
    std::vector<int8_t>  fail_xs(static_cast<size_t>(max_len));
    std::vector<int32_t> fail_got(static_cast<size_t>(max_len));

    for (int64_t i = 0; i < streams; ++i) {
        const int len = draw_stream(s, min_len, max_len, coefs, xs.data());
        fir6_golden_stream(coefs, xs.data(), len, want.data());

        bool bad = false;
        uint8_t yv; int32_t yd;
        reset(dut, &yv, &yd);                                     // IO-RST-001, ARCH-RESET-001
        for (int k = 0; k < MAX_TAPS; ++k) {
            dut.cycle(0, 0, 0, 1, coefs[k], &yv, &yd);            // IO-COEF-001
            // No load cycle follows an accepted sample, so none of them may
            // present a result (FIR-LAT-001, IO-RES-001).
            if (yv) { ++valid_errors; bad = true; }
        }
        // The drain's samples come first: accepted sample n is the drain's for
        // n < PROLOGUE and x[n - PROLOGUE] after it. Sample n is presented in
        // cycle n and its result in cycle n + LATENCY, counted across the
        // samples and the tail; y_valid must be high in exactly those cycles
        // (IO-RES-001).
        const int accepted = PROLOGUE + len;
        for (int t = 0; t < accepted + LATENCY; ++t) {
            const bool sample = t < accepted;
            const int8_t x = (sample && t >= PROLOGUE) ? xs[t - PROLOGUE] : 0;
            dut.cycle(0, sample ? 1 : 0, x, 0, 0, &yv, &yd);
            const int n = t - LATENCY;
            if (n >= 0) {
                if (!yv) { ++valid_errors; bad = true; }
                got[n] = yd;
            } else if (yv) { ++valid_errors; bad = true; }
        }

        for (int n = 0; n < len; ++n) {
            ++results;
            if (static_cast<int64_t>(got[PROLOGUE + n]) != want[n]) { ++mismatches; bad = true; }
        }
        if (bad && fail_stream < 0) {
            fail_stream = i;
            fail_len = len;
            std::memcpy(fail_coefs, coefs, MAX_TAPS);
            std::memcpy(fail_xs.data(), xs.data(), static_cast<size_t>(len));
            std::memcpy(fail_got.data(), got.data() + PROLOGUE, static_cast<size_t>(len) * sizeof(int32_t));
        }
    }

    std::printf("streams=%lld results=%lld mismatches=%lld valid_errors=%lld "
                "cycles=%lld fail_stream=%lld\n",
                static_cast<long long>(streams), static_cast<long long>(results),
                static_cast<long long>(mismatches), static_cast<long long>(valid_errors),
                static_cast<long long>(dut.clocks),
                static_cast<long long>(fail_stream));

    std::FILE *fo = std::fopen(fail_path, "wb");
    if (!fo) return die("cannot open failure file");
    std::fwrite(&fail_stream, sizeof fail_stream, 1, fo);
    int32_t len32 = fail_len;
    std::fwrite(&len32, sizeof len32, 1, fo);
    std::fwrite(fail_coefs, 1, MAX_TAPS, fo);
    if (fail_len) {
        std::fwrite(fail_xs.data(), 1, static_cast<size_t>(fail_len), fo);
        std::fwrite(fail_got.data(), sizeof(int32_t), static_cast<size_t>(fail_len), fo);
    }
    std::fclose(fo);
    return (mismatches || valid_errors) ? 1 : 0;
}

// ── activity: the same traffic, recorded ──────────────────────────────────
//
// Writes a VCD of the block being driven, for `hdl/scripts/power.sh` to hand to
// OpenSTA's `read_power_activities`. Without one, a power number rests on the
// tool's DEFAULT toggle assumption, which is a guess about this design that
// nobody made and nobody checked.
//
// It drives VER-BULK-001's trace exactly — the protocol's reset, a six-cycle coefficient
// load, the drain, `len` accepted samples, LATENCY tail cycles — from the same `draw_stream`
// and the same seed as `golden`. That is the point rather than a convenience:
// the switching this records is the switching the oracle proved the netlist
// correct over, so the power figure and the conformance verdict describe one
// run of one design, not two different workloads.
//
// It checks nothing. `golden` is what checks, over 10^6 streams; this drives a
// few hundred, because a VCD is ~2 KB per cycle of gate netlist and the
// activity ratios converge long before the stream count does.
#if VM_TRACE
int mode_activity(uint64_t seed, int64_t streams, int min_len, int max_len,
                  const char *vcd_path, int64_t period_ps) {
    Verilated::traceEverOn(true);
    uint64_t s = seed;
    Dut dut;
    VerilatedVcdC tfp;
    dut.half = static_cast<uint64_t>(period_ps / 2);
    if (dut.half == 0) return die("clock period must be at least 2 ps of VCD time");
    dut.top.trace(&tfp, 99);
    tfp.open(vcd_path);
    if (!tfp.isOpen()) return die("cannot open the VCD for writing");
    dut.tfp = &tfp;

    std::vector<int8_t> xs(static_cast<size_t>(max_len));
    int8_t coefs[MAX_TAPS];
    uint8_t yv; int32_t yd;
    int64_t samples = 0;

    for (int64_t i = 0; i < streams; ++i) {
        const int len = draw_stream(s, min_len, max_len, coefs, xs.data());
        reset(dut, &yv, &yd);                                     // IO-RST-001, ARCH-RESET-001
        for (int k = 0; k < MAX_TAPS; ++k)
            dut.cycle(0, 0, 0, 1, coefs[k], &yv, &yd);            // IO-COEF-001
        for (int n = 0; n < PROLOGUE; ++n)
            dut.cycle(0, 1, 0, 0, 0, &yv, &yd);                   // drain: DEF-DRAIN-001
        for (int n = 0; n < len; ++n)
            dut.cycle(0, 1, xs[n], 0, 0, &yv, &yd);
        for (int t = 0; t < LATENCY; ++t)
            dut.cycle(0, 0, 0, 0, 0, &yv, &yd);                   // tail: FIR-LAT-001
        samples += PROLOGUE + len;                                // accepted, the drain included
    }
    tfp.close();

    std::printf("streams=%lld cycles=%lld samples=%lld period_ps=%lld vcd=%s\n",
                static_cast<long long>(streams),
                static_cast<long long>(dut.clocks),
                static_cast<long long>(samples),
                static_cast<long long>(period_ps), vcd_path);
    return 0;
}
#endif

}  // namespace

int main(int argc_all, char **argv_all) {
    Verilated::commandArgs(argc_all, argv_all);
    // Verilog plusargs (`+rst_seed=<n>`, read by the reset-skew register of
    // IO-RST-001's test) are Verilated's; the modes see the rest.
    std::vector<char *> args;
    for (int i = 0; i < argc_all; ++i)
        if (i == 0 || argv_all[i][0] != '+') args.push_back(argv_all[i]);
    const int argc = static_cast<int>(args.size());
    char **argv = args.data();
    if (argc < 2) return die("usage: fir6_sim run|stimulus|golden ...");

    if (!std::strcmp(argv[1], "run")) {
        if (argc != 4) return die("usage: fir6_sim run <stim> <out>");
        return mode_run(argv[2], argv[3]);
    }
    if (!std::strcmp(argv[1], "stimulus")) {
        if (argc != 7) return die("usage: fir6_sim stimulus <seed> <streams> <min> <max> <out>");
        return mode_stimulus(std::strtoull(argv[2], nullptr, 10), std::strtoll(argv[3], nullptr, 10),
                             std::atoi(argv[4]), std::atoi(argv[5]), argv[6]);
    }
    if (!std::strcmp(argv[1], "golden")) {
        if (argc != 7) return die("usage: fir6_sim golden <seed> <streams> <min> <max> <fail>");
        return mode_golden(std::strtoull(argv[2], nullptr, 10), std::strtoll(argv[3], nullptr, 10),
                           std::atoi(argv[4]), std::atoi(argv[5]), argv[6]);
    }
    if (!std::strcmp(argv[1], "activity")) {
#if VM_TRACE
        if (argc != 8) return die("usage: fir6_sim activity <seed> <streams> <min> <max> <vcd> <period_ps>");
        return mode_activity(std::strtoull(argv[2], nullptr, 10), std::strtoll(argv[3], nullptr, 10),
                             std::atoi(argv[4]), std::atoi(argv[5]), argv[6],
                             std::strtoll(argv[7], nullptr, 10));
#else
        return die("this binary was built without --trace, so it can write no VCD; "
                   "rebuild with FIR6_VERILATOR_ARGS=--trace (hdl/scripts/power.sh does)");
#endif
    }
    return die("unknown mode");
}
