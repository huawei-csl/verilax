"""Test bootstrap for ringnoc: the model and this directory go on `sys.path`.

The model's modules carry the design's name (`ringnoc_model`, `ringnoc_traffic`),
as do the harness's (`ringnoc_sim`, `ringnoc_trace`), so a bare `pytest` that
collects every design in one process cannot confuse them with another design's.

Two markers, the ones every design's suite carries and for the same reason —
they are what lets `hdl/scripts/conform.sh` run this one suite against three
artifacts:

  needs_sim   the test DRIVES the artifact under test; `conform.sh` points
              FIR6_VERILOG at the emitted Verilog, the mapped netlist or the
              routed one. Derived from the `sim` fixture, never written by hand.
  needs_rtl   the test READS the emitted Verilog structurally; rtl leg only.

Unmarked tests need no artifact: the model's own checks, the source's structure
and the surface map, run by the `unit` stage.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / "model"
for p in (MODEL, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

MARKERS = {
    "needs_sim": "drives the artifact under test (rtl, synth or pnr leg)",
    "needs_rtl": "reads the emitted Verilog structurally (rtl leg only)",
}


def pytest_configure(config):
    for name, blurb in MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {blurb}")


def pytest_collection_modifyitems(items):
    for item in items:
        if "sim" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.needs_sim)


@pytest.fixture(scope="session")
def sim():
    """The Verilator harness over the artifact under test, built once."""
    import ringnoc_sim
    return ringnoc_sim.sim()


_TESTS = {"passed": 0, "failed": 0}


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        _TESTS["passed"] += 1
    elif report.failed:
        _TESTS["failed"] += 1


def pytest_sessionfinish(session, exitstatus):
    if "ringnoc_sim" in sys.modules:
        sys.modules["ringnoc_sim"].write_tally(_TESTS["passed"], _TESTS["failed"])
