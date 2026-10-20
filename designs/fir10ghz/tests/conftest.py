"""Test bootstrap for the 6-tap FIR.

Three roots go on `sys.path`: this directory, so the tests can import the golden
model and the harness; `designs/fir10ghz/hw/`, so `test_params.py` can import the
generator's own parameter table and check it against the clause that owns it;
and the pyCircuit frontend, so the tapered configuration can be elaborated.
Nothing outside `designs/fir10ghz/` and the declared toolchain is imported — the
manifest's whole purpose is that a design does not reach into another one's tree.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HW = HERE.parent / "hw"


def _pycircuit_frontend() -> Path | None:
    """First of: a local `compiler/frontend`, `$PYCIRCUIT_ROOT`, the submodule.

    The order is the External Dependency Contract of `.agents/rules/repository.md`,
    and it matters that `PYCIRCUIT_ROOT` outranks the pin: overriding the pin is
    how a host points the flows at a different checkout, and
    `hdl/scripts/gen-rtl.sh` resolves it the same way.
    """
    env = os.environ.get("PYCIRCUIT_ROOT")
    for root in (REPO,
                 Path(env).expanduser().resolve() if env else None,
                 REPO / "toolchains" / "pycircuit"):
        if root is not None and (root / "compiler" / "frontend").is_dir():
            return root / "compiler" / "frontend"
    return None


for _root in (HERE, HW, _pycircuit_frontend()):
    if _root is not None and str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

import pytest  # noqa: E402

from fir6_sim import sim as _sim  # noqa: E402


@pytest.fixture(scope="session")
def sim():
    """The Verilator harness over `designs/fir10ghz/build/fir6_top.v`, built once."""
    return _sim()


# Two markers, and they are what lets `scripts/flow.sh` run this one suite
# against three artifacts without any of the three claiming more than it checked.
#
#   needs_sim   the test DRIVES the artifact under test. `conform.sh` points
#               FIR6_VERILOG at the emitted Verilog, the synthesised netlist or
#               the routed one, and these tests are the whole of VER-DUT-001's
#               "the same oracle and the same stimulus" — so every one of them
#               runs in every leg.
#   needs_rtl   the test READS the emitted Verilog structurally, through
#               `fir6_netlist.py`. IO-SIG-001's port list and CON-RES-001's
#               flip-flop count are clauses about that file, and a netlist of
#               ASAP7 cells cannot answer them either way — so these run in the
#               RTL leg only, and re-running them under a gate netlist would
#               report a pass about a file that leg never looked at.
#
# What is left unmarked needs no artifact at all: the verification model's own
# self-check (VER-SELF-001) and the clause-to-code surface map. Those run in
# `unit`, before anything has been built — which is the right order, because
# VER-SELF-001 is what establishes that the oracle the other two legs use is an
# oracle at all.
MARKERS = {
    "needs_sim": "drives the artifact under test (rtl, synth or pnr leg)",
    "needs_rtl": "reads the emitted Verilog structurally (rtl leg only)",
}


def pytest_configure(config):
    for name, blurb in MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {blurb}")


def pytest_collection_modifyitems(items):
    """`needs_sim` is derived from the fixture, never written by hand.

    A conformance test that forgot the marker would be deselected from every
    gate leg and still report green in `unit` — a hole of exactly the shape
    VER-DUT-001 exists to prevent. Deriving it from `sim` being requested makes
    that unforgettable; `test_model.py` asserts the derivation still holds.
    """
    for item in items:
        if "sim" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.needs_sim)


# ── what the leg drove, recorded for the flow report ──────────────────────
#
# "96 passed" says how many clauses this leg was asked, not how much of the
# artifact it exercised, and for this suite the two differ by five orders of
# magnitude (VER-BULK-001). So the session records both, and `conform.sh` puts
# them in the flow report beside the pass count.
#
# The tally comes from `fir6_sim`, which counts what it actually drove — the
# session cannot state a floor it did not run.
_TESTS = {"passed": 0, "failed": 0}


def pytest_runtest_logreport(report):
    """Count outcomes, not tests: a setup error is a leg that did not run."""
    if report.when == "call" and report.passed:
        _TESTS["passed"] += 1
    elif report.failed:
        _TESTS["failed"] += 1


def pytest_sessionfinish(session, exitstatus):
    import fir6_sim
    fir6_sim.write_tally(_TESTS["passed"], _TESTS["failed"])
