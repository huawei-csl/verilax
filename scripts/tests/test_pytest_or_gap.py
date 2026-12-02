"""`scripts/pytest_or_gap.py`: the `unit` stage does not pass on a suite that all skipped.

pytest exits 0 when every collected test skipped, so a design's unit suite
whose tests skip for want of verilator, a C compiler or the cross toolchain
read as a green stage that had checked nothing. The runner exits 2 for that
case, and the stage declares `on-exit-2: partial`.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNNER = REPO_ROOT / "scripts" / "pytest_or_gap.py"


def _run(tmp_path: Path, body: str) -> subprocess.CompletedProcess[str]:
    (tmp_path / "test_x.py").write_text("import pytest\n" + body)
    return subprocess.run(
        [sys.executable, str(RUNNER), str(tmp_path), "-q", "-p", "no:cacheprovider"],
        cwd=tmp_path, capture_output=True, text=True)


def test_all_skipped_is_a_gap(tmp_path: Path) -> None:
    r = _run(tmp_path, "@pytest.mark.skip(reason='no verilator')\ndef test_a(): pass\n"
                       "def test_b(): pytest.skip('no clang')\n")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "GAP" in r.stderr and "no verilator" in r.stderr


def test_all_xfailed_is_a_gap(tmp_path: Path) -> None:
    r = _run(tmp_path, "@pytest.mark.xfail(reason='open')\ndef test_a(): assert 0\n")
    assert r.returncode == 2, r.stdout + r.stderr


def test_one_pass_among_skips_is_a_pass(tmp_path: Path) -> None:
    r = _run(tmp_path, "def test_a(): pass\n"
                       "@pytest.mark.skip(reason='x')\ndef test_b(): pass\n")
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_failure_stays_a_failure(tmp_path: Path) -> None:
    r = _run(tmp_path, "def test_a(): assert 0\n"
                       "@pytest.mark.skip(reason='x')\ndef test_b(): pass\n")
    assert r.returncode == 1


def test_nothing_collected_is_pytests_own_code(tmp_path: Path) -> None:
    r = _run(tmp_path, "")
    assert r.returncode == 5


def test_the_unit_stage_uses_it_and_reads_exit_2_as_partial() -> None:
    stage = yaml.safe_load((REPO_ROOT / "harness.yaml").read_text())["stages"]["unit"]
    assert stage["owner"].startswith("scripts/pytest_or_gap.py ")
    assert stage["on-exit-2"] == "partial"
