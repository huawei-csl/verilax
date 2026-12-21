"""The results ledgers, and the README tables generated from them.

Every number in a report names the commit it was measured at and the command
that measured it, so that rerunning that command there reproduces it. The
figures live in ignored files — the build root and the status board — so the
README's used to point at boards no clone has. `scripts/results_ledger.py`
keeps a tracked `designs/<d>/RESULTS.tsv` per design, and the README tables are
generated from those.

Checked here: the committed tables are what the ledgers generate; every
committed ledger is well formed; `collect` reads the run that wrote a record and
no other; a run's commit is cited only when main has it, or when the branch
commit landed with the design's inputs unchanged; a row changes only when its
figure changes; and `gate` fails a report line that adds a measured figure
without a citation, or cites a commit main does not have — which `audit`
names `unresolved`.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


RL = _module("results_ledger", REPO_ROOT / "scripts" / "results_ledger.py")


# ── the committed tree ───────────────────────────────────────────────────────

def test_the_readme_tables_are_what_the_ledgers_generate():
    stale = RL.tables(REPO_ROOT, write=False)
    assert stale == [], (
        f"{', '.join(stale)}: the result tables disagree with designs/*/RESULTS.tsv; "
        "run `scripts/results_ledger.py tables` and commit what it rewrites")


def test_every_committed_ledger_is_well_formed():
    assert RL.check(REPO_ROOT) == []


def test_the_readmes_keep_their_result_regions():
    assert "<!-- results: fir -->" in (REPO_ROOT / "README.md").read_text()
    assert "<!-- results -->" in (REPO_ROOT / "designs" / "README.md").read_text()


# ── collect: which run wrote a record ────────────────────────────────────────

PNR = """# a comment
corner\tTT
hold_corner\tFF
clock_period_ps\t250
setup_slack_ns\t0.013
tns_ns\t0.000
setup_violations\t0
hold_violations\t0
design_area_um2\t453
utilization_pct\t48
drc_violations\t0
"""
SIGNOFF = """drc\tviolations\t208\t11 violations
lvs\tunsupported\t0\tno deck
glsim\tpass\t0\t99 passed
drc_violations_design\t0
drc_violations_library\t11
"""
POWER = """variant\tbase
corner\tTT
activity\tsimulated
total_w\t7.11e-03
leakage_w\t3.46e-05
"""


def _run(board: Path, name: str, date: str, stages: dict[str, str], *, commit="abc1234",
         variant="base", dirty=False, invocation="scripts/flow.sh --design d", seconds=1200):
    d = board / "logs" / "runs" / name
    d.mkdir(parents=True)
    meta = [("design", "d"), ("pnr_variant", variant), ("commit", commit),
            ("dirty", "yes" if dirty else "no"), ("date", date),
            ("invocation", invocation), ("repo", "/tmp/clone")]
    if dirty:
        meta += [("patchid", "feedbeef"), ("patch", "designs/d/reports/status/logs/patches/feedbeef.patch")]
    (d / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in meta))
    (d / "run.tsv").write_text("".join(f"{s}\t{v}\t{seconds}\t\n" for s, v in stages.items()))


def _stamp(path: Path, date: str):
    t = time.mktime(time.strptime(date, "%Y-%m-%d %H:%M")) - time.timezone
    os.utime(path, (t, t))


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    build = tmp_path / "designs" / "d" / "build"
    (build / "pnr").mkdir(parents=True)
    (build / "signoff").mkdir()
    (build / "power").mkdir()
    (build / "pnr" / "pnr.txt").write_text(PNR)
    (build / "signoff" / "signoff.txt").write_text(SIGNOFF)
    (build / "power" / "power.txt").write_text(POWER)
    (build / "pnr" / "pnr-clk999ps.txt").write_text(PNR)      # a leftover: no run made it
    for p in ("pnr/pnr.txt", "signoff/signoff.txt", "power/power.txt"):
        _stamp(build / p, "2026-12-14 10:30")
    return tmp_path


def _by(rows):
    return {(r["figure"], r["variant"]): r for r in rows}


def test_collect_reads_the_run_that_wrote_each_record(tree: Path):
    board = tree / "designs" / "d" / "reports" / "status"
    _run(board, "r_old", "2026-12-14 09:00", {"pnr": "ok", "signoff": "ok", "power": "ok"},
         commit="0ld0001")
    _run(board, "r_writer", "2026-12-14 10:00", {"pnr": "ok", "signoff": "PARTIAL",
                                                 "power": "ok"}, commit="5ec3104")
    # Later runs: one reused pnr, one failed it after the record was written.
    _run(board, "r_reuse", "2026-12-14 10:10", {"pnr": "reused"}, commit="1111111")
    _run(board, "r_late_fail", "2026-12-14 11:00", {"pnr": "FAIL"}, commit="2222222")
    rows = _by(RL.collect("d", tree))
    assert rows[("setup_slack", "base")]["run"] == "r_writer"
    assert rows[("setup_slack", "base")]["commit"] == "5ec3104"
    assert rows[("setup_slack", "base")]["corner"] == "TT"
    assert rows[("hold_violations", "base")]["corner"] == "FF"
    assert rows[("signoff", "base")]["value"] == \
        "PARTIAL (drc violations, lvs unsupported, glsim pass)"
    assert rows[("drc_library", "base")]["value"] == "11"
    assert rows[("power_total", "base")]["value"] == "7.11e-03"
    assert rows[("setup_slack", "base")]["record"] == \
        "designs/d/build/pnr/pnr.txt:setup_slack_ns"
    # Nothing on the board made the leftover variant's record.
    assert not any(v == "clk999ps" for _, v in rows)
    # A candidate is not yet mapped to main.
    assert {r["trace"] for r in rows.values()} == {"unmapped"}


def test_collect_marks_a_dirty_run_and_hides_host_paths(tree: Path):
    board = tree / "designs" / "d" / "reports" / "status"
    _run(board, "r", "2026-12-14 10:00", {"pnr": "ok", "signoff": "ok", "power": "ok"},
         dirty=True, invocation="/tmp/clone/scripts/flow.sh --design d --build /tmp/x")
    row = _by(RL.collect("d", tree))[("area", "base")]
    assert row["trace"] == "dirty" and row["patch"] == "feedbeef"
    assert row["command"] == "scripts/flow.sh --design d --build <path>"


def test_a_run_that_ended_before_the_record_was_written_did_not_write_it(tree: Path):
    # A cluster job whose own record never reached the board rewrote pnr.txt after
    # the last run the board knows of had finished.
    board = tree / "designs" / "d" / "reports" / "status"
    _run(board, "r_earlier", "2026-12-14 08:00", {"pnr": "ok"}, seconds=600)
    assert _by(RL.collect("d", tree))[("area", "base")]["run"] == "-"


def test_a_figure_with_no_run_is_untraceable(tree: Path):
    rows = _by(RL.collect("d", tree))
    assert rows[("area", "base")]["trace"] == "untraceable"
    assert rows[("area", "base")]["run"] == "-"


def test_collect_reads_a_second_front_ends_build_root(tree: Path):
    # P-0034: `flow.sh --hdl spire` keeps its records and its board under
    # designs/<d>/build/spire/; its figures are the design's too, as `spire:<v>`.
    (tree / "designs" / "d" / "design.yaml").write_text("design: d\nrtl-spire:\n  root: x\n")
    sb = tree / "designs" / "d" / "build" / "spire"
    (sb / "pnr").mkdir(parents=True)
    (sb / "power" / "clk900ps").mkdir(parents=True)
    (sb / "pnr" / "pnr-clk900ps.txt").write_text(PNR)
    (sb / "power" / "clk900ps" / "power.txt").write_text(POWER.replace("base", "clk900ps"))
    for p in ("pnr/pnr-clk900ps.txt", "power/clk900ps/power.txt"):
        _stamp(sb / p, "2026-12-14 10:30")
    _run(sb / "reports" / "status", "r_spire", "2026-12-14 10:00", {"pnr": "ok", "power": "ok"},
         commit="5917e00", variant="clk900ps")
    rows = _by(RL.collect("d", tree))
    row = rows[("setup_slack", "spire:clk900ps")]
    assert row["run"] == "r_spire" and row["commit"] == "5917e00"
    assert row["record"] == "designs/d/build/spire/pnr/pnr-clk900ps.txt:setup_slack_ns"
    # An exploration's power record is its own, under power/<variant>/.
    assert rows[("power_total", "spire:clk900ps")]["value"] == "7.11e-03"
    # The design's own front end is untouched by the second one.
    assert ("setup_slack", "base") in rows and ("setup_slack", "spire:base") not in rows
    assert RL.run_dir(tree, "d", row) == sb / "reports" / "status" / "logs" / "runs" / "r_spire"


# ── which commit to cite ─────────────────────────────────────────────────────

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                          text=True, env={**os.environ, "GIT_AUTHOR_NAME": "t",
                                          "GIT_AUTHOR_EMAIL": "t@example.invalid",
                                          "GIT_COMMITTER_NAME": "t",
                                          "GIT_COMMITTER_EMAIL": "t@example.invalid"}
                          ).stdout.strip()


def _commit(repo: Path, path: str, text: str, msg: str) -> str:
    f = repo / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _commit(r, "designs/d/pnr/config.mk", "a\n", "root")
    return r


SPECS = RL.inputs("d", "pycircuit")


def test_a_commit_main_has_is_cited_as_is(repo: Path):
    c = _commit(repo, "designs/d/pnr/config.mk", "b\n", "change")
    assert RL.map_commit(c, SPECS, repo=repo) == (c[:8], "-", "main")


def test_a_rebased_branch_commit_maps_when_the_inputs_are_unchanged(repo: Path):
    _git(repo, "checkout", "-q", "-b", "wt")
    branch = _commit(repo, "designs/d/pnr/config.mk", "b\n", "the change")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "docs/notes.txt", "peer\n", "a peer lands first")     # not an input
    _git(repo, "cherry-pick", "-x", branch)                             # what land's rebase does
    landed = _git(repo, "rev-parse", "HEAD")
    assert RL.map_commit(branch, SPECS, repo=repo) == (landed[:8], branch[:8], "mapped")


def test_a_rebased_branch_commit_is_untraceable_when_an_input_moved(repo: Path):
    _git(repo, "checkout", "-q", "-b", "wt")
    branch = _commit(repo, "designs/d/pnr/config.mk", "b\n", "the change")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "scripts/flow.sh", "peer\n", "a peer changes the flow")
    _git(repo, "cherry-pick", branch)
    assert RL.map_commit(branch, SPECS, repo=repo) == ("-", branch[:8], "untraceable")


def test_a_commit_that_is_gone_is_untraceable(repo: Path):
    assert RL.map_commit("deadbee", SPECS, repo=repo) == ("-", "deadbee", "untraceable")


def test_a_patch_outside_the_inputs_does_not_dirty_a_run():
    assert not RL.touches(["toolchains/spire"], RL.inputs("fir", "pycircuit"))
    assert RL.touches(["toolchains/spire"], RL.inputs("h264", "spire"))
    assert RL.touches(["designs/fir/pnr/config.mk"], RL.inputs("fir", "pycircuit"))
    assert not RL.touches(["designs/fir/README.md", "scripts/tests/test_x.py"],
                          RL.inputs("fir", "pycircuit"))


# ── merging into the tracked ledger ──────────────────────────────────────────

def _row(value, trace="main", run="r1", commit="aaaaaaaa"):
    return {"figure": "area", "variant": "base", "corner": "-", "value": value,
            "unit": "um2", "commit": commit, "measured_at": "-", "patch": "-",
            "trace": trace, "run": run, "command": "c", "record": "x", "date": "d"}


def test_a_row_changes_only_when_its_figure_does():
    old = [_row("453", run="r1")]
    assert RL.merge(old, [_row("453", run="r2")])[0]["run"] == "r1"
    assert RL.merge(old, [_row("460", run="r2")])[0]["run"] == "r2"


def test_a_traceable_measurement_replaces_an_untraceable_one_of_the_same_value():
    old = [_row("453", trace="untraceable", run="r1", commit="-")]
    assert RL.merge(old, [_row("453", run="r2")])[0]["trace"] == "main"


def test_a_figure_a_later_run_did_not_produce_is_kept():
    old = [_row("453")]
    other = dict(_row("7"), figure="drc_own")
    assert len(RL.merge(old, [other])) == 2


# ── check ────────────────────────────────────────────────────────────────────

def _ledger(repo: Path, rows: list[dict[str, str]]):
    _commit(repo, "designs/d/design.yaml", "name: d\n", "a tracked design")
    RL.write_ledger(repo / "designs" / "d" / "RESULTS.tsv", "d", rows)
    _git(repo, "add", "designs/d/RESULTS.tsv")


def test_check_accepts_a_row_citing_a_commit_head_has(repo: Path):
    head = _git(repo, "rev-parse", "HEAD")[:8]
    _ledger(repo, [_row("453", commit=head)])
    assert RL.check(repo) == []


def test_check_refuses_what_cannot_be_traced(repo: Path):
    _ledger(repo, [_row("453", commit="deadbeef"), dict(_row("1"), figure="x", trace="maybe"),
                   dict(_row("2", trace="untraceable"), figure="y", record="/tmp/a/b")])
    errs = "\n".join(RL.check(repo))
    assert "commit deadbeef is not on this branch's history" in errs
    assert "trace 'maybe'" in errs
    assert "a host path" in errs


# ── the tables ───────────────────────────────────────────────────────────────

def test_a_withheld_figure_is_not_quoted():
    rows = [_row("453"), dict(_row("0.013", trace="untraceable", commit="-"),
                              figure="setup_slack", unit="ns", corner="TT")]
    table = RL.design_table("d", rows)
    assert "| Area | 453 µm² |" in table
    assert "| Setup slack (WNS) | withheld — untraceable |" in table
    assert "13 ps" not in table


def test_the_summary_says_a_slack_inside_the_noise_floor_is_no_closure():
    slack = dict(_row("0.001"), figure="setup_slack", unit="ns", corner="TT")
    inside = dict(_row("inside-noise", commit="bbbbbbbb"), figure="closure", unit="verdict",
                  corner="TT")
    row = RL.summary_table({"d": [slack, inside]}).splitlines()[-1]
    assert "+1 ps (TT, inside noise)" in row and "`bbbbbbbb`" in row
    closes = dict(inside, value="closes")
    assert "+1 ps (TT, outside noise) |" in RL.summary_table({"d": [slack, closes]})


def test_the_summary_always_prints_the_closure_verdict():
    """W2-P6: `rv32i`'s "+10 ps (TT)" dropped its `floor-unmeasured`, and read as
    a closure. Every slack that meets the clock says which of the three it is."""
    slack = dict(_row("0.010"), figure="setup_slack", unit="ns", corner="TT")
    verdict = dict(_row("floor-unmeasured", commit="cccccccc"), figure="closure",
                   unit="verdict", corner="TT")
    row = RL.summary_table({"d": [slack, verdict]}).splitlines()[-1]
    assert "+10 ps (TT, floor unmeasured)" in row and "`cccccccc`" in row
    # no verdict in the ledger is said, never left to read as a closure
    assert "+10 ps (TT, no closure verdict)" in RL.summary_table({"d": [slack]})
    withheld = dict(verdict, trace="untraceable")
    assert "+10 ps (TT, closure withheld)" in RL.summary_table({"d": [slack, withheld]})
    # a slack that misses the clock says so by its sign, and claims nothing more
    late = dict(slack, value="-0.302")
    assert "-302 ps (TT) |" in RL.summary_table({"d": [late, dict(verdict, value="violated")]})


def test_a_stale_region_is_rewritten():
    text = "a\n<!-- results: d -->\nold\n<!-- /results -->\nb\n"
    new = RL.render(text, {"d": [_row("453")]})
    assert "old" not in new and "| Area | 453 µm² | - | `aaaaaaaa` · `r1` |" in new
    assert RL.render(new, {"d": [_row("453")]}) == new


# ── gate ─────────────────────────────────────────────────────────────────────

def test_gate_flags_an_uncited_measured_figure(repo: Path):
    base = _commit(repo, "README.md", "# r\n", "readme")
    _commit(repo, "README.md", "# r\nfir closes at 113 ps with +1 ps of slack.\n"
            f"measured at `{base[:8]}`: 453 µm².\n"
            "the spec asks for 400 MHz <!-- target -->\n"
            "see [ledger](designs/fir/RESULTS.tsv): 7.1 mW\n", "numbers")
    hits = RL.gate(base, repo)
    assert len(hits) == 1 and "113 ps" in hits[0]


def test_gate_flags_a_citation_main_does_not_have(repo: Path):
    base = _commit(repo, "README.md", "# r\n", "readme")
    _commit(repo, "README.md", "# r\nthe sweep was run at `deadbeef`, nothing else.\n"
            "pins upstream Ara at `ab4158ae`\n", "a gone commit")
    hits = RL.gate(base, repo)
    assert len(hits) == 1 and "cites deadbeef" in hits[0]


def test_gate_ignores_the_generated_region(repo: Path):
    base = _commit(repo, "README.md", "<!-- results: d -->\n<!-- /results -->\n", "readme")
    _commit(repo, "README.md", "<!-- results: d -->\n| Area | 453 µm² |\n<!-- /results -->\n",
            "table")
    assert RL.gate(base, repo) == []


def test_audit_reads_a_section_from_its_heading_only(repo: Path):
    c = _git(repo, "rev-parse", "HEAD")[:8]
    log = repo / "LOG.md"
    log.write_text(f"## I1 — at `{c}`\n"
                   "the adder binds, and the next steps\n"
                   "#130d's work on the paths that bind within 2 ps.\n"
                   "```text\n# a comment in a block, 3 ps\n```\n"
                   "## I2 — no commit\n"
                   "the pair misses by 4 ps.\n")
    verdicts = {n: v for _, n, _, v in RL.audit([log], repo)}
    assert verdicts == {3: "section", 5: "section", 8: "uncited"}


def test_audit_names_a_citation_main_cannot_resolve(repo: Path):
    on_main = _git(repo, "rev-parse", "HEAD")[:8]
    _git(repo, "checkout", "-q", "-b", "wt")
    branch = _commit(repo, "designs/d/pnr/config.mk", "b\n", "on a branch")[:8]
    _git(repo, "checkout", "-q", "main")
    log = repo / "LOG.md"
    log.write_text(f"## I1 — measured at `{branch}`\n"         # 1: a branch commit
                   "the pair misses by 4 ps.\n"                 # 2: its section cites nothing main has
                   f"## I2 — at `{on_main}`, pyCircuit `1afc298a`\n"   # 3: another repository's id
                   "the pair closes by 1 ps.\n"                 # 4
                   "Nested, at `a2df1a42` / `52768c97`.\n"      # 5: a submodule's pins, no figure
                   f"cites `{branch}` and nothing else\n"       # 6: unresolved, figure or not
                   "the PDK at its own repository's `1e40b86`\n")  # 7: a clone's own id
    verdicts = {n: v for _, n, _, v in RL.audit([log], repo)}
    assert verdicts == {1: "unresolved", 2: "uncited", 4: "section", 6: "unresolved"}


def test_the_signoff_cell_is_the_gates_verdict_where_the_bar_is_met():
    """A record that meets the 2026-12-14 bar carries `signoff.sh`'s own verdict, and
    the ledger quotes it with what it rests on; a record without one keeps the stage
    verdict and the three legs, so a design that does not meet it never reads SIGNED
    OFF (#228)."""
    met = {"drc": ["violations", "267"], "lvs": ["unsupported", "1"], "glsim": ["pass", "0"],
           "verdict": ["SIGNED OFF (own cells; bar 2026-12-14)"],
           "verdict_said": ["drc 0 own + 11 vendored, lvs n/a, glsim pass, "
                            "pnr closes outside its noise floor"]}
    assert RL.signoff_verdict(met, "ok") == (
        "SIGNED OFF (own cells; bar 2026-12-14) (drc 0 own + 11 vendored, lvs n/a, "
        "glsim pass, pnr closes outside its noise floor)")
    short = dict(met, verdict=["NOT SIGNED OFF"], verdict_said=["by the 2026-12-14 bar: drc: 48"])
    assert RL.signoff_verdict(short, "PARTIAL") == \
        "PARTIAL (drc violations, lvs unsupported, glsim pass)"


# ── moves: a DRC count that changes says why ─────────────────────────────────

def _drc(value: str, figure: str = "drc_own") -> dict[str, str]:
    return dict(_row(value), figure=figure, unit="count")


def _stage_ledger(repo: Path, rows: list[dict[str, str]]):
    RL.write_ledger(repo / "designs" / "d" / "RESULTS.tsv", "d", rows)
    _git(repo, "add", "designs/d/RESULTS.tsv")


def test_a_staged_drc_move_is_found_and_a_first_measurement_is_not(repo: Path):
    _stage_ledger(repo, [_row("453"), _drc("917")])
    assert RL.staged_moves(repo) == []          # HEAD has no ledger: a first measurement
    _git(repo, "commit", "-q", "-m", "ledger")
    _stage_ledger(repo, [_row("460"), _drc("794"), _drc("22", "drc_library")])
    assert RL.staged_moves(repo) == [("d", "drc_own", "base", "917", "794")]
    _stage_ledger(repo, [_row("460")])
    assert RL.staged_moves(repo) == [("d", "drc_own", "base", "917", "")]


def test_a_commit_message_must_give_old_new_and_a_reason(repo: Path):
    _stage_ledger(repo, [_drc("1238")])
    _git(repo, "commit", "-q", "-m", "ledger")
    _stage_ledger(repo, [_drc("1190")])
    assert RL.unexplained("d: re-sign off\n", repo)
    assert RL.unexplained("d: re-sign off\n\nd drc_own 1238 → 1190\n", repo)
    assert RL.unexplained("d: 1238 → 11900 because the deck changed\n", repo)
    assert not RL.unexplained("d: re-sign off\n\nd drc_own 1 238 → 1,190: the deck "
                              "dropped the via rule\n", repo)
    assert not RL.unexplained("d: 1238 -> 1190 after the re-route moved the fill\n", repo)
    # A git comment line is not part of the message.
    assert RL.unexplained("d\n\n# 1238 → 1190 because the deck changed\n", repo)


def test_the_commit_msg_hook_refuses_an_unexplained_drc_move():
    hook = (REPO_ROOT / ".githooks" / "commit-msg").read_text()
    assert "results_ledger.py\" moves" in hook
