// Histogram equalization in Halide (RT-APP-001, RT-HAL-001, D-0029): the
// histogram (a reduction, one partial histogram per strip of hstrip rows in
// parallel with rfactor, merged serially), its
// cumulative distribution (a serial scan of 256 bins), and the image remapped
// through it (parallel over rows). Emitted through Halide's C backend, since
// its RISC-V backend demands the vector extension (D-0029 item 4); gen.sh
// writes histeq_pipeline.c and .h, which are committed.
#include "Halide.h"
using namespace Halide;

int main(int argc, char **argv) {
  if (argc != 2) { fprintf(stderr, "usage: %s <output prefix>\n", argv[0]); return 1; }
  ImageParam in(UInt(8), 2, "in");
  Param<int> strip{"strip"};                        // the output: rows per parallel task
  Param<int> hstrip{"hstrip"};                      // the histogram: rows per partial histogram
  Var x("x"), y("y"), i("i"), u("u");
  const Expr w = in.dim(0).extent(), h = in.dim(1).extent();

  Func hist("hist");
  RDom r(0, w, 0, h);
  hist(i) = 0;
  hist(clamp(cast<int>(in(r.x, r.y)), 0, 255)) += 1;

  Func cdf("cdf");
  RDom b(1, 255);
  cdf(i) = hist(0);
  cdf(b) = cdf(b - 1) + hist(b);

  Func out("out");
  const Expr total = w * h, lo = cdf(0);
  out(x, y) = cast<uint8_t>(clamp((cdf(cast<int>(in(x, y))) - lo) * 255 / max(total - lo, 1), 0, 255));

  // schedule: partial histograms per strip in parallel, the scan serial, the
  // output's strips in parallel
  RVar ro("ro"), ri("ri");
  // every buffer on the heap — the runtime's pool in the SPM: a core's stack is
  // 1 KiB at four cores per tile, and 256 bins are 1 KiB alone
  hist.compute_root().store_in(MemoryType::Heap);
  hist.update().split(r.y, ro, ri, hstrip).rfactor(ro, u).compute_root().store_in(MemoryType::Heap)
      .update().parallel(u);
  cdf.compute_root().store_in(MemoryType::Heap);
  out.split(y, y, i, strip).parallel(y);

  Target t("riscv-32-noos-no_runtime");
  const std::string p = argv[1];
  out.compile_to_c(p + ".c", {in, strip, hstrip}, "histeq", t);
  out.compile_to_header(p + ".h", {in, strip, hstrip}, "histeq", t);
  return 0;
}
