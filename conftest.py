"""The whole-repository run: what a bare `pytest` leaves out, and why.

A bare `pytest` (or `pytest .`, `pytest designs scripts`) at the repository
root collects every design's suite and the tools' own, and is meant to say
green or red in about two minutes on the 32-thread desktop. A few tests take
minutes to hours each — a whole-decoder simulation under Spire's interpreter
runs at about 50 cycles a second — and one of them is enough to turn that
answer into a 20-minute wait. Those carry `slow`.

A run that names a narrower path than the test roots runs them like any other
test: `pytest designs/h264/tests` is the design's whole suite, and so is the
flow's `unit` stage, which names the design's test root (`harness.yaml`). So
`slow` takes nothing out of what a stage checks; it decides only what the
two-minute run spends its time on. `--slow` puts them back in a whole run, and
an `-m` expression that names `slow` is obeyed as written.

A design marks its own (`designs/<d>/tests/conftest.py`), by test or by file;
this file only registers the mark and does the leaving out.
"""

from __future__ import annotations

from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.addoption("--slow", action="store_true",
                     help="run `slow` tests in a whole-repository run too")


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "slow: minutes or more; a whole-repository run leaves it out "
                   "(root conftest.py), a run naming the test's path runs it")


def whole_run(config) -> bool:
    """True when the run names no path narrower than the test roots."""
    if config.args_source == pytest.Config.ArgsSource.TESTPATHS:
        return True
    root = Path(config.rootpath).resolve()
    roots = {root, *(root / p for p in config.getini("testpaths"))}
    base = Path(config.invocation_params.dir)
    named = [Path(a.split("::", 1)[0]) for a in config.args]
    return bool(named) and all("::" not in a for a in config.args) \
        and all((base / p).resolve() in roots for p in named)


@pytest.hookimpl(trylast=True)           # after the designs' conftests have marked theirs
def pytest_collection_modifyitems(config, items):
    if config.getoption("--slow") or "slow" in (config.getoption("markexpr") or "") \
            or not whole_run(config):
        return
    slow = [i for i in items if i.get_closest_marker("slow")]
    if slow:
        config.hook.pytest_deselected(items=slow)
        items[:] = [i for i in items if not i.get_closest_marker("slow")]
