"""The land gate against measuring less (docs/ndf-harness HAR-MEAS-001).

Each test builds a throwaway repository with a `main` holding a design's
tests, its counters and its corpus, branches off it, makes one change, and
runs `scripts/measure_guard.py` there as `wt.sh verify` does. A loss is
refused until a decision of the affected tree names the path and a commit on
the branch cites it; a move that loses nothing is not a loss.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[2] / "scripts" / "measure_guard.py"

FILES = {
    "designs/d/tests/test_a.py": "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n",
    "designs/d/tests/helpers.py": "X = 1\n",
    "designs/d/hw/core.sv": "module core; logic [63:0] mcycle, minstret; endmodule\n",
    "designs/d/sw/kat.hex": "00\n01\n02\n03\n",
    "designs/d/sw/prog.c": "int main(void) {\n  return 0;\n}\n",
    "designs/d/ndf/decisions/D-0001.md": "# D-0001: unrelated {#D-0001}\n",
    "scripts/tests/test_s.py": "def test_s():\n    pass\n",
    "README.md": "x\n",
}


def sh(repo: Path, *args: str) -> str:
    return subprocess.run(args, cwd=repo, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main")
    sh(r, "git", "config", "user.email", "t@example.invalid")
    sh(r, "git", "config", "user.name", "t")
    sh(r, "git", "config", "commit.gpgsign", "false")
    for p, text in FILES.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(text)
    sh(r, "git", "add", "-A")
    sh(r, "git", "commit", "-q", "--no-verify", "-m", "base")
    sh(r, "git", "checkout", "-q", "-b", "wt/x")
    return r


def commit(repo: Path, msg: str, write: dict[str, str | None] | None = None,
           move: tuple[str, str] | None = None) -> None:
    for p, text in (write or {}).items():
        if text is None:
            sh(repo, "git", "rm", "-q", p)
        else:
            (repo / p).parent.mkdir(parents=True, exist_ok=True)
            (repo / p).write_text(text)
    if move:
        (repo / move[1]).parent.mkdir(parents=True, exist_ok=True)
        sh(repo, "git", "mv", *move)
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "--no-verify", "-m", msg)


def guard(repo: Path) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(GUARD)], cwd=repo, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def test_a_branch_that_loses_nothing_passes(repo):
    commit(repo, "more", {"designs/d/tests/test_a.py": FILES["designs/d/tests/test_a.py"]
                          + "\n\ndef test_three():\n    pass\n", "README.md": "y\n"})
    rc, out = guard(repo)
    assert rc == 0, out
    assert "nothing measured is lost" in out


def test_a_deleted_test_is_refused(repo):
    commit(repo, "drop a test", {"designs/d/tests/test_a.py": "def test_one():\n    pass\n"})
    rc, out = guard(repo)
    assert rc == 1
    assert "REFUSED   tests" in out and "designs/d/tests/test_a.py (2 → 1)" in out


def test_a_deleted_test_file_is_refused(repo):
    commit(repo, "drop a file", {"scripts/tests/test_s.py": None})
    rc, out = guard(repo)
    assert rc == 1 and "scripts/tests/test_s.py (deleted)" in out


def test_tests_moved_between_files_of_one_directory_are_not_a_loss(repo):
    commit(repo, "split", {"designs/d/tests/test_a.py": "def test_one():\n    pass\n",
                           "designs/d/tests/test_b.py": "def test_two():\n    pass\n"})
    assert guard(repo)[0] == 0


def test_a_renamed_test_file_keeps_its_count(repo):
    commit(repo, "rename", move=("designs/d/tests/test_a.py", "designs/d/tests/test_c.py"))
    assert guard(repo)[0] == 0


def test_removed_counters_are_refused(repo):
    commit(repo, "save area", {"designs/d/hw/core.sv": "module core; endmodule\n"})
    rc, out = guard(repo)
    assert rc == 1
    assert "REFUSED   counters 2 → 0" in out and "designs/d/hw/core.sv" in out


def test_a_deleted_corpus_file_is_refused(repo):
    commit(repo, "drop a program", {"designs/d/sw/prog.c": None})
    rc, out = guard(repo)
    assert rc == 1 and "designs/d/sw/prog.c deleted" in out


def test_a_shortened_corpus_data_file_is_refused_and_rewritten_code_is_not(repo):
    commit(repo, "fewer vectors", {"designs/d/sw/kat.hex": "00\n01\n"})
    rc, out = guard(repo)
    assert rc == 1 and "designs/d/sw/kat.hex: 4 → 2" in out
    sh(repo, "git", "reset", "-q", "--hard", "main")
    commit(repo, "tidy a program", {"designs/d/sw/prog.c": "int main(void) { return 0; }\n"})
    assert guard(repo)[0] == 0


def test_a_decision_that_names_the_path_approves_the_loss(repo):
    commit(repo, "drop a test", {"designs/d/tests/test_a.py": "def test_one():\n    pass\n"})
    # cited, but the decision does not name the path: still refused
    commit(repo, "see D-0001", {"README.md": "z\n"})
    assert guard(repo)[0] == 1
    # a decision naming the path, cited: approved
    commit(repo, "test_two duplicated test_one (D-0002)",
           {"designs/d/ndf/decisions/D-0002.md":
            "# D-0002: drop test_two {#D-0002}\n\n"
            "`designs/d/tests/test_a.py`'s test_two repeated test_one.\n"})
    rc, out = guard(repo)
    assert rc == 0, out
    assert "approved  tests" in out and "designs/d/ndf/decisions/D-0002.md" in out


def test_a_decision_must_be_cited_and_in_the_affected_tree(repo):
    text = "# D-0002: x {#D-0002}\n\ndesigns/d/hw/core.sv loses its counters.\n"
    # the decision exists but no commit message cites it
    commit(repo, "save area", {"designs/d/hw/core.sv": "module core; endmodule\n",
                               "designs/d/ndf/decisions/D-0002.md": text})
    assert guard(repo)[0] == 1
    # cited, but it sits in the harness tree, not the design's
    sh(repo, "git", "reset", "-q", "--hard", "main")
    commit(repo, "save area, D-0002", {"designs/d/hw/core.sv": "module core; endmodule\n",
                                       "docs/ndf-harness/decisions/D-0002.md": text})
    assert guard(repo)[0] == 1


def test_a_path_outside_designs_is_approved_by_the_harness_tree(repo):
    commit(repo, "drop the s test (D-0040)",
           {"scripts/tests/test_s.py": None,
            "docs/ndf-harness/decisions/D-0040.md":
            "# D-0040 {#D-0040}\n\nscripts/tests/test_s.py tested a removed script.\n"})
    rc, out = guard(repo)
    assert rc == 0, out
