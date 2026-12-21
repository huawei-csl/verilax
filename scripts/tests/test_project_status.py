"""`harness.py report`'s last two sections: `TODO.md` as data, and the worktrees judged.

`report` is the first thing a reader of this repository runs, and from
2026-10-13 it answers two questions the manifest does not: what is left on the
list, and which trees under `.agents/worktrees` hold work that is not on `main`.
Both are read, never recorded — `TODO.md` is the one list and git the one record
— so what these tests pin down is the reading:

* **an item's text ends where the next item, a heading, or an unindented line
  begins.** A paragraph at the section's own indent is prose, and a date in it
  must never become the item above it's `done` date.
* **a claim is read as the convention writes it**, user, session and date, and
  a `re-claimed` date supersedes the first.
* **a need that is not in the file blocks nothing** — the numbering has gaps on
  purpose, and a dropped prerequisite is not an unmet one.
* **the verdict order is the order of harm**: a live run, then dirt, then
  commits not on `main`, then a `todo-<id>` tree whose item is still in
  progress — and only `landed` and `empty` are `wt.sh rm`'s to remove. A tree
  that merely cites an item in a commit subject is not that item's tree.
* **the table reads as a task's life**: empty, claimed, in progress, unlanded,
  landed — not the order of harm the verdict is decided in.
* **`committed` comes from the branch's reflog**, which is what tells a tree
  that landed and was kept from one that never committed at all; both are
  `+0` ahead of `main`.

The worktree tests build a scratch clone and read it with the real functions.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "harness.py"

SPEC = importlib.util.spec_from_file_location("harness_project", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM
SPEC.loader.exec_module(HM)


# ---------------------------------------------------------------- TODO.md

FIXTURE = """\
# x — TODO

Convention:

- `- [ ]` open · `- [x]` done · `- [~]` in progress · `- [-]` won't do / obsolete
  `— ~ <user>, session <first-8-of-id>, YYYY-MM-DD` so parallel sessions can see who holds

Next free id: **#7**
Next recurring id: **#R2**

---

## 🛠 Tooling

- [x] #1 **The first thing.** — done 2026-10-01, someone: by hand.
- [~] #2 **The second thing.** (needs #1)
  — ~ ada, session 0123abcd (subagent), 2026-10-02; re-claimed 2026-10-03 (session 4567efgh).
  Two lines of its own prose, then its steps:
  - [x] #2a **A step.** — done 2026-10-02, ada.
  - [ ] #2b **The next step.** (needs #2a, #2c)
    Its own continuation line.
  - [ ] #2c **A step with no date yet.**
  - [ ] a sub-item with no id
- [ ] #3 **Open, and blocked.** (needs #2, #9)

A paragraph of the section's own prose — done 2026-10-04 would be a lie if it were #3's.

- [-] #4 **Not taken.** — not taken 2026-10-05, ada: superseded.

## 🔁 Recurring

- [ ] #R1 **A chore.** — every week; last 2026-10-06.
"""


@pytest.fixture(scope="module")
def data() -> dict:
    return HM.todo_items(FIXTURE)


def test_items_their_states_and_their_sections(data):
    top = [i for i in data["items"] if i["indent"] == 0]
    assert [i["id"] for i in top] == ["1", "2", "3", "4", "R1"]
    assert [i["state"] for i in top] == ["done", "in progress", "open", "dropped", "open"]
    assert {i["section"] for i in top[:4]} == {"🛠 Tooling"}
    assert top[4]["section"] == "🔁 Recurring"
    assert data["next"] == {"free": "7", "recurring": "R2"}
    assert HM.todo_tally(top) == {"done": 1, "in progress": 1, "open": 2, "dropped": 1}


def test_the_convention_block_is_not_an_item(data):
    """`- \\`- [ ]\\`` is an example of an item, and the claim template under it is
    nobody's claim."""
    assert all(i["line"] > 10 for i in data["items"])
    assert all(i["who"] != "<user>" for i in data["items"])


def test_sub_items_belong_to_the_item_above_them(data):
    two = data["by_id"]["2"]
    assert [s["id"] for s in two["subs"]] == ["2a", "2b", "2c", ""]
    assert all(s["parent"] == "2" for s in two["subs"])
    assert data["by_id"]["3"]["subs"] == []


def test_a_claim_is_read_as_written_and_a_reclaim_supersedes_it(data):
    two = data["by_id"]["2"]
    assert (two["who"], two["session"]) == ("ada", "0123abcd")
    assert two["date"] == "2026-10-03"


def test_meridian_claims_and_numbered_sub_steps():
    """P-0006: meridian's `<who> (session <id>), <date>` is a claim, and `#5b2` is an id."""
    text = FIXTURE.replace("- [-] #4 **Not taken.**", """\
- [~] #5 **Claimed by meridian.** — ~ meridian x-5 (session 89abcdef), 2026-10-07
  - [x] #5b1 **A numbered step.** — done 2026-10-07, ada.
  - [~] #5b2 **The next one.** (needs #5b1)
    — ~ meridian x-5 (session 89abcdef), 2026-10-08; one more clause
- [-] #4 **Not taken.**""")
    data = HM.todo_items(text)
    by = data["by_id"]
    assert (by["5"]["who"], by["5"]["session"], by["5"]["date"]) == \
        ("meridian x-5", "89abcdef", "2026-10-07")
    assert [s["id"] for s in by["5"]["subs"]] == ["5b1", "5b2"]
    assert by["5b2"]["needs"] == ["5b1"] and by["5b2"]["session"] == "89abcdef"
    assert HM.todo_problems(data) == []


