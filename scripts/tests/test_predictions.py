"""Predictions written before a run and scored after it (docs/ndf-harness HAR-DRIFT-005).

A prediction is scored once, from the build the run wrote, into a `scored`
line under it; a section already scored is refused. An unscored prediction in
a section that names a run is a warning and never an error; a malformed line,
or a score with no prediction, is an error. Every real iteration log and
experiment README is held to the format.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if "predictions_under_test" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("predictions_under_test",
                                                   REPO_ROOT / "scripts" / "predictions.py")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["predictions_under_test"] = _mod
    _spec.loader.exec_module(_mod)
P = sys.modules["predictions_under_test"]

LOG = """# a design — the iteration log

## I15 — the last step (2026-12-01, kept)

predicted (2026-12-01): area_um2 870, fmax_mhz 8900
scored (status_x_1234567): area_um2 870 vs 861 (+1.0 %), fmax_mhz 8900 vs 8917.12 (-0.2 %)

## I16 — a step not yet run

predicted (2026-12-10): area_um2 900, fmax_mhz 9000, setup_slack_ns 0.002, power_mw 30

## I17 — a step whose run is in, unscored

- predicted (2026-12-10): area_um2 850

Run `status_x_89abcdef`.
"""


def build(tmp: Path) -> Path:
    (tmp / "pnr").mkdir(parents=True)
    (tmp / "pnr" / "pnr.txt").write_text("design_area_um2\t861\nfmax_mhz\t8917.12\nsetup_slack_ns\t0.001\n")
    (tmp / "power").mkdir()
    (tmp / "power" / "power.txt").write_text("total_w\t3.44e-02\n")
    return tmp


def test_unscored_prediction_with_a_run_is_a_warning_only(tmp_path, capsys):
    f = tmp_path / "ITERATIONS.md"
    f.write_text(LOG)
    found = P.check_file(f)
    assert [(x.level, x.line) for x in found] == [("warning", 14)]
    assert P.main(["check", str(f)]) == 0
    assert "1 warning(s)" in capsys.readouterr().out


@pytest.mark.parametrize("bad", [
    "predicted (2026-12-10): area 900",                 # unknown figure
    "predicted (2026-12-10): area_um2 nine hundred",
    "predicted: area_um2 900",                          # no date -> not a prediction line at all
    "predicted (10.12.2026): area_um2 900",
    "scored (status_x_1234567): area_um2 900 vs 861",   # no error term
])
def test_a_malformed_line_or_an_orphan_score_is_an_error(tmp_path, bad):
    f = tmp_path / "README.md"
    f.write_text(f"## E1 — an experiment\n\n{bad}\n")
    levels = [x.level for x in P.check_file(f)]
    if bad.startswith("predicted:"):
        assert levels == []          # prose that says "predicted:" is left alone
    else:
        assert levels == ["error"]
        assert P.main(["check", str(f)]) == 1


def test_a_score_with_no_prediction_above_it_is_an_error(tmp_path):
    f = tmp_path / "README.md"
    f.write_text("## E1\n\nscored (status_x_1234567): area_um2 870 vs 861 (+1.0 %)\n")
    assert [x.text for x in P.check_file(f)] == ["a score with no prediction above it"]


def test_score_writes_the_line_under_the_prediction_and_refuses_a_second(tmp_path):
    f = tmp_path / "ITERATIONS.md"
    f.write_text(LOG)
    b = build(tmp_path / "build")
    line = P.score(f, "I16", b, "base", "status_x_fedcba9")
    assert line == ("scored (status_x_fedcba9): area_um2 900 vs 861 (+4.5 %), fmax_mhz 9000 vs "
                    "8917.12 (+0.9 %), setup_slack_ns 0.002 vs 0.001 (+1.0 ps), power_mw 30 vs 34.4 (-12.8 %)")
    text = f.read_text().splitlines()
    k = text.index("predicted (2026-12-10): area_um2 900, fmax_mhz 9000, setup_slack_ns 0.002, power_mw 30")
    assert text[k + 1] == line
    assert [x.level for x in P.check_file(f)] == ["warning"]      # I17 still unscored
    with pytest.raises(SystemExit, match="already scored"):
        P.score(f, "I16", b, "base", "status_x_fedcba9")
    # a bulleted prediction keeps its bullet
    assert P.score(f, "I17", b, "base", "status_x_89abcdef").startswith("- scored (status_x_89abcdef)")
    assert P.check_file(f) == []


def test_score_needs_a_routed_record(tmp_path):
    f = tmp_path / "ITERATIONS.md"
    f.write_text(LOG)
    with pytest.raises(SystemExit, match="run pnr first"):
        P.score(f, "I16", tmp_path / "empty", "base", "status_x_fedcba9")


def test_every_real_log_keeps_the_format():
    files = P.default_files(REPO_ROOT)
    assert files, "no iteration log or experiment README found"
    errors = [str(x) for f in files for x in P.check_file(f) if x.level == "error"]
    assert errors == []
