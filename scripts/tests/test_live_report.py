"""The status report is rewritten before every stage, and says so while it is.

A run's report used to be written once, at the end. So a two-and-a-half-hour
`pnr` was two and a half hours during which the twelve stages before it had
already answered and nothing showed them — and a run that ended early showed
nothing at all, which is the failure `test_self_copy.py` and the stopped-run
report each closed one half of.

`flow.sh` now re-renders the report before each stage starts, from the rows
already in `run.tsv`. That costs ~0.2 s against stages measured in minutes.

The cost of an intermediate report is that it can be mistaken for a final one,
and every assertion here is about that rather than about the rendering:

* `meta.tsv` carries `running`, and its PRESENCE is what "not finished" means.
  `flow.sh` clears it after the loop, which is what turns the last intermediate
  render into the final report.
* the bottom line leads with it, ahead of the stop notice and ahead of every
  count, because each of those counts is a count of what has happened so far —
  "none failed" is true of a run that has not yet reached the stage that fails.
* stages the run has not reached are rendered `pending`, DERIVED from
  `stages_selected` rather than written into `run.tsv`. They are transient: each
  becomes a real row the moment its stage starts. Without them a report rendered
  eight stages in reads as a design whose flow has eight stages.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

SELECTED = "deps spec rtl synth lec pnr signoff"


def _record(tmp_path: Path, running: str | None, done: list[tuple[str, str]]) -> Path:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    meta = [("name", "status_x"), ("design", "fir"), ("design_build", "build"),
            ("repo", str(tmp_path)), ("stages_selected", SELECTED)]
    if running is not None:
        meta.append(("running", running))
    (run_dir / "meta.tsv").write_text(
        "".join(f"{k}\t{v}\n" for k, v in meta))
    (run_dir / "run.tsv").write_text(
        "".join(f"{s}\t{st}\t1\n" for s, st in done))
    return run_dir


def _render(tmp_path: Path, run_dir: Path) -> str:
    out = tmp_path / "out"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status_x.md").read_text()


def test_an_in_progress_report_says_so_before_anything_else(tmp_path):
    md = _render(tmp_path, _record(tmp_path, "rtl", [("deps", "ok"), ("spec", "ok")]))
    bluf = md.split("::: bluf")[1]
    assert "NOT FINAL" in bluf and "`rtl` is running now" in bluf
    # Ahead of the counts it qualifies: a reader meeting "none failed" first has
    # already been told the wrong thing.
    assert bluf.index("NOT FINAL") < bluf.index("stage(s) ran green")


def test_stages_not_yet_reached_are_pending_and_not_absent(tmp_path):
    md = _render(tmp_path, _record(tmp_path, "rtl", [("deps", "ok"), ("spec", "ok")]))
    for stage in ("synth", "lec", "pnr", "signoff"):
        assert re.search(rf"^\| `{stage}` \| · pending ", md, re.M), stage
    assert re.search(r"^\| `rtl` \| ▶ running ", md, re.M)
    # And they are not claimed to have been measured.
    assert "4 further stage(s) have not been reached" in md


def test_pending_rows_are_derived_and_never_written_to_run_tsv(tmp_path):
    # They are transient. A pending row persisted into the record would still be
    # there after the stage ran, and the run's own evidence would disagree with
    # itself about what happened.
    run_dir = _record(tmp_path, "rtl", [("deps", "ok"), ("spec", "ok")])
    before = (run_dir / "run.tsv").read_text()
    _render(tmp_path, run_dir)
    assert (run_dir / "run.tsv").read_text() == before
    assert "pending" not in before


def test_a_finished_run_carries_no_in_progress_notice(tmp_path):
    # flow.sh clears `running` after the loop, which is what turns the last
    # intermediate render into the final report.
    md = _render(tmp_path, _record(tmp_path, "", [("deps", "ok"), ("spec", "ok")]))
    assert "NOT FINAL" not in md
    assert "pending" not in md


def test_a_record_with_no_running_key_at_all_renders_as_final(tmp_path):
    # Every report written before this existed, re-rendered later.
    md = _render(tmp_path, _record(tmp_path, None, [("deps", "ok"), ("spec", "ok")]))
    assert "NOT FINAL" not in md and "pending" not in md


def test_flow_sh_renders_before_each_stage_and_clears_it_after():
    src = FLOW_SH.read_text()
    # Called for the stage about to run, BEFORE it runs rather than after it: what
    # a reader wants during a long stage is everything that came before it.
    call = src.index('live_report "$s"')
    # The bare call, anchored: `head1 "$s" "n/a"` is an earlier line that starts
    # with the same text, and matching it compares against the wrong branch.
    runs = re.search(r'^\s*head1 "\$s"\s*$', src, re.M)
    assert runs and call < runs.start(), \
        "the render moved after the stage it is supposed to precede"
    # And cleared once the loop is done, which is what turns the last intermediate
    # render into the final report.
    clear = src.index('meta running ""')
    assert clear > call, \
        "flow.sh no longer clears `running`, so every report reads as unfinished"


def test_a_report_that_cannot_be_written_does_not_fail_the_run():
    # A report is not a finding about the design, and the run is the thing worth
    # protecting -- this is the one call in the file that must never propagate.
    src = FLOW_SH.read_text()
    body = src.split("live_report() {")[1].split("\n}")[0]
    assert "|| true" in body
    assert '[ "${WRITE_REPORT}" = 1 ]' in body, "--no-report must suppress it too"