def test_titles_and_closing_dates(data):
    by = data["by_id"]
    assert by["1"]["title"] == "The first thing"
    assert by["1"]["date"] == "2026-10-01"
    assert by["4"]["date"] == "2026-10-05"
    assert by["R1"]["title"] == "A chore"


def test_section_prose_is_not_the_item_above_it(data):
    """The paragraph after #3 carries a date; #3 is open and must stay undated."""
    assert data["by_id"]["3"]["date"] == ""


def test_needs_and_what_actually_blocks(data):
    by = data["by_id"]
    assert by["2"]["needs"] == ["1"] and by["2"]["blocked_by"] == []
    assert by["2b"]["needs"] == ["2a", "2c"] and by["2b"]["blocked_by"] == ["2c"]
    # #9 is not in the file: dropped with the design it belonged to, so not unmet.
    assert by["3"]["needs"] == ["2", "9"] and by["3"]["blocked_by"] == ["2"]


def test_the_fixture_has_no_problems_and_a_broken_list_names_its_own(data):
    assert HM.todo_problems(data) == []
    broken = FIXTURE.replace("- [ ] #3 **Open", "- [ ] #2 **Open") \
                    .replace("Next free id: **#7**", "Next free id: **#4**") \
                    .replace("  — ~ ada, session 0123abcd (subagent), 2026-10-02; re-claimed 2026-10-03 (session 4567efgh).\n", "")
    problems = HM.todo_problems(HM.todo_items(broken))
    assert any("#2 is allocated twice" in p for p in problems)
    assert any("next free id is #4, but #4" in p for p in problems)
    assert any("#2 (line" in p and "no claim line" in p for p in problems)


def test_a_close_names_its_commit():
    """From CLOSE_COMMIT_SINCE on, `— done <date>` carries the sha main has (or `no commit`)."""
    text = ("## Items\n\n"
            "- [x] #1 **Old.** — done 2026-11-30: closed before the rule\n"
            "- [x] #2 **Landed.** — done 2026-12-03, 4c97b616: the work\n"
            "- [x] #3 **Nothing tracked.** — done 2026-12-04, no commit: a decision only\n"
            "- [x] #4 **Silent.** — done 2026-12-04: no sha\n"
            "- [x] #5 **Branch sha.** — done 2026-12-05, commits deadbeef0 and 4c97b616\n"
            "- [-] #6 **Dropped.** — dropped 2026-12-05\n")
    data = HM.todo_items(text)
    by = data["by_id"]
    assert [by[i]["commit"] for i in "123456"] == \
        ["", "4c97b616", "no commit", "", "deadbeef0", ""]
    problems = HM.close_commit_problems(data, on_main=lambda sha: sha == "4c97b616")
    assert len(problems) == 2
    assert "#4 (line" in problems[0] and "names no commit" in problems[0]
    assert "#5 (line" in problems[1] and "deadbeef0, which main does not have" in problems[1]
    # A clone without `main` cannot say; it does not guess.
    assert len(HM.close_commit_problems(data, on_main=lambda sha: None)) == 1


def test_last_closed_says_what_each_item_asked_and_did(capsys):
    """`Last closed` prints each item's title and its close note, not a bare id.

    A close note written before the title (`- [x] #3 — done …: … **bold** …`) has
    no title of its own: its first bold phrase belongs to the note, so the note
    stands alone rather than a fragment of it posing as the title.
    """
    text = ("Next free id: **#4**\n\n## Items\n\n"
            "- [x] #1 **Titled.** — done 2026-12-03, 4c97b616: what it did\n"
            "- [x] #2 **No note.** — done 2026-12-04, commits deadbeef0 and 4c97b616\n"
            "- [x] #3 — done 2026-12-05, no commit: the note first, then **a phrase** of it\n")
    data = HM.todo_items(text)
    by = data["by_id"]
    assert [by[i]["note"] for i in "123"] == \
        ["what it did", "", "the note first, then **a phrase** of it"]
    data["archived"] = {}
    HM.print_todo(data, agents={})
    out = capsys.readouterr().out
    last = out[out.index("Last closed"):].splitlines()
    rows = [line.strip() for line in last if line.strip()]
    assert rows[1:5] == ["[x] #3     2026-12-05  the note first, then **a phrase** of it",
                         "[x] #2     2026-12-04  No note",
                         "[x] #1     2026-12-03  Titled",
                         "→ what it did"]


def _beacon(top, name, **fields):
    d = top / ".meridian" / "agents"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(fields))


