"""A run reads a frozen copy of the tree, so `main` can move under it (TODO #156).

`scripts/src_copy.sh` takes the copy; `flow.sh` and `experiment.py` run from it.
Two halves, one test each where it matters:

* **the copy itself**, against a throwaway repository: what is copied, what is
  linked, that it is a git repository answering for itself, that nothing done
  to the checkout afterwards reaches it, and that linking never writes through
  a link into the checkout (the first version deleted a status board that way);
* **a real stage while main moves**: a clone of this repository runs `fir`'s
  `params` stage, and the moment that stage starts, the clone's
  `scripts/ndf_surface.py` is overwritten in place with a script that fails and
  says so, and committed. The stage must run the bytes the run started from,
  write its output into the clone's real build root, and keep its name.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_COPY = REPO_ROOT / "scripts" / "src_copy.sh"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                           *args], check=True, capture_output=True, text=True).stdout.strip()


def copy(repo: Path) -> Path:
    out = subprocess.run(["bash", str(SRC_COPY), str(repo)], check=True,
                         capture_output=True, text=True)
    return Path(out.stdout.strip())


def link(repo: Path, src: Path, *paths: str) -> None:
    subprocess.run(["bash", str(SRC_COPY), "--link", str(repo), str(src), *paths],
                   check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "scripts").mkdir(parents=True)
    (r / "scripts" / "tool.py").write_text("before\n")
    (r / "designs/d/reports").mkdir(parents=True)
    (r / ".gitignore").write_text("build/\ndesigns/*/reports/status/\nlocal.env\n.flow-src/\n")
    git(r, "init", "-q")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "init")
    (r / "designs/d/build").mkdir(parents=True)
    (r / "designs/d/build/out.txt").write_text("a build\n")
    (r / "local.env").write_text("HOST=1\n")
    (r / "untracked.txt").write_text("not ignored\n")
    return r


def test_the_copy_is_the_snapshot_and_its_own_repository(repo: Path) -> None:
    src = copy(repo)
    assert src.parent == repo / ".flow-src"
    assert (src / "scripts/tool.py").read_text() == "before\n"
    assert (src / "untracked.txt").read_text() == "not ignored\n"     # what git add -A sees
    assert not (src / "scripts/tool.py").is_symlink()
    assert (src / "scripts/tool.py").stat().st_ino != (repo / "scripts/tool.py").stat().st_ino
    # Ignored paths are the checkout's, through a link.
    assert (src / "designs/d/build").is_symlink()
    assert (src / "designs/d/build/out.txt").read_text() == "a build\n"
    assert (src / "local.env").is_symlink()
    # Its own git, at the checkout's commit, showing the checkout's dirt and no more.
    assert git(src, "rev-parse", "--show-toplevel") == str(src)
    assert git(src, "rev-parse", "HEAD") == git(repo, "rev-parse", "HEAD")
    assert git(src, "status", "--porcelain") == git(repo, "status", "--porcelain")
    # The same tree is the same copy.
    assert copy(repo) == src


def test_without_rsync_tar_makes_the_same_copy(repo: Path, tmp_path: Path) -> None:
    # The cluster's chroot has no rsync, and its git (the host's, bound in)
    # finds no templates; the copy must depend on neither.
    (repo / "scripts/run.sh").write_text("#!/bin/sh\n")
    (repo / "scripts/run.sh").chmod(0o755)
    (repo / "scripts/alias.py").symlink_to("tool.py")
    (repo / "dir with space").mkdir()
    (repo / "dir with space/f.txt").write_text("spaced\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "more")
    (repo / "scripts/tool.py").unlink()          # in the index, gone from the tree
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for d in os.environ["PATH"].split(os.pathsep):
        for t in Path(d).glob("*") if Path(d).is_dir() else []:
            if t.name != "rsync" and not (bindir / t.name).exists() and os.access(t, os.X_OK):
                (bindir / t.name).symlink_to(t)
    out = subprocess.run(["bash", str(SRC_COPY), str(repo)], check=True, capture_output=True,
                         text=True, env={**os.environ, "PATH": str(bindir),
                                         "GIT_TEMPLATE_DIR": str(tmp_path / "no-templates")})
    src = Path(out.stdout.strip())
    assert not (src / "scripts/tool.py").exists()
    assert (src / "scripts/run.sh").stat().st_mode & 0o111
    assert (src / "scripts/alias.py").is_symlink()
    assert os.readlink(src / "scripts/alias.py") == "tool.py"
    assert (src / "dir with space/f.txt").read_text() == "spaced\n"
    assert (src / "untracked.txt").read_text() == "not ignored\n"
    assert (src / "designs/d/build").is_symlink()
    assert git(src, "status", "--porcelain") == git(repo, "status", "--porcelain")


def test_nothing_done_to_the_checkout_reaches_the_copy(repo: Path) -> None:
    src = copy(repo)
    with (repo / "scripts/tool.py").open("w") as fh:   # in place: same inode
        fh.write("after\n")
    git(repo, "commit", "-qam", "moved")
    assert (src / "scripts/tool.py").read_text() == "before\n"
    assert copy(repo) != src                          # a new tree, a new copy


def test_linking_never_writes_through_a_link(repo: Path) -> None:
    """`designs/d/reports/` holds nothing tracked, so git lists it AND
    `designs/d/reports/status/` as ignored. Linking the second through the
    first once replaced the checkout's board with a link to itself."""
    (repo / "designs/d/reports/.gitkeep").unlink(missing_ok=True)
    git(repo, "rm", "-rq", "--cached", "designs/d/reports", "--ignore-unmatch")
    status = repo / "designs/d/reports/status"
    status.mkdir(parents=True)
    (status / "status.md").write_text("the board\n")
    src = copy(repo)
    link(repo, src, "designs/d/reports/status", "designs/d/build", "build")
    assert status.is_dir() and not status.is_symlink()
    assert (status / "status.md").read_text() == "the board\n"
    assert (src / "designs/d/reports/status/status.md").read_text() == "the board\n"


