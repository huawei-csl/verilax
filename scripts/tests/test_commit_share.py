"""`commit_share.py`: where a span of commits went, by design.

What these pin down:

* **a commit goes to the designs whose directories it changes** — a file
  directly in `designs/` (its README) belongs to none; merges are not counted.
* **a sweep is split, not multiplied** — a commit that changes k designs gives
  each 1/k, so the weighted rows and the no-design count add up to the total.
* **the share is the named designs' weighted commits over all commits.**
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("commit_share", REPO_ROOT / "scripts/commit_share.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


@pytest.fixture
def repo(tmp_path):
    def run(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    def commit(msg, *paths):
        for p in paths:
            f = tmp_path / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f.read_text() + "x" if f.exists() else "x")
            run("add", p)
        run("commit", "-q", "-m", msg)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "t@example.invalid")
    run("config", "user.name", "t")
    commit("base", "README.md")
    commit("fir work", "designs/fir/a.txt")
    commit("fir and h264", "designs/fir/b.txt", "designs/h264/b.txt")
    commit("h264", "designs/h264/c.txt")
    commit("sweep", "designs/fir/d", "designs/h264/d", "designs/aes/d", "designs/rv32i/d")
    commit("designs index only", "designs/README.md")
    commit("tooling", "scripts/x.py")
    run("checkout", "-q", "-b", "side", "HEAD~1")
    commit("side", "designs/aes/s")
    run("checkout", "-q", "main")
    run("merge", "-q", "--no-ff", "-m", "merge", "side")
    return tmp_path


def test_weighted_share_and_rows_add_up(repo):
    rows = cs.commits(["HEAD~7..HEAD"], cwd=repo)  # merge + 7 first-parent commits after base
    s = cs.summarise(rows, ["fir", "aes"])
    # Merge excluded: fir, fir+h264, h264, sweep, README, tooling, side = 7.
    assert s["total"] == 7
    assert s["no_design"] == 2
    per = s["per_design"]
    assert per["fir"] == {"commits": 1.75, "touched": 3}
    assert per["h264"] == {"commits": 1.75, "touched": 3}
    assert per["aes"] == {"commits": 1.25, "touched": 2}
    assert per["rv32i"] == {"commits": 0.25, "touched": 1}
    assert sum(r["commits"] for r in per.values()) + s["no_design"] == pytest.approx(7)
    assert s["share_commits"] == 3.0 and s["share"] == pytest.approx(3 / 7)
    text = cs.render(s, "flagship")
    assert "flagship share (fir, aes): 3.0/7 = 42.9 %" in text
    assert list(per)[:2] == ["fir", "h264"]  # by weight, then name


def test_a_named_design_with_no_commits_still_has_a_row(repo):
    s = cs.summarise(cs.commits(["HEAD~1..HEAD"], cwd=repo), ["xiangshan"])
    assert "  * xiangshan" in cs.render(s, "flagship")


def test_empty_span_and_bad_arguments(repo):
    s = cs.summarise([], ["fir"])
    assert s["share"] is None and "n/a (no commits)" in cs.render(s, "flagship")
    with pytest.raises(SystemExit):
        cs.span_args("A..B", "2026-01-01", None, "main")
    assert cs.span_args(None, None, None, "main") == ["--since=7 days ago", "main"]