def test_meridian_agents_a_session_is_the_proof_a_beacon_adds_what_it_does(tmp_path):
    """A live `mer-<project>-<id>` session marks its item; the beacon gives state
    and task. A beacon with no session is a finished agent's leftover."""
    top = tmp_path / "proj"
    top.mkdir()
    _beacon(top, "proj-R8", state="working", task="recording the run", updated=1000.0)
    _beacon(top, "proj-205", state="working", task="left behind", updated=1000.0)
    sessions = {"mer-proj-R8": 900.0, "mer-proj-208": 950.0, "mer-other-3": 1.0,
                "mer-master": 1.0}
    agents = HM.meridian_agents(top, sessions=sessions, now=1010.0)
    assert agents == {"R8": {"state": "working", "task": "recording the run", "since": 900.0},
                      "208": {"state": "", "task": "", "since": 950.0}}


def test_meridian_agents_without_the_socket_a_fresh_beacon_counts(tmp_path):
    """No socket to read (a sandbox, another host): a beacon counts on its own
    only within meridian's 15-minute window, and never once it says done."""
    top = tmp_path / "proj"
    top.mkdir()
    _beacon(top, "proj-R3", state="working", task="fresh", updated=10_000.0, started=9_000.0)
    _beacon(top, "proj-R6", state="working", task="stale", updated=10_000.0 - 16 * 60)
    _beacon(top, "proj-R2", state="done", task="finished", updated=10_000.0)
    agents = HM.meridian_agents(top, sessions=None, now=10_000.0, read_socket=False)
    assert list(agents) == ["R3"] and agents["R3"]["since"] == 9_000.0


def test_meridian_agents_a_claim_kept_by_meridian_marks_its_item(tmp_path):
    """`meridian claim` / a dispatch writes `.meridian/claims/<id>.json` instead of
    a `[~]` in TODO.md (#236): an agent's claim marks its item while the agent's
    session lives, an interactive session's while its process does."""
    import os
    top = tmp_path / "proj"
    d = top / ".meridian" / "claims"
    d.mkdir(parents=True)
    rows = {"168e": {"agent": "proj-168"}, "9": {"agent": "proj-9"},
            "12": {"session": "abcdef12-x", "pid": os.getpid()},
            "13": {"session": "deadbeef-x", "pid": 2 ** 22 + 12345}}
    for item, rec in rows.items():
        (d / f"{item}.json").write_text(json.dumps({"item": item, "since": 5.0, **rec}))
    agents = HM.meridian_agents(top, sessions={"mer-proj-168": 1.0}, now=10.0)
    assert agents == {"168": {"state": "", "task": "", "since": 1.0},
                      "168e": {"state": "claimed", "task": "by proj-168", "since": 5.0},
                      "12": {"state": "claimed", "task": "by session abcdef12", "since": 5.0}}


def test_an_item_with_an_agent_on_it_says_so(capsys):
    """An OVERDUE chore meridian is already running is marked, and so is a parent
    whose sub-item has an agent."""
    text = ("Next free id: **#3**\nNext recurring id: **#R2**\n\n## Items\n\n"
            "- [ ] #1 **Parent.**\n"
            "  - [ ] #1a **Child.**\n"
            "- [ ] #2 **Idle.**\n"
            "- [ ] #R1 **A chore** — every week; last 2026-01-01\n")
    data = HM.todo_items(text)
    data["archived"] = {}
    HM.print_todo(data, agents={"R1": {"state": "working", "task": "doing the chore", "since": 0},
                                "1a": {"state": "", "task": "", "since": 0}})
    out = capsys.readouterr().out
    rows = {line[6:].split()[0]: line for line in out.splitlines() if line.startswith("  [")}
    assert "meridian has an agent on 2 of them" in out
    assert "OVERDUE" in rows["#R1"] and "▶ agent working: doing the chore" in rows["#R1"]
    assert "▶ agent on #1a" in rows["#1"]
    assert "▶" not in rows["#2"]


def test_waiting_fields_and_cadences_the_dispatcher_can_read():
    """A `(waiting: …)` field is one meridian can watch, one per item, and every
    open recurring chore carries one cadence; a late chore is OVERDUE."""
    text = ("## Items\n\n"
            "- [ ] #1 **Slurm.** (waiting: slurm 4711 4712_3)\n"
            "- [~] #2 **Remote file.** — ~ ada, session 0123abcd, 2026-12-14\n"
            "  (waiting: file host-1:/scratch/x/done/*.ok build/flag)\n"
            "- [ ] #3 **Item and user.** (waiting: #1, #2a)\n"
            "- [ ] #4 **Prose.** (waiting: the cluster)\n"
            "- [ ] #5 **Twice.** (waiting: user) and later (waiting: #1)\n"
            "- [x] #6 **Closed, so not checked.** (waiting: soon) — done 2026-12-01, no commit\n"
            "\n## Recurring\n\n"
            "- [ ] #R1 **Weekly.** — every week, by Monday 12:00 local; last 2026-12-01\n"
            "- [ ] #R2 **Six-hourly.** — every 6 hours, and after a land; last 2026-12-13\n"
            "- [ ] #R3 **No cadence.** Runs now and then.\n"
            "- [ ] #R4 **Two cadences.** — every day; last 2026-12-01\n"
            "  An old log line — every day; last 2026-11-01\n"
            "- [ ] #R5 **Never run.** — every month; last never\n"
            "- [-] #R6 **Suspended.** — every day; last 2020-01-01\n")
    data = HM.todo_items(text)
    by = data["by_id"]
    assert by["1"]["waiting"] == ["slurm 4711 4712_3"]
    assert by["2"]["waiting"] == ["file host-1:/scratch/x/done/*.ok build/flag"]
    problems = HM.waiting_problems(data)
    assert len(problems) == 4, problems
    assert "#4 (line" in problems[0] and "the cluster" in problems[0]
    assert "#5 (line" in problems[1] and "2 waiting fields" in problems[1]
    assert "#R3 (line" in problems[2] and "no `— every" in problems[2]
    assert "#R4 (line" in problems[3] and "2 cadences" in problems[3]
    today = HM._dt.date(2026, 12, 14)
    assert HM.days_overdue(by["R1"], today) == 6
    assert HM.days_overdue(by["R1"], HM._dt.date(2026, 12, 8)) is None  # due today: on time
    assert HM.days_overdue(by["R2"], today) is None       # an hour cadence is daily
    assert HM.days_overdue(by["R5"], today) is None       # never run: due, not late
    assert HM.days_overdue(by["R6"], today) is None       # suspended


