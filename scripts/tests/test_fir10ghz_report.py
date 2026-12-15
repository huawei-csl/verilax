"""The fir10ghz report against the iteration log it is generated from (TODO #130g).

`designs/fir10ghz/report/REPORT.md` is built by `build.py` from the table in
`designs/fir10ghz/ITERATIONS.md` and the prose in `report.template`. A report that
is a second copy of a log goes stale the day the log moves, so this is the gate
that makes the copy a function of it: a log row edited without rebuilding the
report fails here, and so does a number in the prose that neither the log nor a
record it cites states — or a figure that names no commit, or one `main` lacks.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BUILD = REPO / "designs" / "fir10ghz" / "report" / "build.py"


def _build():
    spec = importlib.util.spec_from_file_location("fir10ghz_report_build", BUILD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_report_is_what_the_log_says(capsys):
    rc = _build().main(["--check"])
    assert rc == 0, capsys.readouterr().out


def test_every_plotted_step_is_read():
    mod = _build()
    rows, meta = mod.read_log()
    pts = {p["id"]: p for p in mod.points(rows)}
    # The ends of the history are where the report's headline comes from.
    assert pts["I3"]["target"] == "181.8" and pts["I3"]["achieved"] == "178.12"
    assert pts["I3"]["L"] == "5" and pts["I0"]["L"] == "3"
    assert {"F1", "F6"} <= meta["ff"] and "F7" not in meta["ff"]


def test_every_row_names_a_commit_and_the_report_cites_every_figure():
    mod = _build()
    rows, _ = mod.read_log()
    commits = mod.row_commits(rows)
    assert set(commits) == {r["id"] for r in rows}
    # `the same` takes the row above's commit.
    assert commits["I11b"] == commits["I11a"] and commits["I13c"] == commits["I13a"]
    spec = importlib.util.spec_from_file_location("results_ledger_217",
                                                  REPO / "scripts" / "results_ledger.py")
    rl = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = rl                      # its dataclasses look themselves up
    spec.loader.exec_module(rl)
    report = REPO / "designs" / "fir10ghz" / "report" / "REPORT.md"
    bad = [(n, v, text[:80]) for _, n, text, v in rl.audit([report], REPO)
           if v in ("uncited", "unresolved")]
    assert bad == []
