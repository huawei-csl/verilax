"""Design discovery lists what the repository tracks, never what the disk holds.

A design may sit at `designs/<name>/` as a clone of its own repository,
excluded per clone in `.git/info/exclude` (designs/README.md, "A design this
repository does not carry"). The user's checkout has one; no worktree does. When
discovery globbed the disk, the same commit passed every gate in a worktree and
failed pytest in that checkout, so nobody saw the red. These tests build such a
checkout in a scratch repository and hold every enumerating reader to the index.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, file: str):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


DM = _load("design_manifest", "design.py")
NDF = _load("ndf_tracked_under_test", "ndf.py")
PRED = _load("predictions_tracked_under_test", "predictions.py")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
                        "HOME": str(cwd), "PATH": "/usr/bin:/bin"})


def _design(base: Path, name: str) -> None:
    (base / "designs" / name / "ndf").mkdir(parents=True)
    (base / "designs" / name / "design.yaml").write_text(f"name: {name}\n")
    (base / "designs" / name / "ndf" / "ndf.yaml").write_text(f"project: {name}\n")
    (base / "designs" / name / "noise.yaml").write_text(f"design: {name}\n")
    (base / "designs" / name / "ITERATIONS.md").write_text("# iterations\n")


def _checkout(tmp_path: Path) -> Path:
    """One tracked design, one untracked directory, one excluded nested clone."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _design(repo, "carried")
    _git(repo, "add", "-A")
    # Untracked and not ignored: a design someone has started and not added.
    _design(repo, "loose")
    # A clone of its own repository, excluded per clone the way the README says.
    _design(repo, "nested")
    _git(repo / "designs" / "nested", "init", "-q")
    _git(repo / "designs" / "nested", "add", "-A")
    (repo / ".git" / "info" / "exclude").write_text("designs/nested/\n")
    return repo


def test_an_untracked_design_directory_is_not_enumerated(tmp_path):
    repo = _checkout(tmp_path)
    assert DM.known_designs(repo) == ["carried"]
    assert DM.tracked_designs(repo, "ndf/ndf.yaml") == ["carried"]
    assert NDF.known_designs(repo) == ["carried"]
    assert [p.relative_to(repo) for p in DM.tracked_paths(repo, "noise.yaml")] \
        == [Path("designs/carried/noise.yaml")]
    assert [p.relative_to(repo) for p in PRED.default_files(repo)] \
        == [Path("designs/carried/ITERATIONS.md")]


def test_the_designs_command_lists_tracked_trees_only(tmp_path):
    repo = _checkout(tmp_path)
    out = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "ndf.py"),
                          "--root", str(repo), "designs"],
                         capture_output=True, text=True, check=True).stdout
    assert out == "carried\tdesigns/carried/ndf\n"


def test_an_untracked_design_is_still_reachable_by_name(tmp_path):
    """Not enumerated is not refused: `--design <name>` reads the path."""
    repo = _checkout(tmp_path)
    assert (repo / "designs" / "nested" / DM.MANIFEST).is_file()
    for name in ("loose", "nested"):
        assert DM.load(name, repo, hdl="").name == name


def test_a_tracked_manifest_deleted_from_the_disk_is_not_listed(tmp_path):
    repo = _checkout(tmp_path)
    (repo / "designs" / "carried" / "design.yaml").unlink()
    assert DM.known_designs(repo) == []


def test_the_real_checkout_agrees_with_its_index():
    """Every listed design's manifest is a file git tracks here."""
    tracked = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-files", "--", "designs/*/design.yaml"],
                             capture_output=True, text=True, check=True).stdout.split()
    assert DM.known_designs() == sorted(Path(p).parts[1] for p in tracked)


def test_a_bare_pytest_collects_tracked_design_suites_only(tmp_path):
    """`designs/conftest.py`: recursion skips an untracked tree; naming it runs it."""
    repo = tmp_path / "repo"
    (repo / "designs").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["designs"]\naddopts = "--import-mode=importlib"\n')
    (repo / "designs" / "conftest.py").write_text(
        (REPO_ROOT / "designs" / "conftest.py").read_text())
    for name, body in (("carried", "assert True"), ("nested", "assert False")):
        (repo / "designs" / name / "tests").mkdir(parents=True)
        (repo / "designs" / name / "tests" / f"test_{name}.py").write_text(
            f"def test_{name}():\n    {body}\n")
    _git(repo, "add", "pyproject.toml", "designs/conftest.py", "designs/carried")
    (repo / ".git" / "info" / "exclude").write_text("designs/nested/\n")

    def pytest(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
                              cwd=repo, capture_output=True, text=True)

    bare = pytest()
    assert bare.returncode == 0, bare.stdout
    assert "1 passed" in bare.stdout
    assert "1 untracked design tree(s) not collected" in bare.stdout
    assert "nested" not in bare.stdout
    named = pytest("designs/nested/tests")
    assert named.returncode == 1 and "1 failed" in named.stdout, named.stdout