def test_a_wait_on_its_own_sub_items_is_refused():
    """A parent's `(waiting: #…)` that names itself or its own sub-items held them
    too, since a lettered sub-item is dispatched only through its parent: #120
    waited on #120s, #120p, #120h and #120m, and nothing ran for four days."""
    text = ("## Items\n\n"
            "- [ ] #120 **Parent.** (waiting: #120s, #120p)\n"
            "  - [ ] #120s **Child.** (waiting: file done/x)\n"
            "  - [ ] #120p **Sibling.** (waiting: #120s)\n"
            "- [ ] #12 **Not its parent.** (waiting: #120s, #1200)\n"
            "- [ ] #132g **Lettered.** (waiting: #132g3)\n"
            "- [ ] #7 **Itself.** (waiting: #7)\n")
    problems = HM.waiting_problems(HM.todo_items(text))
    assert len(problems) == 3, problems
    assert "#120 (line" in problems[0] and "#120s, #120p" in problems[0]
    assert "#132g (line" in problems[1] and "#132g3" in problems[1]
    assert "#7 (line" in problems[2]
    assert HM.is_own_id("120s", "120") and HM.is_own_id("132g3", "132g")
    assert not HM.is_own_id("1200", "120") and not HM.is_own_id("132g34", "132g3")


# The real list lives in the private half (TODO.md is a link into
# verilax-private/); a clone without it has no list to check.
needs_real_list = pytest.mark.skipif(not HM.TODO.is_file(),
                                     reason="TODO.md is kept in the private half, absent here")


@needs_real_list
def test_the_real_list_keeps_its_own_rules():
    """Ids are never reused, the counter is above every id allocated, and the
    Goals section is still the map of the items."""
    real = HM.load_todo()
    assert real["goals"], "TODO.md has lost its Goals section"
    problems = [p for p in HM.todo_problems(real)
                if "allocated twice" in p or "next free id" in p or "no #id" in p
                or "Goals" in p or "commit" in p or "waiting" in p or "cadence" in p]
    assert problems == []
    # closed items live in the archive beside it (`todo-archive`); together they are the list
    assert len([i for i in [*real["items"], *real["archived"].values()] if i["indent"] == 0]) > 50


@needs_real_list
def test_print_todo_runs_over_the_real_list(capsys):
    HM.print_todo(HM.load_todo())
    out = capsys.readouterr().out
    assert out.startswith("Waiting on the user — ") and "TODO.md — " in out
    assert "Remaining — " in out and "Last closed" in out


# ---------------------------------------------------------------- the worktrees

ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / ".gitignore").write_text(".agents/worktrees/\nbuild/\n")
    (r / "a.txt").write_text("a\n")
    git(r, "add", ".")
    git(r, "commit", "-qm", "init")
    return r


def add(clone: Path, slug: str) -> Path:
    path = clone / ".agents" / "worktrees" / slug
    git(clone, "worktree", "add", "-q", "-b", f"wt/{slug}", str(path), "main")
    return path


def commit_in(tree: Path, name: str, subject: str = "") -> None:
    (tree / name).write_text(name + "\n")
    git(tree, "add", name)
    git(tree, "commit", "-qm", subject or name)


def stamp(tree: Path) -> None:
    gd = Path(git(tree, "rev-parse", "--path-format=absolute", "--git-dir"))
    (gd / "wt-verified").write_text(git(tree, "rev-parse", "HEAD^{tree}") + "\n")


IN_PROGRESS = {"id": "5", "state": "in progress"}
DONE = {"id": "5", "state": "done"}


def facts_of(clone: Path) -> dict[str, dict]:
    return {f["slug"] or ("MAIN" if f["main"] else str(f["path"])): f
            for f in HM.worktree_facts(clone)}


