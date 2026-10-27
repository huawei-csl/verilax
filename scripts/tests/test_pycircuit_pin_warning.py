"""The "not the pinned pyCircuit" warning compares commits, not strings.

The run's revision and the gitlink pin are both abbreviated hashes, and not
always to the same length: `1afc298a` against `1afc298` is one commit, and the
warning fired on it in every report.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"


def _render(tmp_path: Path, rev: str, pin: str) -> str:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "meta.tsv").write_text(
        "name\tstatus_x\ndesign\tfir\ndesign_build\tbuild\n"
        f"repo\t{tmp_path}\nstages_selected\tparams\n"
        f"pycircuit_rev\t{rev}\npycircuit_pin\t{pin}\n")
    (run_dir / "run.tsv").write_text("params\tok\t0\n")
    out = tmp_path / "out"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status.md").read_text()


@pytest.mark.parametrize("rev,pin", [("1afc298a", "1afc298"), ("1afc298", "1afc298a"),
                                     ("1afc298a", "1afc298a")])
def test_one_commit_at_two_lengths_is_not_a_mismatch(tmp_path, rev, pin):
    assert "**not** the pinned" not in _render(tmp_path, rev, pin)


def test_a_different_commit_is_still_named(tmp_path):
    assert "**not** the pinned `1afc298`" in _render(tmp_path, "380ca4ef", "1afc298")
