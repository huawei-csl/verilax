#!/usr/bin/env python3
"""Back up the Agent session logs a design wants to keep, under `designs/<name>/chat/`.

    scripts/chat_sync.py sync                          # every design, every listed chat
    scripts/chat_sync.py sync --design xiangshan       # one design
    scripts/chat_sync.py sync --dry-run                # say what would change, change nothing
    scripts/chat_sync.py add --design xiangshan 7ea06039-0149-409e-a4e8-602ba6924868 \\
        --note "the NDF tree's first draft"
    scripts/chat_sync.py list                          # what is kept, and in what state
    scripts/chat_sync.py discover [--dry-run]          # list recent chats by what they touched
    scripts/chat_sync.py hook < payload.json           # the same, for one session (an agent hook)

The agent keeps a session's full log in `~/.agents/projects/<project>/<id>.jsonl`
and deletes it once it is older than `cleanupPeriodDays` (30 by default). Some of
those logs are the only record of how a design came to be, so each design lists
the ones it wants in `chat/chats.json` and this copies them beside it.

A chat is listed without anyone asking: `.agents/settings.json` runs `hook` on
SessionStart and after every turn (Stop), so every session opened here -- a
human's or one meridian spawned -- is listed for each design it is *about*, by the
rules at `related()`. `discover` applies the same rules to every recent log, for a
session the hook missed. Neither copies anything; `sync` does. `add` stays for a
chat the rules would not pick, and for giving one a note.

A log only ever grows: a resumed session appends prompts and outputs to the same
file. So a sync is one of four things, decided per file:

* **the source grew, and the backup is a byte prefix of it** -- copy it over;
* **the source is gone** -- leave the backup exactly as it is and mark the file
  `missing` in the manifest, with the date it was first found gone;
* **the source shrank, or no longer starts with what was backed up** -- keep the
  old backup under a `.superseded-<stamp>` name, record it, and back up the new
  file from scratch. Nothing is overwritten that was not a prefix of its successor;
* **unchanged** -- nothing.

Besides `<id>.jsonl`, a session may own a `<id>/` directory -- its subagents' logs
and the tool outputs too large to inline, which the main log points at. Every file
under it is backed up by the same rule, so "the full log" is the full log.

`chat/` is ignored by the `.gitignore` this script writes inside it: the logs are
private conversation, they name things this repository must not, and a backup of
them does not belong in a public tree. The manifest stays beside them for the same
reason. Every design gets a `chat/`, whether or not it lists anything yet.

Stdlib only. Exit status is 0 unless a file could not be read or written; a missing
source is a state to record, not an error.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = "chats.json"
CHUNK = 1 << 20
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def default_projects_dir(repo: Path = REPO) -> Path:
    """Where the agent keeps this checkout's session logs: the path, non-alphanumerics as '-'."""
    home = Path(os.environ.get("AGENT_HOME") or Path.home() / ".agents").expanduser()
    return home / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repo))


def _tilde(p: Path) -> str:
    home = str(Path.home())
    s = str(p)
    return "~" + s[len(home):] if s == home or s.startswith(home + os.sep) else s


def designs(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/design.yaml"))


# --- the manifest ---------------------------------------------------------------

def chat_dir(design: Path, create: bool) -> Path:
    d = design / "chat"
    if create:
        d.mkdir(exist_ok=True)
        gi = d / ".gitignore"
        if not gi.exists():
            gi.write_text("# Private session logs: backed up here, never committed (scripts/chat_sync.py).\n*\n")
        if not (d / MANIFEST).exists():
            save(d, {"chats": []})
    return d


def load(d: Path) -> dict:
    p = d / MANIFEST
    if not p.exists():
        return {"chats": []}
    data = json.loads(p.read_text())
    data.setdefault("chats", [])
    return data


def save(d: Path, data: dict) -> None:
    tmp = d / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, d / MANIFEST)


class _Lock:
    """One sync per chat/ at a time: the daily run and a hand-run must not interleave."""

    def __init__(self, d: Path, enabled: bool):
        self.path, self.enabled, self.fh = d / ".lock", enabled, None

    def __enter__(self):
        if self.enabled:
            self.fh = open(self.path, "w")
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        if self.fh:
            self.fh.close()


# --- one file -------------------------------------------------------------------

def _is_prefix(backup: Path, source: Path) -> bool:
    """True if every byte of `backup` is where it was at the start of `source`."""
    with open(backup, "rb") as b, open(source, "rb") as s:
        while True:
            chunk = b.read(CHUNK)
            if not chunk:
                return True
            if s.read(len(chunk)) != chunk:
                return False


