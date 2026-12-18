"""`flow_report.py`'s three seams, each on its own: load, derive, render.

`main()` was one 1 100-line function that read the run, folded it into the
board's state, counted verdicts and wrote Markdown in one pass, so a change to
how a verdict is counted could only be tested by rendering a whole board and
grepping it. It is now four calls:

* `load(run_dir, out_dir, repo)` reads everything a board is made of and is the
  only one that touches the disk (it folds the run into the state file, which
  is the one write a load makes);
* `derive(ld)` turns that into what the board says -- the verdict lists, the
  reasons, a live run's running and pending rows -- and reads nothing;
* `render(ld, dv)` turns both into Markdown lines plus the files the board links
  (the flow figure), and writes nothing;
* `write_board` writes them.

The other report tests render whole boards through the CLI; these pin each seam
so that a change to one is tested without the other two.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
_SPEC = importlib.util.spec_from_file_location("flow_report", REPO_ROOT / "scripts" / "flow_report.py")
FR = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("flow_report", FR)
_SPEC.loader.exec_module(FR)

SELECTED = "deps spec rtl synth lec"


def _run(tmp_path: Path, rows: list[tuple], running: str | None = None,
         design: str = "fir") -> Path:
    run_dir = tmp_path / "out" / "logs" / "runs" / "status_t1"
    run_dir.mkdir(parents=True)
    meta = [("name", "status_t1"), ("design", design), ("design_build", "build"),
            ("repo", str(tmp_path)), ("date", "2026-12-14 10:00 UTC"), ("commit", "abc1234"),
            ("dirty", "no"), ("stages_selected", SELECTED),
            ("invocation", f"scripts/flow.sh --design {design}")]
    if running:
        meta.append(("running", running))
    (run_dir / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in meta))
    (run_dir / "run.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    return run_dir


# ------------------------------------------------------------------- load

def test_load_reads_the_record_and_folds_it_into_the_state(tmp_path):
    run_dir = _run(tmp_path, [("deps", "ok", "3"), ("spec", "FAIL", "1")])
    out = tmp_path / "out"
    ld = FR.load(run_dir, out, tmp_path)
    assert ld.meta["design"] == "fir" and ld.meta["repo"] == str(tmp_path.resolve())
    assert [r[:2] for r in ld.rows] == [["deps", "ok"], ["spec", "FAIL"]]
    # The fold: the board's state now carries this run's rows, on disk too.
    assert ld.state["deps"]["verdict"] == "ok" and ld.state["deps"]["run"] == "status_t1"
    assert ld.state["spec"]["verdict"] == "FAIL"
    assert "status_t1" in (out / "logs" / "stages.tsv").read_text()
    # The base variant: no tag, and pnr's record is pnr.txt.
    assert ld.tag == "" and ld.variant == "base" and ld.pnr_txt.name == "pnr.txt"


def test_load_reads_a_stage_log_once_and_links_only_one_that_exists(tmp_path):
    run_dir = _run(tmp_path, [("deps", "ok", "3")])
    out = tmp_path / "out"
    (out / "logs").mkdir(parents=True, exist_ok=True)
    (out / "logs" / "deps.log").write_text("$ scripts/deps.sh\nall tools found\n")
    ld = FR.load(run_dir, out, tmp_path)
    assert ld.stage_log("deps") == ["$ scripts/deps.sh", "all tools found"]
    (out / "logs" / "deps.log").write_text("changed\n")
    assert ld.stage_log("deps")[-1] == "all tools found"       # cached, read once
    assert ld.log_link("deps") == "deps.log" and ld.log_link("spec") == ""
    assert ld.run_href("status_t1") == "logs/runs/status_t1/meta.tsv"
    assert ld.run_href("status_gone") == "" and ld.run_href("") == ""


def test_load_returns_none_when_there_is_nothing_to_render(tmp_path):
    run_dir = _run(tmp_path, [])
    assert FR.load(run_dir, tmp_path / "out", tmp_path) is None
    # A live run with no row yet is something to render: its first stage is running.
    run_dir2 = tmp_path / "live"
    run_dir2.mkdir()
    (run_dir2 / "meta.tsv").write_text(
        "name\tstatus_t2\ndesign\tfir\nrepo\t%s\nrunning\tdeps\nstages_selected\tdeps\n" % tmp_path)
    (run_dir2 / "run.tsv").write_text("")
    assert FR.load(run_dir2, tmp_path / "out2", tmp_path) is not None


def test_load_without_an_out_dir_renders_into_the_board_the_record_names(tmp_path):
    """P-0027: a variant's record defaulted to the design's own board, and on
    2026-12-17 folded aes's Spire run over 20 of its pyCircuit rows."""
    for build, board in (("designs/fir/build/spire", "designs/fir/build/spire/reports/status"),
                         ("designs/fir/build", "designs/fir/reports/status")):
        run_dir = _run(tmp_path / build.replace("/", "_"), [("deps", "ok", "3")])
        meta = run_dir / "meta.tsv"
        meta.write_text(meta.read_text().replace("design_build\tbuild\n", f"design_build\t{build}\n"))
        ld = FR.load(run_dir, None, tmp_path)
        assert ld.out_dir == tmp_path / board
        assert "status_t1" in (tmp_path / board / "logs" / "stages.tsv").read_text()
        if "spire" in build:     # the variant's record never touched the design's own board
            assert not (tmp_path / "designs/fir/reports/status").exists()


