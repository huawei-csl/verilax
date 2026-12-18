"""`wt.sh land` cleans up after itself, and `wt.sh rm` can remove what it made.

On 2026-09-30 `.agents/worktrees/` held seven worktrees, five of them landed a
day or more earlier: `land` fast-forwarded `main` and then only suggested
`wt.sh rm`, which nobody ran. And `rm` could not have removed two of the five
anyway: git refuses a worktree with a submodule checked out unless given
`--force`, so every `wt.sh new --sub` worktree was stranded.

So `land` now removes the worktree and its branch once `main` has moved, after
copying its untracked (not ignored) files into the main checkout, where they
stay untracked. It never overwrites: if a path already exists there with
different content, nothing is copied and the worktree stays. `--keep` leaves it.
`rm` passes git its `--force` for submodules only after checking each one is
clean, at the recorded commit, and that the commit is in the main checkout's
module store, because the submodule's git dir goes with the worktree.

Each test builds a scratch repository and runs the real script in it. The
gates are skipped by writing `verify`'s stamp directly; they are the repo's,
not this scratch repo's.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

WT_SH = Path(__file__).resolve().parents[2] / "scripts" / "wt.sh"

ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True,
                          capture_output=True, text=True).stdout.strip()


def wt(cwd: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(["bash", str(WT_SH), *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    if ok:
        assert r.returncode == 0, r.stderr
    return r


def stamp(tree: Path) -> None:
    """Mark the worktree's HEAD tree as verified, as `wt.sh verify` would."""
    gd = Path(git(tree, "rev-parse", "--path-format=absolute", "--git-dir"))
    (gd / "wt-verified").write_text(git(tree, "rev-parse", "HEAD^{tree}") + "\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / ".gitignore").write_text(".agents/worktrees/\nbuild/\n")
    (r / "a.txt").write_text("a\n")
    git(r, "add", ".")
    git(r, "commit", "-qm", "init")
    return r


def new(repo: Path, slug: str, *args: str) -> Path:
    return Path(wt(repo, "new", slug, *args).stdout.strip())


def commit_in(tree: Path, name: str, text: str) -> None:
    (tree / name).write_text(text)
    git(tree, "add", name)
    git(tree, "commit", "-qm", name)


def test_land_removes_the_worktree_and_carries_untracked_files(repo: Path) -> None:
    t = new(repo, "job")
    commit_in(t, "b.txt", "b\n")
    (t / "notes").mkdir()
    (t / "notes" / "scratch.md").write_text("keep me\n")
    (t / "build").mkdir()
    (t / "build" / "out.log").write_text("ignored, so not carried\n")
    stamp(t)
    r = wt(t, "land")
    assert "landed" in r.stderr
    assert not t.exists()
    assert git(repo, "branch", "--list", "wt/job") == ""
    assert (repo / "b.txt").read_text() == "b\n"                  # main moved, and checked out
    assert (repo / "notes" / "scratch.md").read_text() == "keep me\n"
    assert "notes/scratch.md" in git(repo, "status", "--porcelain", "-uall")  # untracked
    assert not (repo / "build").exists()


def test_a_differing_untracked_file_keeps_the_worktree(repo: Path) -> None:
    t = new(repo, "job")
    commit_in(t, "b.txt", "b\n")
    (t / "x.md").write_text("worktree's\n")
    (t / "y.md").write_text("would be copied, but is not\n")
    (repo / "x.md").write_text("main checkout's\n")
    stamp(t)
    r = wt(t, "land")
    assert "landed" in r.stderr and "x.md" in r.stderr
    assert t.exists() and (t / "x.md").exists()
    assert (repo / "x.md").read_text() == "main checkout's\n"
    assert not (repo / "y.md").exists()                            # all or nothing
    assert (repo / "b.txt").exists()                               # main moved regardless


def test_an_identical_untracked_file_is_no_obstacle(repo: Path) -> None:
    t = new(repo, "job")
    commit_in(t, "b.txt", "b\n")
    (t / "x.md").write_text("same\n")
    (repo / "x.md").write_text("same\n")
    stamp(t)
    wt(t, "land")
    assert not t.exists()


def test_keep_leaves_the_worktree(repo: Path) -> None:
    t = new(repo, "job")
    commit_in(t, "b.txt", "b\n")
    stamp(t)
    wt(t, "land", "--keep")
    assert t.exists() and (repo / "b.txt").exists()


def test_a_branch_already_on_main_is_removed_too(repo: Path) -> None:
    t = new(repo, "job")
    r = wt(t, "land")
    assert "nothing to land" in r.stderr
    assert not t.exists()


@pytest.mark.parametrize("path", ["/etc/passwd", "../outside", "sub/../../x", "./a.txt", ".", ""])
def test_adopt_refuses_a_path_outside_the_repository(repo: Path, path: str) -> None:
    """`adopt` joins its argument onto both checkouts and rm -rf's the
    worktree's copy, so an absolute path or a `.`/`..` component is refused."""
    t = new(repo, "job")
    (t.parent / "outside").write_text("keep me\n")
    r = wt(t, "adopt", path, ok=False)
    assert r.returncode != 0
    assert "adopt:" in r.stderr, r.stderr
    assert (t.parent / "outside").read_text() == "keep me\n"


def test_adopt_still_takes_a_repo_relative_path(repo: Path) -> None:
    t = new(repo, "job")
    (repo / "b.txt").write_text("b\n")
    wt(t, "adopt", "b.txt")
    assert (t / "b.txt").read_text() == "b\n"


def test_rm_refuses_untracked_files(repo: Path) -> None:
    t = new(repo, "job")
    (t / "x.md").write_text("x\n")
    r = wt(repo, "rm", "job", ok=False)
    assert r.returncode != 0 and "untracked" in r.stderr
    assert t.exists()


@pytest.fixture
def with_sub(repo: Path, tmp_path: Path) -> Path:
    s = tmp_path / "sub"
    s.mkdir()
    git(s, "init", "-q", "-b", "main")
    (s / "s.txt").write_text("s\n")
    git(s, "add", ".")
    git(s, "commit", "-qm", "sub")
    git(repo, "submodule", "add", "-q", str(s), "vendor/sub")
    git(repo, "commit", "-qm", "add sub")
    return repo


def test_rm_removes_a_worktree_with_a_clean_submodule(with_sub: Path) -> None:
    t = new(with_sub, "job", "--sub", "vendor/sub")
    assert (t / "vendor" / "sub" / "s.txt").exists()
    wt(with_sub, "rm", "job")
    assert not t.exists()


def test_rm_refuses_a_dirty_submodule(with_sub: Path) -> None:
    t = new(with_sub, "job", "--sub", "vendor/sub")
    (t / "vendor" / "sub" / "new.txt").write_text("work\n")
    r = wt(with_sub, "rm", "job", ok=False)
    assert r.returncode != 0 and "vendor/sub" in r.stderr
    assert t.exists()


def test_rm_refuses_a_submodule_commit_only_the_worktree_has(with_sub: Path) -> None:
    t = new(with_sub, "job", "--sub", "vendor/sub")
    commit_in(t / "vendor" / "sub", "more.txt", "more\n")
    git(t, "commit", "-qam", "bump sub")
    git(with_sub, "merge", "-q", "--ff-only", "wt/job")            # as if landed
    r = wt(with_sub, "rm", "job", ok=False)
    assert r.returncode != 0 and "module store lacks" in r.stderr
    assert t.exists()


# A flow run's board and run record are ignored, so carrying untracked files
# passed them by and #124e's 250 ps results went with its worktree (TODO #126).
# land now folds every record the main checkout lacks into its board. The
# scratch repo's flow_report.py is a stub that writes which record it was given.
STUB_REPORT = """\
import argparse, pathlib, sys
ap = argparse.ArgumentParser()
ap.add_argument("--run-dir", type=pathlib.Path)
ap.add_argument("--repo", type=pathlib.Path)
ap.add_argument("--out-dir", type=pathlib.Path)
a = ap.parse_args()
if (a.repo / "report-fails").exists():
    sys.exit(1)
a.out_dir.mkdir(parents=True, exist_ok=True)
with open(a.out_dir / "status.md", "a") as f:
    f.write(f"{a.run_dir.name} {a.repo}\\n")
"""
RUNS = "designs/d/reports/status/logs/runs"


@pytest.fixture
def flow_repo(repo: Path) -> Path:
    (repo / ".gitignore").write_text(".agents/worktrees/\nbuild/\ndesigns/*/build/\ndesigns/*/reports/status/\n")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "flow_report.py").write_text(STUB_REPORT)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "stub report")
    return repo


