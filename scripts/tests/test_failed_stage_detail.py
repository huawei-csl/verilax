"""A FAIL whose log the evidence filter misses still shows the log.

`params` exits 1 on "UNTRIAGED clauses: D-0012". No line of its output carries
a word `EVIDENCE` has a pattern for, so the stage-detail section printed "No
output captured." over a log that names the clause and says what to do about
it. "No output" is a claim about the log, and it is only true of an empty one.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

PARAMS_LOG = """\
  $ python scripts/ndf_surface.py --coverage --map m.yaml --ndf ndf
28 mapped facts: 28 agrees, 0 diverges, 0 no-implementation, 0 spec-tbd
UNTRIAGED clauses: D-0012
  each needs a row in m.yaml, bucketed as one of fact | subsumed | behavioral | hole | meta
"""


def _render(tmp_path: Path, log: str | None) -> str:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "meta.tsv").write_text(
        "name\tstatus_x\ndesign\tfir\ndesign_build\tbuild\n"
        f"repo\t{tmp_path}\nstages_selected\tparams\n")
    (run_dir / "run.tsv").write_text("params\tFAIL\t0\n")
    if log is not None:
        (run_dir / "params.log").write_text(log)
    out = tmp_path / "out"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status_x.md").read_text().split("# Stage detail", 1)[1]


def test_a_failed_stage_shows_the_line_that_failed_it(tmp_path):
    detail = _render(tmp_path, PARAMS_LOG)
    assert "No output captured." not in detail
    assert "UNTRIAGED clauses: D-0012" in detail
    assert "each needs a row in m.yaml" in detail
    # The command is already in its own block; the tail does not repeat it.
    assert detail.count("ndf_surface.py --coverage") == 1


def test_a_failed_stage_with_an_empty_log_still_says_so(tmp_path):
    assert "No output captured." in _render(tmp_path, "")
