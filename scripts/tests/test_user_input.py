"""What waits on the user, and who owns each problem.

Three rules, from the 2026-12-14 weekly review (accepted by the user):

* **one list of what waits on the user** — a dated `- ⏳` line under TODO.md's
  NEEDS USER INPUT per decision (since when, which item, what is asked).
  `harness.py todo` prints it first; an item `(waiting: user)` without a line,
  or a line whose items have all closed, is a problem the checker names.
* **every open problem is owned** — an open P-* in PROBLEMS.md cites, under
  `Related:`, an open or in-progress item, and each entry is filed under the
  section its `Status:` says. Checked against the real files by `wt.sh verify`.
* **the user hears about a decision once, after 30 minutes, in working
  hours** (`scripts/notify_user.py`): 08:00–18:00, Monday to Friday; what came
  due outside is batched at the next opening; nothing is sent twice, and only
  the API's `ok` counts as sent.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


HM = _load("harness_user_input", REPO_ROOT / "scripts" / "harness.py")
NU = _load("notify_user_under_test", REPO_ROOT / "scripts" / "notify_user.py")

LIST = """\
# x — TODO

## 🚧 NEEDS USER INPUT — human design decisions required

- ⏳ 2026-12-14 17:50 · #1 · Option a or b for the clock tree?
- ⏳ 2026-12-15 09:10 · #2, #3 · Keep the old floorplan,
  or the wider one?
- ⏳ 2026-12-15 · #4 · No time given?
- ⏳ yesterday · #1 · Malformed?
- ⏳ 2026-12-15 10:00 · #5 · Answered long ago?
- ⏳ 2026-12-15 11:00 · no item · Does this start a goal?

- [x] #9 **An old decided item.** — decided 2026-08-25, ada: kept as history.

## Items

- [ ] #1 **Waits on the user.** (waiting: user)
- [~] #2 **In progress.** — ~ ada, session 0123abcd, 2026-12-15
- [x] #3 **Closed.** — done 2026-12-01, no commit: x
- [ ] #4 **Open.**
- [x] #5 **Closed too.** — done 2026-12-02, no commit: y
- [ ] #6 **Waits on the user, unasked.** (waiting: user)
"""


@pytest.fixture(scope="module")
def data() -> dict:
    return HM.todo_items(LIST)


def test_decision_lines_are_read_and_are_not_items(data):
    ds = data["decisions"]
    assert [d["ok"] for d in ds] == [True, True, True, False, True, True]
    assert ds[5]["refs"] == [] and ds[5]["ask"] == "Does this start a goal?"
    assert ds[1]["refs"] == ["2", "3"] and ds[1]["time"] == "09:10"
    assert ds[1]["ask"] == "Keep the old floorplan, or the wider one?"
    assert HM.decision_since(ds[0]) == dt.datetime(2026, 12, 14, 17, 50)
    assert "9" in data["by_id"] and sorted(data["by_id"]) == ["1", "2", "3", "4", "5", "6", "9"]


def test_the_checker_names_what_the_list_gets_wrong(data):
    problems = HM.decision_problems(data)
    assert len(problems) == 4, problems
    assert "line 8" in problems[0] and "no time" in problems[0]
    assert "line 9" in problems[1] and "is not `- ⏳" in problems[1]
    assert "line 10" in problems[2] and "#5 done" in problems[2] and "answered" in problems[2]
    assert problems[3].startswith("#6 ") and "waiting on the user" in problems[3]
    assert problems == [p for p in HM.todo_problems(data) if p in problems]


def test_todo_prints_what_waits_first(data, capsys):
    HM.print_decisions(data, now=dt.datetime(2026, 12, 15, 9, 40))
    out = capsys.readouterr().out
    assert out.startswith("Waiting on the user — 5")
    lines = out.splitlines()[1:5]
    assert "2026-12-14 17:50" in lines[0] and "16 h" in lines[0] and "#1" in lines[0]
    assert "2026-12-15 --:--" in lines[1]          # a bare date sorts as its midnight
    assert "(30 min)" in lines[2] and "#2 #3" in lines[2]


PROBLEMS = """\
# x — PROBLEMS

### P-NNNN — <the template>

- **Status:** open | resolved | won't fix
- **Related:** TODO #N

## Open

### P-0005 — owned by an open item

- **Status:** open
- **Related:** TODO #4 · GH-12 · P-0001

### P-0004 — its item closed and nobody took it

- **Status:** open — reopened 2026-12-09
- **Related:** TODO #3, #77

