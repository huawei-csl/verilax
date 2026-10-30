#!/usr/bin/env python3
"""Run every analysis the reduced clusters can answer today, and record it.

TODO #R9's paper (designs/mempool/reports/paper/) draws its reduced-cluster
figures and tables from the record this script writes, data/runs.json; no
number in the paper is typed in by hand.

What runs, on each 16-core reduced cluster of tests/README.md:

  latency        tests/sw/latency.c: zero-load round trip, own tile / group / remote
  <kernel>       the five kernels of sw/kernels/ on every core, instrumented (below)
  <kernel>_solo  the same binary's work for core 0 alone, every other core asleep:
                 the idealized single core of VER-IDEAL-001 / D-0021 item 5. It is
                 <kernel>'s own image with one L2 word, r9_solo, set to 1, so both
                 runs execute the same code at the same addresses (TODO #149: a
                 separately compiled solo binary moved axpy's loop across an L0
                 line and slowed the baseline by about 5 %)
  <kernel>_db    the double-buffered variants, with every round's phases timed
  <app>          the applications of sw/apps/, unmodified (they time themselves)

The instrumentation never touches sw/kernels/: the kernels are copied under
build/r9-paper/, and kernel.h and dbuf.h in the copy gain a few CSR reads
(minstret, mcycle) whose results go to L2 outside the timed region where
they can. Every edit is an exact text substitution that must match once, so a
change to the kernels' harness stops this script instead of measuring
something else. Sizes, flags and the timed region are the kernels' own.

    python3 designs/mempool/reports/paper/scripts/measure.py [--jobs 8]

With --configs g4t16c4 --out data/runs256.json, the same runs on the full
256-core cluster (TODO #141p): Table I and Figs. 13-15 at the paper's size.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
DESIGN = PAPER.parents[1]
REPO = DESIGN.parents[1]
sys.path.insert(0, str(DESIGN / "tests"))
import mempool_sim as ms  # noqa: E402

CONFIGS = ("g4t2c2", "g1t4c4", "g2t2c4")
APP_CONFIGS = ("g4t2c2", "g1t4c4", "g4t16c4")   # tests/test_apps.py's, and the full cluster
KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")
CLASSES = ("compute", "control", "sync", "icache", "lsu", "raw")   # runtime.h's CNT_* order

# --- the instrumentation, as exact substitutions into copies ---------------

KERNEL_H = [
    ("L1 volatile uint32_t kernel_t0, kernel_t1;\n",
     """L1 volatile uint32_t kernel_t0, kernel_t1;

