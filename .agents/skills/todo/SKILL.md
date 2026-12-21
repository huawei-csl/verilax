---
name: todo
description: Answer the user's questions about the TODO list — one item (`#206`, `#168h`, `#R7`), a design's items, what is open, in flight, waiting or overdue, what was last closed. Use when the user types /todo, with or without a question, or asks about the state of an item, a goal or the list. Always starts by running `./scripts/harness.py todo`. Read-only unless the user asks for a change.
---

# /todo — questions about the TODO list

The user types `/todo` followed by a question, usually about one item ("what is
left on #167?", "why is #120 waiting?", "what runs for #148e?"). The answer is
aligned with the list as it stands now, never with what an earlier turn or a
memory said.

## Every time, first

```sh
./scripts/harness.py todo
```

Run it from the repository root (the main checkout or any worktree; `TODO.md` is
the same link in both) before answering, even when the same question was asked
a minute ago: the list is shared by every session and changes under you. Its
output is the overview: who waits on the user, what is in flight (cluster jobs,
tmux sessions, with their item), counts per section, every remaining item with
its claim and `waiting:` field, the last closed items, and lint notes.

## Then narrow to the question

- **One item** (`#206`, sub-item `#168h`, recurring `#R7`): find it with
  `grep -n '#206\b' TODO.md` — the line starting `- [ ]`, `- [~]` or `- [x]` is
  the item; read it in full with the Read tool from that line to the next item at
  the same indent. The other hits are references (Goals table, other items).
  A sub-item sits indented under its parent; read the parent's first lines too.
- **Closed and gone from TODO.md:** `grep -n '#<id>\b' verilax-private/TODO-archive/*.md`.
- **Is something running for it:** `./scripts/harness.py inflight` (the whole
  picture, `todo` prints only a summary) — job ids, hosts, latest log line.
  `todo`'s cluster and tmux rows are a cache `inflight` wrote; over 6 h old it
  says STALE, so quote them only after `inflight` has read them again.
- **A goal (G1–G7):** its section under "🎯 Goals" in `TODO.md`.
- **Waiting on the user:** the "🚧 NEEDS USER INPUT" section; `todo` lists it first.

Answer from what these say: the item's status, its claim (who, session, date),
what it waits on, which sub-items are open, the last status line. Quote ids, job
ids and dates as written; say which run or line a figure comes from. When the
list and a board or a job disagree, say so instead of picking one.

## Read-only unless asked

`/todo` answers questions. Claiming, closing, adding, dropping or editing an item
happens only when the user asks for it in so many words, and then follows
[`how-to-work-here/todo.md`](../how-to-work-here/todo.md) — edit through the
link, re-read before editing, commit with `verilax-private/link-private.sh
commit`.