# ------------------------------------------------------------------- derive

def _ld(rows, state, **over) -> SimpleNamespace:
    """A load, by hand: derive reads these fields and nothing on disk."""
    ld = SimpleNamespace(
        meta={"name": "r1", "design": "d", "stages_selected": ""}, rows=rows, state=state,
        unserved_why={}, order=["deps", "spec", "rtl", "synth", "lec", "conform-rtl"],
        sync={}, tag="", name="r1", conform_head={}, tallies=[])
    for k, v in over.items():
        setattr(ld, k, v)
    return ld


def _st(verdict, run="r1", why="", secs="1"):
    return {"verdict": verdict, "run": run, "why": why, "secs": secs}


def test_derive_counts_the_board_from_the_state_and_the_run_from_its_rows():
    rows = [["deps", "ok", "3"], ["spec", "reused", "0", "current since 10:00"]]
    state = {"deps": _st("ok"), "spec": _st("ok"), "rtl": _st("FAIL", run="r0"),
             "synth": _st("n/a", why="no netlist")}
    dv = FR.derive(_ld(rows, state))
    assert dv.ok == ["deps", "spec"] and dv.fail == ["rtl"] and dv.na == ["synth"]
    assert dv.reused == ["spec"]                       # a claim about the run: its rows
    assert dv.reuse_why == {"spec": "current since 10:00"}
    assert dv.na_why == {"synth": "no netlist"}
    assert dv.reached == "spec" and dv.total == 3
    assert [s for s, _, _ in dv.stages] == ["deps", "spec", "rtl", "synth"]   # flow order


def test_derive_tells_unserved_from_n_a_by_the_manifests_reason_and_copies_the_rows():
    rows = [["lec", "n/a", "0", "owed,  no  prover"], ["rtl", "n/a", "0", "another reason"]]
    ld = _ld(rows, {"lec": _st("unserved"), "rtl": _st("n/a")},
             unserved_why={"lec": "owed, no prover", "rtl": "not this one"})
    dv = FR.derive(ld)
    assert [r[1] for r in dv.rows] == ["unserved", "n/a"]
    assert ld.rows[0][1] == "n/a"                      # the load is not mutated
    assert dv.unserved == ["lec"] and dv.na == ["rtl"]


def test_derive_lays_a_live_runs_running_and_pending_rows_over_the_board():
    ld = _ld([["deps", "ok", "1"]], {"deps": _st("ok"), "rtl": _st("ok", run="r0")},
             meta={"name": "r1", "design": "d", "running": "spec",
                   "stages_selected": "deps spec rtl"})
    dv = FR.derive(ld)
    assert dict((s, st) for s, st, _ in dv.stages) == {
        "deps": "ok", "spec": "running", "rtl": "pending"}
    assert dv.running == "spec" and dv.pending == ["rtl"]
    # The counts are of the board before the overlay: rtl's earlier ok still
    # counts while this run has yet to reach it.
    assert dv.ok == ["deps", "rtl"]


