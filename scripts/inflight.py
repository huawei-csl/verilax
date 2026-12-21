#!/usr/bin/env python3
"""Work in flight, wherever it runs — one row each, with the item it serves.

    scripts/harness.py inflight           # every source, the remote ones over ssh
    scripts/harness.py inflight --local   # this host only: flow runs and agents
    scripts/harness.py inflight --json    # the rows as data

Long work runs in four places, and each kept its own state: a flow run's pid
lock and board on this host, a SLURM job on the cluster, a tmux session on a
big-memory host, a meridian agent. This reads all four and prints one table —
where it runs, what it is, the TODO item it serves and that item's goal, how long
it has run, and its latest intermediate result:

* **flow runs and experiments** — a live `designs/*/build/.flow.pid` (or
  `.experiment.pid`) in the main checkout or a worktree under
  `.agents/worktrees/`: the stage running now, the verdicts so far, and the
  headline figures of the board's candidate `RESULTS.tsv` from this run.
* **cluster jobs** — `squeue` for `$USER` on `cluster.env`'s `SLURM_HOST`, each
  job's log's last line, and a flow run's board in the job's checkout.
* **tmux sessions** — on each host of `INFLIGHT_TMUX_HOSTS` (the environment,
  or `hdl/scripts/local.env`; space-separated ssh aliases, `local` for this
  host's default server): the pane's last line, whether anything still runs
  under it, and a flow run in the checkout it sits in.
* **meridian's agents** — what each says it is doing (`meridian report`).
* **idle interactive sessions** — an agent session open in this checkout or a
  worktree, outside meridian, that has said nothing for `INFLIGHT_IDLE_HOURS`
  (24): its pid, memory and how long it has been silent, for its owner to
  close. Listed greyed; `harness.py todo` counts them.

The remote probes are this file, piped to `python3 -` over ssh, so one reader
serves every host; each runs in parallel under a timeout and a host that does not
answer is a row that says so, never a failure. Their rows are cached in the git
directory (`inflight.json`) for `harness.py todo`'s short block, which never
uses ssh.

**Which item a row serves** is read in this order: the tag the work was launched
with (`FLOW_ITEM=#N` in a run's `meta.tsv` or its environment, which defaults to
the id in meridian's `MERIDIAN_AGENT_ID`, so a run or job an agent starts is
tagged without asking; `submit.sh --item N`, the job's comment; a tmux session
named `verilax-<id>-…`; a meridian agent's own id); an
item id in its name (job name, session name, checkout or worktree name); and
last, an item whose text names it (job id, session name, directory), an item
whose `(waiting: …)` field names it first. The last is marked `*`: inferred, not
tagged. The goal is the one whose lines in TODO.md's Goals cite the item, or its
parent.

Read-only: nothing here starts, stops or changes anything it finds. Beyond the
standard library it imports nothing, so that it runs as the remote probe.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SSH_TIMEOUT = 30          # seconds one remote probe may take, ssh included
CACHE_NAME = "inflight.json"
TAIL_BYTES = 16384        # how much of a log's end is read for its last line
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")
# An item id inside a name: `todo-120n`, `grp148e-full`, `verilax-206`, but not
# the date in `…-1214` nor the `0046` of `d0046`.
NAME_ID_RE = re.compile(r"(?<![0-9])(\d{2,3}(?:[a-z]\d?)?)(?![0-9a-z])")
TAG_RE = re.compile(r"#?(R?\d+(?:[a-z]\d*)?)\b")
# The figures a row shows from a run's candidate ledger, in this order.
HEADLINE = ("clock_period", "setup_slack", "closure", "area", "drc_router", "signoff")


# ---------------------------------------------------------------- probes
#
# Each returns a list of plain dicts (JSON-safe), so a remote host's rows travel
# back as `json.dumps` output and are read here exactly as local ones are.

def _read_tsv_meta(path: Path) -> dict[str, str]:
    """meta.tsv: key<TAB>value, append-and-last-wins."""
    out: dict[str, str] = {}
    try:
        for line in path.read_text(errors="replace").splitlines():
            key, sep, value = line.partition("\t")
            if sep:
                out[key] = value
    except OSError:
        pass
    return out


AGENT_ID_RE = re.compile(r"-(R?\d+[a-z0-9]*)$")


def env_item(pid: int) -> str:
    """The item a live process was started for: its FLOW_ITEM, else the id in
    meridian's MERIDIAN_AGENT_ID (`<project>-<id>`), which the agent's children
    inherit. Readable only for one's own processes; `` otherwise."""
    try:
        env = dict(kv.split(b"=", 1) for kv in
                   (Path("/proc") / str(pid) / "environ").read_bytes().split(b"\0") if b"=" in kv)
    except (OSError, ValueError):
        return ""
    if env.get(b"FLOW_ITEM"):
        return env[b"FLOW_ITEM"].decode(errors="replace")
    m = AGENT_ID_RE.search(env.get(b"MERIDIAN_AGENT_ID", b"").decode(errors="replace"))
    return f"#{m.group(1)}" if m else ""