def test_empty_unlanded_landed_and_dirty(clone: Path) -> None:
    add(clone, "empty")
    commit_in(add(clone, "unlanded"), "b.txt")
    landed = add(clone, "landed")
    commit_in(landed, "c.txt")
    git(clone, "merge", "-q", "--ff-only", "wt/landed")
    dirty = add(clone, "dirty")
    (dirty / "a.txt").write_text("changed\n")
    (dirty / "new.txt").write_text("new\n")

    f = facts_of(clone)
    assert f["MAIN"]["main"] and f["MAIN"]["branch"] == "main"
    assert (f["empty"]["ahead"], f["empty"]["committed"]) == (0, False)
    assert (f["landed"]["ahead"], f["landed"]["committed"]) == (0, True)
    assert (f["unlanded"]["ahead"], f["unlanded"]["behind"]) == (1, 1)
    assert (f["dirty"]["dirty"], f["dirty"]["untracked"]) == (1, 1)

    verdict = {slug: HM.worktree_verdict(f[slug], None)[0] for slug in ("empty", "unlanded", "landed", "dirty")}
    assert verdict == {"empty": "empty", "unlanded": "unlanded", "landed": "landed", "dirty": "in progress"}
    assert "scripts/wt.sh rm empty" in HM.worktree_verdict(f["empty"], None)[1]
    assert "scripts/wt.sh rm landed" in HM.worktree_verdict(f["landed"], None)[1]
    assert "scripts/wt.sh land" in HM.worktree_verdict(f["unlanded"], None)[1]
    # The land queue is retired (TODO #156): there is no `queued` verdict left.
    assert "queued" not in HM.VERDICTS and "queued" not in HM.LIFECYCLE


def test_verified_is_the_stamp_of_this_very_tree(clone: Path) -> None:
    t = add(clone, "job")
    commit_in(t, "b.txt")
    assert facts_of(clone)["job"]["verified"] is False
    assert "not verified" in HM.worktree_verdict(facts_of(clone)["job"], None)[1]
    stamp(t)
    assert facts_of(clone)["job"]["verified"] is True
    assert "verified" in HM.worktree_verdict(facts_of(clone)["job"], None)[1]
    commit_in(t, "c.txt")                       # the stamp is the old tree's
    assert facts_of(clone)["job"]["verified"] is False


def test_a_todo_tree_whose_item_is_in_progress_is_claimed_not_landed(clone: Path) -> None:
    t = add(clone, "todo-5")
    commit_in(t, "b.txt", "TODO: claim #5")
    git(clone, "merge", "-q", "--ff-only", "wt/todo-5")        # land --keep
    f = facts_of(clone)["todo-5"]
    by_id = {"5": IN_PROGRESS}
    item, named = HM.item_for(f, by_id)
    assert item is IN_PROGRESS and named
    assert HM.worktree_verdict(f, item, named)[0] == "claimed"
    assert HM.worktree_verdict(f, DONE, True)[0] == "landed"
    # An open item's kept tree has landed only part of it: no rm advice.
    verdict, note = HM.worktree_verdict(f, {**IN_PROGRESS, "state": "open"}, True)
    assert verdict == "partly landed" and "wt.sh rm" not in note
    # Unlanded commits under an item marked done is a finding of its own.
    commit_in(t, "c.txt")
    f = facts_of(clone)["todo-5"]
    verdict, note = HM.worktree_verdict(f, DONE, True)
    assert verdict == "unlanded" and "marked done but this is not on main" in note


def test_a_commit_that_cites_an_item_does_not_make_the_tree_that_items(clone: Path) -> None:
    t = add(clone, "sidecar")
    commit_in(t, "b.txt", "something about #5 that is still open")
    git(clone, "merge", "-q", "--ff-only", "wt/sidecar")
    f = facts_of(clone)["sidecar"]
    item, named = HM.item_for(f, {"5": IN_PROGRESS})
    assert item is IN_PROGRESS and not named
    assert HM.worktree_verdict(f, item, named)[0] == "landed"


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="pid liveness is read from /proc")
def test_a_live_run_outranks_everything(clone: Path) -> None:
    t = add(clone, "running")
    (t / "a.txt").write_text("dirty too\n")
    build = t / "designs" / "x" / "build"
    build.mkdir(parents=True)
    # bash would exec a lone `sleep` away, and its cmdline with it; python keeps argv.
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "flow.sh"])
    try:
        (build / ".flow.pid").write_text(f"{proc.pid}\n")
        f = facts_of(clone)["running"]
        assert f["live"] == [f"designs/x/build/.flow.pid (pid {proc.pid})"]
        assert HM.worktree_verdict(f, None)[0] == "live run"
    finally:
        proc.kill()
        proc.wait()
    (build / ".flow.pid").write_text("999999999\n")      # no such process
    assert facts_of(clone)["running"]["live"] == []
    assert HM.worktree_verdict(facts_of(clone)["running"], None)[0] == "in progress"


def test_print_worktrees_runs_over_a_scratch_clone(clone: Path, capsys) -> None:
    add(clone, "empty")
    HM.print_worktrees(clone, {})
    out = capsys.readouterr().out
    assert "1 under .agents/worktrees" in out
    assert "empty" in out and "1 empty — 1 removable" in out


