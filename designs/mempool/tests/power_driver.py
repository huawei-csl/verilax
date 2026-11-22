"""The `power` stage's activity driver for mempool (TODO #141q, D-0041).

`hdl/scripts/power.sh` annotates a routed netlist with a trace of that netlist
running the design's own stimulus. For the tile, the stimulus is one of the
paper's kernels at 256 cores: global tile `--gate-tile` of the design-point
cluster is the routed netlist and the other 63 tiles are RTL, so the tile's
banks see the remote traffic of the whole cluster, not a model's. The trace
covers the kernel's measured region (kernel.h's region_begin..region_end, the
cycles Table I counts) and nothing else, and only the gate tile's signals.

    python designs/mempool/tests/power_driver.py --netlist <6_final.v> \\
        --out <dir> --vcd <file> --period-ticks 3000 --timescale 1ps --workload dotp

The last line printed is for power.sh: `scope=<the tile's VCD scope>
cycles=<the window's length> window=<first>..<last> workload=<name>`.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mempool_sim as ms  # noqa: E402

KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")    # Table I's five (RT-KERN-001)
DEFAULT_TILE = 1        # group 0, tile 1: see D-0041 for why not tile 0


def symbol(elf: Path, name: str) -> int:
    out = subprocess.run([f"{ms.CROSS}nm", str(elf)], text=True, capture_output=True, check=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == name:
            return int(parts[0], 16)
    raise RuntimeError(f"{elf}: no symbol {name}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="where the model is built")
    ap.add_argument("--vcd", type=Path, required=True)
    ap.add_argument("--period-ticks", type=int, required=True, help="the clock period in VCD ticks")
    ap.add_argument("--timescale", default="1ps")
    ap.add_argument("--workload", default="dotp", choices=KERNELS)
    ap.add_argument("--gate-tile", type=int, default=DEFAULT_TILE)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--max-cycles", type=int, default=20_000_000)
    a = ap.parse_args(argv)

    if a.timescale != "1ps":
        sys.exit(f"power_driver: the model runs at 1 ps per time unit, not {a.timescale}")
    if a.period_ticks % 2:
        sys.exit(f"power_driver: a {a.period_ticks}-tick period has no whole half period")
    cfg = ms.Config.parse("g4t16c4")                  # the design point: the netlist's own map
    ms.BUILD = a.out                                  # the model and the program beside the run
    exe = ms.build_sim(cfg, jobs=a.jobs, netlist=a.netlist, cells=ms.asap7_cells(), tag="gate",
                       gate_tile=a.gate_tile, half_period=a.period_ticks // 2)
    hexf = ms.build_program(a.workload, cfg, kernel=True)
    elf = hexf.with_suffix(".elf")
    on, off = symbol(elf, "kernel_t0"), symbol(elf, "kernel_t1")
    a.vcd.parent.mkdir(parents=True, exist_ok=True)
    rc, log = ms.run(exe, hexf, max_cycles=a.max_cycles, timeout=7 * 24 * 3600,
                     extra=(f"+act={a.vcd.resolve()}", f"+act_on={on:08x}", f"+act_off={off:08x}"))
    m = re.search(r"\[tb\] activity window (\d+) (\d+) (\d+)", log)
    if not m:
        sys.exit(f"power_driver: {a.workload} closed no activity window (exit {rc}):\n{log[-3000:]}")
    first, last, cycles = m.groups()
    g, t = divmod(a.gate_tile, cfg.tiles)
    scope = f"mempool_tb/g_cluster/dut/g_group[{g}]/i_group/g_tile[{t}]/g_gate/i_tile"
    print(f"scope={scope} cycles={cycles} window={first}..{last} workload={a.workload}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