def _pid_alive(pid: int, needles: tuple[bytes, ...]) -> bool:
    try:
        cmdline = (Path("/proc") / str(pid) / "cmdline").read_bytes()
    except OSError:
        return False
    return any(n in cmdline for n in needles)


def _last_line(text: str) -> str:
    for line in reversed(ANSI_RE.sub("", text).splitlines()):
        if line.strip():
            return " ".join(line.split())
    return ""


def _tail(path: str) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            return _last_line(f.read().decode(errors="replace"))
    except OSError:
        return ""


def _headline(ledger: Path, run: str) -> list[dict]:
    """The candidate ledger's headline rows this run wrote."""
    try:
        lines = ledger.read_text(errors="replace").splitlines()
    except OSError:
        return []
    head: list[str] = []
    rows = []
    for line in lines:
        if line.startswith("#") or not line.strip():
            continue
        cells = line.split("\t")
        if not head:
            head = cells
            continue
        row = dict(zip(head, cells))
        if row.get("run") == run and row.get("figure") in HEADLINE:
            rows.append({k: row.get(k, "") for k in ("figure", "variant", "corner", "value", "unit")})
    return rows


def probe_checkout(top: Path, check_pid: bool = True, since: float = 0.0) -> list[dict]:
    """Live flow runs and experiments in one checkout.

    `check_pid` is off where the pid lives on another machine (a cluster job's
    compute node): a lock written since `since` then counts as live.
    """
    rows = []
    for pattern, kind, needles in (("designs/*/build*/.flow.pid", "flow", (b"flow.sh",)),
                                   ("designs/*/build*/.experiment.pid", "experiment",
                                    (b"experiment.py",))):
        for lock in sorted(top.glob(pattern)):
            try:
                pid = int(lock.read_text().strip())
                started = lock.stat().st_mtime
            except (OSError, ValueError):
                continue
            if check_pid and not _pid_alive(pid, needles):
                continue
            if not check_pid and started < since - 60:
                continue
            design = lock.parent.parent.name
            row = {"kind": kind, "design": design, "pid": pid, "started": started,
                   "checkout": str(top)}
            if kind == "flow":
                row.update(_flow_progress(top / "designs" / design / "reports" / "status",
                                          lock.parent, started))
            if not row.get("item") and check_pid:
                row["item"] = env_item(pid)
            rows.append(row)
    return rows


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def _flow_progress(status: Path, build: Path, started: float = 0.0) -> dict:
    """The newest run's record: what runs now, what it has said, what it has measured.

    A run writes its record under the build root (`flow-logs/<run>/`) and files a
    copy with the board (`logs/runs/<run>/`); whichever was written last is read.
    A run at the commit of an earlier one has its name, so the candidate ledger is
    read only once it has been written since this run began.
    """
    metas = sorted([*build.glob("flow-logs/*/meta.tsv"), *status.glob("logs/runs/*/meta.tsv")],
                   key=_mtime)
    if not metas:
        return {}
    meta = _read_tsv_meta(metas[-1])
    counts: dict[str, int] = {}
    try:
        for line in (metas[-1].parent / "run.tsv").read_text(errors="replace").splitlines():
            cells = line.split("\t")
            if len(cells) > 1 and not line.startswith("#"):
                counts[cells[1]] = counts.get(cells[1], 0) + 1
    except OSError:
        pass
    run = meta.get("name", metas[-1].parent.name)
    running = meta.get("running", "")
    stage_log = metas[-1].parent / f"{running}.log"
    return {"run": run, "running": running, "item": meta.get("item", ""),
            "stage_last": _tail(str(stage_log)) if running else "",
            "invocation": meta.get("invocation", ""), "commit": meta.get("commit", ""),
            "host": meta.get("host", ""), "verdicts": counts,
            "figures": (_headline(status / "RESULTS.tsv", run)
                        if _mtime(status / "RESULTS.tsv") >= started else [])}


