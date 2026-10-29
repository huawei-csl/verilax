"""`hdl/scripts/perf_compare.py` — the `perf` stage, an ESL model against the RTL (TODO #131b).

What is checked:

* **the RTL's count is its last retire, not the sweep's budget.** The summary's
  `cycles` column is what a trace was run for; a comparator that read it would
  compare against a number the design never chose.
* **only a drained run is compared.** A capped trace and one that retired up to
  its budget are listed with their state and counted nowhere — a lower bound
  reported as the answer is the one way this could lie.
* **report-only (#131a): the tally has no `matched`, and its oracle is
  `unbanded`,** so the report prints "no band" and keeps it out of every total.
* **a design with no corpus or no sweep is MISSING** (42), never a pass, and one
  where nothing drained is a failure (1).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
sys.path.insert(0, str(REPO / "scripts"))
import flow_report  # noqa: E402
import perf_compare  # noqa: E402


def _build(tmp: Path, sweep_rows: list[str], esl_rows: list[str],
           retires: dict[str, list[int]]) -> Path:
    (tmp / "esl").mkdir(parents=True)
    (tmp / "esl" / "corpus.tsv").write_text(
        "# a comment line the model writes\ntrace\tstatus\trecords\tcycles\trob_count\n"
        + "".join(r + "\n" for r in esl_rows))
    sys_dir = tmp / "backends" / "sys"
    sys_dir.mkdir(parents=True)
    (sys_dir / "sweep-summary.tsv").write_text(
        "trace\trecords\tcycles\tcapped\tretire_events\tresult\tdiff_cycles\tports_differing\tstalled_at\n"
        + "".join(r + "\n" for r in sweep_rows))
    for t, cyc in retires.items():
        (sys_dir / f"{t}.v.retire").write_text(
            "# cycle\tunit\ttag\tdata\n" + "".join(f"{c:8d}\talu0  \t0x00\t-\n" for c in cyc))
    return tmp


def _sweep(t, budget, capped="no"):
    return f"{t}\t10\t{budget}\t{capped}\t10\tPASS\t0\t0\t0"


def test_rtl_count_is_the_last_retire_and_only_drained_runs_count(tmp_path):
    b = _build(tmp_path,
               [_sweep("a", 10000), _sweep("cap", 60000, "yes"), _sweep("busy", 5000),
                _sweep("nolog", 9000), _sweep("esl_failed", 9000)],
               ["a\tok\t10\t2000\t0", "cap\tok\t10\t90000\t0", "busy\tok\t10\t100\t0",
                "nolog\tok\t10\t100\t0", "esl_failed\tfail\t10\t0\t0"],
               {"a": [3, 400, 1000], "cap": [59990], "busy": [4000],
                "esl_failed": [10]})
    rows, tally = perf_compare.compare(b)
    by = {r["trace"]: r for r in rows}
    assert by["a"]["rtl_cycles"] == "1000" and by["a"]["ratio"] == "2.000"
    assert by["cap"]["rtl_state"] == "capped" and by["cap"]["ratio"] == ""
    # quiet for 1000 cycles of a 5000 budget: under the 2000-cycle window, so it never finished
    assert by["busy"]["rtl_state"] == "undrained" and by["busy"]["ratio"] == ""
    assert by["nolog"]["rtl_state"] == "no-log"
    assert by["esl_failed"]["rtl_state"].endswith("esl fail") and by["esl_failed"]["ratio"] == ""
    assert (tally["traces"], tally["compared"], tally["capped"], tally["undrained"]) == (5, 1, 1, 2)
    assert tally["ratio_geomean_x1000"] == 2000 and tally["cycles"] == 1000
    assert "matched" not in tally and tally["oracle"] == "unbanded"


def test_the_stage_writes_a_tally_the_report_reads_as_unbanded(tmp_path, capsys):
    b = _build(tmp_path, [_sweep("a", 10000), _sweep("b", 10000)],
               ["a\tok\t10\t500\t0", "b\tok\t10\t2000\t0"],
               {"a": [1000], "b": [1000]})
    assert perf_compare.main(["--build", str(b)]) == 0
    assert "2 of 2 traces compared" in capsys.readouterr().out
    t = flow_report.read_stimulus(b / "perf" / "stimulus.tsv")
    assert t["oracle"] == "unbanded" and t["compared"] == 2
    assert flow_report.stimulus_said(t) == "2 timed, no band"
    assert flow_report.STIMULUS_STAGES["perf"] == "perf/stimulus.tsv"
    lines = (b / "perf" / "perf.tsv").read_text().splitlines()
    assert lines[1].split("\t") == ["trace", "records", "esl_cycles", "rtl_cycles", "rtl_state", "ratio"]


def test_missing_inputs_are_missing_and_nothing_drained_is_a_failure(tmp_path):
    assert perf_compare.main(["--build", str(tmp_path)]) == perf_compare.MISSING
    b = _build(tmp_path / "x", [_sweep("cap", 60000, "yes")], ["cap\tok\t10\t9\t0"], {"cap": [5]})
    assert perf_compare.main(["--build", str(b)]) == 1
