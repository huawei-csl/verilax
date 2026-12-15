#!/usr/bin/env python3
"""Tell the user, once, about a decision that has waited on them for 30 minutes.

    scripts/notify_user.py                 # one round: send what is due, record it
    scripts/notify_user.py --dry-run       # what a round would send now, sending nothing
    scripts/notify_user.py --list          # everything waiting, and what was sent for it
    scripts/notify_user.py --install-timer # a user systemd timer running a round every 5 min
    scripts/notify_user.py --remove-timer

Two things wait on the user, and a round reads both:

* **a decision line** under `## 🚧 NEEDS USER INPUT` in TODO.md
  (`- ⏳ 2026-12-15 09:40 · #200 · <what is asked>`, `harness.py`'s
  DECISION_RE) — added by the agent that stopped for the user, removed when the
  answer is recorded;
* **an agent parked at needs-input** — a live session whose meridian beacon
  (`.meridian/agents/<id>.json` in the main checkout, written by
  `meridian report --state needs-input "<question>"`) says so. An agent whose
  item also has a decision line is that line, not a second question.

The user's rule (2026-12-14): a question unanswered for **30 minutes** gets one
message — what is asked, which item, since when — and never a second. Messages
go out only **08:00–18:00 local, Monday to Friday**. Whatever came due outside
that window is held and sent as one batched message at the next opening; inside
it, each decision gets its own message as it comes due.

A message counts as sent only when the API answered `ok`; the record of what
was sent (and its message id) is `$XDG_STATE_HOME/verilax/notify-user.json`,
with a line per send in `notify-user.log` beside it. Nothing here is tracked
and nothing here holds a secret.

The sender is the user's own bot, configured on this host only, never in a
tracked file: `VERILAX_NOTIFY_BOT` (a script defining `TELEGRAM_TOKEN` and
`CHAT_ID`) and `VERILAX_NOTIFY_PYTHON` (an interpreter with `requests`), from
the environment or from `hdl/scripts/local.env` (gitignored). The token never
leaves that interpreter: it loads the bot's module, posts, and prints the
API's `ok`. Unconfigured, a round says what it would send and exits 3.

Stdlib only; reads TODO.md through `harness.py`, the list's one reader.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WAIT = _dt.timedelta(minutes=30)
OPENS, CLOSES = _dt.time(8, 0), _dt.time(18, 0)
BUSINESS_DAYS = range(0, 5)                      # Monday .. Friday
TELEGRAM_LIMIT = 4000                            # the API's 4096, with room to spare
TIMER = "verilax-notify-user"
PRUNE_AFTER = _dt.timedelta(days=90)

_spec = importlib.util.spec_from_file_location("harness_for_notify", REPO_ROOT / "scripts" / "harness.py")
assert _spec is not None and _spec.loader is not None
HM = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = HM
_spec.loader.exec_module(HM)

AGENT_ITEM_RE = re.compile(rf"-({HM._ID})$")    # meridian's `verilax-200`, `verilax-R3`

# Runs inside the bot's interpreter: the token stays there. argv[1] is the bot
# script; the message is stdin; one JSON line out; exit 0 only on the API's ok.
SEND_SNIPPET = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("verilax_notify_bot", sys.argv[1])
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)
import requests
text = sys.stdin.read()
try:
    r = requests.post(f"https://api.telegram.org/bot{bot.TELEGRAM_TOKEN}/sendMessage",
                      json={"chat_id": bot.CHAT_ID, "text": text}, timeout=30)
    j = r.json()
except Exception as e:
    j = {"ok": False, "description": type(e).__name__}
print(json.dumps({"ok": bool(j.get("ok")), "message_id": (j.get("result") or {}).get("message_id"),
                  "description": j.get("description")}))
sys.exit(0 if j.get("ok") else 1)
"""


# what waits --------------------------------------------------------------------

def main_checkout() -> Path:
    """The clone's own directory, where meridian's beacons and local.env live."""
    r = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--path-format=absolute",
                        "--git-common-dir"], capture_output=True, text=True)
    return Path(r.stdout.strip()).parent if r.returncode == 0 else REPO_ROOT


def decisions_waiting(data: dict) -> list[dict]:
    """The decision lines that still hold an open item, as waits."""
    out = []
    for d in data.get("decisions") or []:
        if not d["ok"] or (d["refs"] and not any(HM.ref_state(data, r) in HM.REMAINING
                                                  for r in d["refs"])):
            continue
        # The line's identity is when it started and what it holds: rewording
        # the question does not make it a second decision.
        out.append({"key": f"decision:{d['date']} {d['time']}:{','.join(d['refs'])}",
                    "since": HM.decision_since(d), "refs": d["refs"], "ask": d["ask"],
                    "who": ""})
    return out


def _alive(pid) -> bool:
    try:
        return bool(pid) and Path(f"/proc/{int(pid)}").exists()
    except (TypeError, ValueError):
        return False