def _copy(source: Path, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    n = 0
    with open(source, "rb") as s, open(tmp, "wb") as t:
        while chunk := s.read(CHUNK):
            t.write(chunk)
            n += len(chunk)
    os.chmod(tmp, 0o600)                 # a log is private; keep the source's own mode
    os.replace(tmp, dest)
    return n


def _superseded_name(dest: Path, stamp: str) -> Path:
    stem, suffix = (dest.name[: -len(dest.suffix)], dest.suffix) if dest.suffix else (dest.name, "")
    cand = dest.with_name(f"{stem}.superseded-{stamp}{suffix}")
    i = 1
    while cand.exists():
        cand = dest.with_name(f"{stem}.superseded-{stamp}-{i}{suffix}")
        i += 1
    return cand


def sync_file(source: Path, dest: Path, state: dict, chat: Path, dry: bool) -> str:
    """Bring one backup up to date; mutate `state` (its manifest record); return the action."""
    now = _now()
    if not source.is_file():
        if state.get("status") == "missing":
            return "missing"
        if not dry:
            state["status"] = "missing"
            state["missing_since"] = now
        return "now-missing" if dest.exists() else "never-seen"

    size = source.stat().st_size
    action = "copied"
    if dest.exists():
        have = dest.stat().st_size
        if size == have and _is_prefix(dest, source):
            action = "unchanged"
        elif size > have and _is_prefix(dest, source):
            action = "grew"
        else:
            reason = "source shrank" if size < have else "source diverged"
            action = "superseded"
            if not dry:
                keep = _superseded_name(dest, _dt.datetime.now().strftime("%Y%m%dT%H%M%S"))
                os.replace(dest, keep)
                state.setdefault("superseded", []).append(
                    {"file": str(keep.relative_to(chat)), "size": have, "reason": reason, "at": now})
    if dry or action == "unchanged":
        if not dry and state.get("status") != "synced":
            state.update(status="synced", missing_since=None)
            state["returned"] = now
        return action
    state["size"] = _copy(source, dest)
    state.update(status="synced", synced=now, missing_since=None)
    return action


# --- one chat -------------------------------------------------------------------

def sync_chat(entry: dict, chat: Path, projects: Path, dry: bool) -> list[tuple[str, str]]:
    sid = entry["session"]
    main = Path(os.path.expanduser(entry.get("source") or projects / f"{sid}.jsonl"))
    side = main.with_suffix("")          # <id>/ beside <id>.jsonl
    files = entry.setdefault("files", {})

    wanted = {f"{sid}.jsonl": main}
    if side.is_dir():
        for p in sorted(side.rglob("*")):
            if p.is_file():
                wanted[f"{sid}/{p.relative_to(side)}"] = p
    for rel in files:                    # a file seen once stays tracked, so its loss is recorded
        wanted.setdefault(rel, side / rel[len(sid) + 1:] if rel.startswith(sid + "/") else main)

    out = []
    for rel, src in sorted(wanted.items()):
        state = files.setdefault(rel, {})
        out.append((rel, sync_file(src, chat / rel, state, chat, dry)))
    entry["status"] = files[f"{sid}.jsonl"].get("status", "pending")
    return out


def sync_design(design: Path, projects: Path, dry: bool, only: set[str] | None = None) -> int:
    chat = chat_dir(design, create=not dry)
    errors = 0
    with _Lock(chat, enabled=chat.exists()):
        data = load(chat)
        for entry in data["chats"]:
            if only and entry["session"] not in only:
                continue
            try:
                results = sync_chat(entry, chat, projects, dry)
            except OSError as e:
                print(f"{design.name}: {entry['session']}: ERROR {e}", file=sys.stderr)
                errors += 1
                continue
            for rel, action in results:
                if action != "unchanged" or rel.endswith(".jsonl") and "/" not in rel:
                    print(f"{design.name}: {rel}: {action}")
        if not dry and chat.exists():
            save(chat, data)
    return errors


# --- which designs a chat is about ----------------------------------------------
#
# A chat is listed for a design when it is *about* that design, judged from what
# the session did, never from what it was told: hook-injected context (the flow
# skill names `--design fir`) and tool results (a `git status` names every design)
# are not read. What counts, strongest first:
#
# * the session was started inside `designs/<name>/`;
# * it wrote a file there (Edit, Write, NotebookEdit);
# * a prompt a human typed names `designs/<name>/` or `--design <name>`;
# * a command it ran says `--design <name>`;
# * `READS` or more of its tool calls act on a path in `designs/<name>/`.
#
# Only where a call acts counts (its command, file_path, path), never what it
# writes: a TODO edit that quotes `--design fir` is not a fir run.
#
# One `cat` of a design's file while working on something else is not enough.

READS = 3
_WRITERS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
_TARGETS = {"command", "file_path", "notebook_path", "path"}   # where a call acts, not what it writes
_PATH = re.compile(r"(?:^|[^A-Za-z0-9_.-])designs/([A-Za-z0-9_.-]+)(?=/|\b)")
_FLAG = re.compile(r"--design(?:=|\s+)([A-Za-z0-9_.-]+)")


def design_of(path: str | Path, root: Path) -> str | None:
    """The design whose tree `path` is in, if any."""
    try:
        rel = Path(path).resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    name = rel.parts[0] if rel.parts else None
    return name if name and (root / name / "design.yaml").is_file() else None


def _typed(rec: dict) -> bool:
    """A prompt a human typed -- not meridian's own `agent -p`, a notification or a peer's message."""
    if rec.get("isMeta"):
        return False
    kind = (rec.get("origin") or {}).get("kind")
    return kind == "human" if kind else rec.get("promptSource") != "sdk"


def related(transcript: Path, root: Path, cwd: str | None = None) -> dict[str, str]:
    """{design: why} for every design `transcript` is about, by the rules above."""
    known = {d.name for d in designs(root)}
    why: dict[str, str] = {}
    reads: dict[str, int] = {}
    if cwd and (d := design_of(cwd, root)):
        why[d] = "started in its tree"
    try:
        fh = open(transcript, encoding="utf-8", errors="replace")
    except OSError:
        return why
    with fh:
        for line in fh:
            if "designs/" not in line and "--design" not in line:
                continue                 # most lines; skip the parse
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            msg = rec.get("message") or {}
            content = msg.get("content")
            if rec.get("type") == "user" and isinstance(content, str) and _typed(rec):
                texts = [("prompt", "", content)]
            elif rec.get("type") == "assistant" and isinstance(content, list):
                texts = [("tool:" + b.get("name", ""), k, v)
                         for b in content if isinstance(b, dict) and b.get("type") == "tool_use"
                         for k, v in (b.get("input") or {}).items()
                         if k in _TARGETS and isinstance(v, str)]
            else:
                continue
            for kind, key, text in texts:
                if kind == "prompt" or key == "command":
                    for name in set(_FLAG.findall(text)) & known:
                        why.setdefault(name, "named in a prompt" if kind == "prompt" else "ran with --design")
                for name in set(_PATH.findall(text)) & known:
                    if kind == "prompt":
                        why.setdefault(name, "named in a prompt")
                    elif kind.removeprefix("tool:") in _WRITERS:
                        why.setdefault(name, "wrote in its tree")
                    else:
                        reads[name] = reads.get(name, 0) + 1
    for name, n in reads.items():
        if n >= READS:
            why.setdefault(name, f"{n} tool calls in its tree")
    return why


def register(design: Path, sid: str, source: str | None, note: str) -> bool:
    """List `sid` for `design` if it is not listed yet; True if it was added."""
    chat = chat_dir(design, create=True)
    if any(e["session"] == sid for e in load(chat)["chats"]):
        return False                     # the common case, and no lock taken for it
    with _Lock(chat, enabled=True):
        data = load(chat)
        if any(e["session"] == sid for e in data["chats"]):
            return False
        entry = {"session": sid, "added": _now(), "note": note}
        if source:
            entry["source"] = source
        data["chats"].append(entry)
        save(chat, data)
    return True


def _source_for(transcript: Path, projects: Path) -> str | None:
    """None when the log is where `sync` looks by default, else the path to record."""
    try:
        return None if transcript.parent.resolve() == projects.resolve() else _tilde(transcript)
    except OSError:
        return _tilde(transcript)


# --- CLI ------------------------------------------------------------------------

def _pick(root: Path, names: list[str] | None) -> list[Path]:
    all_ = designs(root)
    if not names:
        return all_
    by = {d.name: d for d in all_}
    bad = [n for n in names if n not in by]
    if bad:
        sys.exit(f"chat_sync: no such design: {', '.join(bad)} (have: {', '.join(by)})")
    return [by[n] for n in names]


def cmd_sync(a) -> int:
    return sum(sync_design(d, a.projects_dir, a.dry_run) for d in _pick(a.designs_root, a.design))


def cmd_add(a) -> int:
    (design,) = _pick(a.designs_root, [a.design])
    arg = a.session
    if _UUID.match(arg):
        sid, source = arg, None
    else:
        p = Path(os.path.expanduser(arg)).resolve()
        if p.suffix != ".jsonl" or not _UUID.match(p.stem):
            sys.exit(f"chat_sync: {arg}: expected a session id or a <session-id>.jsonl path")
        sid = p.stem
        source = None if p.parent == a.projects_dir.resolve() else _tilde(p)
    if register(design, sid, source, a.note or ""):
        print(f"{design.name}: added {sid}")
    elif a.note:
        chat = chat_dir(design, create=True)
        with _Lock(chat, enabled=True):
            data = load(chat)
            next(e for e in data["chats"] if e["session"] == sid)["note"] = a.note
            save(chat, data)
    return sync_design(design, a.projects_dir, dry=False, only={sid})


def _auto(design: Path, sid: str, source: str | None, why: str, dry: bool) -> bool:
    if dry:
        listed = any(e["session"] == sid for e in load(design / "chat")["chats"])
        if not listed:
            print(f"{design.name}: would add {sid} ({why})")
        return not listed
    if register(design, sid, source, f"auto: {why}"):
        print(f"{design.name}: added {sid} ({why})")
        return True
    return False


def cmd_hook(a) -> int:
    """An agent hook: list this session for every design it is about. Never fails."""
    try:
        p = json.load(sys.stdin)
        sid, cwd = p.get("session_id", ""), p.get("cwd")
        transcript = Path(p.get("transcript_path") or a.projects_dir / f"{sid}.jsonl")
        if not _UUID.match(sid):
            return 0
        by = {d.name: d for d in designs(a.designs_root)}
        src = _source_for(transcript, a.projects_dir)
        for name, why in related(transcript, a.designs_root, cwd).items():
            with contextlib.redirect_stdout(sys.stderr):   # SessionStart stdout is context
                _auto(by[name], sid, src, why, dry=False)
    except Exception as e:                                 # a hook must not break a session
        print(f"chat_sync hook: {e}", file=sys.stderr)
    return 0


def cmd_discover(a) -> int:
    """List every recent session log of this checkout (and its nested trees) by its content."""
    root_dir = a.projects_dir
    dirs = [root_dir] + sorted(p for p in root_dir.parent.glob(root_dir.name + "-*") if p.is_dir())
    by = {d.name: d for d in designs(a.designs_root)}
    cutoff = _dt.datetime.now().timestamp() - a.days * 86400
    added = 0
    for d in dirs:
        for log in sorted(d.glob("*.jsonl")):
            if not _UUID.match(log.stem) or log.stat().st_mtime < cutoff:
                continue
            src = _source_for(log, a.projects_dir)
            for name, why in related(log, a.designs_root, _first_cwd(log)).items():
                added += _auto(by[name], log.stem, src, why, a.dry_run)
    print(f"discover: {added} {'would be ' if a.dry_run else ''}added")
    return 0


def _first_cwd(log: Path) -> str | None:
    """The directory a session was started in, from the first record that says."""
    with open(log, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"cwd"' in line:
                try:
                    return json.loads(line).get("cwd")
                except ValueError:
                    pass
    return None


def cmd_list(a) -> int:
    for d in _pick(a.designs_root, a.design):
        data = load(d / "chat")
        for e in data["chats"]:
            main = e.get("files", {}).get(f"{e['session']}.jsonl", {})
            extra = len(e.get("files", {})) - 1
            sup = sum(len(f.get("superseded", [])) for f in e.get("files", {}).values())
            bits = [e.get("status", "pending"), f"{main.get('size', 0):,} B"]
            if extra > 0:
                bits.append(f"+{extra} side files")
            if sup:
                bits.append(f"{sup} superseded")
            if main.get("missing_since"):
                bits.append(f"source gone since {main['missing_since'][:10]}")
            note = f"  -- {e['note']}" if e.get("note") else ""
            print(f"{d.name}: {e['session']}  [{', '.join(bits)}]{note}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--designs-root", type=Path, default=REPO / "designs", help=argparse.SUPPRESS)
    ap.add_argument("--projects-dir", type=Path, default=default_projects_dir(),
                    help="where session logs live (default: this checkout's ~/.agents/projects dir)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sync", help="back up every listed chat")
    s.add_argument("--design", action="append", help="only this design (repeatable)")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_sync)

    s = sub.add_parser("add", help="list a chat for a design, and back it up now")
    s.add_argument("--design", required=True)
    s.add_argument("session", help="a session id, or the path to its .jsonl")
    s.add_argument("--note", help="why this chat is kept")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("hook", help="as an agent hook: list this session where it belongs")
    s.set_defaults(fn=cmd_hook)

    s = sub.add_parser("discover", help="list recent sessions by what they touched")
    s.add_argument("--days", type=int, default=31, help="only logs modified this recently")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_discover)

    s = sub.add_parser("list", help="what each design keeps, and in what state")
    s.add_argument("--design", action="append")
    s.set_defaults(fn=cmd_list)

    a = ap.parse_args(argv)
    return 1 if a.fn(a) else 0


if __name__ == "__main__":
    sys.exit(main())