def test_rows_are_sorted_in_the_order_of_a_tasks_life(clone: Path, capsys) -> None:
    """Made, claimed, worked in, committed, landed: top to bottom, whatever the
    order the trees were created in or the order their verdicts are decided in."""
    landed = add(clone, "todo-9")
    commit_in(landed, "d.txt", "TODO: #9 closed")
    git(clone, "merge", "-q", "--ff-only", "wt/todo-9")
    commit_in(add(clone, "unlanded"), "b.txt")
    (add(clone, "dirty") / "a.txt").write_text("changed\n")
    claimed = add(clone, "todo-5")
    commit_in(claimed, "c.txt", "TODO: claim #5")
    git(clone, "merge", "-q", "--ff-only", "wt/todo-5")
    add(clone, "empty")
    HM.print_worktrees(clone, {"5": IN_PROGRESS, "9": {"id": "9", "state": "done"}})
    out = capsys.readouterr().out
    rows = [line.split()[0] for line in out.splitlines() if line.startswith(("empty", "todo-", "dirty", "unlanded"))]
    assert rows == ["empty", "todo-5", "dirty", "unlanded", "todo-9"]
    assert "1 empty · 1 claimed · 1 in progress · 1 unlanded · 1 landed" in out


GOALS = """\
## 🎯 Goals — what the items add up to

### G1 — A goal

- **Achieved:** the first thing (#1).
- **Still required:** the claimed one (#2), and one since closed (#4).

| design | achieved | still required |
| --- | --- | --- |
| `x` | #1 | #2b |

"""


def test_goals_cite_every_open_item_and_nothing_closed_as_required():
    data = HM.todo_items(FIXTURE.replace("## 🛠 Tooling", GOALS + "## 🛠 Tooling", 1))
    problems = HM.goals_problems(data)
    # #3 and #R1 are open and uncited; #4 is dropped yet still required.
    assert any(p.startswith("#3 ") and "no goal" in p for p in problems)
    assert any(p.startswith("#R1 ") and "no goal" in p for p in problems)
    assert any(p.startswith("#4 is dropped") for p in problems)
    assert not any(p.startswith(("#1 ", "#2 ", "#2b ")) for p in problems)
    assert len(problems) == 3


def test_no_goals_section_no_goal_problems(data):
    assert data["goals"] == [] and HM.goals_problems(data) == []


# ------------------------------------------------- the Goals held to the boards

G3_TABLE = """\
## 🎯 Goals — what the items add up to

### G3 — Every design through signoff

| design | achieved | still required |
| --- | --- | --- |
| `clean` | to GDS (#1); signed off, DRC-clean in its own cells (#2) | — |
| `dirty` | to GDS and closed (#1) | — |
| `honest` | to GDS (#1) | its DRC violations (#2) |
| `boardless` | NDF (#1) | — |
| the design with no name | to GDS (#1) | — |

"""

STAGES_TSV = "# stage\tverdict\tsecs\n" + "".join(
    f"{stage}\t{verdict}\t0\n" for stage, verdict in (
        ("deps", "ok"), ("pnr", "ok"), ("drift", "PARTIAL"), ("signoff", "PARTIAL"),
        ("power", "ok"), ("ir-em", "PARTIAL"), ("dft", "unserved")))


def board(root, design, stages=STAGES_TSV, drc_own="0", glsim="pass", unserved=(),
          closure="closes"):
    status = root / "designs" / design / "reports" / "status"
    (status / "logs").mkdir(parents=True)
    (status / "logs" / "stages.tsv").write_text(stages)
    (status / "RESULTS.tsv").write_text(
        "# candidate\nfigure\tvariant\tcorner\tvalue\n"
        f"drc_own\tbase\t-\t{drc_own}\ndrc_own\tclk200ps\t-\t7\nglsim\tbase\t-\t{glsim}\n"
        f"closure\tbase\tTT\t{closure}\n")
    (root / "designs" / design / "design.yaml").write_text(
        "flow:\n" + "".join(f"  {s}:\n    verdict: unserved\n    why: owed\n" for s in unserved)
        if unserved else "name: x\n")


def test_a_goal_row_that_claims_nothing_left_is_held_to_its_board(tmp_path):
    """W1-P5: G3 said "—" over a board with an `ir-em` FAIL, DRC violations and a
    power stage the design itself leaves unserved. The ceilings of this repository
    (signoff without LVS, ir-em without dynamic analysis, report-only drift, a stage
    unserved for every design) are not held against it; the design's own are."""
    board(tmp_path, "clean")
    board(tmp_path, "dirty", stages=STAGES_TSV.replace("ir-em\tPARTIAL", "ir-em\tFAIL")
          .replace("pnr\tok", "pnr\tPARTIAL") + "power2\tunserved\t0\n",
          drc_own="48", unserved=("power2",))
    board(tmp_path, "honest", drc_own="12")
    (tmp_path / "designs" / "boardless").mkdir(parents=True)
    data = HM.todo_items(FIXTURE.replace("## 🛠 Tooling", G3_TABLE + "## 🛠 Tooling", 1))
    data["boards"] = tmp_path
    problems, warnings = HM.goal_board_findings(data)
    assert len(problems) == 1 and "`dirty` row still requires nothing" in problems[0]
    for said in ("`pnr` PARTIAL", "`ir-em` FAIL", "`power2` unserved",
                 "48 KLayout DRC violations in its own cells"):
        assert said in problems[0]
    assert "drift" not in problems[0] and "`signoff` PARTIAL" not in problems[0] \
        and "dft" not in problems[0]
    # the check fails the list, through the reader `verify` runs
    assert problems[0] in HM.todo_problems(data) and "Goals" in problems[0]
    # an absent board is said, never passed; an over-claiming *achieved* cell is warned
    assert any("`boardless`" in w and "not checked" in w for w in warnings)
    assert any("`dirty`" in w and "\"closed\"" in w and "PARTIAL" in w for w in warnings)
    assert not any("`clean`" in w or "`honest`" in w for w in warnings)
    assert HM.goal_board_findings(data)[1] == [w for w in HM.todo_warnings(data) if "Goals" in w]