def agents_waiting(beacons: Path, asked: set[str]) -> list[dict]:
    """Live agents whose beacon is needs-input, unless a decision line covers their item."""
    out = []
    for f in sorted(beacons.glob("*.json")) if beacons.is_dir() else []:
        try:
            b = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if b.get("state") != "needs-input" or not _alive(b.get("pid")):
            continue
        agent = str(b.get("id") or f.stem)
        m = AGENT_ITEM_RE.search(agent)
        refs = [m.group(1)] if m else []
        if set(refs) & asked:
            continue
        since = _dt.datetime.fromtimestamp(float(b.get("updated") or b.get("started") or 0))
        ask = str(b.get("task") or "(no question given)")
        digest = hashlib.sha1(ask.encode()).hexdigest()[:10]
        out.append({"key": f"agent:{agent}:{digest}", "since": since, "refs": refs,
                    "ask": ask, "who": agent})
    return out


def waiting(todo: Path, beacons: Path) -> list[dict]:
    data = HM.load_todo(todo) if todo.is_file() else {"decisions": [], "by_id": {}}
    found = decisions_waiting(data)
    asked = {r for w in found for r in w["refs"]}
    return sorted(found + agents_waiting(beacons, asked), key=lambda w: w["since"])


# when to speak -----------------------------------------------------------------

def in_hours(now: _dt.datetime) -> bool:
    return now.weekday() in BUSINESS_DAYS and OPENS <= now.time() < CLOSES


def plan(waits: list[dict], sent: dict, now: _dt.datetime) -> tuple[list[dict], list[dict]]:
    """(batch, singles) to send now.

    Due means unanswered for WAIT and not yet sent. Outside the window nothing
    goes. Inside it, what came due before this window opened (overnight, a
    weekend) is one batch; what came due since goes one message each.
    """
    due = [w for w in waits if w["key"] not in sent and now - w["since"] >= WAIT]
    if not in_hours(now):
        return [], []
    opened = _dt.datetime.combine(now.date(), OPENS)
    batch = [w for w in due if w["since"] + WAIT < opened]
    singles = [w for w in due if w["since"] + WAIT >= opened]
    if len(batch) == 1:
        singles, batch = batch + singles, []
    return batch, singles


def _span(age: _dt.timedelta) -> str:
    minutes = int(age.total_seconds() // 60)
    if minutes < 120:
        return f"{minutes} min"
    return f"{minutes // 60} h" if minutes < 48 * 60 else f"{age.days} days"


def _line(w: dict) -> str:
    items = " ".join("#" + r for r in w["refs"]) or "no item"
    by = f" (agent {w['who']})" if w["who"] else ""
    return f"{items}{by}: {w['ask']}"


def message_one(w: dict, now: _dt.datetime) -> str:
    since = w["since"].strftime("%Y-%m-%d %H:%M")
    text = f"verilax — waiting on you since {since} ({_span(now - w['since'])})\n{_line(w)}"
    if w["who"]:
        text += f"\n\nmeridian answer {w['who']}"
    return text[:TELEGRAM_LIMIT]


def message_batch(ws: list[dict], now: _dt.datetime) -> str:
    head = f"verilax — {len(ws)} decisions waiting on you (held overnight or over the weekend):"
    body = "\n".join(f"• since {w['since']:%Y-%m-%d %H:%M}, {_line(w)}" for w in ws)
    return f"{head}\n{body}"[:TELEGRAM_LIMIT]


# sending and the record --------------------------------------------------------

def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "verilax"


def load_sent(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def save_sent(path: Path, sent: dict, now: _dt.datetime, live: set[str]) -> None:
    keep = {k: v for k, v in sent.items()
            if k in live or now - _dt.datetime.fromisoformat(v["sent"]) < PRUNE_AFTER}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(keep, indent=1, sort_keys=True) + "\n")
    tmp.replace(path)


def sender_config(checkout: Path) -> tuple[str, str]:
    """(python, bot script) from the environment, else from local.env; "" when unset."""
    keys = ("VERILAX_NOTIFY_PYTHON", "VERILAX_NOTIFY_BOT")
    vals = {k: os.environ.get(k, "") for k in keys}
    env_file = checkout / "hdl" / "scripts" / "local.env"
    if not all(vals.values()) and env_file.is_file():
        script = (f"set -a; . {shlex.quote(str(env_file))} >/dev/null 2>&1; "
                  + "; ".join(f'printf "%s\\n" "${{{k}:-}}"' for k in keys))
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)
        got = (r.stdout.splitlines() + ["", ""])[:2]
        for k, v in zip(keys, got):
            vals[k] = vals[k] or v.strip()
    return vals["VERILAX_NOTIFY_PYTHON"], vals["VERILAX_NOTIFY_BOT"]


def send(text: str, python: str, bot: str) -> dict:
    """{ok, message_id, description} from the API itself."""
    try:
        r = subprocess.run([python, "-I", "-c", SEND_SNIPPET, bot], input=text,
                           capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"ok": False, "message_id": None, "description": type(e).__name__}
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        out = {"ok": False, "message_id": None,
               "description": (r.stderr.strip().splitlines() or ["no answer"])[-1][:200]}
    out["ok"] = bool(out.get("ok")) and r.returncode == 0
    return out


