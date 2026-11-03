"""What a run that moved under itself says moved (TODO #98), and why none does now (#156).

Since TODO #156 a run reads a frozen copy of the tree (scripts/src_copy.sh), so
nothing that happens to the checkout reaches it and no run renames itself
`_moved_` any more. The snapshot below still runs twice -- over the copy -- and
a difference now means a stage wrote into its own sources, which is recorded
(`src_written`) without withdrawing the run. Records of the old `_moved_` kind
still exist under every design's reports, and still render; the rendering tests
below are for them. What follows is the account as it was written for #98:

`flow.sh` snapshots the working tree before stage 1 and again after the last
stage. When the two disagree the run renames itself
`status_<design>_<sha>_moved_<start>_<end>` and the report withdraws every
number it measured — correctly, because no single tree state owns them. What it
did not say was *what* had moved, and the two halves of that answer are very
different findings: the flow rewriting an input under itself is a bug in the
flow, and a parallel session saving `scripts/flow_report.py` in another window
is not. Reading it out of `reports/status/patches/` means diffing two patch
files, which is a diff, not a read.

So each snapshot is now a Git tree object as well as a patch, and this file
holds both ends of the mechanism that turns the pair into a line of prose:

* **the shell**, lifted out of `scripts/flow.sh` rather than retyped — a copy of
  a function is not a test of one. The lifted `snapshot_tree` is run against a
  throwaway repository that is edited between its two calls, and the paths
  `git diff-tree` names are checked against the edits actually made.
* **the report's rendering**, which has to name the paths in the verdict that
  withdraws the numbers AND in the provenance table, has to stay silent for a
  run that did not move, and has to keep rendering a run record written before
  any of this existed.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"


def _flow_report():
    spec = importlib.util.spec_from_file_location(
        "flow_report", REPO_ROOT / "scripts" / "flow_report.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["flow_report"] = mod
    spec.loader.exec_module(mod)
    return mod


# ── the shell, as flow.sh actually spells it ──────────────────────────────
# The function body from its `snapshot_tree() {` to the `}` in column one. An
# edit to flow.sh that changes what a snapshot is shows up here; one that
# renames or deletes the function fails the lift rather than silently testing a
# stale copy.
_FN = re.compile(r"^snapshot_tree\(\) \{.*?^\}", re.S | re.M)


def _snapshot_tree_fn() -> str:
    found = _FN.search(FLOW_SH.read_text())
    assert found, f"no snapshot_tree() in {FLOW_SH.name} — it was renamed or removed"
    return found.group(0)


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=repo, capture_output=True,
                         text=True, check=True)
    return out.stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A one-commit repository shaped like this one where it matters.

    `designs/*/reports/status/` is gitignored here for the same reason it is
    there: a run's own report is an artifact of the tree, and a tree that
    contains its own measurement moves every time it is measured.
    """
    r = tmp_path / "repo"
    (r / "scripts").mkdir(parents=True)
    (r / "designs" / "d" / "reports" / "status" / "patches").mkdir(parents=True)
    (r / "scripts" / "flow_report.py").write_text("before\n")
    (r / "harness.yaml").write_text("stages: []\n")
    (r / ".gitignore").write_text("designs/*/reports/status/\n")
    _git(r, "init", "-q", ".")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "init")
    return r