### P-0003 — fixed but never moved

- **Status:** resolved
- **Related:** TODO #2

## Resolved

### P-0002 — reopened but left here

- **Status:** open
- **Related:** TODO #2

### P-0001 — won't fix, filed right

- **Status:** won't fix
- **Related:** TODO #3
"""


def test_every_open_problem_is_owned_and_filed_where_its_status_says(data):
    entries = HM.problem_entries(PROBLEMS)
    assert [e["id"] for e in entries] == ["P-0005", "P-0004", "P-0003", "P-0002", "P-0001"]
    assert entries[0]["refs"] == ["4"] and entries[1]["refs"] == ["3", "77"]
    problems = HM.problem_owner_problems(entries, data)
    assert len(problems) == 3, problems
    assert problems[0].startswith("P-0004") and "#3 done, #77 unknown" in problems[0]
    assert problems[1].startswith("P-0003") and "move it to Resolved" in problems[1]
    assert problems[2].startswith("P-0002") and "move it to Open" in problems[2]


def test_resolving_a_problem_moves_it_by_itself(data, tmp_path):
    """`problems-file` (run by `link-private.sh commit`) files each entry where
    its `Status:` says: a resolved one to the top of Resolved, a reopened one to
    the top of Open; the entries' own text is not touched."""
    new, moved = HM.file_problems(PROBLEMS)
    assert moved == ["P-0003", "P-0002"]
    entries = HM.problem_entries(new)
    assert [(e["id"], e["filed"]) for e in entries] == [
        ("P-0002", "open"), ("P-0005", "open"), ("P-0004", "open"),
        ("P-0003", "resolved"), ("P-0001", "resolved")]
    assert [p for p in HM.problem_owner_problems(entries, data) if "move it" in p] == []
    assert sorted(new.splitlines()) == sorted(PROBLEMS.splitlines())   # moved, not edited
    assert "\n\n\n" not in new and new.endswith("won't fix\n- **Related:** TODO #3\n")
    assert HM.file_problems(new) == (new, [])                          # a filed file stays
    f = tmp_path / "PROBLEMS.md"
    f.write_text(PROBLEMS)
    assert HM.main(["problems-file", str(f), "--dry-run"]) == 0 and f.read_text() == PROBLEMS
    assert HM.main(["problems-file", str(f)]) == 0 and f.read_text() == new
    assert HM.file_problems(PROBLEMS.replace("## Resolved", "## Done")) == (
        PROBLEMS.replace("## Resolved", "## Done"), [])                # no Resolved: left alone


def test_an_archived_item_is_closed_not_unknown(data):
    archived = dict(data, archived={"77": {"state": "done"}})
    assert HM.ref_state(archived, "77") == "done" and HM.ref_state(data, "77") is None


# The real lists live in the private half; a clone without them has none to check.
needs_real_lists = pytest.mark.skipif(not (HM.TODO.is_file() and HM.PROBLEMS.is_file()),
                                      reason="TODO.md and PROBLEMS.md are kept in the private half")


@needs_real_lists
def test_the_real_lists_own_every_problem_and_list_every_decision():
    real = HM.load_todo()
    assert HM.decision_problems(real) == []
    assert HM.problem_owner_problems(HM.load_problems(), real) == []


# ---------------------------------------------------------------- notify_user

def w(key: str, since: dt.datetime, refs=("1",), who="") -> dict:
    return {"key": key, "since": since, "refs": list(refs), "ask": f"question {key}?", "who": who}


TUE = dt.date(2026, 12, 15)
at = lambda d, h, m=0: dt.datetime.combine(d, dt.time(h, m))  # noqa: E731


def test_working_hours_are_eight_to_six_on_weekdays():
    assert NU.in_hours(at(TUE, 8)) and NU.in_hours(at(TUE, 17, 59))
    assert not NU.in_hours(at(TUE, 7, 59)) and not NU.in_hours(at(TUE, 18))
    sat = dt.date(2026, 12, 19)
    assert not NU.in_hours(at(sat, 10))


def test_thirty_minutes_then_once():
    a = w("a", at(TUE, 9, 0))
    assert NU.plan([a], {}, at(TUE, 9, 29)) == ([], [])
    assert NU.plan([a], {}, at(TUE, 9, 30)) == ([], [a])
    assert NU.plan([a], {"a": {"sent": "2026-12-15T09:30:00"}}, at(TUE, 9, 35)) == ([], [])


