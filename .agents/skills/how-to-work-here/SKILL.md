---
name: how-to-work-here
description: How every agent works in this repository — its own git worktree, commits there, verifies there, and lands onto main through `scripts/wt.sh land`; what to do when a dispatched item is taken, blocked, waiting or suspended; the public-repository rules. Loaded into every agent. Its reference files (land.md, todo.md, heavy-jobs.md beside this one) are read when the situation they name comes up.
---

# How to work here

Several agents change this repository at once. The rule that keeps them apart is
structural:

> **Nobody edits, stages or commits in the main checkout** — the clone's own
> directory, where `main` is checked out (`dirname $(git rev-parse
> --path-format=absolute --git-common-dir)` names it). That tree is the user's.
> Every agent works in its own worktree under `.agents/worktrees/<slug>` on branch
> `wt/<slug>`, and `main` moves only through `scripts/wt.sh land`.

Reading the main checkout is fine. Two exceptions to "no writes": `TODO.md` and
`PROBLEMS.md` are links into the private half, edited in place (below); and
**running the flow there is preferred** — a run edits no tracked file, reads a
frozen copy of the tree (`.flow-src/`), and its board is then main's directly. Run
a stage in your worktree only to test a change you have not landed.

## The cycle

```sh
scripts/wt.sh new <slug>      # prints the path; then EnterWorktree path=<it>, or cd there for every command
#   edit, commit on wt/<slug> as often as you like — hooks run; never --no-verify
scripts/wt.sh verify          # every gate but the design suites, in parallel, ~15 s; stamps the commit that passed
scripts/wt.sh land            # rebase onto main, re-verify if it moved, fast-forward main, remove the worktree
```

- Check `git rev-parse --show-toplevel` ends in `.agents/worktrees/<slug>` before
  the first edit. `git add -A` / `commit -a` are safe in your own worktree — unless
  a detached run of yours is writing into it; then stage by path.
- A new worktree has no submodules (`wt.sh sub <path>` when you change one), no
  build roots (a run there starts cold) and not the nested design clone that is its
  own repository. Details, and everything `land` does: [land.md](land.md).
- Touched a design? Run its own suite (`designs/<d>/tests`) where a build exists and
  say so in the commit message.
- `land` never pushes; pushing is the user's call, `origin` only.

| `land` exit | meaning | what you do |
|---|---|---|
| 2 | a gate failed | fix, commit, land again |
| 3 | the rebase stopped on a conflict | resolve keeping **both** intents ([land.md](land.md)), `git rebase --continue`, land again |
| 5 | an uncommitted edit in the main checkout conflicts | first check for a stale `.git/index.lock`; else tell the user which paths |

A green `land` deletes your cwd: read its `landed: <sha>` line, then `ExitWorktree`
(keep). For more work, `wt.sh new` again.

## Is the item yours?

A dispatch is not proof the item is free. Before the first edit:

- `meridian claims verilax` shows another live holder, the item is `[~]` with
  another session's older claim, or it carries **HELD BY A LIVE
  SESSION — DO NOT DISPATCH**: ask `ListAgents` (the only check that names an owner;
  meridian's counts and `ps` do not) and, if unclear, message the claimant. If the
  claimant is alive, step down with no edits — the user's standing answer;
- an interactive session's background subagents are invisible to meridian: look
  at the `*/subagents/*.meta.json` files in the agent CLI's project directory;
- a dead holder's worktree may have a live duplicate writing in it, and a killed
  session can return under a new name: `git log` / `git diff` before every commit
  there, never `commit -a` in a tree you took over.

## When the item cannot go ahead — one rule

Read the item's checkbox and prerequisites first. Exactly one case applies:

| the situation | what you do |
|---|---|
| **(a)** a prerequisite is open, **not running and owned by nobody** | claim it, do it, then the item. Still stop at any gate the item names (a user approval). |
| **(b)** a prerequisite **is running** — a job (slurm, a detached run, files to appear) or another item | commit your work, put one `(waiting: …)` field in the item's text (forms below), commit that TODO edit, exit. Never ask, never stay alive to watch. Dispatched anyway with the wait already recorded and nothing changed: a **no-op** — no edit, no commit, `meridian report --state done "no-op: <what it waits on>"`. When the job has **ended**, that is a change: read its result, act on it, record it. |
| **(c)** it needs **the user's decision** | `(waiting: user)` in the item and a line under NEEDS USER INPUT in `TODO.md`, `- ⏳ YYYY-MM-DD HH:MM · #<id> · <what is asked>`; commit your work and that TODO edit, then `meridian report --state needs-input "<question>"`, ask the question in this session and **stay alive for the answer**. Never `report --state done` for it: meridian never closes a session whose item says `(waiting: user)`, and `meridian answer` attaches to it. When the answer comes, record it (remove the line, write the decision into the item, delete the field) and go on. A question that already has a line gets no second one. `scripts/notify_user.py` messages the user on Telegram once after 30 min unanswered, weekdays 08–18 only; never message them yourself. |
| **(d)** the item is `[-]` or says **do not dispatch** | exit without touching it: no edit, no commit, `meridian report --state done "no-op: suspended"`. |

The waiting field, in the item's own text:

    (waiting: slurm <jobid> … [check-by YYYY-MM-DD])   a cluster job leaving the queue
    (waiting: file [host:]<path|glob> …) every pattern matching (ssh for host:)
    (waiting: #<id>)                     another item closing
    (waiting: user)                      the user's answer (removed when it comes)

Meridian never dispatches the item while the field holds and re-checks it every
round, so it goes out again once the job ends or the files appear; the agent that
picks it up deletes the field first. `harness.py todo` checks the form. A slurm wait
is watched too: from its `check-by` date, or 48 h after its line was last committed,
meridian sends a read-only **progress check** — read the job, rewrite the status line,
set a new `check-by` at most 2 days ahead, commit, `report --state done "progress: …"`.

Each `TODO.md` commit that touches an item resets meridian's back-off and causes the
next dispatch, so a case-(b) or (d) session that edits `TODO.md` is churn. Meridian closes a session soon
after its turn ends on a clean tree: never end a turn expecting to come back. The one
exception is case (c): a session waiting for the user's answer is kept.

## TODO.md: claim, close, problems

`TODO.md` and `PROBLEMS.md` are links into `verilax-private/`, shared live by every
session and worktree. Edit them **through the link** (Edit tool or Python — `sed -i`
replaces the link with a file), re-read right before editing, and commit only your
own hunk:

**A claim is not a TODO.md edit** (since 2026-12-21). Meridian keeps it in
`.meridian/claims/<id>.json`: a dispatched agent's item is claimed already (its prompt
says so), and an interactive session, or an agent starting a sub-item, runs

```sh
meridian claim <id>        # refuses an item a live holder has; meridian release <id> gives it back
```

A claim leaves with the holder — `meridian report --state done`, the session ending,
or its transcript silent for 6 h. `TODO.md` commits carry results, waits and closes;
`link-private.sh commit -m …` commits them and refuses one that grows an open item
already over 80 lines (trim it first — [todo.md](todo.md)). Old `[~]` claims still
count until their items close.

Close **after** `land`, with main's sha from the `landed:` line: `— done YYYY-MM-DD,
<sha>: <one line>` (`no commit` when no tracked file changed). Closing, dropping or
re-scoping an item moves its id in TODO.md's **Goals** in the same edit. A problem
you will not fix now becomes a `P-NNNN` in `PROBLEMS.md`, never a sentence in a
report. All of this in detail: [todo.md](todo.md).

`meridian report` writes relative to the cwd: run it from the main checkout,
`(cd "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")" &&
meridian report "…")`.

## This repository is public

Its whole history is published; a line that should not be public costs a history
rewrite. The hooks (`.githooks/README.md`) catch the forbidden-term list, host paths,
addresses, e-mails, session ids, private-half paths, submodule URLs, foreign
headers and secrets. On a hit fix the content; `PUBLIC_CHECKS_SKIP=<check>` only
for a hit the **user** decided may be published. What no hook sees is yours:

- **Nothing about the host, the cluster or the people** — no node, partition,
  host or user names, no job ids in a subject; scripts take `$USER` or a setting.
- **Nothing about the process** — provenance names a commit, never a session,
  meridian agent, chat log or TODO id. No mention of the agent product's name in
  content, paths or trailers: write "agent".
- **The private half stays private** — nothing tracked depends on
  `verilax-private/` or `docs/reports-internal/` beyond README's paragraph on it.
- **Someone else's material carries its notice** (header, `LICENSES/`,
  `THIRD_PARTY_LICENSES`) in the same commit; a new import is declared in
  `pyproject.toml` in the same commit.
- **A cited commit id resolves on `main`**, never a branch commit `land` rebases away.
- **The README stays true** — a change to what it counts moves it in the same commit.
- **Every number in a report is traceable and reproducible** — its commit, its
  exact command and configuration, its record (the `flow` skill). No evidence is
  never a pass (the `flow-stage` skill).

## Heavy jobs

This host (91 GiB) is the user's desktop, and its slice swaps rather than kills.
Before any stage that can grow large (synth, pnr, signoff/DRC, a GDS merge, a model
build), estimate its peak; **≤ 48 GiB runs here only for a flagship design**;
anything larger, unknown at SoC size, or a non-flagship's heavy stage is offloaded.
Read [heavy-jobs.md](heavy-jobs.md) before launching one.

## Where the rest is

| when you are… | read |
|---|---|
| landing, resolving a conflict, adopting work from the main checkout, cleaning up worktrees, or `land` surprised you | [land.md](land.md) |
| claiming, closing, adding items, keeping Goals in step, recording a problem | [todo.md](todo.md) |
| about to launch a heavy stage | [heavy-jobs.md](heavy-jobs.md), then the cluster or big-memory-host skill |
| running a design, reading a board, quoting a number | the `flow` skill (loaded) |
| adding or changing a stage, a manifest, a design | the `flow-stage` skill |
| DRC, KLayout, signoff decks, LVS | the `signoff` skill |
| writing NDF clauses, Q-* or D-* | the `ndf` skill |