def test_derive_keeps_only_the_tallies_of_stages_the_board_stands_behind():
    t_ok = {"oracle": "independent", "compared": 10, "matched": 10}
    t_old = {"oracle": "independent", "compared": 99, "matched": 99}
    ld = _ld([["conform-rtl", "ok", "1"]], {"conform-rtl": _st("ok"), "check-pycc": _st("MISSING")},
             tallies=[("check-pycc", t_old), ("conform-rtl", t_ok)],
             conform_head={"conform-rtl": "108 passed"})
    dv = FR.derive(ld)
    assert dv.stimulus_rows == [("conform-rtl", t_ok)]
    assert dv.conform_head["conform-rtl"].startswith("108 passed · ")
    assert ld.conform_head == {"conform-rtl": "108 passed"}    # copied, not mutated


# ------------------------------------------------------------------- render

def _loaded(tmp_path, rows):
    run_dir = _run(tmp_path, rows)
    ld = FR.load(run_dir, tmp_path / "out", tmp_path)
    # Every on-demand read replaced: render must make its board from these alone.
    ld.stage_log = lambda s: {"spec": ["$ scripts/ndf.py check", "error: 3 clauses dangle"]}.get(s, [])
    ld.log_link = lambda s: f"{s}.log"
    ld.run_href = lambda rid: ""
    ld.graph = lambda statuses, sync: "<svg>figure</svg>"
    return ld


def test_render_makes_lines_and_the_figure_and_writes_nothing(tmp_path):
    ld = _loaded(tmp_path, [("deps", "ok", "3"), ("spec", "FAIL", "1")])
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    lines, assets = FR.render(ld, FR.derive(ld))
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == before
    assert assets == {"logs/flow-graph.svg": "<svg>figure</svg>\n"}
    md = "\n".join(lines)
    assert md.startswith("---\ntitle: \"fir — Flow Status: NDF → GDS\"")
    assert "**1 failed** (`spec`)" in md
    assert '<img src="logs/flow-graph.svg"' in md
    # The failed stage's detail is its log's tail, from the accessor.
    assert "error: 3 clauses dangle" in md
    assert "| `spec` | [" in md and "](logs/spec.log)" in md


def test_render_without_a_figure_says_so(tmp_path):
    ld = _loaded(tmp_path, [("deps", "ok", "3")])
    ld.graph = lambda statuses, sync: None
    lines, assets = FR.render(ld, FR.derive(ld))
    assert assets == {} and "<p>No stage in this run produces a file.</p>" in lines


# ------------------------------------------------------------------- write_board

def test_write_board_writes_the_files_then_the_markdown(tmp_path, capsys):
    rc = FR.write_board(tmp_path, "status-x", ["# a", "b"], {"logs/flow-graph-x.svg": "<svg/>\n"},
                        build_html=False)
    assert rc == 0
    assert (tmp_path / "status-x.md").read_text() == "# a\nb\n"
    assert (tmp_path / "logs" / "flow-graph-x.svg").read_text() == "<svg/>\n"
    assert not list(tmp_path.glob(".*.tmp")) and not (tmp_path / "status-x.html").exists()
    assert f"wrote {tmp_path / 'status-x.md'}" in capsys.readouterr().out


def test_the_cli_is_the_four_calls(tmp_path):
    import subprocess
    run_dir = _run(tmp_path, [("deps", "ok", "3")])
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "flow_report.py"),
                        "--run-dir", str(run_dir), "--out-dir", str(out), "--repo", str(tmp_path),
                        "--no-html"], capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    md = (out / "status.md").read_text()
    ld = FR.load(run_dir, out, tmp_path)
    assert md == "\n".join(FR.render(ld, FR.derive(ld))[0]) + "\n"
    empty = _run(tmp_path / "e", [])
    r = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "flow_report.py"),
                        "--run-dir", str(empty), "--out-dir", str(tmp_path / "e" / "out"),
                        "--no-html"], capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 1 and "nothing to render" in r.stderr