def test_due_outside_hours_is_held_and_batched_at_eight():
    mon = dt.date(2026, 12, 14)
    late, later, today = w("x", at(mon, 17, 45)), w("y", at(mon, 22)), w("z", at(TUE, 7, 50))
    waits = [late, later, today]
    assert NU.plan(waits, {}, at(mon, 18, 20)) == ([], [])      # due at 18:15: held
    assert NU.plan(waits, {}, at(TUE, 7, 55)) == ([], [])
    batch, singles = NU.plan(waits, {}, at(TUE, 8, 0))
    assert batch == [late, later] and singles == []             # z is due at 08:20
    assert NU.plan(waits, {"x": {}, "y": {}}, at(TUE, 8, 20)) == ([], [today])
    # A lone held decision goes as itself, not as a batch of one.
    assert NU.plan([late], {}, at(TUE, 8, 0)) == ([], [late])


def test_the_weekend_waits_for_monday():
    fri, mon = dt.date(2026, 12, 18), dt.date(2026, 12, 21)
    a, b = w("a", at(fri, 17, 40)), w("b", at(dt.date(2026, 12, 19), 11))
    assert NU.plan([a, b], {}, at(dt.date(2026, 12, 20), 12)) == ([], [])
    assert NU.plan([a, b], {}, at(mon, 8, 5)) == ([a, b], [])


def test_messages_say_what_which_item_and_since_when():
    one = NU.message_one(w("a", at(TUE, 9), refs=("200",), who="verilax-200"), at(TUE, 9, 31))
    assert "since 2026-12-15 09:00 (31 min)" in one and "#200 (agent verilax-200): question a?" in one
    assert "meridian answer verilax-200" in one
    many = NU.message_batch([w("a", at(TUE, 1)), w("b", at(TUE, 2), refs=("2", "3"))], at(TUE, 8))
    assert many.startswith("verilax — 2 decisions") and "#2 #3: question b?" in many


def _tree(tmp_path: Path, todo: str, beacons: dict[str, dict]) -> tuple[Path, Path]:
    (tmp_path / "TODO.md").write_text(todo)
    d = tmp_path / ".meridian" / "agents"
    d.mkdir(parents=True)
    for name, b in beacons.items():
        (d / f"{name}.json").write_text(json.dumps(b))
    return tmp_path / "TODO.md", d


def test_a_round_sends_each_decision_once_and_only_on_ok(tmp_path, capsys):
    import os
    since = at(TUE, 9).timestamp()
    todo, beacons = _tree(tmp_path, LIST, {
        # Item #1 has a decision line: the agent is that line, not a second message.
        "x-1": {"id": "x-1", "state": "needs-input", "pid": os.getpid(), "updated": since,
                "task": "Option a or b?"},
        # #4's line covers its agent too; #7 has none, so its agent is a wait of its own.
        "x-4": {"id": "x-4", "state": "needs-input", "pid": os.getpid(), "updated": since,
                "task": "Fast or slow corner?"},
        "x-7": {"id": "x-7", "state": "needs-input", "pid": os.getpid(), "updated": since,
                "task": "Which corner?"},
        "x-6": {"id": "x-6", "state": "working", "pid": os.getpid(), "updated": since},
        "x-dead": {"id": "x-dead", "state": "needs-input", "pid": 0, "updated": since},
    })
    waits = NU.waiting(todo, beacons)
    assert [(x["refs"], x["who"]) for x in waits] == [
        (["1"], ""), (["4"], ""), (["7"], "x-7"), (["2", "3"], ""), ([], "")]
    record = tmp_path / "state" / "notify-user.json"
    calls: list[str] = []

    def flaky(text):
        calls.append(text)
        return {"ok": len(calls) > 1, "message_id": len(calls), "description": "nope"}

    now = at(TUE, 9, 35)
    assert NU.round_(now, todo, beacons, record, dry_run=False, sender=flaky) == 1
    # 08:00 opened the window: #1 (17:50 yesterday) and #4 (00:00) were held → one batch,
    # which failed; the agent (09:00) is a single and went; #2/#3 (09:10) is not yet due.
    assert len(calls) == 2 and calls[0].startswith("verilax — 2 decisions")
    assert "meridian answer x-7" in calls[1]
    sent = json.loads(record.read_text())
    assert list(sent) == ["agent:x-7:" + NU.hashlib.sha1(b"Which corner?").hexdigest()[:10]]
    assert NU.round_(at(TUE, 9, 36), todo, beacons, record, dry_run=False, sender=flaky) == 0
    assert len(calls) == 3 and calls[2].startswith("verilax — 2 decisions")
    # Every wait is now recorded; later rounds send nothing.
    assert NU.round_(at(TUE, 9, 45), todo, beacons, record, dry_run=False, sender=flaky) == 0
    assert len(calls) == 4 and "#2 #3" in calls[3]               # 09:10 + 30 min
    assert NU.round_(at(TUE, 10, 30), todo, beacons, record, dry_run=False, sender=flaky) == 0
    assert len(calls) == 4
    log = (record.parent / "notify-user.log").read_text().splitlines()
    assert [line.split("\t")[1] for line in log] == ["FAILED", "ok", "ok", "ok"]