def checkout_of(path: str) -> Path | None:
    """The verilax checkout a directory sits in, if any: walk up to `scripts/flow.sh`."""
    p = Path(path)
    for d in (p, *p.parents):
        if (d / "scripts" / "flow.sh").is_file() and (d / "designs").is_dir():
            return d
    return None


def probe_local_checkouts(main: Path) -> list[dict]:
    """The main checkout and every worktree under it."""
    rows = probe_checkout(main)
    wt = main / ".agents" / "worktrees"
    for top in sorted(wt.iterdir()) if wt.is_dir() else []:
        for row in probe_checkout(top):
            row["worktree"] = top.name
            rows.append(row)
    return rows


# ---------------------------------------------------------------- idle sessions
#
# An interactive agent session left open holds memory (about 0.2 GB each) and,
# while it lives, its claims; W2 found 15 alive 3–18 days with nothing running.
# The agent CLI keeps one small file per live process under `<home>/sessions/`
# (`<pid>.json`: `cwd`, `sessionId`, `startedAt`, `status`, a `tmux` pane for a
# session started in one) and its transcript under `<home>/projects/<cwd with
# every non-alphanumeric as '-'>/<sessionId>.jsonl`. `<home>` is `$AGENT_HOME`,
# else `~/.agents` (as `chat_sync.py`). Meridian's own sessions (a tmux session
# named `mer-…`) are its to reap and are left out.

IDLE_HOURS = float(os.environ.get("INFLIGHT_IDLE_HOURS", "24"))


def agent_home() -> Path:
    return Path(os.environ.get("AGENT_HOME") or Path.home() / ".agents").expanduser()