def test_every_form_of_closes_is_held_to_the_closure_verdict(tmp_path):
    """W2-P6: the check read only "closed", so "closes at 3.6 ns" over a floor
    nobody measured stood. Every form is held to the board's `pnr` and to its
    closure verdict; a denial claims nothing."""
    rows = {"a": "closes at 3.6 ns (#1)", "b": "closing the probe (#1)",
            "c": "close to GDS (#1)", "d": "to GDS and closed (#1)",
            "e": "routed, none closes (#1)", "f": "routed, not closed (#1)"}
    verdicts = {"a": "floor-unmeasured", "b": "inside-noise", "c": "violated",
                "d": "closes", "e": "violated", "f": "violated"}
    for name, verdict in verdicts.items():
        board(tmp_path, name, closure=verdict)
    table = ("## 🎯 Goals — what the items add up to\n\n### G3 — Every design through signoff\n\n"
             "| design | achieved | still required |\n| --- | --- | --- |\n"
             + "".join(f"| `{n}` | {said} | more (#2) |\n" for n, said in rows.items()) + "\n")
    data = HM.todo_items(FIXTURE.replace("## 🛠 Tooling", table + "## 🛠 Tooling", 1))
    data["boards"] = tmp_path
    warnings = HM.goal_board_findings(data)[1]
    for name, word in (("a", "closes"), ("b", "closing"), ("c", "close")):
        assert any(f"`{name}`" in w and f"\"{word}\"" in w and verdicts[name] in w
                   for w in warnings), name
    assert not any(f"`{n}`" in w for w in warnings for n in "def")


def test_the_signoff_bar_is_own_cells_and_the_netlist(tmp_path):
    board(tmp_path, "a")
    assert HM.signoff_bar(HM.read_board(tmp_path, "a")) == ""
    board(tmp_path, "b", glsim="disagrees")
    assert "gate-level sim is disagrees" in HM.signoff_bar(HM.read_board(tmp_path, "b"))
    board(tmp_path, "c", stages=STAGES_TSV.replace("signoff\tPARTIAL", "signoff\tFAIL"))
    assert HM.signoff_bar(HM.read_board(tmp_path, "c")) == "`signoff` is FAIL"
    # a slack inside the noise floor, or one nobody measured a floor for, is not
    # the closure the bar asks for (#228)
    for verdict in ("inside-noise", "floor-unmeasured"):
        board(tmp_path, f"e-{verdict}", closure=verdict)
        assert f"closure is {verdict}" in HM.signoff_bar(HM.read_board(tmp_path, f"e-{verdict}"))
        # ...and a "DRC-clean" claim does not rest on it
        assert HM.signoff_bar(HM.read_board(tmp_path, f"e-{verdict}"), closure=False) == ""
    status = tmp_path / "designs" / "d" / "reports" / "status" / "logs"
    status.mkdir(parents=True)
    (status / "stages.tsv").write_text(STAGES_TSV)
    assert "no own-cell DRC count" in HM.signoff_bar(HM.read_board(tmp_path, "d"))
    assert HM.read_board(tmp_path, "nowhere") is None


def test_a_scratch_list_is_held_to_no_board(data):
    assert data.get("boards") is None and HM.goal_board_findings(data) == ([], [])


# ---------------------------------------------------------------- the archive

ARCHIVE_FIXTURE = """\
# x — TODO

- `- [ ]` open; the convention's own example: `(needs #1, #2)` on the dependent item

Next free id: **#12**

## 🛠 Tooling

- [x] #1 **Closed and whole.** — done 2026-11-03, abc1234: by hand.
  Its prose line.
  - [x] #1a **Its closed step.** — done 2026-11-02, abc1234.

- [~] #2 **Open, with a closed step.** — ~ ada, session 0123abcd, 2026-12-01 (needs #1)
  - [x] #2a **A closed step.** — done 2026-12-02, abc1234.
    Its own line.
  - [ ] #2b **An open step.** (needs #2a, #3) (needs #1 and the cluster's #3)

- [x] #3 **Closed, but a step is open.** — done 2026-12-03, abc1234
  - [ ] #3a **Still open.**

- [-] #4 **Dropped, undated, last seen 2026-10-09.**

## 🌱 Designs

- [ ] #141 **The clean tree.**
  - [x] #141a **Closed, but inside the clean block.** — done 2026-11-01, abc1234 (needs #1)
"""


