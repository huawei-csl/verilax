"""One status file per design, built up across runs, rewritten as each run goes.

A run used to write a report of its own, named for its commit and patch, and a
`--from pnr` run's report listed `pnr` alone — the netlist it routed came from a
run nobody could see from it. Now every run folds its rows into
`reports/status/logs/stages.tsv` and re-renders `reports/status/status.md`, so:

* a stage this run did not run keeps the row of the run that last did, with that
  run's date — the board is the design's state, not one run's;
* `reused` and `not-run` never overwrite a row: the files are still the ones an
  earlier run wrote, and that run's row answers for them;
* a stage whose inputs changed after it ran is marked out of sync, and the arrow
  from the changed file into it is drawn dashed red;
* each stage's latest log is copied to `logs/<stage>.log`.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"
STALE_RED = "#d93025"


def _run(tmp_path: Path, name: str, rows: list[tuple[str, str]], date: str) -> Path:
    run_dir = tmp_path / "flow-logs" / name
    run_dir.mkdir(parents=True)
    selected = " ".join(s for s, _ in rows)
    (run_dir / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in (
        ("name", name), ("design", "fir"), ("design_build", "build"),
        ("design_top", "fir6_top"), ("repo", str(tmp_path)), ("date", date),
        ("commit", "abc1234"), ("dirty", "no"), ("stages_selected", selected),
        ("invocation", f"scripts/flow.sh --design fir {selected}"))))
    (run_dir / "run.tsv").write_text("".join(f"{s}\t{st}\t1\n" for s, st in rows))
    for s, st in rows:
        (run_dir / f"{s}.log").write_text(f"[{s}] {st} in {name}\n")
    return run_dir


def _render(tmp_path: Path, run_dir: Path) -> str:
    out = tmp_path / "status"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(run_dir),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status.md").read_text()


def _row(md: str, stage: str) -> str:
    m = re.search(rf"^\| `{stage}` \|.*$", md, re.M)
    assert m, f"no row for {stage}"
    return m.group(0)


def _build(tmp_path: Path, synth_age: float, rtl_age: float) -> None:
    b = tmp_path / "build"
    (b / "synth").mkdir(parents=True, exist_ok=True)
    # An hour ahead, not now. A stage's inputs are resolved in the REAL checkout
    # -- `rtl` reads designs/fir/hw/ -- and in a worktree made seconds ago those
    # files are younger than a fixture output dated `now - 10`, so `rtl` was out
    # of sync and the test failed exactly when `wt.sh verify` follows `wt.sh new`.
    now = time.time() + 3600
    for rel, age in (("synth/fir6_top.mapped.v", synth_age), ("synth/area.txt", synth_age),
                     ("synth/synth.log", synth_age), ("fir6_top.v", rtl_age)):
        f = b / rel
        f.write_text(rel + "\n")
        os.utime(f, (now - age, now - age))


def test_a_stage_this_run_skipped_keeps_the_row_of_the_run_that_ran_it(tmp_path):
    _build(tmp_path, synth_age=50, rtl_age=100)
    _render(tmp_path, _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "ok")], "2026-10-01 10:00 UTC"))
    md = _render(tmp_path, _run(tmp_path, "run2", [("pnr", "PARTIAL")], "2026-10-02 10:00 UTC"))
    synth, pnr = _row(md, "synth"), _row(md, "pnr")
    # synth's row is run1's, with run1's date: not marked as this run's.
    assert "✅ ok" in synth and "this run" not in synth
    assert "this run" in pnr
    assert md.index("| `synth` |") < md.index("| `pnr` |")
    state = (tmp_path / "status" / "logs" / "stages.tsv").read_text()
    assert re.search(r"^synth\tok\t.*\trun1\t", state, re.M)
    assert re.search(r"^pnr\tPARTIAL\t.*\trun2\t", state, re.M)
    # Each stage's latest log sits beside the board.
    assert "in run1" in (tmp_path / "status" / "logs" / "synth.log").read_text()
    assert "in run2" in (tmp_path / "status" / "logs" / "pnr.log").read_text()


def _boxes(tmp_path: Path) -> set[str]:
    svg = (tmp_path / "status" / "logs" / "flow-graph.svg").read_text()
    return set(re.findall(r">([a-z][a-z-]*)</text>", svg))


def test_the_figure_draws_every_stage_on_the_board_not_only_this_runs(tmp_path):
    # A one-stage run used to draw one box under a table of every stage: the
    # figure filtered on what the RUN selected, the table on what the BOARD holds.
    _build(tmp_path, synth_age=50, rtl_age=100)
    _render(tmp_path, _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "ok")], "2026-10-01 10:00 UTC"))
    _render(tmp_path, _run(tmp_path, "run2", [("conform-rtl", "ok")], "2026-10-02 10:00 UTC"))
    boxes = _boxes(tmp_path)
    assert {"rtl", "synth", "conform-rtl"} <= boxes
    # A stage no run has reached is still not drawn: the board says nothing of it.
    assert "pnr" not in boxes


def test_reused_and_not_run_never_overwrite_a_row(tmp_path):
    _build(tmp_path, synth_age=50, rtl_age=100)
    _render(tmp_path, _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "FAIL")], "2026-10-01 10:00 UTC"))
    md = _render(tmp_path, _run(tmp_path, "run2", [("rtl", "reused"), ("synth", "not-run")],
                                "2026-10-02 10:00 UTC"))
    assert "❌ FAIL" in _row(md, "synth")
    assert "✅ ok" in _row(md, "rtl")


def test_a_stage_whose_input_moved_after_it_ran_is_out_of_sync(tmp_path):
    # rtl rewrote fir6_top.v AFTER synth last ran: synth's row and the arrow
    # from fir6_top.v into synth's files describe a netlist that is gone.
    _build(tmp_path, synth_age=100, rtl_age=10)
    md = _render(tmp_path, _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "ok")], "2026-10-01 10:00 UTC"))
    assert "out of sync" in _row(md, "synth")
    assert "out of sync" not in _row(md, "rtl")
    bluf = md.split("::: bluf")[1].split(":::")[0]
    assert "**Out of sync (1):** `synth`" in bluf
    svg = (tmp_path / "status" / "logs" / "flow-graph.svg").read_text()
    assert f'stroke="{STALE_RED}"' in svg and "out of sync" in svg


def test_in_sync_draws_no_red_dashes(tmp_path):
    _build(tmp_path, synth_age=10, rtl_age=100)
    md = _render(tmp_path, _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "ok")], "2026-10-01 10:00 UTC"))
    assert "out of sync" not in _row(md, "synth")
    svg = (tmp_path / "status" / "logs" / "flow-graph.svg").read_text()
    assert f'stroke="{STALE_RED}"' not in svg.split("<rect", 1)[1]


def test_flow_sh_rerenders_after_every_finished_stage():
    # Before the stage was already there; after it is what makes stage 1's
    # verdict readable the moment stage 1 ends, not when stage 2 starts.
    body = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    row = """printf '%s\\t%s\\t%s%s\\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" "${COST}" >> "${RUN_DIR}/run.tsv"\n"""
    after = body.split(row)[-1]
    assert 'live_report ""' in after.split("done\n", 1)[0]
    # And the per-run report and its archiver are gone from the run.
    assert "status_archive.py" not in body.split("# ---------------------------------------------------------------- report", 1)[1]