def flow_run(tree: Path, name: str, date: str, out: str) -> None:
    """Leave what a finished flow.sh run leaves: a record, its .folded marker, its outputs."""
    import hashlib
    rec = tree / RUNS / name
    rec.mkdir(parents=True)
    (rec / "meta.tsv").write_text(f"name\t{name}\ndesign\td\ndesign_build\tdesigns/d/build\ndate\t{date}\n")
    f = tree / "designs/d/build/out.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(out)
    (f.parent / "pnr").mkdir(exist_ok=True)
    (f.parent / "pnr" / "6_finish.rpt").write_text(out)     # an output the MANIFEST does not list
    sha = hashlib.sha256(out.encode()).hexdigest()
    (rec / "MANIFEST.tsv").write_text(f"# header\ndesigns/d/build/out.txt\tstage\t{len(out)}\t{sha}\tyes\n"
                                      "designs/d/build/gone.txt\tother\t-\t-\tnot-run\n")
    (rec / ".folded").write_text("")
    patches = tree / "designs/d/reports/status/logs/patches"
    patches.mkdir(parents=True, exist_ok=True)
    (patches / f"{name}.patch").write_text("diff\n")


def test_land_folds_a_worktrees_flow_runs_into_main(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "250 ps\n")
    flow_run_dir = t / RUNS / "run_a"           # an older record of the same tree
    flow_run_dir.mkdir()
    (flow_run_dir / "meta.tsv").write_text("name\trun_a\ndesign\td\ndate\t2026-10-13 09:00 UTC\n")
    stamp(t)
    r = wt(t, "land")
    assert "folded run_b" in r.stderr and not t.exists()
    board = (flow_repo / "designs/d/reports/status/status.md").read_text().splitlines()
    assert board == [f"run_a {flow_repo}", f"run_b {flow_repo}"]          # oldest first, over main's files
    assert (flow_repo / RUNS / "run_b/.folded").exists()
    assert (flow_repo / "designs/d/build/out.txt").read_text() == "250 ps\n"
    assert (flow_repo / "designs/d/build/pnr/6_finish.rpt").read_text() == "250 ps\n"  # #126b's miss
    assert (flow_repo / "designs/d/reports/status/logs/patches/run_b.patch").exists()