// --- R9 instrumentation (reports/paper/scripts/measure.py); in L2 ---
uint32_t r9_ir0[NUM_CORES], r9_ir1[NUM_CORES], r9_fin[NUM_CORES];
volatile uint32_t r9_solo = 7;                       // 1 in a solo run (solo_image sets it)
volatile uint32_t r9_solo_done = 7;                  // 1 once core 0 is done
L1 volatile uint32_t r9_solo_l1;                     // r9_solo where core 0 reads it locally
volatile uint32_t r9_db_on = 7;                      // 1 in a double-buffered run
uint32_t r9_db_arr[4 * NUM_CORES], r9_db_last[4], r9_db_wake[4], r9_db_start;
uint32_t r9_c0[CNT_N * NUM_CORES], r9_c1[CNT_N * NUM_CORES];   // VER-CNT-001's classes
"""),
    # region_begin: instret before the barrier (its store is then outside the
    # timed region); in a solo run every core but 0 sleeps until 0 is done.
    # Solo is a run-time switch, read where it costs the timed region
    # nothing: into a local before the barrier, and by core 0 from its own
    # bank at the end
    ("""static inline void region_begin(uint32_t id) {
  barrier();
  if (id == 0) kernel_t0 = rdcycle();
}""",
     """static inline void region_begin(uint32_t id) {
  r9_ir0[id] = rdinstret();
  rdcounters(&r9_c0[CNT_N * id]);
  uint32_t solo = r9_solo;
  if (id == 0) r9_solo_l1 = solo;
  fence();
  barrier();
  if (id == 0) kernel_t0 = rdcycle();
  else if (solo == 1) while (r9_solo_done != 1) asm volatile("wfi" ::: "memory");
}"""),
    # region_end: each core's own finish before the barrier, instret after it
    ("""static inline void region_end(uint32_t id) {
  barrier();
  if (id == 0) kernel_t1 = rdcycle();
}""",
     """static inline void region_end(uint32_t id) {
  uint32_t f = rdcycle();
  if (id == 0 && r9_solo_l1 == 1) {
    kernel_t1 = f;
    r9_fin[0] = f;
    r9_solo_done = 1;
    fence();
    for (uint32_t c = 1; c < NUM_CORES; c++) *CTRL_WAKE = c;
    barrier();
  } else {
    barrier();
    if (id == 0) kernel_t1 = rdcycle();
    if (r9_solo != 1) r9_fin[id] = f;
  }
  r9_ir1[id] = rdinstret();
  rdcounters(&r9_c1[CNT_N * id]);
  fence();
}"""),
    ("""  barrier();
  if (id != 0) return 0;
  uint32_t cyc = kernel_t1 - kernel_t0;""",
     """  barrier();
  if (id != 0) return 0;
  {
    uint32_t ir = 0, fs = 0, fm = 0;
    for (uint32_t i = 0; i < NUM_CORES; i++) {
      ir += r9_ir1[i] - r9_ir0[i];
      uint32_t f = r9_fin[i] - kernel_t0; fs += f; if (f > fm) fm = f;
    }
    puts_("R9 instret "); putu(ir); puts_(" fin_sum "); putu(fs); puts_(" fin_max "); putu(fm);
    puts_(" fin0 "); putu(r9_fin[0] - kernel_t0); puts_("\\n");
    if (r9_db_on != 1 && r9_solo != 1) {
      // each class's cycles from just before the first barrier to just after
      // the last; pad is how many of them lie outside kernel_t0..kernel_t1
      uint32_t pad = 0;
      puts_("R9 cnt");
      for (uint32_t k = 0; k < CNT_N; k++) {
        uint32_t s = 0;
        for (uint32_t i = 0; i < NUM_CORES; i++) s += r9_c1[CNT_N * i + k] - r9_c0[CNT_N * i + k];
        puts_(" "); putu(s);
      }
      for (uint32_t i = 0; i < NUM_CORES; i++) {
        uint32_t b = 0, e = 0;
        for (uint32_t k = 0; k < CNT_N; k++) { b += r9_c0[CNT_N * i + k]; e += r9_c1[CNT_N * i + k]; }
        pad += (kernel_t0 - b) + (e - kernel_t1);
      }
      puts_(" pad "); putu(pad); puts_("\\n");
    }
    if (r9_db_on == 1) {
      puts_("R9DB start "); putu(r9_db_start - kernel_t0);
      for (uint32_t r = 0; r < 4; r++) {
        uint32_t s = 0;
        for (uint32_t i = 0; i < NUM_CORES; i++) s += r9_db_arr[r * NUM_CORES + i] - kernel_t0;
        puts_(" | r"); putu(r); puts_(" arr_sum "); putu(s);
        puts_(" last "); putu(r9_db_last[r] - kernel_t0); puts_(" wake "); putu(r9_db_wake[r] - kernel_t0);
      }
      puts_("\\n");
    }
  }
  uint32_t cyc = kernel_t1 - kernel_t0;"""),
]

DBUF_H = [
    ("""static void round_barrier(uint32_t r) {
  uint32_t n = __atomic_fetch_add(&db_count, 1, __ATOMIC_ACQ_REL);
  if (n == NUM_CORES - 1) {
    db_count = 0;
""",
     """#if ROUNDS != 4
#error "R9 instrumentation assumes four rounds"
#endif
static void round_barrier(uint32_t r) {
  r9_db_arr[r * NUM_CORES + hartid()] = rdcycle();
  uint32_t n = __atomic_fetch_add(&db_count, 1, __ATOMIC_ACQ_REL);
  if (n == NUM_CORES - 1) {
    r9_db_last[r] = rdcycle();
    db_count = 0;
"""),
    ("""    *CTRL_WAKE = 0xffffffffu;
  }
  asm volatile("wfi" ::: "memory");
}

// the initial""",
     """    *CTRL_WAKE = 0xffffffffu;
  }
  asm volatile("wfi" ::: "memory");
  if (hartid() == 0) r9_db_wake[r] = rdcycle();
  if (r == ROUNDS - 1) r9_ir1[hartid()] = rdinstret();
}

// the initial"""),
    ("""    dma_wait(in_id[0]);
  }
  barrier();
}""",
     """    dma_wait(in_id[0]);
  }
  barrier();
  if (id == 0) { r9_db_start = rdcycle(); r9_db_on = 1; }
  r9_ir0[id] = rdinstret();
}"""),
]


