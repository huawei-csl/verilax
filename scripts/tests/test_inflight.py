"""`harness.py inflight`: work in flight, read from where it runs, named by its item.

What these pin down:

* **a live lock is a run, a dead one is not** — a `.flow.pid` whose process is
  gone (or is not flow.sh) is a leftover; on a cluster checkout, where the pid
  lives on a compute node, a lock counts only when written since the job began.
* **the run's own record is read as it goes**: the last `running` row of
  `meta.tsv` (append-and-last-wins), the verdicts in `run.tsv`, the running
  stage's log, and only the candidate ledger rows *this* run wrote.
* **the item comes from the launch tag first**, then an id in a name, and only
  then from TODO text — a `(waiting: …)` field naming the job before prose that
  mentions it; a date in a session name is never read as an id.
* **the goal is the one citing the item, or its parent.**
* **an unreachable host is a row, never a failure.**
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


IF = _load("inflight_under_test", "inflight.py")
HM = _load("harness_inflight", "harness.py")

TODO = """\
# x — TODO

## 🎯 Goals — what the items add up to

### G1 — The flow

- **Achieved:** a thing (#51).
- **Still required:** the run (#55).

### G4 — The tiles

- **Still required:** the hierarchy (#57).

## Items

- [~] #55 **Run the flagship.** — ~ someone, session 1234abcd, 2026-12-15
  Notes about job 7654321 in passing.
- [ ] #56 **Wait on the cluster.** (waiting: slurm 7654321)
- [ ] #57 **The hierarchy.**
  - [ ] #57b **Group on the big host.** tmux `grp-full` in `/scratch/u/grp-run`.
- [x] #51 **Old.** — done 2026-12-01, abc1234: x
"""


@pytest.fixture
def linker():
    items = HM.todo_items(TODO)["items"]
    return IF.Linker(TODO, items)


# ---------------------------------------------------------------- probes

def _board(top: Path, design: str, run: str, meta: list[tuple[str, str]], runs: list[str],
           ledger_run: str) -> None:
    build = top / "designs" / design / "build"
    rec = build / "flow-logs" / run
    rec.mkdir(parents=True)
    (rec / "meta.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in meta))
    (rec / "run.tsv").write_text("".join(f"{s}\t{v}\t1\n" for s, v in
                                         (r.split(":") for r in runs)))
    (rec / "pnr.log").write_text("step 1\n\x1b[32mrouting 40 %\x1b[0m\n\n")
    status = top / "designs" / design / "reports" / "status"
    status.mkdir(parents=True)
    head = "figure\tvariant\tcorner\tvalue\tunit\tcommit\tmeasured_at\tpatch\ttrace\trun\n"
    (status / "RESULTS.tsv").write_text(
        "# a comment\n" + head
        + f"clock_period\tbase\t-\t250\tps\tc\t-\t-\tok\t{ledger_run}\n"
        + f"setup_slack\tbase\tSS\t-0.033\tns\tc\t-\t-\tok\t{ledger_run}\n"
        + f"power_total\tbase\t-\t1\tmW\tc\t-\t-\tok\t{ledger_run}\n"
        + "clock_period\tbase\t-\t300\tps\tc\t-\t-\tok\tan_older_run\n")


def test_a_live_lock_is_a_run_and_its_record_is_read_as_it_goes(tmp_path):
    proc = subprocess.Popen(["sh", "-c", "sleep 30", "flow.sh"])
    try:
        _board(tmp_path, "fir", "status_fir_abc",
               [("name", "status_fir_abc"), ("invocation", "scripts/flow.sh --design fir"),
                ("item", "#55"), ("running", "synth"), ("running", ""), ("running", "pnr")],
               ["deps:ok", "synth:ok", "lec:PARTIAL"], "status_fir_abc")
        lock = tmp_path / "designs/fir/build/.flow.pid"
        lock.write_text(f"{proc.pid}\n")
        ledger = tmp_path / "designs/fir/reports/status/RESULTS.tsv"
        start = lock.stat().st_mtime
        os.utime(ledger, (start - 600, start - 600))      # an earlier run's, same name
        assert IF.probe_checkout(tmp_path)[0]["figures"] == []
        os.utime(ledger, (start + 5, start + 5))          # written by this run
        # a leftover lock: its process is gone
        (tmp_path / "designs/aes/build").mkdir(parents=True)
        (tmp_path / "designs/aes/build/.flow.pid").write_text("999999999\n")
        rows = IF.probe_checkout(tmp_path)
    finally:
        proc.kill()
    assert [r["design"] for r in rows] == ["fir"]
    r = rows[0]
    assert r["running"] == "pnr" and r["item"] == "#55"
    assert r["verdicts"] == {"ok": 2, "PARTIAL": 1}
    assert r["stage_last"] == "routing 40 %"
    # only this run's headline rows, and only headline figures
    assert [(f["figure"], f["value"]) for f in r["figures"]] == [("clock_period", "250"),
                                                                   ("setup_slack", "-0.033")]
    assert IF.flow_latest(r) == ("running pnr · 2 ok, 1 PARTIAL · 250 ps · setup SS -33 ps"
                                 " · routing 40 %")


def test_an_untagged_run_takes_its_item_from_the_agent_that_started_it(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("FLOW_ITEM", "MERIDIAN_AGENT_ID")}
    procs = [subprocess.Popen(["sh", "-c", "sleep 30", "flow.sh"], env=dict(env, **extra))
             for extra in ({"MERIDIAN_AGENT_ID": "proj-141f"},
                           {"MERIDIAN_AGENT_ID": "proj-141f", "FLOW_ITEM": "#9"}, {})]
    try:
        assert [IF.env_item(p.pid) for p in procs] == ["#141f", "#9", ""]
    finally:
        for p in procs:
            p.kill()


def test_a_lock_on_another_machine_counts_only_since_the_job_began(tmp_path):
    _board(tmp_path, "cva6", "r", [("name", "r")], [], "r")
    lock = tmp_path / "designs/cva6/build/.flow.pid"
    lock.write_text("12\n")
    t = lock.stat().st_mtime
    assert IF.probe_checkout(tmp_path) == []                         # pid 12 is not flow.sh here
    assert len(IF.probe_checkout(tmp_path, check_pid=False, since=t - 10)) == 1
    assert IF.probe_checkout(tmp_path, check_pid=False, since=t + 3600) == []


def test_squeue_and_tmux_rows_are_parsed():
    jobs = IF.parse_squeue("1234567|soc-synth-pnr|RUNNING|2:17:20|p1|/s/v-206|(null)|"
                           "2026-12-15T11:05:12\nnoise\n"
                           "7|x|PENDING|0:00|p|/s/v|item=#57b|N/A\n")
    assert [j["job"] for j in jobs] == ["1234567", "7"]
    assert jobs[0]["comment"] == "" and jobs[1]["comment"] == "item=#57b"
    panes = IF.parse_tmux("grp-full\t1765000000\t/scratch/u/grp-run\t42\n"
                          "grp-full\t1765000000\t/elsewhere\t43\nbad\tx\t/p\tnope\n")
    assert panes == [{"session": "grp-full", "started": 1765000000.0,
                      "path": "/scratch/u/grp-run", "pid": 42}]


def test_settings_files_are_read_as_the_shell_would(tmp_path, monkeypatch):
    f = tmp_path / "cluster.env"
    f.write_text('SLURM_HOST=${SLURM_HOST:-login-node}\nexport DIR="/storage/$USER/x"\n'
                 "LIT='$NOT'\nHOSTS=a b  # two\nREF=${DIR}/y\n")
    monkeypatch.delenv("SLURM_HOST", raising=False)
    monkeypatch.setenv("USER", "u")
    got = IF.read_env_file(f)
    assert got == {"SLURM_HOST": "login-node", "DIR": "/storage/u/x", "LIT": "$NOT",
                   "HOSTS": "a b", "REF": "/storage/u/x/y"}
    monkeypatch.setenv("SLURM_HOST", "other")
    assert IF.read_env_file(f)["SLURM_HOST"] == "other"


# ---------------------------------------------------------------- linking

def test_the_tag_wins_then_a_name_then_text(linker):
    assert linker.link("item=#57b", ["todo-55"], ["7654321"]) == ("57b", "tag")
    assert linker.link("", ["todo-55"], ["7654321"]) == ("55", "name")
    # the waiting field names job 7654321; #55 only mentions it in prose
    assert linker.link("", ["soc-synth"], ["7654321"]) == ("56", "text")
    assert linker.link("#404", ["nothing"], ["nowhere"]) == ("", "")


def test_a_date_or_a_serial_in_a_name_is_not_an_id(linker):
    assert linker.from_names(["verilax-xs-tied-1214", "mp-tile-d0005", "run-55x"]) == ""
    assert linker.from_names(["mpp57b-full"]) == "57b"


def test_a_session_is_found_by_its_name_or_its_directory(linker):
    assert linker.link("", ["grp-full"], ["grp-full", "/scratch/u/grp-run"]) == ("57b", "text")
    assert linker.link("", ["other"], ["other", "/scratch/u/grp-run"]) == ("57b", "text")


def test_the_goal_is_the_items_or_its_parents(linker):
    assert linker.goal("55") == "G1"
    assert linker.goal("57b") == "G4"
    assert linker.goal("56") == ""


# ---------------------------------------------------------------- rows

def test_rows_for_a_reader(linker):
    now = 1_800_000_000.0
    raw = [
        {"source": "cluster", "kind": "slurm", "job": "7654321", "name": "flow", "state": "RUNNING",
         "partition": "p", "workdir": "/s/v", "comment": "", "started": now - 7200,
         "last": "Report metrics", "flows": [{"kind": "flow", "design": "fir", "running": "pnr",
                                               "verdicts": {"ok": 5}, "item": "#55"}]},
        {"source": "bighost", "kind": "error", "error": "no answer in 30 s"},
        {"source": "bighost", "kind": "tmux", "session": "grp-full", "path": "/scratch/u/grp-run",
         "started": now - 60, "busy": False, "last": "done", "flows": []},
    ]
    rows = IF.rows_for_reader(raw, linker, {"57": {"state": "working", "task": "t", "since": 0}},
                              now=now)
    job, err, tmux, agent = rows
    assert (job["item"], job["how"], job["goal"], job["for"]) == ("55", "tag", "G1", "2 h 00")
    assert job["latest"] == "running pnr · 5 ok · Report metrics"
    assert not err["live"] and err["latest"] == "no answer in 30 s"
    assert tmux["what"] == "grp-full (idle)" and not tmux["live"] and tmux["how"] == "text"
    assert (agent["item"], agent["goal"]) == ("57", "G4")


def test_the_brief_block_prints_after_the_decisions(capsys):
    data = HM.todo_items(TODO)
    data["archived"] = {}
    rows = [{"where": "cluster 7654321", "what": "flow", "item": "56", "how": "text", "goal": "",
             "for": "1 h 00", "latest": "running pnr", "live": True}]
    HM.print_todo(data, agents={}, inflight=(rows, time.time()))
    out = capsys.readouterr().out
    assert out.index("Waiting on the user") < out.index("In flight — 1") < out.index("TODO.md —")
    assert "#56*" in out and "running pnr" in out


def test_the_cache_keeps_only_remote_rows(tmp_path):
    (tmp_path / ".git").mkdir()
    IF.write_cache(tmp_path, [{"source": "here", "kind": "flow"},
                              {"source": "cluster", "kind": "slurm"}])
    at, rows = IF.read_cache(tmp_path)
    assert at > 0 and rows == [{"source": "cluster", "kind": "slurm"}]
    assert IF.read_cache(tmp_path / "nowhere") == (0.0, [])


# ---------------------------------------------------------------- idle sessions, stale cache (#237)

def _session(home: Path, pid: int, cwd: Path, said: float, **extra) -> str:
    sid = f"{pid:08x}-0000-4000-8000-000000000000"
    (home / "sessions").mkdir(parents=True, exist_ok=True)
    rec = {"pid": pid, "cwd": str(cwd), "sessionId": sid, "status": "idle",
           "startedAt": (said - 3600) * 1000, "updatedAt": said * 1000, "name": f"s{pid}",
           "procStart": IF._proc_start(pid) or "1", **extra}
    (home / "sessions" / f"{pid}.json").write_text(json.dumps(rec))
    log = home / "projects" / __import__("re").sub(r"[^A-Za-z0-9]", "-", str(cwd))
    log.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(said))
    (log / f"{sid}.jsonl").write_text(
        json.dumps({"type": "user", "timestamp": stamp}) + "\n"
        + json.dumps({"type": "mode", "mode": "x"}) + "\n")   # bookkeeping, no timestamp
    return sid


def test_an_interactive_session_silent_for_a_day_is_listed(tmp_path):
    """W2-F13: 15 sessions alive 3–18 days with nothing running. Only a live pid
    (same start time), in this checkout, outside meridian, silent over a day."""
    main, home, now = tmp_path / "repo", tmp_path / "home", time.time()
    (main / ".agents" / "worktrees" / "wt-a").mkdir(parents=True)
    me = os.getpid()
    _session(home, me, main / ".agents" / "worktrees" / "wt-a", now - 3 * 86400)
    rows = IF.probe_sessions(main, home=home, now=now)
    assert [(r["pid"], r["status"]) for r in rows] == [(me, "idle")]
    assert now - rows[0]["said"] == pytest.approx(3 * 86400, abs=2)
    _session(home, me, main, now - 3600)                           # spoke an hour ago
    assert IF.probe_sessions(main, home=home, now=now) == []
    _session(home, me, main, now - 3 * 86400, tmux="mer-repo-7:@1.%1")  # meridian's own
    assert IF.probe_sessions(main, home=home, now=now) == []
    _session(home, me, main, now - 3 * 86400, procStart="12")     # its pid was reused
    assert IF.probe_sessions(main, home=home, now=now) == []
    _session(home, me, tmp_path / "elsewhere", now - 3 * 86400)   # another checkout
    assert IF.probe_sessions(main, home=home, now=now) == []
    assert IF.probe_sessions(main, home=tmp_path / "none", now=now) == []


def test_an_idle_session_reads_as_a_greyed_row():
    linker = IF.Linker(TODO, HM.todo_items(TODO)["items"])
    now = time.time()
    raw = [{"source": "here", "kind": "session", "pid": 42, "session": "abcd1234",
            "name": "verilax-57", "cwd": "/r/.agents/worktrees/todo-57", "status": "idle",
            "started": now - 5 * 86400, "said": now - 4 * 86400, "rss_kib": 2097152}]
    (row,) = IF.rows_for_reader(raw, linker, now=now)
    assert row["where"] == "here · session · wt todo-57" and not row["live"]
    assert row["item"] == "57" and row["latest"].startswith("idle 4 d 0 h · pid 42 · 2.0 GB")


def test_the_brief_says_when_its_cache_is_stale_and_counts_idle_sessions(capsys):
    now = time.time()
    HM.print_inflight_brief([], now - 15 * 3600, idle=[{"rss_kib": 1048576}] * 2, now=now)
    out = capsys.readouterr().out
    assert "STALE" in out and "2 interactive sessions here idle over 24 h (2.0 GB)" in out
    HM.print_inflight_brief([], now - 2 * 3600, now=now)
    out = capsys.readouterr().out
    assert "STALE" not in out and "2 h 00 ago" in out and "idle over" not in out
