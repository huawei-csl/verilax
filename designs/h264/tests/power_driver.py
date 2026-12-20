#!/usr/bin/env python3
"""The `power` stage's activity run for h264: the routed netlist, decoding a stream.

    power_driver.py --netlist <6_final.v> --out <dir> --vcd <file>
                    --period-ticks <n> --timescale <unit> [--workload <name>]

Called by `hdl/scripts/power.sh` (its "A DESIGN'S OWN DRIVER"). It builds the
harness the conformance legs use, `sim/h264_sim.cpp` through h264_sim.py, over
the given gate netlist, the ASAP7 cell models and the line buffers' macro
models, traced, and decodes one stream with it:

    qcif-11x9-subset  (default) VER-STREAM-001's `qcif-11x9` (176 x 144, four
                      pictures: an IDR and three P) generated within MIT's
                      baseline's subset (hw/baseline/sim.py's `subset`): the
                      bytes experiments/mit-baseline traced for its power, so
                      the two energies per frame are of the same work
    qcif-11x9         the corpus stream itself, as the tree's own suite feeds it

The bench offers every input at once and returns each read the cycle after it
is taken (h264_sim.AT_ONCE), the nearest to the baseline's harness, whose frame
buffer is a register file. The trace runs from reset to the cycle the decoder
goes quiet after the last picture is taken.

It checks every announcement and every frame against the golden model before
it reports anything: a trace of a netlist that decoded wrongly is not the
activity of this design. The last line names the VCD scope of the netlist's
instances and the window traced, as power.sh expects.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORKLOADS = ("qcif-11x9-subset", "qcif-11x9")


def cell_models(out: Path) -> list[str]:
    """hdl/scripts/asap7-cells.sh's models for this design's flavour, RVT."""
    script = (f'. "{REPO}/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              f'. "{REPO}/hdl/scripts/asap7-cells.sh"; '
              f'asap7_cell_models "{REPO}" "{out}/cells" RVT >&2 || exit 1; '
              'printf "%s\\n" "${ASAP7_CELL_V[@]}"')
    proc = subprocess.run(["bash", "-c", script], text=True, capture_output=True,
                          env={**os.environ, "REPO_DIR": str(REPO)})
    if proc.returncode != 0:
        sys.exit(f"power_driver: no ASAP7 cell models: {proc.stderr.strip()}")
    return proc.stdout.split()


def stream(workload: str) -> bytes:
    sys.path.insert(0, str(HERE))
    import h264_corpus as C
    import h264_gen as G
    cfg, seed = C.STREAMS["qcif-11x9"]
    if workload == "qcif-11x9-subset":
        sys.path.insert(0, str(HERE.parent / "hw" / "baseline"))
        import sim as baseline   # hw/baseline/sim.py: the baseline's subset
        cfg = baseline.subset(cfg)
    return G.generate(cfg, seed)[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vcd", required=True)
    ap.add_argument("--period-ticks", type=int, required=True)
    ap.add_argument("--timescale", default="1ps")
    ap.add_argument("--workload", default=WORKLOADS[0], choices=WORKLOADS)
    a = ap.parse_args()
    if a.period_ticks <= 0 or a.period_ticks % 2:
        sys.exit("power_driver: the period must be an even number of ticks")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    # h264_sim.py reads these when it is imported: the seam conform.sh's
    # gate-level legs use, with the trace's flags added.
    os.environ["FIR6_VERILOG"] = str(Path(a.netlist).resolve())
    os.environ["FIR6_EXTRA_V"] = " ".join(cell_models(out))
    os.environ["FIR6_SIM_DIR"] = str(out.resolve())
    os.environ["FIR6_VERILATOR_ARGS"] = (
        f"--trace-underscore --timescale {a.timescale}/{a.timescale} "
        "--x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING")
    sys.path.insert(0, str(HERE))
    data = stream(a.workload)
    import h264_model as M
    import h264_sim as sim

    events = M.Model().decode(data)
    frames = sum(isinstance(e, M.Announce) for e in events)
    run = sim.run(data, sim.AT_ONCE, seed=1, vcd=Path(a.vcd).resolve(), half=a.period_ticks // 2)
    bad = sim.compare(events, run)
    if bad:
        sys.exit(f"power_driver: {a.workload} decoded wrongly on this netlist: {bad[:3]}")
    print(f"decoded {a.workload}: {frames} pictures, {len(data)} bytes, "
          f"every announcement and sample equal to the model")
    print(f"scope=TOP/h264_top workload={a.workload} frames={frames} bytes={len(data)} "
          f"cycles={run.cycles}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
