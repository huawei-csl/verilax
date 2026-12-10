#!/usr/bin/env python3
"""jpegdec on the experiment's streams: its RTL's cycle count on the gate set,
and the activity run of its `ref` layout's power.

    ref_driver.py --out <dir>                         # the RTL, every gate stream
    ref_driver.py --netlist <v> --out <dir> --vcd <vcd> --period-ticks <n> --timescale <ts>
                                                      # hdl/scripts/power.sh --driver

designs/jpegdec/tests/power_driver.py is the design's own activity run, over
the pictures as jpegdec's tests code them; core_jpeg cannot read that coding
(cj_driver.py says why), so both decoders are measured here on the same
libjpeg-coded bytes, cj_driver.py's `gate_streams` and `power_streams`. The
harness is the design's own (tests/jpegdec_sim.py over tests/sim/
jpegdec_sim.cpp), streams back to back with no stall, and every frame is held
to the golden model sample for sample before anything is reported.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
TESTS = REPO / "designs" / "jpegdec" / "tests"


def cell_models(out: Path) -> list[str]:
    script = (f'. "{REPO}/hdl/scripts/toolchains.sh" >/dev/null 2>&1; '
              f'. "{REPO}/hdl/scripts/asap7-cells.sh"; '
              f'asap7_cell_models "{REPO}" "{out}/cells" RVT >&2 || exit 1; '
              'printf "%s\\n" "${ASAP7_CELL_V[@]}"')
    proc = subprocess.run(["bash", "-c", script], text=True, capture_output=True,
                          env={**os.environ, "REPO_DIR": str(REPO)})
    if proc.returncode != 0:
        sys.exit(f"ref_driver: no ASAP7 cell models: {proc.stderr.strip()}")
    return proc.stdout.split()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--netlist")
    ap.add_argument("--vcd")
    ap.add_argument("--period-ticks", type=int, default=0)
    ap.add_argument("--timescale", default="1ps")
    ap.add_argument("--workload", default="pictures", choices=("pictures",))
    a = ap.parse_args()
    if a.vcd and (not a.netlist or a.period_ticks <= 0 or a.period_ticks % 2):
        sys.exit("ref_driver: --vcd needs --netlist and an even --period-ticks")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    os.environ["FIR6_SIM_DIR"] = str(out.resolve())
    if a.netlist:
        os.environ["FIR6_VERILOG"] = str(Path(a.netlist).resolve())
        os.environ["FIR6_EXTRA_V"] = " ".join(cell_models(out))
        os.environ["FIR6_VERILATOR_ARGS"] = (
            f"--trace-underscore --timescale {a.timescale}/{a.timescale} "
            "--x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING")
    sys.path.insert(0, str(TESTS))
    sys.path.insert(0, str(HERE))
    import jpegdec_model as gm
    import jpegdec_sim as sim
    import cj_driver

    streams = cj_driver.power_streams() if a.vcd else cj_driver.gate_streams()
    data = b"".join(s for _, s in streams)
    run = sim.run(data, vcd=Path(a.vcd) if a.vcd else None, half=max(1, a.period_ticks // 2))
    frames = run.frames()
    if not run.quiet or len(frames) != len(streams) + 1:
        sys.exit(f"ref_driver: decoded {len(frames) - 1} of {len(streams)} frames")
    for (name, s), (rows, end) in zip(streams, frames):
        bad = sim.compare(gm.decode(s), rows, end)
        if bad:
            sys.exit(f"ref_driver: {name} decoded wrongly: {bad[:3]}")
    what = "netlist" if a.netlist else "rtl"
    print(f"decoded {len(streams)} frames, {len(data)} bytes, every sample equal to the model")
    print(f"scope=TOP/jpegdec_top workload={a.workload} frames={len(streams)} bytes={len(data)} "
          f"cycles={run.cycles} of={what}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
