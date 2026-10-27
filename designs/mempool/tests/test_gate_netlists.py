"""The hardened tile's gate netlists run the same programs as its RTL.

The flow's `conform-synth` and `conform-pnr` legs serve pyCircuit designs and
firmware-oracle SoCs; this design is neither yet, so the check lives here,
outside the `unit` stage (marker `needs_sim`), and is run by hand after
`synth` or `pnr`:

    python3 -m pytest designs/mempool/tests -m needs_sim -q

Each netlist is read with the ASAP7 RVT cell models and the SRAM macros'
models, in tb/mp_tile_world.sv exactly as the RTL is. A Verilator build of the
tile netlist takes about 20 minutes and 4 GB.
"""
from pathlib import Path

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.needs_sim

RESULTS = ms.DESIGN / "build" / "pnr" / "results" / "asap7" / "mp_tile" / "base"
NETLISTS = {"synth": RESULTS / "1_2_yosys.v", "pnr": RESULTS / "6_final.v"}


@pytest.fixture(scope="module", params=sorted(NETLISTS))
def gate_sim(request):
    net = NETLISTS[request.param]
    if not net.exists():
        pytest.skip(f"no {net.name}: run the {request.param} stage first")
    cfg = ms.Config.parse("tile")
    return cfg, ms.build_sim(cfg, netlist=net, cells=ms.asap7_cells(), tag=request.param)


@pytest.mark.parametrize("prog", [p for p in ms.PROGRAMS if p not in ms.GROUP_ONLY])
def test_program_on_netlist(gate_sim, prog):
    cfg, exe = gate_sim
    rc, out = ms.run(exe, ms.build_program(prog, cfg), timeout=3600)
    assert rc == 0 and "EOC 0" in out, out
