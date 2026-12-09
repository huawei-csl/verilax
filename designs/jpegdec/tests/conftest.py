"""Test bootstrap for the baseline JPEG decoder.

This directory goes on `sys.path`, so the tests import the golden model, the
stream builder and the harness. Nothing outside `designs/jpegdec/` is imported,
and the hardware sources are never imported: the implementation tests read and
drive what `gen-rtl.sh` emitted.

Two markers, the ones `hdl/scripts/conform.sh` selects on, so that one suite
runs against three artifacts without any leg claiming more than it checked:

  needs_sim   the test DRIVES the artifact under test — the emitted Verilog,
              the synthesised netlist or the routed one. Derived from the
              `sim` fixture, never written by hand, so a conformance test
              cannot forget it and be left out of every gate leg.
  needs_rtl   the test READS the emitted Verilog structurally (VER-SIG-001's
              port list); the rtl leg only.

Unmarked tests need no artifact: the golden model's own criteria (VER-IDCT-001,
VER-STREAM-001, VER-XDEC-001), run by the `unit` stage.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pytest  # noqa: E402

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
    """The harness module, with its Verilator model built once for the session."""
    import jpegdec_sim
    jpegdec_sim.build_harness()
    return jpegdec_sim


_TESTS = {"passed": 0, "failed": 0}


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed:
        _TESTS["passed"] += 1
    elif report.failed:
        _TESTS["failed"] += 1


def pytest_sessionfinish(session, exitstatus):
    if "jpegdec_sim" in sys.modules:
        sys.modules["jpegdec_sim"].write_tally(_TESTS["passed"], _TESTS["failed"])
