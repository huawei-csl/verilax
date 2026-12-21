"""The hardened tile's gate netlists run the same programs as its RTL.

All but `ms.RTL_ONLY`'s: `counters` reads the class counters synthesis does
not build (D-0035), so on a netlist it can only fail.

The flow's `conform-rtl`, `conform-synth` and `conform-pnr` legs run this file
(TODO #141e): `hdl/scripts/conform.sh` points it at one artifact through
`FIR6_VERILOG` — the design's filelist `hw/rtl/mempool.f` for the rtl leg, ORFS's
`1_2_yosys.v` or `6_final.v` for the gate legs. Outside the `unit` stage (marker
`needs_sim`); run by hand, with no artifact named, it takes both netlists:

    python3 -m pytest designs/mempool/tests -m needs_sim -q

A hand run asks the flow first (`scripts/harness.py freshness`) and skips a
netlist whose stage it calls stale: an old layout is not what the flow makes now.

Each netlist is read with the ASAP7 RVT cell models and the SRAM macros'
models, in tb/mp_tile_world.sv exactly as the RTL is. A Verilator build of the
tile netlist takes about 20 minutes and 4 GB.
"""
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.needs_sim

RESULTS = ms.DESIGN / "build" / "pnr" / "results" / "asap7" / "mp_tile" / "base"
NETLISTS = {"synth": RESULTS / "1_2_yosys.v", "pnr": RESULTS / "6_final.v"}
# The one artifact a conform leg names. A filelist is the RTL itself, built as
# `rtlsim` builds it; a netlist is read with this suite's own cell set, which
# adds the set/reset flip-flop the platform's models lack (tb/asap7_dffasr.v).
ARTIFACT = os.environ.get("FIR6_VERILOG")
if ARTIFACT:
    NETLISTS = {Path(os.environ.get("FIR6_SIM_DIR", "flow")).name: Path(ARTIFACT)}


def freshness(stage):
    """The flow's verdict on `stage` and why, as `harness.py freshness` gives them."""
    root = ms.DESIGN.parents[1]
    out = subprocess.run([sys.executable, str(root / "scripts" / "harness.py"),
                          "freshness", ms.DESIGN.name, "--shell"],
                         cwd=root, capture_output=True, text=True).stdout
    found = {}
    for line in out.splitlines():
        words = shlex.split(line)
        if len(words) == 1 and "=" in words[0]:
            key, value = words[0].split("=", 1)
            found[key] = value
    return found.get(f"FLOW_FRESH_{stage}"), found.get(f"FLOW_FRESHWHY_{stage}", "")


@pytest.fixture(scope="module", params=sorted(NETLISTS))
def gate_sim(request):
    net = NETLISTS[request.param]
    cfg = ms.Config.parse("tile")
    if net.suffix == ".f":
        return cfg, ms.build_sim(cfg)
    if not net.exists():
        if ARTIFACT:
            pytest.fail(f"no {net}: the leg's artifact is missing")
        pytest.skip(f"no {net.name}: run the {request.param} stage first")
    if not ARTIFACT:
        # A netlist left by an older run is not a finding about today's RTL.
        verdict, why = freshness(request.param)
        if verdict == "stale":
            pytest.skip(f"{net.name} is stale ({why}): re-run the {request.param} stage first")
    return cfg, ms.build_sim(cfg, netlist=net, cells=ms.asap7_cells(), tag=request.param)


@pytest.mark.parametrize("prog", [p for p in ms.PROGRAMS
                                  if p not in ms.GROUP_ONLY and p not in ms.RTL_ONLY])
def test_program_on_netlist(gate_sim, prog):
    cfg, exe = gate_sim
    rc, out = ms.run(exe, ms.build_program(prog, cfg), timeout=3600)
    assert rc == 0 and "EOC 0" in out, out