def test_an_output_root_no_run_has_written_is_made_and_linked(repo: Path) -> None:
    src = copy(repo)
    link(repo, src, "designs/e/build", "build")
    for p in ("designs/e/build", "build"):
        assert (repo / p).is_dir() and (src / p).is_symlink()
    (src / "designs/e/build/x").write_text("out\n")
    assert (repo / "designs/e/build/x").read_text() == "out\n"
    assert git(src, "status", "--porcelain") == git(repo, "status", "--porcelain")


def test_a_deeper_link_first_does_not_block_the_root(repo: Path) -> None:
    """`--hdl spire` links designs/<d>/build/spire, which makes designs/<d>/build
    a plain directory of the copy. A default run on the same copy then links
    designs/<d>/build itself, and used to die "holds it as content" — so the
    suite went red or green depending on which flow test touched the copy first."""
    src = copy(repo)
    (src / "designs/d/build").unlink()                 # as for a root no run had written
    link(repo, src, "designs/d/build/spire")
    assert not (src / "designs/d/build").is_symlink()
    link(repo, src, "designs/d/build")
    assert (src / "designs/d/build").is_symlink()
    assert (src / "designs/d/build/out.txt").read_text() == "a build\n"
    assert (repo / "designs/d/build/spire").is_dir()


def test_runs_linking_into_one_copy_at_once_all_succeed(repo: Path) -> None:
    """Two runs of one tree share its copy, and every run links `build`. Checked
    then made, the link raced: of 16 at once 14 died on `ln: File exists`, and a
    second `ln -s` that found the first one's link followed it and left a link to
    itself inside the checkout's `build/` (P-0036, a `wt.sh verify` that went red
    in a fresh worktree). Several rounds, because a race lost once is luck."""
    src = copy(repo)
    for rnd in range(5):
        root = f"out{rnd}"
        procs = [subprocess.Popen(["bash", str(SRC_COPY), "--link", str(repo), str(src),
                                   root, f"designs/r{rnd}/build"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for _ in range(16)]
        errs = [p.communicate()[1] for p in procs]
        assert [p.returncode for p in procs] == [0] * 16, errs
        for p in (root, f"designs/r{rnd}/build"):
            assert (src / p).is_symlink() and (repo / p).is_dir()
            assert list((repo / p).iterdir()) == [], f"a link was written through into {p}"


def test_real_content_is_still_refused(repo: Path) -> None:
    src = copy(repo)
    (src / "designs/d/build").unlink()
    (src / "designs/d/build").mkdir()
    (src / "designs/d/build/made-here.txt").write_text("not a link\n")
    out = subprocess.run(["bash", str(SRC_COPY), "--link", str(repo), str(src), "designs/d/build"],
                         capture_output=True, text=True)
    assert out.returncode != 0 and "holds it as content" in out.stderr
    assert (src / "designs/d/build/made-here.txt").exists()


def test_a_submodule_is_a_link_and_not_a_type_change(repo: Path, tmp_path: Path) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    git(sub, "init", "-q")
    (sub / "f").write_text("x\n")
    git(sub, "add", "f")
    git(sub, "commit", "-qm", "s")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "tools/sub")
    git(repo, "commit", "-qm", "sub")
    src = copy(repo)
    assert (src / "tools/sub").is_symlink() and (src / "tools/sub/f").read_text() == "x\n"
    assert git(src, "status", "--porcelain") == git(repo, "status", "--porcelain")


def test_prune_spares_a_copy_a_live_run_reads(repo: Path) -> None:
    src = copy(repo)
    os.utime(src / ".flow-src-used", (0, 0))
    (src / ".flow-src-pids").write_text(f"{os.getpid()}\n")
    subprocess.run(["bash", str(SRC_COPY), "--prune", str(repo)], check=True)
    assert src.is_dir()
    (src / ".flow-src-pids").write_text("999999999\n")
    subprocess.run(["bash", str(SRC_COPY), "--prune", str(repo)], check=True)
    assert not src.exists()


# ── a real stage, while main moves under it ──────────────────────────────────

POISON = 'import sys\nprint("READ-THE-LIVE-TREE")\nsys.exit(7)\n'


def test_a_stage_reads_the_tree_the_run_started_from(tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(REPO_ROOT), str(clone)],
                   check=True)
    git(clone, "checkout", "-q", "-B", "main", git(REPO_ROOT, "rev-parse", "HEAD"))
    # The interpreter, wrapped: the first time it is asked to run the params
    # stage's script, the CHECKOUT's copy of that script is rewritten in place
    # and committed -- a land, arriving mid-stage -- and only then does it run.
    moved = tmp_path / "moved"
    wrapper = tmp_path / "python"
    wrapper.write_text(f"""#!/usr/bin/env bash
case "$*" in *ndf_surface.py*)
  if [ ! -e {moved} ]; then
    touch {moved}
    printf '%s' '{POISON}' > {clone}/scripts/ndf_surface.py
    git -C {clone} -c user.name=t -c user.email=t@t commit -qam 'a land, mid-run'
  fi ;;
esac
exec {sys.executable} "$@"
""")
    wrapper.chmod(0o755)
    start = git(clone, "rev-parse", "--short", "HEAD")
    r = subprocess.run(["bash", str(clone / "scripts/flow.sh"), "--design", "fir",
                        "--from", "params", "--to", "params", "--no-report", "--no-mem-floor"],
                       cwd=clone, capture_output=True, text=True, timeout=300,
                       env={**os.environ, "PYTHON": str(wrapper)})
    out = r.stdout + r.stderr
    assert moved.exists(), "the stage never ran, so nothing moved under it:\n" + out
    assert git(clone, "rev-parse", "--short", "HEAD") != start            # main did move
    assert "READ-THE-LIVE-TREE" not in out
    assert r.returncode == 0, out
    # Its output is in the checkout's own build root, not in the copy.
    surface = clone / "designs/fir/build/params/surface.tsv"
    assert surface.is_file() and not surface.is_symlink()
    runs = list((clone / "designs/fir/build/flow-logs").iterdir())
    assert [p.name for p in runs] == [f"status_fir_{start}"]               # no _moved_
    meta = dict(line.split("\t", 1) for line in
                (runs[0] / "meta.tsv").read_text().splitlines() if "\t" in line)
    assert meta["repo"] == str(clone)
    assert Path(meta["src"]).parent == clone / ".flow-src"
    assert "src_written_n" not in meta
