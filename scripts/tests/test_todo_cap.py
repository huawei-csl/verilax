"""The cap that bites: an open TODO.md item over ITEM_HARD_CAP lines takes no new lines.

From the 2026-12-21 weekly review (W2-P10, accepted by the user): `todo-cap`
compares TODO.md as committed with TODO.md as it would be committed, and
refuses when an open top-level item over the cap grew. A trim, an edit in
place, a closed item, or an item under the cap always pass.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HARNESS = REPO_ROOT / "scripts" / "harness.py"
_spec = importlib.util.spec_from_file_location("harness_todo_cap", HARNESS)
HM = importlib.util.module_from_spec(_spec)
sys.modules["harness_todo_cap"] = HM
_spec.loader.exec_module(HM)


def _todo(lines: int, state: str = " ", extra: str = "") -> str:
    body = "".join(f"  line {n} of the log\n" for n in range(lines - 1))
    return (f"## Items\n\n- [ ] #1 **Small.** under the cap.\n"
            f"- [{state}] #2 **Big.** an item with a long log.\n{body}{extra}"
            f"- [ ] #3 **After.** the next item.\n")


def test_growing_an_item_over_the_cap_is_refused():
    old, new = _todo(90), _todo(91)
    refused = HM.cap_refusals(old, new)
    assert [i for i, _ in refused] == ["2"]
    assert "up from 90" in refused[0][1]


def test_crossing_the_cap_is_refused():
    assert [i for i, _ in HM.cap_refusals(_todo(80), _todo(81))] == ["2"]


def test_an_edit_in_place_or_a_trim_passes():
    old = _todo(90)
    assert HM.cap_refusals(old, old.replace("line 5 of", "line five of")) == []
    assert HM.cap_refusals(old, _todo(85)) == []


def test_under_the_cap_and_closed_items_pass():
    assert HM.cap_refusals(_todo(40), _todo(79)) == []
    assert HM.cap_refusals(_todo(90, "x"), _todo(95, "x")) == []


def test_a_new_item_born_over_the_cap_is_refused():
    assert [i for i, _ in HM.cap_refusals("", _todo(85))] == ["2"]


def test_the_command_refuses_and_lets_through(tmp_path):
    old, new = tmp_path / "old.md", tmp_path / "new.md"
    old.write_text(_todo(90))
    new.write_text(_todo(92))
    run = lambda env=None: subprocess.run(  # noqa: E731
        [sys.executable, str(HARNESS), "todo-cap", str(old), str(new)],
        capture_output=True, text=True, env=env)
    r = run()
    assert r.returncode == 1 and "#2" in r.stderr and "takes no new lines" in r.stderr
    r = run({**os.environ, "TODO_CAP_SKIP": "#2"})
    assert r.returncode == 0 and "let through" in r.stderr
    new.write_text(_todo(90))
    assert run().returncode == 0