def _proc_start(pid: int) -> str:
    """Field 22 of /proc/<pid>/stat (start time in clock ticks), "" when gone."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return ""


def _rss_kib(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return 0


def last_said(transcript: Path, chunk: int = 1 << 18) -> float:
    """Epoch of a transcript's newest `user` or `assistant` record, 0 when none.

    Read from the end: an idle process keeps appending bookkeeping records
    without a timestamp, so neither the mtime nor the last line says when the
    session last did anything.
    """
    try:
        size = transcript.stat().st_size
        with open(transcript, "rb") as fh:
            end = size
            while end > 0:
                start = max(0, end - chunk)
                fh.seek(start)
                lines = fh.read(end - start).splitlines()
                for line in reversed(lines[1:] if start else lines):
                    if b'"timestamp"' not in line or not (b'"type":"user"' in line
                                                          or b'"type":"assistant"' in line):
                        continue
                    try:
                        rec = json.loads(line)
                        stamp = rec["timestamp"].replace("Z", "+00:00")
                        from datetime import datetime
                        return datetime.fromisoformat(stamp).timestamp()
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
                end = start
    except OSError:
        pass
    return 0.0


def probe_sessions(main: Path, home: Path | None = None, now: float | None = None,
                   idle_hours: float = IDLE_HOURS) -> list[dict]:
    """Interactive agent sessions alive in this checkout or its worktrees and silent
    for over `idle_hours`: one `session` row each, never stopped here."""
    home = home or agent_home()
    now = time.time() if now is None else now
    root = str(main.resolve())
    rows = []
    for f in sorted((home / "sessions").glob("*.json")) if (home / "sessions").is_dir() else []:
        try:
            s = json.loads(f.read_text())
            pid = int(s.get("pid") or f.stem)
        except (OSError, ValueError, TypeError):
            continue
        cwd = str(s.get("cwd") or "")
        if not (cwd == root or cwd.startswith(root + os.sep)):
            continue
        if str(s.get("tmux") or "").startswith("mer-"):
            continue
        started = _proc_start(pid)
        if not started or (s.get("procStart") and str(s["procStart"]) != started):
            continue                                  # gone, or its pid reused
        sid = str(s.get("sessionId") or "")
        said = last_said(home / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd) / f"{sid}.jsonl")
        said = said or float(s.get("updatedAt") or 0) / 1000
        if not said or now - said < idle_hours * 3600:
            continue
        rows.append({"kind": "session", "pid": pid, "session": sid[:8],
                     "name": str(s.get("name") or ""), "cwd": cwd,
                     "status": str(s.get("status") or ""),
                     "started": float(s.get("startedAt") or 0) / 1000, "said": said,
                     "rss_kib": _rss_kib(pid)})
    return rows


def parse_squeue(text: str) -> list[dict]:
    """`squeue -h -o '%i|%j|%T|%M|%P|%Z|%k|%S'` rows."""
    jobs = []
    for line in text.splitlines():
        cells = line.split("|")
        if len(cells) < 8:
            continue
        job, name, state, used, part, workdir, comment, start = cells[:8]
        jobs.append({"job": job, "name": name, "state": state, "used": used,
                     "partition": part, "workdir": workdir,
                     "comment": "" if comment == "(null)" else comment, "start": start})
    return jobs


def _slurm_time(stamp: str) -> float:
    try:
        return time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def probe_slurm() -> list[dict]:
    """The user's SLURM jobs, run on the login node."""
    r = subprocess.run(["squeue", "-u", os.environ.get("USER", ""), "-h", "-o",
                        "%i|%j|%T|%M|%P|%Z|%k|%S"],
                       capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        return [{"kind": "error", "error": "squeue: " + _last_line(r.stderr or r.stdout)}]
    rows = []
    for job in parse_squeue(r.stdout):
        job["kind"] = "slurm"
        job["started"] = _slurm_time(job["start"]) if job["state"] == "RUNNING" else 0.0
        info = subprocess.run(["scontrol", "show", "job", "-o", job["job"]],
                              capture_output=True, text=True, timeout=10).stdout
        out = re.search(r"\bStdOut=(\S+)", info)
        job["log"] = out.group(1) if out else ""
        job["last"] = _tail(job["log"]) if job["log"] and job["state"] == "RUNNING" else ""
        top = checkout_of(job["workdir"])
        job["flows"] = (probe_checkout(top, check_pid=False, since=job["started"])
                        if top and job["started"] else [])
        rows.append(job)
    return rows


def parse_tmux(text: str) -> list[dict]:
    """`tmux list-panes -a -F` rows: session, created, pane path, pane pid (first pane each)."""
    seen: dict[str, dict] = {}
    for line in text.splitlines():
        cells = line.split("\t")
        if len(cells) < 4 or cells[0] in seen:
            continue
        name, created, path, pid = cells[:4]
        try:
            seen[name] = {"session": name, "started": float(created), "path": path,
                          "pid": int(pid)}
        except ValueError:
            continue
    return list(seen.values())


def _children(pid: int) -> list[int]:
    out: list[int] = []
    try:
        for task in (Path("/proc") / str(pid) / "task").iterdir():
            out += [int(c) for c in (task / "children").read_text().split()]
    except (OSError, ValueError):
        pass
    return out


def _comm(pid: int) -> str:
    try:
        return (Path("/proc") / str(pid) / "comm").read_text().strip()
    except OSError:
        return ""


def _leaf(pid: int) -> str:
    """The command at the bottom of what runs under `pid` (`openroad`, `make`), or ``."""
    kids, name = _children(pid), ""
    depth = 0
    while kids and depth < 12:
        busy = [k for k in kids if _children(k)]
        quiet = [k for k in kids if _comm(k) not in ("tee", "tail", "cat")]
        pid, depth = max(busy or quiet or kids), depth + 1
        try:
            argv = (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")
            name = os.path.basename(argv[0].decode(errors="replace"))
            if name in ("bash", "sh", "python3", "python") and len(argv) > 1 and argv[1]:
                name += " " + os.path.basename(argv[1].decode(errors="replace"))
        except OSError:
            break
        kids = [k for k in _children(pid)]
    return name


def probe_tmux(socket: str = "") -> list[dict]:
    """Every session on one tmux server: its pane's last line, and a flow run under it."""
    base = ["tmux"] + (["-L", socket] if socket else [])
    try:
        r = subprocess.run(base + ["list-panes", "-a", "-F",
                                   "#{session_name}\t#{session_created}\t"
                                   "#{pane_current_path}\t#{pane_pid}"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [{"kind": "error", "error": f"tmux: {e}"}]
    if r.returncode != 0:
        return []                                   # no server: nothing runs
    rows = []
    for s in parse_tmux(r.stdout):
        s["kind"] = "tmux"
        s["busy"] = bool(_children(s["pid"]))
        s["runs"] = _leaf(s["pid"]) if s["busy"] else ""
        pane = subprocess.run(base + ["capture-pane", "-p", "-t", s["session"]],
                              capture_output=True, text=True, timeout=10).stdout
        s["last"] = _last_line(pane)
        top = checkout_of(s["path"])
        s["flows"] = probe_checkout(top) if top else []
        rows.append(s)
    return rows


def _probe_main(argv: list[str]) -> int:
    """`--probe slurm|tmux|checkout <dir>`: the remote side, rows as JSON on stdout."""
    what = argv[0] if argv else ""
    if what == "slurm":
        rows = probe_slurm()
    elif what == "tmux":
        rows = probe_tmux()
    elif what == "checkout" and len(argv) > 1:
        rows = probe_checkout(Path(argv[1]))
    else:
        print(f"inflight: unknown probe {what!r}", file=sys.stderr)
        return 2
    json.dump(rows, sys.stdout)
    return 0


# ---------------------------------------------------------------- remote

def remote(host: str, probe: list[str], timeout: int = SSH_TIMEOUT) -> list[dict]:
    """This file, run on `host` as `python3 - --probe …`; an unreachable host is one error row."""
    source = Path(__file__).read_text()
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host,
                            "python3", "-", "--probe", *probe],
                           input=source, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [{"kind": "error", "error": f"no answer in {timeout} s" if isinstance(
            e, subprocess.TimeoutExpired) else str(e)}]
    if r.returncode != 0:
        return [{"kind": "error", "error": _last_line(r.stderr) or f"exit {r.returncode}"}]
    try:
        return json.loads(r.stdout)
    except ValueError:
        return [{"kind": "error", "error": "unreadable answer: " + _last_line(r.stdout)}]


def read_env_file(path: Path) -> dict[str, str]:
    """`KEY=value` lines of a shell settings file (`export` and quotes allowed), with
    `$VAR`, `${VAR}` and `${VAR:-default}` expanded from the environment, then the
    file's earlier lines."""
    out: dict[str, str] = {}

    def expand(value: str) -> str:
        def one(m: re.Match) -> str:
            name = m.group(1) or m.group(3)
            got = os.environ.get(name, out.get(name, ""))
            return got if got or m.group(2) is None else m.group(2)
        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}|\$(\w+)", one, value)

    try:
        text = path.read_text()
    except OSError:
        return out
    for line in text.splitlines():
        m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if m:
            value = m.group(2).strip()
            if value[:1] in "'\"" and value[-1:] == value[:1]:
                value = value[1:-1]
                if m.group(2).strip()[:1] == "'":
                    out[m.group(1)] = value
                    continue
            else:
                value = value.split(" #", 1)[0].strip()
            out[m.group(1)] = expand(value)
    return out


def settings(main: Path) -> dict[str, str]:
    """Where to look: the cluster host and the tmux hosts. The environment wins."""
    cluster = read_env_file(main / "scripts" / "slurm" / "cluster.env")
    local = read_env_file(main / "hdl" / "scripts" / "local.env")
    return {"slurm_host": os.environ.get("SLURM_HOST", cluster.get("SLURM_HOST", "")),
            "tmux_hosts": os.environ.get("INFLIGHT_TMUX_HOSTS",
                                         local.get("INFLIGHT_TMUX_HOSTS", ""))}


def collect(main: Path, local_only: bool = False) -> list[dict]:
    """Every source's rows, each with `source` (`here`, `cluster`, a tmux host)."""
    conf = settings(main)
    jobs: list[tuple[str, object]] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs.append(("here", pool.submit(probe_local_checkouts, main)))
        jobs.append(("here", pool.submit(probe_sessions, main)))
        if not local_only:
            if conf["slurm_host"]:
                jobs.append(("cluster", pool.submit(remote, conf["slurm_host"], ["slurm"])))
            for host in conf["tmux_hosts"].split():
                fut = (pool.submit(probe_tmux) if host == "local"
                       else pool.submit(remote, host, ["tmux"]))
                jobs.append((host, fut))
        rows = []
        for source, fut in jobs:
            for row in fut.result():                  # type: ignore[attr-defined]
                row["source"] = source
                rows.append(row)
    return rows


# ---------------------------------------------------------------- linking

def goal_map(text: str) -> dict[str, str]:
    """item id -> the goal (`G3`) whose lines in TODO.md's Goals section cite it."""
    out: dict[str, str] = {}
    inside, goal = False, ""
    for line in text.splitlines():
        if line.startswith("## "):
            inside = bool(re.match(r"##\s*\W*\s*Goals\b", line))
            goal = ""
            continue
        if not inside:
            continue
        m = re.match(r"###\s+(G\d+)\b", line)
        if m:
            goal = m.group(1)
            continue
        if goal:
            for ref in re.findall(r"#(R?\d+(?:[a-z]\d*)?)\b", line):
                out.setdefault(ref, goal)
    return out


def item_texts(text: str, items: list[dict]) -> dict[str, str]:
    """Each item's own text: its lines, up to its first sub-item."""
    lines = text.splitlines()
    out = {}
    for item in items:
        if not item.get("id"):
            continue
        end = item["end"]
        if item.get("subs"):
            end = min(end, min(s["line"] for s in item["subs"]) - 1)
        out[item["id"]] = "\n".join(lines[item["line"] - 1:end])
    return out


class Linker:
    """Which TODO item a row serves, and that item's goal."""

    def __init__(self, text: str, items: list[dict]):
        self.by_id = {i["id"]: i for i in items if i.get("id")}
        self.goals = goal_map(text)
        self.texts = item_texts(text, items)

    def goal(self, item: str) -> str:
        if item in self.goals:
            return self.goals[item]
        parent = self.by_id.get(item, {}).get("parent", "")
        return self.goals.get(parent, "") if parent else ""

    def from_tag(self, tag: str) -> str:
        m = TAG_RE.search(tag or "")
        return m.group(1) if m and m.group(1) in self.by_id else ""

    def from_names(self, names: list[str]) -> str:
        for name in names:
            for token in NAME_ID_RE.findall(name or ""):
                if token in self.by_id:
                    return token
        return ""

    def from_text(self, needles: list[str]) -> str:
        """The item whose text names one of `needles`; waiting fields and open items first."""
        best: tuple | None = None
        for item, body in self.texts.items():
            state = self.by_id[item].get("state", "")
            waiting = " ".join(self.by_id[item].get("waiting") or [])
            for needle in needles:
                if not needle or len(needle) < 5:
                    continue
                pat = re.compile(r"(?<![\w/.-])" + re.escape(needle) + r"(?![\w-])")
                if not pat.search(body):
                    continue
                rank = (0 if pat.search(waiting) else 1,
                        0 if state in ("in progress", "open") else 1,
                        len(body))
                if best is None or rank < best[0]:
                    best = (rank, item)
        return best[1] if best else ""

    def link(self, tag: str, names: list[str], needles: list[str]) -> tuple[str, str]:
        """(item id, how): how is `tag`, `name`, `text` or ``."""
        for how, found in (("tag", self.from_tag(tag)), ("name", self.from_names(names)),
                           ("text", self.from_text(needles))):
            if found:
                return found, how
        return "", ""


# ---------------------------------------------------------------- rows to read

def _age(seconds: float) -> str:
    if seconds <= 0:
        return "—"
    m = int(seconds // 60)
    if m < 60:
        return f"{m} min"
    h, m = divmod(m, 60)
    if h < 48:
        return f"{h} h {m:02d}"
    d, h = divmod(h, 24)
    return f"{d} d {h} h"


def _figure(row: dict) -> str:
    fig, value, unit, corner = row["figure"], row["value"], row["unit"], row.get("corner", "")
    corner = f" {corner}" if corner and corner != "-" else ""
    if unit == "ns":
        try:
            return f"{fig.split('_')[0]}{corner} {float(value) * 1000:+.0f} ps"
        except ValueError:
            pass
    if fig == "clock_period":
        return f"{value} {unit}"
    if unit in ("verdict", "") or fig == "closure":
        return f"{fig} {value}"
    return f"{fig} {value} {unit}".replace("area ", "").replace(" um2", " µm²")


def flow_latest(flow: dict) -> str:
    """`running pnr · 19 ok, 3 PARTIAL · 250 ps · setup SS -33 ps`."""
    parts = []
    if flow.get("running"):
        parts.append(f"running {flow['running']}")
    v = flow.get("verdicts") or {}
    said = [f"{v[k]} {k}" for k in ("ok", "FAIL", "PARTIAL", "MISSING", "KILLED") if v.get(k)]
    if said:
        parts.append(", ".join(said))
    parts += [_figure(f) for f in flow.get("figures") or []]
    if flow.get("stage_last"):
        parts.append(flow["stage_last"])
    return " · ".join(parts) or "no record yet"


def rows_for_reader(raw: list[dict], linker: Linker, agents: dict[str, dict] | None = None,
                    now: float | None = None) -> list[dict]:
    """Every probe row, and every agent, as `{where, what, item, how, goal, for, latest}`."""
    now = time.time() if now is None else now
    out = []

    def add(where: str, what: str, item_how: tuple[str, str], started: float, latest: str,
            live: bool = True) -> None:
        item, how = item_how
        out.append({"where": where, "what": what, "item": item, "how": how,
                    "goal": linker.goal(item) if item else "",
                    "for": _age(now - started) if started else "—", "latest": latest,
                    "live": live})

    def flow_row(where: str, f: dict, extra_names: list[str]) -> None:
        names = [f.get("worktree", ""), Path(f.get("checkout", "")).name, *extra_names]
        what = f"{f['kind']} {f['design']}" + (f" ({f['invocation'].split(' ', 1)[-1]})"
                                               if f.get("invocation") else "")
        add(where, what, linker.link(f.get("item", ""), names, extra_names),
            f.get("started", 0.0), flow_latest(f) if f["kind"] == "flow" else f"pid {f['pid']}")

    for r in raw:
        src, kind = r.get("source", ""), r.get("kind", "")
        if kind == "error":
            add(src, "(unreachable)", ("", ""), 0.0, r.get("error", ""), live=False)
        elif kind in ("flow", "experiment"):
            where = "here" + (f" · wt {r['worktree']}" if r.get("worktree") else "")
            flow_row(where, r, [])
        elif kind == "slurm":
            names = [r["name"], Path(r["workdir"]).name]
            tag = r["comment"] if r["comment"].startswith("item=") else ""
            item_how = linker.link(tag, names, [r["job"], r["name"], r["workdir"]])
            latest = r.get("last", "") if r["state"] == "RUNNING" else r["state"].lower()
            flows = r.get("flows") or []
            if flows:
                latest = flow_latest(flows[0])
                if r.get("last") and not flows[0].get("stage_last"):
                    latest += " · " + r["last"]
                if not tag and linker.from_tag(flows[0].get("item", "")):
                    item_how = (linker.from_tag(flows[0]["item"]), "tag")
            add(f"cluster {r['job']}", f"{r['name']} ({r['partition']})", item_how,
                r.get("started", 0.0), latest, live=r["state"] == "RUNNING")
        elif kind == "tmux":
            item_how = linker.link("", [r["session"], Path(r["path"]).name],
                                   [r["session"], r["path"]])
            latest = (f"{r['runs']}: " if r.get("runs") else "") + r.get("last", "")
            for f in r.get("flows") or []:
                latest = flow_latest(f)
                if linker.from_tag(f.get("item", "")):
                    item_how = (linker.from_tag(f["item"]), "tag")
            add(f"{src} tmux", r["session"] + ("" if r.get("busy") else " (idle)"), item_how,
                r.get("started", 0.0), latest, live=bool(r.get("busy")))
        elif kind == "session":
            where = "here · session" + (f" · wt {Path(r['cwd']).name}"
                                        if "/.agents/worktrees/" in r["cwd"] else "")
            rss = f" · {r['rss_kib'] / 1048576:.1f} GB" if r.get("rss_kib") else ""
            add(where, f"{r['name'] or r['session']} ({r['status'] or '?'})",
                linker.link("", [r["name"], Path(r["cwd"]).name], []), r.get("started", 0.0),
                f"idle {_age(now - r['said'])} · pid {r['pid']}{rss} · session {r['session']}",
                live=False)
    for item, a in sorted((agents or {}).items()):
        add("here · agent", f"agent {a.get('state') or 'working'}",
            (item, "tag") if item in linker.by_id else ("", ""), a.get("since", 0.0),
            a.get("task", ""))
    return out


def print_rows(rows: list[dict], width: int = 150, color: bool = False) -> None:
    """The table; inferred links marked `*`, idle and unreachable rows greyed."""
    grey, reset = ("\x1b[90m", "\x1b[0m") if color else ("", "")
    head = ("where", "what", "item · goal", "for", "latest")
    cells = []
    for r in rows:
        item = (f"#{r['item']}" + ("*" if r["how"] == "text" else "")
                + (f" · {r['goal']}" if r["goal"] else "")) if r["item"] else "?"
        cells.append((r["where"], _clip(r["what"], 46), item, r["for"], r["latest"]))
    w = [max(len(str(row[i])) for row in [head, *cells]) for i in range(4)]
    room = max(30, width - sum(w) - 8)
    print("  ".join(h.ljust(x) for h, x in zip(head[:4], w)) + "  " + head[4])
    print("  ".join("-" * x for x in w) + "  " + "-" * min(room, 40))
    for r, row in zip(rows, cells):
        line = "  ".join(str(c).ljust(x) for c, x in zip(row[:4], w)) + "  " + _clip(row[4], room)
        print(f"{grey}{line}{reset}" if not r["live"] else line)
    if any(r["how"] == "text" for r in rows):
        print("\n* the item was found by its text naming the job; launch it with a tag "
              "(FLOW_ITEM=#N, submit.sh --item N, tmux verilax-<id>-…)")


def _clip(text: str, width: int) -> str:
    one = " ".join(str(text).split())
    return one if len(one) <= width else one[:width - 1] + "…"


# ---------------------------------------------------------------- the cache

def cache_path(main: Path) -> Path:
    return main / ".git" / CACHE_NAME


def write_cache(main: Path, raw: list[dict]) -> None:
    """The remote rows, for `harness.py todo`. Best effort: a read-only .git is no error."""
    remote_rows = [r for r in raw if r.get("source") != "here"]
    try:
        cache_path(main).write_text(json.dumps({"at": time.time(), "rows": remote_rows}))
    except OSError:
        pass


def read_cache(main: Path) -> tuple[float, list[dict]]:
    try:
        data = json.loads(cache_path(main).read_text())
        return float(data.get("at", 0)), list(data.get("rows", []))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0.0, []


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        sys.exit(_probe_main(sys.argv[2:]))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    # Standalone, without TODO.md: the rows, unlinked. `harness.py inflight` links them.
    raw = collect(Path(__file__).resolve().parent.parent, local_only=a.local)
    print(json.dumps(raw, indent=1) if a.json else json.dumps(raw))