def test_a_pulled_record_is_folded_into_the_local_board(tmp_path):
    # What scripts/slurm/pull.sh brings back: a collected record whose stage logs
    # sit under logs/ and whose meta names the CLUSTER's checkout. Rebuilt here
    # with --repo, it reads this checkout's files and keeps the local rows for
    # the stages the job did not run.
    _build(tmp_path, synth_age=50, rtl_age=100)
    _render(tmp_path, _run(tmp_path, "local1", [("rtl", "ok"), ("synth", "ok")], "2026-10-01 10:00 UTC"))
    rec = tmp_path / "status" / "logs" / "runs" / "cluster1"
    (rec / "logs").mkdir(parents=True)
    (rec / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in (
        ("name", "cluster1"), ("design", "fir"), ("design_build", "build"),
        ("repo", "/storage/nowhere/verilax"), ("date", "2026-10-03 10:00 UTC"),
        ("invocation", "scripts/flow.sh --design fir pnr"))))
    (rec / "run.tsv").write_text("pnr\tPARTIAL\t900\n")
    (rec / "logs" / "pnr.log").write_text("[pnr] routed on the cluster\n")
    out = tmp_path / "status"
    r = subprocess.run(["python3", str(FLOW_REPORT), "--run-dir", str(rec), "--repo", str(tmp_path),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    md = (out / "status.md").read_text()
    assert "◐ PARTIAL" in _row(md, "pnr") and "this run" in _row(md, "pnr")
    assert "✅ ok" in _row(md, "synth")
    assert "routed on the cluster" in (out / "logs" / "pnr.log").read_text()
    assert "/storage/nowhere" not in _row(md, "synth")


def test_a_renamed_stage_keeps_its_row_and_a_removed_one_leaves_the_board(tmp_path):
    """The board answers for the stages the manifest has NOW (2026-10-19).

    A board written before the stage renames carries `cppsim`, `verify-rtl` and
    the like; those rows move to the new names with their logs, so a verdict is
    not lost because the word for it changed. A stage the manifest no longer has
    at all -- `area` was removed, `fwsim` folded into `conform-rtl` -- leaves the
    board, or the bottom line would keep counting a stage no run can produce.
    """
    _build(tmp_path, synth_age=50, rtl_age=100)
    old = [("verify-rtl", "ok"), ("cppsim", "n/a"), ("fwsim", "n/a"),
           ("area", "n/a"), ("cycle", "n/a"), ("synth", "ok")]
    _render(tmp_path, _run(tmp_path, "run1", old, "2026-10-01 10:00 UTC"))
    md = _render(tmp_path, _run(tmp_path, "run2", [("pnr", "ok")], "2026-10-02 10:00 UTC"))
    state = (tmp_path / "status" / "logs" / "stages.tsv").read_text()
    for gone in ("verify-rtl", "cppsim", "fwsim", "area", "cycle"):
        assert not re.search(rf"^{gone}\t", state, re.M), gone
        assert f"| `{gone}` |" not in md, gone
    assert re.search(r"^check-pycc\tok\t.*\trun1\t", state, re.M)
    assert re.search(r"^rtlsim\tn/a\t", state, re.M)
    assert re.search(r"^esl\tn/a\t", state, re.M)
    assert "✅ ok" in _row(md, "check-pycc")
    # The log moved with the row.
    assert "in run1" in (tmp_path / "status" / "logs" / "check-pycc.log").read_text()


def test_recent_runs_are_a_grid_with_every_stage_and_no_truncation(tmp_path):
    """"Recent runs" used to list a run's stages as text and cut it at ten ("… 9
    more"). The grid has a row per stage and a column per run, one glyph each."""
    _build(tmp_path, synth_age=50, rtl_age=100)
    run1 = _run(tmp_path, "run1", [("rtl", "ok"), ("synth", "FAIL")], "2026-10-01 10:00 UTC")
    _render(tmp_path, run1)
    # Collected, as flow.sh leaves a finished run's record beside the board.
    shutil.copytree(run1, tmp_path / "status" / "logs" / "runs" / "run1")
    md = _render(tmp_path, _run(tmp_path, "run2", [("synth", "ok"), ("pnr", "PARTIAL")], "2026-10-02 10:00 UTC"))
    hist = md.split("# Recent runs", 1)[1].split("# Reproducing", 1)[0]
    assert "more" not in hist
    # Newest first: run2 is column 1 and this run, run1 column 2.
    assert re.search(r"^\| 1 \| 2026-10-02 [0-9:]+ · this run \|", hist, re.M)
    assert re.search(r"^\| 2 \| 2026-10-01 [0-9:]+ · \[record\]", hist, re.M)
    rows = {m.group(1): [c.strip() for c in m.group(2).split("|")]
            for m in re.finditer(r"^\| `([^`]+)` \| (.*) \|$", hist, re.M)}
    assert rows["rtl"] == ["", "✅"]          # run2 did not select it
    assert rows["synth"] == ["✅", "❌"]
    assert rows["pnr"] == ["◐", ""]
