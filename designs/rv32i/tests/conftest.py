"""Test bootstrap for the rv32i tree.

This directory goes on `sys.path`, so the tests can import the golden model,
the corpus, the cycle reference and the simulation harness. Paths are expressed
from this file's own tree, never from a counted repository root
(`.agents/rules/repository.md`, Source and Test Contracts).

Two markers, the same two fir's suite carries and for the same reason — they are
what lets `scripts/flow.sh` run this one suite against three artifacts:

  needs_sim   the test DRIVES the artifact under test; `conform.sh` points
              FIR6_VERILOG at the emitted Verilog, the mapped netlist or the
              routed one. Derived from the `sim` fixture, never written by hand.
  needs_rtl   the test READS the emitted Verilog structurally (ARCH-PORT-001's
              port list); rtl leg only.

Unmarked tests need no artifact: the golden model's and the corpus's own checks,
run by the `unit` stage.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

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
    import rv32i_sim
    return rv32i_sim.sim()


_TESTS = {"passed": 0, "failed": 0}


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        _TESTS["passed"] += 1
    elif report.failed:
        _TESTS["failed"] += 1


def pytest_sessionfinish(session, exitstatus):
    import rv32i_sim
    rv32i_sim.write_tally(_TESTS["passed"], _TESTS["failed"])