def log(path: Path, now: _dt.datetime, keys: list[str], result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(f"{now:%Y-%m-%d %H:%M:%S}\t{'ok' if result['ok'] else 'FAILED'}\t"
                f"{result.get('message_id') or '-'}\t{' '.join(keys)}\t"
                f"{result.get('description') or ''}\n")


def round_(now: _dt.datetime, todo: Path, beacons: Path, record: Path, dry_run: bool,
           sender=None) -> int:
    waits = waiting(todo, beacons)
    sent = load_sent(record)
    batch, singles = plan(waits, sent, now)
    outgoing = ([(message_batch(batch, now), batch)] if batch else []) + \
        [(message_one(w, now), [w]) for w in singles]
    if not outgoing:
        held = [w for w in waits if w["key"] not in sent and now - w["since"] >= WAIT]
        print(f"notify-user: {len(waits)} waiting, nothing to send"
              + (f" ({len(held)} due, held until working hours)" if held else ""))
        if not dry_run:
            save_sent(record, sent, now, {w["key"] for w in waits})
        return 0
    if dry_run:
        for text, _ in outgoing:
            print(f"--- would send:\n{text}")
        return 0
    if sender is None:
        python, bot = sender_config(main_checkout())
        if not (python and bot):
            for text, _ in outgoing:
                print(f"--- due, but no sender is configured "
                      f"(VERILAX_NOTIFY_PYTHON, VERILAX_NOTIFY_BOT):\n{text}")
            return 3
        sender = lambda text: send(text, python, bot)  # noqa: E731
    rc = 0
    for text, ws in outgoing:
        result = sender(text)
        keys = [w["key"] for w in ws]
        log(record.with_name("notify-user.log"), now, keys, result)
        if result["ok"]:
            for k in keys:
                sent[k] = {"sent": now.isoformat(timespec="seconds"),
                           "message_id": result.get("message_id")}
            print(f"notify-user: sent message {result.get('message_id')} for {', '.join(keys)}")
        else:
            rc = 1
            print(f"notify-user: NOT sent ({result.get('description')}) for {', '.join(keys)}",
                  file=sys.stderr)
    save_sent(record, sent, now, {w["key"] for w in waits})
    return rc


# the timer ---------------------------------------------------------------------

def unit_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "systemd" / "user"


def install_timer(checkout: Path) -> int:
    d = unit_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{TIMER}.service").write_text(
        "[Unit]\nDescription=verilax: message the user about decisions waiting on them\n\n"
        "[Service]\nType=oneshot\n"
        f"WorkingDirectory={checkout}\n"
        f"ExecStart=/usr/bin/env python3 {checkout}/scripts/notify_user.py\n")
    (d / f"{TIMER}.timer").write_text(
        "[Unit]\nDescription=verilax: a notify-user round every 5 minutes\n\n"
        "[Timer]\nOnCalendar=*:0/5\nAccuracySec=30s\n\n[Install]\nWantedBy=timers.target\n")
    for cmd in (["daemon-reload"], ["enable", "--now", f"{TIMER}.timer"]):
        if subprocess.run(["systemctl", "--user", *cmd]).returncode:
            return 1
    print(f"notify-user: {TIMER}.timer installed in {d}, running {checkout}/scripts/notify_user.py")
    return 0


def remove_timer() -> int:
    subprocess.run(["systemctl", "--user", "disable", "--now", f"{TIMER}.timer"])
    for ext in ("service", "timer"):
        (unit_dir() / f"{TIMER}.{ext}").unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"])
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="notify_user.py", description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="say what would be sent; send nothing")
    ap.add_argument("--list", action="store_true", help="everything waiting, and what was sent")
    ap.add_argument("--now", help="pretend it is this local time (YYYY-MM-DD HH:MM); implies --dry-run")
    ap.add_argument("--install-timer", action="store_true")
    ap.add_argument("--remove-timer", action="store_true")
    args = ap.parse_args(argv)
    checkout = main_checkout()
    if args.install_timer:
        return install_timer(checkout)
    if args.remove_timer:
        return remove_timer()
    now = _dt.datetime.fromisoformat(args.now) if args.now else _dt.datetime.now().replace(microsecond=0)
    todo = checkout / "TODO.md"
    beacons = checkout / ".meridian" / "agents"
    record = state_dir() / "notify-user.json"
    if args.list:
        sent = load_sent(record)
        for w in waiting(todo, beacons):
            mark = sent.get(w["key"])
            state = (f"sent {mark['sent']} (message {mark.get('message_id')})" if mark
                     else "due" if now - w["since"] >= WAIT else "not yet due")
            print(f"{w['since']:%Y-%m-%d %H:%M}  {state:<40}  {_line(w)}")
        return 0
    return round_(now, todo, beacons, record, dry_run=args.dry_run or bool(args.now))


if __name__ == "__main__":
    sys.exit(main())
