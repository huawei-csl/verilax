"""`wt.sh verify`'s gates: what README.md lists is what runs, and `land` skips only work it may.

Two claims, each once a sentence nobody checked:

* **README's "Gates" list is what `wt.sh verify` runs.** The list used to name
  the design suites, `noise.py show` and a freedoms ledger, none of which
  verify ran, and leave out the clean-room audit and the results ledger, which
  it did. Each command `run_gates` starts is read out of `wt.sh`, each command
  of README's first block under "## Gates" out of the README, and the two sets
  must be equal.
* **`land` re-runs pytest only when the rebase could have changed its answer.**
  After a rebase that brought in nothing the branch touches, nothing its tests
  name and no pytest configuration, the second pytest run is skipped and the
  skip is printed. Anything else runs it. The gap accepted with this: an
  interaction through a file neither side's tests name.

The land tests build a scratch repository whose gate scripts are stubs, so the
real `wt.sh` runs every gate and only pytest's own outcome is in question.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WT_SH = REPO_ROOT / "scripts" / "wt.sh"
README = REPO_ROOT / "README.md"


def _key(tokens: list[str]) -> str:
    """A gate as `<script> <first argument>`, or `pytest <path>`: what both sides spell alike."""
    while tokens and tokens[0] in ("$py", "python", "python3"):
        tokens = tokens[1:]
    if tokens[:2] == ["-m", "pytest"]:
        return f"pytest {tokens[-1]}"
    return " ".join(tokens[:2])


def gates_wt_sh_runs() -> set[str]:
    body = WT_SH.read_text().split("run_gates() {", 1)[1].split("\n}\n", 1)[0]
    out = set()
    for line in body.splitlines():
        m = re.match(r"\s*gate\s+(\S+)\s+(.*)$", line)
        if m and not line.lstrip().startswith("gate()"):
            out.add(_key(shlex.split(m.group(2))[0:]))
    return out


def gates_readme_lists() -> set[str]:
    text = README.read_text()
    section = text.split("\n## Gates\n", 1)[1]
    block = section.split("```sh\n", 1)[1].split("```", 1)[0]
    out = set()
    for line in block.splitlines():
        cmd = line.split("#", 1)[0].strip()
        if cmd:
            out.add(_key(shlex.split(cmd)))
    return out


def test_readme_gates_are_what_verify_runs() -> None:
    runs, listed = gates_wt_sh_runs(), gates_readme_lists()
    assert len(runs) >= 13, runs              # the parser still finds the gates
    assert listed == runs, (
        f"README lists, verify does not run: {sorted(listed - runs)}; "
        f"verify runs, README does not list: {sorted(runs - listed)}")


def test_a_linter_change_relints_every_tree() -> None:
    """The trigger names the linter and the format it implements, and lints `ndf.py designs` plus the harness tree."""
    text = WT_SH.read_text()
    m = re.search(r"^NDF_LINTER=\(([^)]*)\)", text, re.M)
    assert m, "wt.sh names the NDF linter's files"
    for path in m.group(1).split():
        assert (REPO_ROOT / path).is_file(), path
    assert "scripts/ndf.py designs" in text and "trees+=(docs/ndf-harness)" in text


def test_the_surface_gate_finds_every_designs_map() -> None:
    """The path verify looks for a map at is the one each design's manifest names as its `surface:`."""
    import yaml
    m = re.search(r"^SURFACE_MAP=(\S+)", WT_SH.read_text(), re.M)
    assert m, "wt.sh names the surface map's path"
    named = {}
    for manifest in REPO_ROOT.glob("designs/*/design.yaml"):
        surface = (yaml.safe_load(manifest.read_text()) or {}).get("surface")
        if surface:
            named[manifest.parent.name] = surface
    assert named, "no design names a surface map"
    assert named == {d: f"designs/{d}/{m.group(1)}" for d in named}, named


# ── land's pytest skip, in a scratch repository ─────────────────────────────

ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
    "WT_PYTEST_WORKERS": "0",       # xdist in-process: one trivial test needs no workers
}

STUBS = [
    ".githooks/scan-forbidden.sh", ".githooks/public_checks.py",
    "scripts/harness.py", "scripts/design.py", "scripts/design-consistency.py",
    "scripts/clean-room-audit.py", "scripts/measure_guard.py", "scripts/freedoms.py",
    "scripts/results_ledger.py", "scripts/ndf.py", "scripts/ndf_surface.py",
]


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True,
                          capture_output=True, text=True).stdout.strip()