def test_a_verilator_obj_dir_is_not_folded(flow_repo: Path) -> None:
    """Its makefiles name the worktree's paths; main rebuilds it instead."""
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    obj = t / "designs/d/build/sim/obj_dir"
    obj.mkdir(parents=True)
    (obj / "V.mk").write_text(f"VM_USER_CLASSES = {t}/sim.cpp\n")
    lyt = t / "designs/d/build/pnr/objects/klayout.lyt"
    lyt.parent.mkdir(parents=True)
    lyt.write_text("<lef-files>../../../../../../../x.lef</lef-files>\n")
    stamp(t)
    wt(t, "land")
    assert (flow_repo / "designs/d/build/out.txt").exists()
    assert not (flow_repo / "designs/d/build/sim/obj_dir").exists()
    assert not (flow_repo / "designs/d/build/pnr/objects/klayout.lyt").exists()


def test_make_state_naming_the_worktree_is_dropped_and_results_kept(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    sim = t / "designs/d/build/sim"
    sim.mkdir(parents=True)
    (sim / "tb.d").write_text(f"tb.o: {t}/designs/d/tb.cpp\n")
    (sim / "tb.o").write_text("obj\n")
    (sim / "hello.run.log").write_text("passed\n")
    stamp(t)
    wt(t, "land")
    main_sim = flow_repo / "designs/d/build/sim"
    assert (main_sim / "hello.run.log").read_text() == "passed\n"
    assert not (main_sim / "tb.d").exists() and not (main_sim / "tb.o").exists()


def test_a_folded_record_is_not_folded_twice_and_a_newer_output_stays(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "worktree's\n")
    flow_run(flow_repo, "run_main", "2026-10-15 12:00 UTC", "main's, newer\n")
    old = t / "designs/d/build/out.txt"
    os.utime(old, (1, 1))
    os.utime(t / "designs/d/build/pnr/6_finish.rpt", (1, 1))
    (flow_repo / RUNS / "run_old").mkdir(parents=True)
    (flow_repo / RUNS / "run_old/.folded").write_text("")
    (t / RUNS / "run_old").mkdir()
    (t / RUNS / "run_old/meta.tsv").write_text("name\trun_old\ndesign\td\ndate\t2026-01-01 00:00 UTC\n")
    stamp(t)
    wt(t, "land")
    assert (flow_repo / "designs/d/build/out.txt").read_text() == "main's, newer\n"
    assert (flow_repo / "designs/d/build/pnr/6_finish.rpt").read_text() == "main's, newer\n"
    assert (flow_repo / "designs/d/reports/status/status.md").read_text() == f"run_b {flow_repo}\n"


def test_a_board_that_cannot_be_rebuilt_keeps_the_worktree(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    (flow_repo / "report-fails").write_text("")
    stamp(t)
    r = wt(t, "land")
    assert "landed" in r.stderr and t.exists()
    assert (flow_repo / "b.txt").exists()                               # main moved regardless
    assert not (flow_repo / RUNS / "run_b/.folded").exists()
    assert wt(flow_repo, "rm", "job", ok=False).returncode != 0
    (flow_repo / "report-fails").unlink()
    wt(flow_repo, "rm", "job")                                          # folds, then removes
    assert not t.exists() and (flow_repo / RUNS / "run_b/.folded").exists()


# Agents run the flow in the main checkout, and peers land meanwhile. A run
# reads a frozen copy of the tree (scripts/src_copy.sh, TODO #156), so a land
# never waits for one, whatever it touches; folding skips only the design whose
# run is live; and --keep folds too, so a worktree kept for weeks no longer
# holds the only record of its runs.
@pytest.fixture
def live_main(flow_repo: Path):
    (flow_repo / "designs/d/ndf").mkdir(parents=True)
    (flow_repo / "designs/d/ndf/spec.md").write_text("spec\n")
    git(flow_repo, "add", ".")
    git(flow_repo, "commit", "-qm", "inputs")
    proc = subprocess.Popen(["bash", "-c", "exec -a flow.sh sleep 300"])
    pid = flow_repo / "designs/d/build/.flow.pid"
    pid.parent.mkdir(parents=True, exist_ok=True)
    pid.write_text(f"{proc.pid}\n")
    yield flow_repo
    proc.kill()
    proc.wait()


def test_land_keep_folds(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    stamp(t)
    wt(t, "land", "--keep")
    assert t.exists() and (flow_repo / RUNS / "run_b/.folded").exists()


def test_a_live_run_in_main_does_not_stop_a_land_elsewhere(live_main: Path) -> None:
    t = new(live_main, "job")
    commit_in(t, "TODO.md", "claim\n")
    stamp(t)
    r = wt(t, "land")
    assert "carry on" in r.stderr and (live_main / "TODO.md").exists()


def test_a_land_moving_a_live_runs_inputs_moves_main_at_once(live_main: Path) -> None:
    """The run reads its own frozen copy, so even its own design's sources move
    under it: no refusal (the old exit 4), no queue (the old exit 6)."""
    t = new(live_main, "job")
    commit_in(t, "designs/d/ndf/spec.md", "spec, edited\n")
    stamp(t)
    r = wt(t, "land")
    assert "landed" in r.stderr and "carry on" in r.stderr
    assert (live_main / "designs/d/ndf/spec.md").read_text() == "spec, edited\n"
    assert not (live_main / ".git" / "wt-land-queue").exists()
    assert wt(live_main, "drain", ok=False).returncode != 0      # the command is gone


def test_a_design_with_a_live_run_in_main_is_not_folded(live_main: Path) -> None:
    t = new(live_main, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    stamp(t)
    r = wt(t, "land")
    assert "not folded yet" in r.stderr and t.exists()
    assert not (live_main / RUNS / "run_b/.folded").exists()


def test_a_symlink_never_replaces_a_file_in_main(flow_repo: Path) -> None:
    """#122's land, 2026-10-23: links into a removed worktree overwrote main's GDS."""
    gds = flow_repo / "designs/d/build/pnr/6_final.gds"
    gds.parent.mkdir(parents=True)
    gds.write_text("main's layout\n")
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    link = t / "designs/d/build/pnr/6_final.gds"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to("/nonexistent/elsewhere/6_final.gds")
    (t / "designs/d/build/pnr/new.lnk").symlink_to("/nonexistent/x")
    stamp(t)
    wt(t, "land")
    assert not gds.is_symlink() and gds.read_text() == "main's layout\n"
    assert not (flow_repo / "designs/d/build/pnr/new.lnk").is_symlink()


# A variant's run (--hdl spire) keeps its board and records under its own root,
# designs/<d>/build/<variant>/reports/status/. The fold saw only the design's own
# board, so `rm` removed run-168e-spire's two Spire records unfolded and said
# nothing (P-0027). It folds them into the variant's board, never the design's.
VRUNS = "designs/d/build/spire/reports/status/logs/runs"


def variant_run(tree: Path, name: str, date: str, out: str) -> None:
    rec = tree / VRUNS / name
    rec.mkdir(parents=True)
    (rec / "meta.tsv").write_text(f"name\t{name}\ndesign\td\ndesign_build\tdesigns/d/build/spire\n"
                                  f"design_hdl\tspire\ndate\t{date}\n")
    (rec / ".folded").write_text("")
    (tree / "designs/d/build/spire/out.txt").write_text(out)


def test_land_folds_a_variant_run_into_the_variants_board(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    variant_run(t, "run_v", "2026-12-15 12:00 UTC", "spire\n")
    stamp(t)
    r = wt(t, "land")
    assert "folded run_v into designs/d/build/spire/reports/status" in r.stderr and not t.exists()
    assert (flow_repo / VRUNS / "run_v/.folded").exists()
    assert (flow_repo / "designs/d/build/spire/reports/status/status.md").read_text() == f"run_v {flow_repo}\n"
    assert (flow_repo / "designs/d/build/spire/out.txt").read_text() == "spire\n"
    assert not (flow_repo / "designs/d/reports/status").exists()       # the design's own board untouched


def test_rm_refuses_a_variant_run_it_cannot_fold(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    variant_run(t, "run_v", "2026-12-15 12:00 UTC", "spire\n")
    (flow_repo / "report-fails").write_text("")
    r = wt(flow_repo, "rm", "job", ok=False)
    assert r.returncode != 0 and "status board lacks" in r.stderr and t.exists()
    (flow_repo / "report-fails").unlink()
    wt(flow_repo, "rm", "job")
    assert not t.exists() and (flow_repo / VRUNS / "run_v/.folded").exists()


def test_rm_refuses_a_live_variant_run(flow_repo: Path) -> None:
    t = new(flow_repo, "job")
    proc = subprocess.Popen(["bash", "-c", "exec -a flow.sh sleep 300"])
    try:
        pid = t / "designs/d/build/spire/.flow.pid"
        pid.parent.mkdir(parents=True)
        pid.write_text(f"{proc.pid}\n")
        r = wt(flow_repo, "rm", "job", ok=False)
        assert r.returncode != 0 and "live run" in r.stderr and t.exists()
    finally:
        proc.kill()
        proc.wait()


def test_a_carried_filelist_names_the_main_checkout(flow_repo: Path) -> None:
    """aes-drc's land, 2026-12-16: main's fir6_top.f named the removed worktree
    and synth FAILed there. Logs, a record of what ran, keep the path they ran at."""
    t = new(flow_repo, "job")
    commit_in(t, "b.txt", "b\n")
    flow_run(t, "run_b", "2026-10-14 12:00 UTC", "x\n")
    build = t / "designs/d/build"
    (build / "d.f").write_text(f"// generated\n{build}/d.v\n")
    (build / "synth").mkdir()
    (build / "synth/synth.ys").write_text(f"read_verilog -f {build}/d.f\n")
    (build / "synth/synth.log").write_text(f"reading {build}/d.f\n")
    os.utime(build / "d.f", (1_700_000_000, 1_700_000_000))
    stamp(t)
    wt(t, "land")
    main = flow_repo / "designs/d/build"
    assert (main / "d.f").read_text() == f"// generated\n{main}/d.v\n"
    assert (main / "d.f").stat().st_mtime == 1_700_000_000          # --freshness sees the same stage
    assert (main / "synth/synth.ys").read_text() == f"read_verilog -f {main}/d.f\n"
    assert (main / "synth/synth.log").read_text() == f"reading {build}/d.f\n"
