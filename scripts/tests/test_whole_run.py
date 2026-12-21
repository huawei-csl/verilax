"""The root conftest.py: a whole-repository run leaves `slow` out, a named path does not.

A bare `pytest -n auto` at the repository root answers in about two minutes
only because the tests that take minutes each (h264's Spire benches) are left
out of it; a run that names a design's tests, as the flow's `unit` stage does,
must still run every one of them. Which run is which is `whole_run`'s answer,
checked here on the shapes pytest hands it. And with `-n` and no `--dist`, the
tests are spread by work stealing, not xdist's up-front `load` (183 s against
88 s for the bare run at 35a3f884); a named `--dist` is obeyed.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("root_conftest_under_test", REPO_ROOT / "conftest.py")
RC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RC)


def config(args, source=pytest.Config.ArgsSource.ARGS, cwd=REPO_ROOT):
    return SimpleNamespace(
        args_source=source, args=list(args), rootpath=REPO_ROOT,
        invocation_params=SimpleNamespace(dir=cwd),
        getini=lambda key: {"testpaths": ["designs", "scripts"]}[key])


@pytest.mark.parametrize("args, cwd, whole", [
    (["designs", "scripts"], REPO_ROOT, True),           # pytest's own expansion of a bare run
    (["."], REPO_ROOT, True),
    (["designs"], REPO_ROOT, True),
    ([".."], REPO_ROOT / "scripts", True),
    (["designs/h264/tests"], REPO_ROOT, False),           # what `unit` names
    (["designs/h264/tests/test_top_spire.py"], REPO_ROOT, False),
    (["designs::x"], REPO_ROOT, False),
    (["tests"], REPO_ROOT / "scripts", False),
])
def test_a_whole_run_is_one_that_names_nothing_narrower_than_the_roots(args, cwd, whole):
    assert RC.whole_run(config(args, cwd=cwd)) is whole


def test_a_bare_run_is_whole():
    assert RC.whole_run(config(["designs", "scripts"], pytest.Config.ArgsSource.TESTPATHS))


def test_the_spire_benches_are_slow_and_a_named_directory_keeps_them():
    """h264 marks its `test_*_spire.py` slow; naming its directory collects them all."""
    def collected(*args):
        r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q",
                            "-p", "no:cacheprovider", *args],
                           cwd=REPO_ROOT, capture_output=True, text=True)
        return [line for line in r.stdout.splitlines() if "::" in line]
    slow = collected("designs/h264/tests", "-m", "slow")
    assert slow and all("_spire.py::" in t for t in slow)
    assert set(slow) <= set(collected("designs/h264/tests"))


def xconfig(args, dist="load", distload=False):
    return SimpleNamespace(invocation_params=SimpleNamespace(args=tuple(args)),
                           option=SimpleNamespace(distload=distload),
                           getvalue=lambda key: {"dist": dist}[key])


@pytest.mark.parametrize("args, dist, distload, stolen", [
    (["-n", "auto"], "load", False, True),                 # xdist's default for -n: replaced
    (["-n", "auto", "--dist", "load"], "load", False, False),
    (["-n", "auto", "--dist=load"], "load", False, False),
    (["-n", "auto", "-d"], "load", True, False),
    (["-n", "auto", "--dist", "loadgroup"], "loadgroup", False, False),   # wt.sh verify's
])
def test_an_unnamed_load_schedule_becomes_work_stealing(args, dist, distload, stolen, monkeypatch):
    pytest.importorskip("xdist")
    from xdist.scheduler import WorkStealingScheduling
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    made = []
    monkeypatch.setattr("xdist.scheduler.WorkStealingScheduling",
                        lambda config, log: made.append(config) or WorkStealingScheduling)
    got = RC.pytest_xdist_make_scheduler(xconfig(args, dist, distload), log=None)
    assert (got is WorkStealingScheduling) is stolen and len(made) == stolen


def test_a_dist_in_pytest_addopts_is_named(monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "--dist load")
    assert RC.dist_named(xconfig(["-n", "auto"]))
