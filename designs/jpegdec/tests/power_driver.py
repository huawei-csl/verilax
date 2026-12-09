#!/usr/bin/env python3
"""The `power` stage's activity run for jpegdec: the routed netlist, decoding pictures.

    power_driver.py --netlist <6_final.v> --out <dir> --vcd <file>
                    --period-ticks <n> --timescale <unit> [--workload <name>]

Called by `hdl/scripts/power.sh` (its "A DESIGN'S OWN DRIVER"). It builds the
same harness the conformance legs use, `sim/jpegdec_sim.cpp`, over the given
gate netlist and the ASAP7 cell models, traced, and decodes a workload with it:

    pictures   (default) the three VER-XDEC-001 pictures in 4:2:0 at quality 75,
               coded by this directory's builder, back to back, with no stall

It checks the frames it decoded against the golden model before it reports
anything, since a trace of a netlist that decoded wrongly is not the activity
of this design. The last line it prints names the VCD scope of the netlist's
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--vcd", required=True)
    ap.add_argument("--period-ticks", type=int, required=True)
    ap.add_argument("--timescale", default="1ps")
    ap.add_argument("--workload", default="pictures")
    a = ap.parse_args()
    if a.workload != "pictures":
        sys.exit(f"power_driver: no workload {a.workload!r}; there is one, pictures")
    if a.period_ticks % 2:
        sys.exit("power_driver: the period must be an even number of ticks")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    os.environ["FIR6_VERILOG"] = str(Path(a.netlist).resolve())
    os.environ["FIR6_EXTRA_V"] = " ".join(cell_models(out))
    os.environ["FIR6_SIM_DIR"] = str(out.resolve())
    os.environ["FIR6_VERILATOR_ARGS"] = (
        f"--trace-underscore --timescale {a.timescale}/{a.timescale} "
        "--x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING")
    sys.path.insert(0, str(HERE))
    import jpegdec_cases as cases
    import jpegdec_model as gm
    import jpegdec_sim as sim

    streams = [(n, s, b) for n, s, b in cases.picture_streams() if n.endswith("-420-q75")]
    data = b"".join(s for _, s, _ in streams)
    run = sim.run(data, vcd=Path(a.vcd), half=a.period_ticks // 2)
    frames = run.frames()
    if not run.quiet or len(frames) != len(streams) + 1:
        sys.exit(f"power_driver: the traced run decoded {len(frames) - 1} of {len(streams)} frames")
    for (name, s, _), (rows, end) in zip(streams, frames):
        bad = sim.compare(gm.decode(s), rows, end)
        if bad:
            sys.exit(f"power_driver: {name} decoded wrongly on this netlist: {bad[:3]}")
    print(f"decoded {len(streams)} frames, {len(data)} bytes, every sample equal to the model")
    print(f"scope=TOP/jpegdec_top cycles={run.cycles}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