def patch(text: str, subs, what: str) -> str:
    for old, new in subs:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"measure.py: {what} changed; an anchor matches {n} times:\n{old}")
        text = text.replace(old, new)
    return text


def overlay(dst: Path) -> Path:
    """sw/kernels/ copied to dst with the instrumentation in."""
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(ms.KERNELS_DIR, dst)
    (dst / "kernel.h").write_text(patch((dst / "kernel.h").read_text(), KERNEL_H, "kernel.h"))
    (dst / "dbuf.h").write_text(patch((dst / "dbuf.h").read_text(), DBUF_H, "dbuf.h"))
    return dst


def solo_image(hexf: Path) -> Path:
    """<k>.hex with r9_solo set to 1, as <k>_solo.hex: the same binary, run solo."""
    elf = hexf.with_suffix(".elf")
    syms = subprocess.run([f"{ms.CROSS}nm", str(elf)], text=True, capture_output=True,
                          check=True).stdout
    m = re.search(r"^([0-9a-f]+) [dDgG] r9_solo$", syms, re.M)
    if not m:
        raise SystemExit(f"measure.py: no r9_solo in {elf}")
    i = (int(m.group(1), 16) - 0x8000_0000) // 4         # the image starts at the L2's base
    words = hexf.read_text().split()
    if words[i] != "00000007":
        raise SystemExit(f"measure.py: {hexf} word {i} is {words[i]}, not r9_solo's initial 7")
    words[i] = "00000001"
    out = hexf.with_name(f"{hexf.stem}_solo.hex")
    out.write_text("\n".join(words) + "\n")
    return out


# --- parsing -----------------------------------------------------------------

def num(pat: str, text: str) -> int | None:
    m = re.search(pat, text)
    return int(m.group(1)) if m else None


