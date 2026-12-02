import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent

# A bare `pytest` from the repository root collects every design in one process, and
# Python keeps one module per name. This tree is a fork of the mempool tree and carries
# its helpers under the same names (`mempool_sim`), so whichever suite imported a name
# first would serve it to the other, and that suite's tests would run against the wrong
# tree's RTL and testbenches. So this suite claims its names just before each of its
# test modules is imported and before each of its tests runs (fixtures included, for the
# imports a test makes late), and hands them back after each: the modules it imported
# are remembered here, not left in `sys.modules` or on `sys.path` for a suite collected
# or run after it. Run alone, none of this changes anything. The mechanism is the
# mempool tree's, taken from its `tests/conftest.py` (the direction D-0001 allows).
#
# The helpers next to this file are imported by bare name through `sys.path`, with
# this directory first. Names from the design's own script directories are claimed
# the same way, without touching the path.
_PATH_DIRS = (HERE,)
_OTHER_DIRS = (DESIGN / "pnr", DESIGN / "reports" / "paper" / "scripts")
_OWN: dict = {p.stem: p.parent
              for d in (*_PATH_DIRS, *_OTHER_DIRS) for p in sorted(d.glob("*.py"))
              if p.stem.isidentifier() and p.stem != "conftest"
              and not p.stem.startswith("test_") and p.stem not in sys.stdlib_module_names}
_MINE: dict = {}


def _is_ours(mod, home: Path) -> bool:
    where = getattr(mod, "__file__", None)
    return bool(where) and Path(where).resolve().parent == home


def _unpath() -> None:
    for d in _PATH_DIRS:
        while str(d) in sys.path:
            sys.path.remove(str(d))


def _claim_helpers() -> None:
    _unpath()
    sys.path[:0] = [str(d) for d in _PATH_DIRS]
    for name, home in _OWN.items():
        mod = sys.modules.get(name)
        if _is_ours(mod, home):
            _MINE[name] = mod                    # ours: remember it
        elif name in _MINE:
            sys.modules[name] = _MINE[name]      # someone else's is cached: put ours back
        elif mod is not None:
            del sys.modules[name]                # someone else's, ours not imported yet


def _release_helpers() -> None:
    _unpath()
    for name, home in _OWN.items():
        if _is_ours(sys.modules.get(name), home):
            _MINE[name] = sys.modules.pop(name)  # remembered, and no longer served to others


def _is_own_module(path) -> bool:
    path = Path(str(path)).resolve()
    return path.parent == HERE and path.name.startswith("test_") and path.suffix == ".py"


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "needs_sim: drives a gate netlist the flow writes (synth, pnr); "
                   "not part of the unit stage")


def pytest_collectstart(collector):
    if _is_own_module(collector.path):
        _claim_helpers()


def pytest_collectreport(report):
    # A report has no absolute path; this hook is only called for nodes under this
    # directory, and releasing twice is harmless.
    if report.nodeid.split("::")[0].endswith(".py"):
        _release_helpers()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    # Not scoped to this directory by pytest: called for every design's tests.
    if not _is_own_module(item.path):
        return (yield)
    _claim_helpers()
    try:
        return (yield)
    finally:
        _release_helpers()