def test_archive_plan_moves_whole_closed_blocks_and_marks_needs_met():
    new, months, report = HM.archive_plan(ARCHIVE_FIXTURE, {})
    assert sorted(report["ids"]) == ["1", "1a", "2a", "4"]
    assert sorted(months) == ["2026-10", "2026-11", "2026-12"]
    left = HM.todo_items(new)["by_id"]
    assert set(left) == {"2", "2b", "3", "3a", "141", "141a"}
    # a need on an id that left is met; a plain list keeps its open half
    assert "(needed #1 — met)" in new
    assert "(needs #3) (needed #2a — met)" in new
    # prose with an open id is left for a person, and named
    assert "(needs #1 and the cluster's #3)" in new
    assert report["by_hand"] == ["(needs #1 and the cluster's #3)"]
    # the convention block is not an item, and the clean tree's block is not touched
    assert "`(needs #1, #2)` on the dependent item" in new
    assert "- [x] #141a **Closed, but inside the clean block.** — done 2026-11-01, abc1234 (needs #1)" in new
    assert "\n\n\n" not in new
    emptied, _, _ = HM.archive_plan("## A\n\n- [x] #1 **Gone.** — done 2026-12-01, no commit\n\n---\n\n"
                                    "---\n\n## B\n\n- [ ] #2 **Stays.**\n", {})
    assert emptied == "## A\n\n---\n\n## B\n\n- [ ] #2 **Stays.**\n"
    # a closed step leaves under its item's id, dedented to its own level
    (section, group, block), = months["2026-12"]
    assert group == "#2 Open, with a closed step" and block.startswith("- [x] #2a ")
    assert block.splitlines()[1] == "  Its own line."
    assert months["2026-10"][0][2].startswith("- [-] #4 ")


def test_archive_text_files_blocks_by_section_and_again_on_the_next_run():
    _, months, _ = HM.archive_plan(ARCHIVE_FIXTURE, {})
    text = HM.archive_text("", "2026-12", months["2026-12"])
    assert text.startswith("# TODO archive — 2026-12\n")
    assert f"## {HM.ARCHIVE_SUBS}\n\n### #2 Open, with a closed step\n\n- [x] #2a " in text
    again = HM.archive_text(text, "2026-12", [("🛠 Tooling", "", "- [x] #9 **Later.** — done 2026-12-20, abc1234"),
                                             ("", "#2 Open, with a closed step", "- [x] #2c **Also.**")])
    items = HM.todo_items(again)["by_id"]
    assert set(items) == {"2a", "2c", "9"}
    assert items["9"]["section"] == "🛠 Tooling"
    assert again.index("#2c") > again.index("#2a") and again.count("### #2 ") == 1


def test_the_archive_resolves_ids_and_keeps_them_allocated(tmp_path):
    new, months, _ = HM.archive_plan(ARCHIVE_FIXTURE, {})
    goals = ("## 🎯 Goals\n\n### G1 — A goal\n\n- **Achieved:** #1, #2a.\n"
             "- **Still required:** #2, #3a, #141 and #4, also #77.\n\n")
    todo = tmp_path / "TODO.md"
    todo.write_text(new.replace("## 🛠 Tooling", goals + "## 🛠 Tooling", 1)
                    + "\n## More\n\n- [ ] #1 **Allocated again.**\n")
    (tmp_path / "TODO-archive").mkdir()
    for month, gained in months.items():
        (tmp_path / "TODO-archive" / f"{month}.md").write_text(HM.archive_text("", month, gained))
    data = HM.load_todo(todo)
    assert set(data["archived"]) == {"1", "1a", "2a", "4"}
    problems = HM.todo_problems(data)
    assert any("#1 is allocated twice" in p and "archive's 2026-11.md" in p for p in problems)
    assert any(p.startswith("Goals (line") and "#77" in p for p in problems)
    assert any(p.startswith("#4 is dropped") for p in problems)
    assert not any("#2a" in p for p in problems)
    # a later run knows what the archive already holds: #1 is met there
    again, _, report = HM.archive_plan("## T\n\n- [ ] #5 **Late.** (needs #1)\n", data["archived"])
    assert "(needed #1 — met)" in again and report["items"] == 0


def test_an_open_item_over_the_cap_is_a_warning_not_a_problem():
    long_line = "x" * (HM.ITEM_COLUMNS * 30 - 2)      # with its indent, 30 rows
    text = ("## T\n\n- [ ] #1 **Long.**\n  " + long_line + "\n" + "  more\n" * 15
            + "- [x] #2 **Long, but closed.** — done 2026-12-01, no commit\n  " + long_line + "\n"
            + "- [ ] #3 **Short.**\n  - [ ] #3a **A step.**\n    " + "y" * 150 + "\n")
    data = HM.todo_items(text)
    by = data["by_id"]
    assert by["1"]["size"] == 1 + 30 + 15 and by["3"]["size"] == 4
    warnings = HM.todo_warnings(data)
    assert len(warnings) == 1 and warnings[0].startswith("#1 (line 3) is about 46 lines")
    assert HM.todo_problems(data) == []