def parse(kind: str, name: str, cfg: ms.Config, rc: int, out: str) -> dict:
    rec = {"program": name, "config": cfg.name, "cores": cfg.num_cores, "exit": rc,
           "ok": rc == 0 and "EOC 0" in out,
           "output": [l for l in out.splitlines() if not l.startswith("- ")]}
    if kind == "latency":
        rec["latency"] = {m.group(1): int(m.group(2))
                          for m in re.finditer(r"latency (\S+) (\d+) cycles", out)}
    elif kind == "kernel":
        rec["cycles"] = num(r"cycles (\d+) ops", out)
        rec["ops"] = num(r" ops (\d+) ", out)
        rec["self_check"] = " ok " in out
        rec["instret"] = num(r"R9 instret (\d+)", out)
        rec["fin_sum"] = num(r"fin_sum (\d+)", out)
        rec["fin_max"] = num(r"fin_max (\d+)", out)
        rec["fin0"] = num(r"fin0 (\d+)", out)
        m = re.search(r"R9 cnt (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) pad (\d+)", out)
        if m:   # VER-CNT-001's six classes, summed over the cores (D-0035)
            rec["classes"] = dict(zip(CLASSES, map(int, m.groups()[:6])))
            rec["classes_pad"] = int(m.group(7))
        m = re.search(r"R9DB start (\d+)(.*)", out)
        if m:
            rec["db"] = {"start": int(m.group(1)), "rounds": [
                {"arr_sum": int(a), "last": int(b), "wake": int(c)}
                for a, b, c in re.findall(r"arr_sum (\d+) last (\d+) wake (\d+)", m.group(2))]}
    elif kind == "app":
        rec["parallel"] = num(r"parallel (\d+)", out)
        rec["serial"] = num(r"serial (\d+)", out)
        rec["self_check"] = " ok" in out
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", type=Path, default=PAPER / "data" / "runs.json")
    ap.add_argument("--configs", nargs="+", default=list(CONFIGS))
    # at 256 cores the model runs ~1k cycles/s and raytrace's serial reference
    # alone is ~33M cycles: g4t16c4 wants --max-cycles 60000000 --timeout 50000
    ap.add_argument("--max-cycles", type=int, default=20_000_000)
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per run")
    a = ap.parse_args(argv)

    sims = {c: ms.build_sim(ms.Config.parse(c)) for c in a.configs}   # in build/sim, as the tests do
    ms.BUILD = DESIGN / "build" / "r9-paper"                        # the instrumented programs apart
    ms.KERNELS_DIR = overlay(ms.BUILD / "kernels-instr")

    jobs = []
    for c in a.configs:
        cfg = ms.Config.parse(c)
        jobs.append(("latency", "latency", cfg, ms.build_program("latency", cfg)))
        for k in KERNELS:
            hexf = ms.build_program(k, cfg, kernel=True)
            jobs.append(("kernel", k, cfg, hexf))
            jobs.append(("kernel", f"{k}_solo", cfg, solo_image(hexf)))
            jobs.append(("kernel", f"{k}_db", cfg, ms.build_program(f"{k}_db", cfg, kernel=True)))
        if c in APP_CONFIGS:
            for app in ms.APPS:
                jobs.append(("app", app, cfg, ms.build_program(app, cfg, app=True)))

    def one(j):
        kind, name, cfg, hexf = j
        try:
            rc, out = ms.run(sims[cfg.name], hexf, max_cycles=a.max_cycles, timeout=a.timeout)
        except subprocess.TimeoutExpired:
            rc, out = -1, f"timed out after {a.timeout} s"
        print(f"  {cfg.name:7s} {name:12s} exit {rc}", flush=True)
        return parse(kind, name, cfg, rc, out)

    # the applications first: they are the longest, and the pool drains in order
    order = sorted(range(len(jobs)), key=lambda i: jobs[i][0] != "app")
    with ThreadPoolExecutor(a.jobs) as pool:
        done = dict(zip(order, pool.map(one, [jobs[i] for i in order])))
    runs = [done[i] for i in range(len(jobs))]

    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO,
                          text=True, capture_output=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "designs/mempool/hw",
                            "designs/mempool/sw", "designs/mempool/tests"], cwd=REPO,
                           text=True, capture_output=True).stdout.strip()
    rec = {"written_by": "designs/mempool/reports/paper/scripts/measure.py",
           "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "commit": head, "rtl_sw_dirty": bool(dirty),
           "simulator": subprocess.run(["verilator", "--version"], text=True,
                                       capture_output=True).stdout.strip(),
           "runs": runs}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=1) + "\n")
    bad = [f"{r['config']}/{r['program']}" for r in runs if not r["ok"]]
    print(f"wrote {a.out}: {len(runs)} runs, {len(bad)} not ok {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
