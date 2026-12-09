#!/usr/bin/env python3
"""The activity run `hdl/scripts/power.sh` annotates aes's routed netlist with.

    power_driver.py --netlist <6_final.v> --out <dir> --vcd <activity.vcd>
                    --period-ticks <n> --timescale <1ps|100fs|10fs> [--workload <w>]

power.sh's contract for a design's own driver (A DESIGN'S OWN DRIVER there):
build a traced gate-level harness of the netlist, run a stimulus, write the
VCD with the clock in real time — `period-ticks` VCD ticks per clock period of
`timescale` each — and print, as the last line, the VCD scope the netlist sits
under and what was driven (`scope=... cycles=...`).

**The stimulus is the oracle's.** `streaming` (the default) is VER-GOLD-001's
pseudo-random requests driven back to back, `in_valid` and `out_ready` high:
the block computes a round in every cycle, which is its rated throughput
(CON-RATE-001) and the activity a sustained encryption stream has. `stalls`
is VER-STREAM-001 item 5's program, random `in_valid` and `out_ready`, for a
block that idles and holds results. Either way the trace is compared with the
cycle reference as it is in conform-pnr, so the power figure and a
conformance verdict describe one run: a disagreement fails the driver before a
number is printed.

The harness is `aes_sim.py`'s, built with power.sh's flags: `--trace
--trace-underscore` so the yosys-named cells are in the trace (power.sh, THE
SECOND TRAP), and `--timescale` so one VCD tick is the unit power.sh chose.
The ASAP7 cell models are the ones `hdl/scripts/asap7-cells.sh` names for this
design's `vt:`, asked of that script rather than listed here.

Stdlib only.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
DESIGN = "aes"
REQUESTS = 400          # streaming: 400 x 11 = 4 400 cycles of rounds


def cell_models(derive: Path, vt: str) -> list[str]:
    """`asap7_cell_models`' answer, through the script that owns it."""
    script = (f'REPO_DIR="$1"; . "$1/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              f'. "$1/hdl/scripts/asap7-cells.sh"; '
              f'asap7_cell_models "$1" "$2" "$3" || exit 1; printf "%s\\n" "${{ASAP7_CELL_V[@]}}"')
    out = subprocess.run(["bash", "-c", script, "cells", str(REPO), str(derive), vt],
                         text=True, capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"power_driver: no ASAP7 cell models: {out.stderr.strip()}")
    return out.stdout.split()


def design_vt() -> str:
    for line in (HERE.parent / "design.yaml").read_text().splitlines():
        if line.startswith("vt:"):
            return line.split(":", 1)[1].split("#")[0].strip()
    return "RVT"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--netlist", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--vcd", required=True, type=Path)
    ap.add_argument("--period-ticks", required=True, type=int)
    ap.add_argument("--timescale", required=True)
    ap.add_argument("--workload", default="streaming", choices=("streaming", "stalls"))
    args = ap.parse_args(argv)
    if args.period_ticks <= 0 or args.period_ticks % 2:
        raise SystemExit(f"power_driver: --period-ticks {args.period_ticks} is not an even tick count")

    args.out.mkdir(parents=True, exist_ok=True)
    cells = cell_models(args.out / "cells", design_vt())
    # aes_sim reads these when it is imported (the FIR6_* seam of conform.sh).
    os.environ["FIR6_VERILOG"] = str(args.netlist.resolve())
    os.environ["FIR6_EXTRA_V"] = " ".join(cells)
    os.environ["FIR6_SIM_DIR"] = str(args.out.resolve())
    os.environ["FIR6_VERILATOR_ARGS"] = (
        f"--trace-underscore --timescale {args.timescale}/{args.timescale} "
        "--x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING")
    sys.path.insert(0, str(HERE))
    import aes_cycle as cyc
    import aes_sim
    import aes_stimulus as stim

    if args.workload == "streaming":
        reqs = [r for r in stim.gold_requests() if r.tag == "random"][:REQUESTS]
        prog = stim.program_back_to_back(reqs)
    else:
        prog = stim.program_random_ready()
    sim = aes_sim.sim()
    (trace,) = sim.run([prog], vcd=args.vcd, half_ticks=args.period_ticks // 2)
    diffs = aes_sim.compare(trace, cyc.simulate(prog))
    rep = cyc.check_stream(trace)
    if diffs or rep.violations:
        for d in (diffs + rep.violations)[:10]:
            print(f"power_driver: {d}", file=sys.stderr)
        raise SystemExit("power_driver: the netlist disagrees with the reference; "
                         "no power figure for a block that computes something else")
    # scope= first: power.sh reads it as the line's leading field.
    print(f"scope=TOP/aes128_top workload={args.workload} streams=1 "
          f"cycles={len(prog)} samples={rep.results_checked}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