def test_the_send_snippet_keeps_the_token_in_the_bot_interpreter(tmp_path):
    """The snippet loads the bot by path and prints only ok, id and description."""
    assert "TELEGRAM_TOKEN" in NU.SEND_SNIPPET
    assert "print(json.dumps({\"ok\"" in NU.SEND_SNIPPET and "TOKEN}" not in NU.SEND_SNIPPET.split("print(")[1]
    fake = tmp_path / "python"
    fake.write_text("#!/bin/sh\necho '{\"ok\": false, \"description\": \"Unauthorized\"}'\nexit 1\n")
    fake.chmod(0o755)
    out = NU.send("hello", str(fake), str(tmp_path / "bot.py"))
    assert out["ok"] is False and out["description"] == "Unauthorized"


# ---------------------------------------------------------------- owners that are real (#237)

CHORE_LIST = """\
# x — TODO

## Items

- [ ] #4 **Open.**
- [ ] #R7 **A chore that finds problems.** — every day; last 2026-12-20
"""

CHORE_PROBLEMS = """\
## Open

### P-0003 — found by a chore, owned by nobody

- **Status:** open
- **Related:** TODO #R7

### P-0002 — found by a chore, owned by an item

- **Status:** open
- **Related:** TODO #4 (found by #R7)
"""


def test_a_recurring_chore_owns_no_problem():
    """W2-F11: P-0013, P-0025 and P-0028 cited only #R7, which never closes, so
    they read as owned while nobody was going to fix them."""
    data = HM.todo_items(CHORE_LIST)
    problems = HM.problem_owner_problems(HM.problem_entries(CHORE_PROBLEMS), data)
    assert len(problems) == 1, problems
    assert problems[0].startswith("P-0003") and "#R7 recurring" in problems[0]
    assert "owns none" in problems[0]


def test_an_open_problem_untouched_for_three_weeks_is_flagged():
    entries = HM.problem_entries(CHORE_PROBLEMS + "\n## Resolved\n\n### P-0001 — old, closed\n\n"
                                 "- **Status:** resolved\n- **Related:** TODO #4\n")
    today = dt.date(2026, 12, 21)
    touched = {"P-0003": dt.date(2026, 11, 26), "P-0002": dt.date(2026, 12, 1),
               "P-0001": dt.date(2026, 10, 1)}
    warnings = HM.problem_stale_warnings(entries, touched, today=today)
    assert len(warnings) == 1 and warnings[0].startswith("P-0003")
    assert "25 days (since 2026-11-26)" in warnings[0]
    assert HM.problem_stale_warnings(entries, {}, today=today) == []


def test_touched_is_the_newest_blame_date_of_an_entrys_lines(tmp_path):
    import subprocess
    f = tmp_path / "PROBLEMS.md"
    f.write_text("# x\n\n## Open\n\n" + CHORE_PROBLEMS.split("## Open\n\n", 1)[1])
    env = {"GIT_AUTHOR_DATE": "2026-11-26T12:00:00", "GIT_COMMITTER_DATE": "2026-11-26T12:00:00",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "PATH": __import__("os").environ["PATH"], "HOME": str(tmp_path)}
    for cmd in (["init", "-q"], ["add", "PROBLEMS.md"], ["commit", "-q", "-m", "x"]):
        subprocess.run(["git", "-C", str(tmp_path), *cmd], check=True, env=env)
    # an uncommitted edit to P-0002 counts as today; P-0003 keeps its commit's date
    f.write_text(f.read_text().replace("owned by an item", "owned by an item, re-checked"))
    touched = HM.problem_touched(f)
    assert touched["P-0003"] == dt.date(2026, 11, 26)
    assert touched["P-0002"] == dt.date.today()
    assert HM.problem_touched(tmp_path / "absent.md") == {}
