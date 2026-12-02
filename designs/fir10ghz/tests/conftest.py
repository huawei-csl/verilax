"""Test bootstrap for the 6-tap FIR.

Two roots go on `sys.path`: this directory, so the tests can import the golden
model and the harness; and `designs/fir10ghz/hw/`, so `test_params.py` can import the
generator's own parameter table and check it against the clause that owns it.
The hardware sources themselves are never imported: pyCircuit 6 captures them
rather than running them, and the tests read what `gen-rtl.sh` emitted.
Nothing outside `designs/fir10ghz/` is imported — the
manifest's whole purpose is that a design does not reach into another one's tree.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HW = HERE.parent / "hw"


# A bare `pytest` from the repository root collects every design in one
# process, and a fork carries its helpers under the names of the design it was
# forked from (`fir6_model`, `fir6_sim`, ...). Python keeps one module per name,
# so the design collected second would import the first one's. So this design's
# names are claimed here, before its own imports; again as each of its test
# modules is collected, which is when its modules are recorded as its own; and
# before each of its tests runs (`_own_helpers`), for the imports a test makes
# late. Run alone, as every flow stage runs it, none of this changes anything.
_OWN_DIRS = (HERE, HW)
_OWN_NAMES = sorted({p.stem for d in _OWN_DIRS if d.is_dir() for p in d.glob("*.py")
                     if p.stem != "conftest" and not p.stem.startswith("test_")})
_MINE: dict = {}


def _claim_helpers() -> None:
    for root in reversed(_OWN_DIRS):
        if str(root) in sys.path:
            sys.path.remove(str(root))
        sys.path.insert(0, str(root))
    for name in _OWN_NAMES:
        mod = sys.modules.get(name)
        where = getattr(mod, "__file__", None)
        if where and Path(where).resolve().parent in _OWN_DIRS:
            _MINE[name] = mod
        elif name in _MINE:
            sys.modules[name] = _MINE[name]
        elif mod is not None:
            del sys.modules[name]


_claim_helpers()

import pytest  # noqa: E402

import fir6_sim as _fir6_sim  # noqa: E402
from fir6_sim import sim as _sim  # noqa: E402


def pytest_collectreport(report):
    if Path(str(report.fspath)).resolve().parent == HERE:
        _claim_helpers()


@pytest.fixture(autouse=True)
def _own_helpers():
    _claim_helpers()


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
    _fir6_sim.write_tally(_TESTS["passed"], _TESTS["failed"])