def _run_shell(repo: Path, body: str) -> str:
    script = "set -uo pipefail\n" + _snapshot_tree_fn() + "\n" + body
    out = subprocess.run(["bash", "-c", script], cwd=repo,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_snapshot_prints_a_tree_and_an_empty_id_when_clean(repo: Path):
    """A clean tree still has a tree object — that is the whole point.

    The patch id is the run's identity and is empty when there is nothing to
    identify; the tree is what the *next* snapshot is compared against, so it
    has to exist for a run that starts clean and is edited halfway through —
    which is the case that started all of this (TODO #58).
    """
    out = _run_shell(repo, 'P=$(mktemp); read -r T I <<<"$(snapshot_tree "$P")"; '
                           'echo "${T}|${I}"')
    tree, _, patch_id = out.partition("|")
    assert re.fullmatch(r"[0-9a-f]{40}", tree), out
    assert patch_id == "", f"clean tree reported patch id {patch_id!r}"


def test_two_snapshots_name_exactly_the_paths_edited_between_them(repo: Path):
    """The mechanism, end to end: edit, snapshot, diff-tree.

    Three edits of the three kinds a run sees — a tracked file rewritten, an
    untracked file created, and this run's own report written under
    `designs/d/reports/status/` — and only the first two are the tree moving.
    The third is the run measuring itself and must not appear, or every run
    would report that it moved.
    """
    out = _run_shell(repo, """
        P1=$(mktemp); read -r T1 I1 <<<"$(snapshot_tree "$P1")"
        echo after > scripts/flow_report.py
        echo new > TODO.md
        echo report > designs/d/reports/status/status.md
        echo patch > designs/d/reports/status/patches/abc.patch
        P2=$(mktemp); read -r T2 I2 <<<"$(snapshot_tree "$P2")"
        [ "$I1" != "$I2" ] && echo MOVED
        git diff-tree -r --name-only "$T1" "$T2"
    """)
    lines = out.splitlines()
    assert lines[0] == "MOVED", out
    assert sorted(lines[1:]) == ["TODO.md", "scripts/flow_report.py"], out


def test_a_tree_edited_and_put_back_did_not_move(repo: Path):
    """Two identical trees are one tree state, and the run keeps its numbers.

    An editor that writes a file and an undo that writes it back leave a tree
    that is byte-identical to the one the run started against. Reporting that
    as a move would withdraw a perfectly good set of numbers.
    """
    out = _run_shell(repo, """
        P1=$(mktemp); read -r T1 I1 <<<"$(snapshot_tree "$P1")"
        echo after > scripts/flow_report.py
        echo before > scripts/flow_report.py
        P2=$(mktemp); read -r T2 I2 <<<"$(snapshot_tree "$P2")"
        [ "$T1" = "$T2" ] && echo SAME-TREE
        [ "$I1" = "$I2" ] && echo SAME-ID
    """)
    assert out.splitlines() == ["SAME-TREE", "SAME-ID"], out


def test_flow_sh_records_what_the_diff_found():
    """The wiring, named once here so a silent removal is a failing test.

    The lifted function above proves the snapshots can be compared; these three
    lines are what makes the comparison reach `meta.tsv`, and nothing else in
    this file would notice if they went away.
    """
    text = FLOW_SH.read_text()
    assert 'git diff-tree -r --name-only' in text
    assert 'meta src_written_n' in text
    assert 'meta src_written ' in text


# ── the report's rendering ────────────────────────────────────────────────

def test_cell_names_every_path_when_they_fit():
    cell = _flow_report().moved_paths_cell(
        {"moved_paths_n": "2", "moved_paths": "scripts/flow_report.py, TODO.md"})
    assert cell == "`scripts/flow_report.py`, `TODO.md`"


def test_cell_says_how_many_it_is_not_naming():
    """A cell holds a handful; the count is what sends a reader to the patches.

    Without it the row reads as the whole answer, which for forty paths is a
    more confident lie than the blank it replaced.
    """
    paths = [f"designs/d/build/pnr/logs/asap7/top/base/step_{i}.log" for i in range(40)]
    cell = _flow_report().moved_paths_cell(
        {"moved_paths_n": "40", "moved_paths": ", ".join(paths)})
    assert cell.endswith(" more)")
    named = cell.count("`") // 2
    assert 0 < named < 40
    assert f"(+{40 - named} more)" in cell


def test_no_differing_path_is_not_a_blank_cell():
    """Two ids that differ over trees that do not: say so, do not say nothing.

    A blank here reads as "not recorded", which is the one thing it is not.
    """
    cell = _flow_report().moved_paths_cell({"moved_paths_n": "0"})
    assert "patch id" in cell and "path" in cell


def test_a_run_that_did_not_move_renders_no_row():
    assert _flow_report().moved_paths_cell({"dirty": "yes"}) == ""


def _render(tmp_path: Path, meta: dict, extra_rows: str = "") -> str:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "meta.tsv").write_text(
        "".join(f"{k}\t{v}\n" for k, v in meta.items()))
    (run_dir / "run.tsv").write_text("deps\tok\t3\nspec\tok\t7\n" + extra_rows)
    out_dir = tmp_path / "out"
    r = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "flow_report.py"),
         "--run-dir", str(run_dir), "--out-dir", str(out_dir), "--no-html"],
        cwd=REPO_ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return (out_dir / "status.md").read_text()


_MOVED_META = {
    "name": "status_d_0497cd0_moved_8039fb9cfc72_b2b3af589756",
    "design": "fir", "design_title": "t", "design_build": "designs/fir/build",
    "design_top": "fir6_top", "branch": "main", "commit": "0497cd0",
    "dirty": "yes", "patchid": "8039fb9cfc72",
    "tree_moved": "yes", "dirty_end": "yes", "patchid_end": "b2b3af589756",
    "date": "2026-09-15 10:00 UTC", "host": "t",
}


def test_the_disclaimer_names_what_moved(tmp_path: Path):
    """The title of TODO #98: a report that withdraws its numbers says why.

    Both places, and the same answer in both — a reader who stops at the
    verdict and a reader who scrolls to provenance must not come away with two
    different accounts of one run.
    """
    md = _render(tmp_path, _MOVED_META | {
        "moved_paths_n": "2", "moved_paths": "scripts/flow_report.py, TODO.md"})
    assert "What moved: `scripts/flow_report.py`, `TODO.md`." in md
    assert ("| Paths that changed during the run | "
            "`scripts/flow_report.py`, `TODO.md` |") in md


def test_a_moved_run_recorded_before_this_existed_still_renders(tmp_path: Path):
    """Archived run records have no `moved_paths`, and are still read.

    The report drops the row and the sentence rather than printing an empty
    one: the run genuinely did not record what moved, and a row saying so is
    the honest shape of that.
    """
    md = _render(tmp_path, _MOVED_META)
    assert "The working tree changed while the latest run was measuring it" in md
    assert "What moved:" not in md
    assert "Paths that changed during the run" not in md


def test_no_run_renames_itself_moved_any_more():
    """A land into the main checkout moves the tree under a live run, and the
    run reads a frozen copy taken before stage 1 (TODO #156): flow.sh takes the
    copy, and nothing in it composes a `_moved_` name or narrows by run inputs."""
    text = FLOW_SH.read_text()
    assert 'scripts/src_copy.sh "${CHECKOUT}"' in text
    assert '_moved_${PATCH_ID' not in text
    assert 'RUN_INPUTS' not in text and 'run_inputs.sh' not in text
    assert not (REPO_ROOT / "scripts" / "run_inputs.sh").exists()