def wt(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(["bash", str(WT_SH), *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r


def commit(tree: Path, name: str, text: str) -> None:
    (tree / name).parent.mkdir(parents=True, exist_ok=True)
    (tree / name).write_text(text)
    git(tree, "add", name)
    git(tree, "commit", "-qm", name)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / ".gitignore").write_text(".agents/worktrees/\n.venv/\n")
    (r / ".venv" / "bin").mkdir(parents=True)
    (r / ".venv" / "bin" / "python").symlink_to(sys.executable)
    for s in STUBS:
        p = r / s
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/sh\nexit 0\n" if s.endswith(".sh") else "")
        p.chmod(0o755)
    (r / "scripts" / "tests").mkdir()
    (r / "scripts" / "tests" / "test_stub.py").write_text("def test_ok():\n    pass\n")
    git(r, "add", ".")
    git(r, "commit", "-qm", "init")
    return r


def worktree(repo: Path) -> Path:
    t = Path(wt(repo, "new", "job").stdout.strip())
    return t


def test_land_skips_pytest_when_main_brought_in_nothing_the_branch_touches(repo: Path) -> None:
    t = worktree(repo)
    commit(t, "b.txt", "b\n")
    assert "ok" in wt(t, "verify").stderr
    commit(repo, "c.txt", "a peer's unrelated change\n")
    r = wt(t, "land")
    assert "skip   pytest: the rebase brought in 1 path(s)" in r.stderr, r.stderr
    assert "landed" in r.stderr


def test_land_runs_pytest_when_a_test_of_the_branch_names_what_main_changed(repo: Path) -> None:
    t = worktree(repo)
    commit(t, "scripts/tests/test_b.py", "HELPER = 'scripts/helper.py'\n\ndef test_b():\n    pass\n")
    wt(t, "verify")
    commit(repo, "scripts/helper.py", "X = 1\n")
    r = wt(t, "land")
    assert "skip   pytest" not in r.stderr and re.search(r"ok .* -m pytest", r.stderr), r.stderr


def test_land_runs_pytest_after_a_commit_made_since_verify(repo: Path) -> None:
    t = worktree(repo)
    commit(t, "b.txt", "b\n")
    wt(t, "verify")
    commit(t, "b.txt", "b, changed after verify\n")
    commit(repo, "c.txt", "c\n")
    r = wt(t, "land")
    assert "skip   pytest" not in r.stderr and re.search(r"ok .* -m pytest", r.stderr), r.stderr


def test_land_runs_pytest_when_main_brings_in_pytest_configuration(repo: Path) -> None:
    t = worktree(repo)
    commit(t, "b.txt", "b\n")
    wt(t, "verify")
    commit(repo, "scripts/tests/conftest.py", "\n")
    r = wt(t, "land")
    assert "skip   pytest" not in r.stderr, r.stderr


def test_each_gate_has_its_own_log_and_its_wall_time(repo: Path) -> None:
    t = worktree(repo)
    commit(t, "b.txt", "b\n")
    r = wt(t, "verify")
    gd = Path(git(t, "rev-parse", "--path-format=absolute", "--git-dir"))
    logs = {p.name for p in gd.glob("wt-gate-*.log")}
    assert {"wt-gate-pytest.log", "wt-gate-harness.log", "wt-gate-forbidden-tree.log"} <= logs, logs
    assert re.search(r"ok +\d+\.\d s  .*scripts/harness\.py check", r.stderr), r.stderr
    assert "gates took" in r.stderr


# ── the surface-coverage gate, in the same scratch repository ───────────────

def _surface_repo(repo: Path) -> Path:
    """A design `d` with a tree and a map, and a checker that refuses whatever it is run on."""
    commit(repo, "designs/d/ndf/decisions/D-0001.md", "# D-0001\n")
    commit(repo, "designs/d/tests/data/ndf_rtl_surface.yaml", "clauses: {D-0001: meta}\n")
    commit(repo, "designs/e/ndf/decisions/D-0001.md", "# D-0001\n")   # a tree with no map
    stub = repo / "scripts" / "ndf_surface.py"
    stub.write_text("import sys\nprint('UNTRIAGED clauses: D-0002', sys.argv[1:])\nsys.exit(1)\n")
    git(repo, "commit", "-qam", "a checker that refuses")
    return worktree(repo)


def _verify(t: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(WT_SH), "verify"], cwd=t, env=ENV, capture_output=True, text=True)


def test_a_clause_with_no_surface_row_fails_verify(repo: Path) -> None:
    t = _surface_repo(repo)
    commit(t, "designs/d/ndf/decisions/D-0002.md", "# D-0002\n")
    r = _verify(t)
    assert r.returncode == 2, r.stderr
    assert re.search(r"FAILED .*scripts/ndf_surface\.py --design d --coverage", r.stderr), r.stderr
    assert "UNTRIAGED clauses: D-0002" in r.stderr


def test_a_map_change_alone_runs_the_coverage(repo: Path) -> None:
    t = _surface_repo(repo)
    commit(t, "designs/d/tests/data/ndf_rtl_surface.yaml", "clauses: {}\n")
    r = _verify(t)
    assert re.search(r"FAILED .*ndf_surface\.py --design d --coverage", r.stderr), r.stderr


def test_the_coverage_runs_only_on_what_the_branch_touches(repo: Path) -> None:
    t = _surface_repo(repo)
    commit(t, "designs/e/ndf/decisions/D-0002.md", "# D-0002\n")   # e has no map
    commit(t, "b.txt", "b\n")
    r = _verify(t)
    assert r.returncode == 0 and "ndf_surface.py" not in r.stderr, r.stderr


def test_a_checker_change_runs_every_map(repo: Path) -> None:
    t = _surface_repo(repo)
    commit(t, "scripts/ndf_surface.py", "import sys\nsys.exit(1)\n")
    r = _verify(t)
    assert re.search(r"FAILED .*ndf_surface\.py --design d --coverage", r.stderr), r.stderr
    assert "--design e --coverage" not in r.stderr
