#!/usr/bin/env python3
"""mkH264Mit's routed netlist against the golden model: the gate-level gate,
and the activity run its power is annotated with.

    mit_driver.py --netlist <6_final.v> --out <dir>      # the gate at gate level
    mit_driver.py --netlist <v> --out <dir> --vcd <vcd> --period-ticks <n> --timescale <ts>
                                                         # hdl/scripts/power.sh --driver

**What is simulated** is upstream's harness, mkTHMit (bsv/mkTHMit.bsv: the input
generator reading input.hex, the frame buffer, the sample printer) with the
netlist in place of mkH264Mit's Verilog, under Verilator with the ASAP7 cell
models (hdl/scripts/asap7-cells.sh) and the five macros' models (pnr/verilog/),
clocked by verilog/mit_tb.v. Everything but the block is what build.sh compiled
into $MIT_RTL (default designs/h264/build/experiments/mit-baseline/rtl).

**The gate** is hw/baseline/sim.py's judgement, every sample of every frame
equal to the golden model (tests/h264_model.py): its matrix at one seed a row,
and its subset (VER-STREAM-001's corpus streams within the baseline's subset)
without 1920 x 1088, whose 4.2 M cycles the RTL gate covers. A difference fails
the netlist, and no power figure is printed for it.

**The power workload** is `qcif-11x9` within the subset: 176 x 144, four
pictures (an IDR and three P), every one of the 99 macroblocks of every
picture decoded and checked, traced from the first cycle after reset to the
harness's own end (`CYCLES`). The last line names the scope power.sh reads the
VCD under: `scope=mit_tb/th/h264 ... cycles=<n>`.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "designs" / "h264" / "hw" / "baseline"))
sys.path.insert(0, str(REPO / "designs" / "h264" / "tests"))
import h264_corpus as C   # noqa: E402
import h264_gen as G      # noqa: E402
import h264_model as M    # noqa: E402
import sim as S           # noqa: E402  hw/baseline/sim.py: MATRIX, SMALL, subset()

RTL = Path(os.environ.get("MIT_RTL") or REPO / "designs" / "h264" / "build" / "experiments" / "mit-baseline" / "rtl")
TB = HERE / "verilog" / "mit_tb.v"
BSC_TC = REPO / "hdl" / "scripts" / "bsc-toolchain.sh"
POWER_STREAM = "qcif-11x9"
GATE_SKIP = ("1080-120x68",)
CYCLE_CAP = 20_000_000


def cell_models(derive: Path, vt: str) -> list[Path]:
    script = ('REPO_DIR="$1"; . "$1/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              '. "$1/hdl/scripts/asap7-cells.sh"; '
              'asap7_cell_models "$1" "$2" "$3" || exit 1; printf "%s\\n" "${ASAP7_CELL_V[@]}"')
    out = subprocess.run(["bash", "-c", script, "cells", str(REPO), str(derive), vt],
                         text=True, capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"mit_driver: no ASAP7 cell models: {out.stderr.strip()}")
    return [Path(p) for p in out.stdout.split()]


def build(out: Path, netlist: Path, half: int, timescale: str | None, trace: bool) -> Path:
    """mkTHMit with `netlist` as mkH264Mit, under Verilator; returns the executable."""
    bsvlib = subprocess.run([str(BSC_TC), "run", "sh", "-c", 'printf %s "$BLUESPECDIR"'],
                            text=True, capture_output=True, check=True).stdout + "/Verilog"
    macros = [l.strip() for l in (RTL / "mkH264Mit.macros.f").read_text().splitlines() if l.strip()]
    obj = out / "obj"
    cmd = ["verilator", "--binary", "--timing", "-O3", "-j", str(min(16, os.cpu_count() or 1)),
           "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-MULTIDRIVEN", "-Wno-PINMISSING",
           "--x-assign", "0", "--x-initial", "0",
           "--top-module", "mit_tb", f"-GHALF={half}",
           "-y", str(RTL / "verilog"), "-y", str(HERE / "verilog"), "-y", bsvlib, "+libext+.v",
           str(TB), str(netlist.resolve()), *map(str, cell_models(out / "cells", "RVT")), *macros,
           "--Mdir", str(obj), "-o", "../mit_sim"]
    if trace:
        cmd[1:1] = ["--trace", "--trace-underscore"]
    if timescale:
        cmd[1:1] = ["--timescale", f"{timescale}/{timescale}"]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "verilator.log", "w") as log:
        if subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT).returncode != 0:
            raise SystemExit(f"mit_driver: verilator failed — {out / 'verilator.log'}")
    return out / "mit_sim"


def run(exe: Path, stream: bytes, vcd: Path | None = None) -> tuple[bytes, list[str], int]:
    """The harness on `stream` to its own end: the samples it printed, its first
    ERROR lines and the cycles it ran."""
    with tempfile.TemporaryDirectory(prefix="mit-driver-") as wd:
        Path(wd, "input.hex").write_text("".join(f"{b:02x}\n" for b in stream))
        Path(wd, "input_size.hex").write_text(f"{len(stream):08x}\n")
        cmd = [str(exe)] + ([f"+vcd={vcd}"] if vcd else [])
        p = subprocess.Popen(cmd, cwd=wd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1 << 20)
        out, errs, cycles = bytearray(), [], 0
        assert p.stdout is not None
        for line in p.stdout:
            if line.startswith(b"OUT "):
                out.append(int(line[4:6], 16))
            elif line.startswith(b"ERROR") and len(errs) < 5:
                errs.append(line.decode(errors="replace").strip())
            elif line.startswith(b"CYCLES "):
                cycles = int(line[7:])
            elif line.startswith(b"CCLCycleCount ") and int(line[14:]) > CYCLE_CAP:
                errs.append(f"stopped at {CYCLE_CAP} cycles")
                break
        p.kill()
        p.wait()
    return bytes(out), errs, cycles


def judge(stream: bytes, got: bytes, errs: list[str]) -> tuple[bool, str]:
    frames = [e for e in M.Model().decode(stream) if isinstance(e, M.Announce)]
    want = b"".join(f.y + f.cb + f.cr for f in frames)
    if got == want:
        return True, f"{len(frames)} frames equal"
    n = min(len(got), len(want))
    first = next((i for i in range(n) if got[i] != want[i]), n)
    size = len(want) // max(len(frames), 1)
    return False, (f"{len(got)} of {len(want)} samples; first difference in frame {first // size}, "
                   f"sample {first % size}" + (f"; {errs[0]}" if errs else ""))


def gate(exe: Path) -> int:
    bad = 0
    for name, extra in S.MATRIX:
        stream, _ = G.generate(G.Config(**{**S.SMALL, **extra}), 1)
        got, errs, cycles = run(exe, stream)
        ok, why = judge(stream, got, errs)
        bad += not ok
        print(f"matrix {name:32s} {'equal' if ok else 'DIFFER'}  {why}, {cycles} cycles", flush=True)
    for name, (cfg, seed) in C.STREAMS.items():
        if name in GATE_SKIP:
            print(f"subset {name:32s} not run at gate level (the RTL gate covers it)", flush=True)
            continue
        stream, _ = G.generate(S.subset(cfg), seed)
        got, errs, cycles = run(exe, stream)
        ok, why = judge(stream, got, errs)
        bad += not ok
        print(f"subset {name:32s} {'equal' if ok else 'DIFFER'}  {why}, {cycles} cycles", flush=True)
    print(f"mit_driver: gate {'FAILED, ' + str(bad) + ' stream(s) differ' if bad else 'passed'}")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--netlist", required=True, type=Path)
    ap.add_argument("--vcd", type=Path)
    ap.add_argument("--period-ticks", type=int, default=0)
    ap.add_argument("--timescale")
    ap.add_argument("--workload", default=POWER_STREAM, choices=(POWER_STREAM,))
    a = ap.parse_args(argv)
    if a.vcd and (a.period_ticks <= 0 or a.period_ticks % 2):
        raise SystemExit(f"mit_driver: --period-ticks {a.period_ticks} is not an even tick count")
    if not (RTL / "mkH264Mit.macros.f").is_file():
        raise SystemExit(f"mit_driver: no {RTL}/mkH264Mit.macros.f — run designs/h264/experiments/mit-baseline/build.sh")

    if not a.vcd:
        return gate(build(a.out, a.netlist, 5, None, False))

    exe = build(a.out, a.netlist, a.period_ticks // 2, a.timescale, True)
    cfg, seed = C.STREAMS[POWER_STREAM]
    stream, _ = G.generate(S.subset(cfg), seed)
    got, errs, cycles = run(exe, stream, a.vcd.resolve())
    ok, why = judge(stream, got, errs)
    print(f"mit_driver: {POWER_STREAM} (subset): {why}, {cycles} cycles")
    if not ok:
        raise SystemExit("mit_driver: the netlist's pictures are not the model's; "
                         "no figure for a block that decodes something else")
    frames = sum(isinstance(e, M.Announce) for e in M.Model().decode(stream))
    # mit_tb dumps its own VCD ($dumpvars), so the hierarchy starts at mit_tb:
    # there is no TOP above it as in a Verilator C++ trace. TOP/... annotated 0 pins.
    print(f"scope=mit_tb/th/h264 workload={POWER_STREAM} frames={frames} bytes={len(stream)} "
          f"cycles={cycles} of=netlist")
    return 0


if __name__ == "__main__":
    sys.exit(main())
