---
name: how-to-work-here
description: How every agent works in this repository — its own git worktree, commits there, verifies there, and lands onto main through `scripts/wt.sh land`, which rebases, re-verifies and fast-forwards. Use at the start of ANY task that will change a tracked file, before the first edit; when claiming, adding, closing or dropping a TODO item (TODO.md's Goals section moves with it); when a rebase conflicts with a peer's work; when `land` refuses; and whenever you are tempted to edit, stage or commit in the main checkout.
---

# How to work here: one worktree per agent, one door onto main

Several agents change this repository at the same time. When they shared one
working tree they shared one index, and every failure the memories describe
followed from that: a peer's `git commit` landed half-finished work, `git
commit -- <paths>` took a peer's edits to a shared file, a phantom revert sat
staged after a temp-index commit, a sweep committed work the user had not seen,
and any commit renamed a live flow run `_moved_` (no longer: runs read a frozen
copy, below).

So the rule is structural, not a matter of care:

> **Nobody edits, stages or commits in the main checkout** — the clone's
> own directory, where `main` is checked out; `dirname $(git rev-parse
> --path-format=absolute --git-common-dir)` names it from anywhere. That tree is
> the user's. Every agent works in its own worktree under `.agents/worktrees/<slug>`
> on branch `wt/<slug>`, and `main` moves only through `scripts/wt.sh land`.

Reading files in the main checkout is fine. Writing them is not, not even one
line. The one exception is the private list: `TODO.md` and `PROBLEMS.md` are
links into `verilax-private/`, not tracked files, and are edited in place (see
*Claiming a TODO item*).

**Running the flow there is fine, and preferred.** A flow run edits no tracked
file: it writes only the ignored build root and status board, so it is not an
edit in the sense above. Run `scripts/flow.sh --design <d> --reuse …` from the
main checkout whenever the stages you need are missing or stale there and the
host has room. Its outputs and board are then main's directly, nothing has to
be folded, and a run in a worktree that starts cold is not needed. Peers keep
landing meanwhile, and `main` moves at once: a run reads a **frozen copy** of
the tree taken when it started (`scripts/src_copy.sh`, under `.flow-src/`; TODO
#156), with its build root, board and every ignored path linked back into the
checkout, so nothing a land does reaches it and no run is renamed `_moved_`.
`experiment.py` reads a copy the same way.
Run a stage in your worktree when what you are testing is a change you have not
landed yet. Recurring item #R7 runs whatever is still outdated in main.

## The cycle

```sh
scripts/wt.sh new <slug>                 # prints the path; branch wt/<slug> from local main
#   -> EnterWorktree with path=<that path>, or cd there for every command
#   edit, then commit on wt/<slug> as often as you like (hooks run as usual)
scripts/wt.sh verify                     # the gates; stamps the tree that passed
scripts/wt.sh land                       # rebase onto main, re-verify if it moved, fast-forward main,
                                         #   then remove this worktree and its branch (--keep: leave it)
```

**Start.** Pick a slug that says what the work is (`fir-hold-corner`,
`todo-118`). From a session: run `scripts/wt.sh new <slug>` and then call the
`EnterWorktree` tool with `path` set to the printed directory, so every tool
call runs there. `EnterWorktree` with a `name`, `agent --worktree`, and a
subagent launched with `isolation: "worktree"` all route through the same
script (it is the `WorktreeCreate` hook), so those are equivalent. If you are
not in a worktree, you are not ready to edit. Check with `git rev-parse
--show-toplevel` — it must end in `.agents/worktrees/<slug>`.

A new worktree has the tracked tree, plus symlinks to the host-local, gitignored
things the gates and the flow need (`.venv`, `hdl/scripts/local.env`, the
forbidden-term list, `verilax-private`, `docs/reports-internal`, the slurm
env). It does **not** have:

- **Submodules.** The flow does not need them: `hdl/scripts/toolchains.sh`
  points `PYCIRCUIT_ROOT` and `ORFS_DIR` at the main checkout's
  `toolchains/pycircuit6` and `toolchains/openroad` (built `pycircuit` included)
  whenever the worktree's own are empty, and the run records which it used.
  Add one only when your task changes it or needs it at the pin rather than
  wherever the main checkout has it: `scripts/wt.sh sub toolchains/pycircuit6`
  (offline, from the main checkout's module store, ~1 s; vendored ones get the
  push/commit locks; a fresh one has no `pycircuit` built). `new <slug> --sub <path>`
  does it at creation.
- **Build roots** (`designs/*/build`). A flow run in a worktree starts cold. To
  measure what `main` already holds, run it in the main checkout (above); for a
  change you have not landed, accept the cold start or use the cluster (its own skill).
- **The nested design clone** that is its own repository (the one this
  repository never names; see `designs/README.md` § "A design this repository
  does not carry"). Work on that design happens in a worktree of *its* repo,
  not this one.

**Commit** in the worktree freely. The commit is yours alone: the index is the
worktree's own, so `git add -A` and `git commit -a` are safe here and nothing
of a peer's can ride along. The hooks still run on every commit — the
forbidden terms, the public checks and gitleaks (*This repository is public*,
below); never `--no-verify`. Write messages the way `git log` here reads — a
subject that states the finding, a body that says why. End them with the
attribution line the session gives you.

**Verify** runs, against the committed tree, everything in README.md's
"Gates" except the design suites: the forbidden-term scan over every tracked
file and over your commits (paths, added lines, messages), the public checks
and secret scanners over your commits, `harness.py check`, `design.py
check`, `design-consistency.py check`, `ndf.py --design <d> check` for every
NDF tree your diff touches, and `pytest scripts/tests` — under a minute in
total. It refuses an uncommitted tree, because it stamps a *commit*. A design's
own suite (`designs/<d>/tests`) needs that design's generated `build/`; if your
change touches a design, run its suite where a build exists and say in the
commit message that you did. Verification is also yours to extend: a change to
a stage is proven by running the stage, not by these gates.

**Land** is the only way onto `main`, and it does the merge work:

1. rebases `wt/<slug>` onto the current local `main`;
2. if that changed the tree since the last `verify` (new commits, or main
   moved underneath you), re-runs `verify` on the rebased tree;
3. takes the land lock (so concurrent lands take turns), re-checks that `main`
   has not moved — if it has, goes round again from 1;
4. fast-forwards `main`. The main checkout is updated with `git merge
   --ff-only`, which keeps every unrelated uncommitted change there. An
   uncommitted edit to a path you also land on (the user's paragraph in
   `README.md`) is carried across with a
   3-way merge and stays uncommitted on top of the new `main`, just as `git
   stash; git merge; git stash pop` would leave it. Working copies are backed
   up under `.git/wt-carry/` first;
5. removes the worktree and its branch, since everything committed is now on
   `main`. Untracked files (not ignored ones: builds, the host-local links) are
   copied into the main checkout first, where they stay untracked for the user
   to keep or delete. A flow run's board and run record are ignored too, so
   they are *folded* instead: each record the main checkout lacks is copied
   there with its design's build root (hardlinked, never over a newer file), and
   `flow_report.py` rebuilds that design's `reports/status/` board — what
   `slurm/pull.sh` does for a cluster run. Folding happens on every land,
   `--keep` included. A design with a live run in the main checkout is not
   folded yet, and that, or a board that will not rebuild, keeps the worktree
   (TODO #126); the next land or `rm` folds it. `rm` without `--force` refuses
   the same way. Nothing is overwritten: if a path there already holds
   something different, nothing is copied and the worktree stays, as it does
   for a live run or a submodule with work in it. `land --keep` skips the
   removal — for a land mid-task, like a claim. Once it is gone your shell's
   directory is gone too, and the agent puts you back in the main checkout:
   for more work, `wt.sh new` again; never edit there.

It never pushes. Pushing to `origin` (public) or `bz` is the user's call, each
time. `land` exits with a code that says what stopped it:

| exit | meaning | what you do |
|---|---|---|
| 2 | a gate failed | fix it, commit, `land` again |
| 3 | the rebase stopped on a conflict | resolve (below), `git add`, `git rebase --continue`, `land` again |
| 5 | an uncommitted edit in the main checkout conflicts with what you land | tell the user which paths; do not touch their files |

## This repository is public

Its whole history is published, so a line that should not be public costs a
history rewrite, not a commit. Getting it ready took four rewrites, a release
review (2026-12-01) and about forty fixes. Every class of leak the review found has a check
now, in `pre-commit`, `commit-msg`, `pre-push` and `wt.sh verify`
([`.githooks/README.md`](../../../.githooks/README.md) lists them):
the untracked forbidden-term list, host paths, private addresses, e-mail
addresses, session ids, private-half paths, links out of the tree, submodule
URLs, unlisted third-party files, and gitleaks and trufflehog. On a hit, fix the
content. `PUBLIC_CHECKS_SKIP=<check>` is for a hit the **user** has decided may be
published, named in the commit message; `--no-verify` never.

What no hook can see is yours to keep out:

- **Nothing about the host, the cluster or the people.** No node, partition,
  host or user names, no job ids in a commit subject, no `squeue -u <name>`. A
  script takes `$USER` or a setting; an example file writes `<you>` and
  placeholder partitions; a test fixture is invented, never copied from a run.
- **Nothing about the process.** Provenance names a commit, not a session,
  meridian agent, chat log or "the user's call in session …"; TODO ids stay out
  of provenance lines (the ndf skill). No chat-log tallies anywhere.
- **The private half stays private.** Nothing tracked depends on
  `verilax-private/` or `docs/reports-internal/` beyond what README.md's
  paragraph on it says, and nothing private becomes a submodule: its URL would
  be published.
- **Someone else's material carries its notice, in the same commit.** Copied,
  adapted or generated code (a tool that embeds its runtime counts) keeps its
  header, gets its license text under `LICENSES/` and an entry in
  `THIRD_PARTY_LICENSES` with the upstream version or commit. A modified copy is
  never called "unmodified". The hook catches a foreign header; it cannot catch
  a file that lost one.
- **A new import is a declared dependency**, in `pyproject.toml` (runtime or an
  extra), in the same commit.
- **A cited commit id resolves on `main`.** After a rewrite every id in the tree
  is mapped (`rewrite-history.sh old2new`); never cite a branch commit that the
  rebase in `land` replaces.
- **The README stays true.** A change to what it counts or claims (designs,
  stages, what a tree elaborates) changes the README in the same commit.
- **Code that runs on other people's machines is careful** and **no evidence is
  never a pass**: the flow skill has both lists, from the review's appendices.
- **Every number in a report is traceable and reproducible.** It names the commit it
  was measured at and the exact command and configuration that produced it, so that
  rerunning that command at that commit gives the same number (within the design's
  noise floor). The flow skill's "Every number is traceable and reproducible" says
  what that takes. A number without it is not published.

Pushing stays the user's call. `pre-push` lets only `main` reach the public
repository and re-reads everything the remote lacks; a mirror that is not
public is named in `git config verilax.privateRemote`.

## Resolving a conflict with a peer

A conflict means a peer landed first and touched the same lines. **You** own
the resolution — do not abort, do not ask them to redo theirs, and never
resolve by taking your side wholesale (`git checkout --ours/--theirs` on a
whole file is almost always wrong here).

- Read what they landed: `git log -p $(git merge-base ORIG_HEAD main)..main --
  <file>` — understand their intent before editing.
- Keep **both** intents. Their lines stay unless yours genuinely supersede them,
  and then the commit message says so.
- NDF clause IDs, `D-`/`Q-` numbers and change-log entries collide the same
  way; the second lander renumbers and updates every reference.
- After resolving: `git rebase --continue`, then `land` again; it re-verifies
  the merged result, which is the point — a clean textual merge can still
  break a gate.

## Claiming a TODO item

`TODO.md` and `PROBLEMS.md` are not tracked in this repository. Each is a link
into the private half, `TODO.md -> verilax-private/TODO.md`, and `wt.sh new`
puts the same link in every worktree. So there is one copy, shared by every
session the moment it is saved, and nothing about it lands: a claim is an edit
to that file, then a commit in the private repository.

```sh
# flip #118 to [~] with "— ~ <user>, session <id8>, <date>"
# (and allocate new ids / bump "Next free id" in the same edit if you add items)
verilax-private/link-private.sh commit -m "TODO: claim #118"
scripts/wt.sh new todo-118          # then do the work there
```

**Close after you land, with the commit.** An item is closed as `— done
YYYY-MM-DD, <sha>: <one line>`, where `<sha>` is the commit the `landed:` line
of `wt.sh land` printed — main's, after the rebase, never your branch's, which
the rebase replaces. Several commits: name the last, or list them. An item
that changed no tracked file says `no commit` in the sha's place. `harness.py
todo` and `wt.sh verify` fail on a close that names no commit, or a commit
main does not have. The sha is what reaches the public repository; session
ids, meridian's names and TODO ids never go into tracked files (`designs/NDF.md`,
the change log's provenance rule).

The file is live, so read the item again right before you edit it: a peer's
claim that appeared since you last read it means the item is taken; step
down. Never write back a copy read minutes ago; the Edit tool refuses a file
that changed since it was read, and that refusal is a lost race, not something
to force. Status lines of items you do not own are never yours to change. If
you and a peer allocated the same `#N`, whoever saved second renumbers to the
next free id and bumps the counter.

Commit with `link-private.sh commit -m …` after every status change (claim,
close, new items): it commits only the private list files, under a lock, so
concurrent sessions take turns. It never pushes. The other checks in the
memories still apply before you start: a live `[~]` claim, a **DO NOT
DISPATCH** banner, and ListAgents plus a message to the claimant for anything
ambiguous.

**An item that can only wait says what it waits on, and its session exits.**
Never stay alive only to watch a job. Commit your work, put one field in the
item's own text, commit that TODO edit, and finish:

    (waiting: slurm <jobid> …)          a cluster job leaving the queue
    (waiting: file [host:]<path|glob> …) every pattern matching (ssh for host:)
    (waiting: #<id>)                    another item closing
    (waiting: user)                     the user's answer (removed when it comes)

Meridian never dispatches the item while the field holds and re-checks it every
round, so the item goes out again once the job ends or the files appear; the
agent that picks it up deletes the field first. Recurring items keep one
cadence, `— every <hour|day|week|month>; last <date>`, updated by each run.
`harness.py todo` checks both forms and prints a late chore **OVERDUE**.

## Keeping TODO.md's Goals in step

`TODO.md` opens with **🎯 Goals**: six-odd high-level goals, each with what is
*Achieved* and what is *Still required*, citing item ids (`#150`, `#141f`).
It is the map a reader uses instead of 7 000 lines of items, so it is only
worth anything if it is current. The rule:

- **The edit that changes an item's status changes its goal too.** Closing,
  dropping, opening or re-scoping a top-level item — or a sub-item that a goal
  names — moves its id between the goal's *Still required* and *Achieved* lines
  (or adds it), in the **same edit**, and bumps the section's `Reviewed` date.
  A claim (`[ ]` → `[~]`) alone needs no goal edit.
- **Every open or in-progress top-level item is cited under exactly one goal.**
  A new item that fits none goes under *Unassigned*; starting a new goal is the
  user's call, so ask before adding one.
- **One sentence and a list of ids per line.** Detail, dates, run logs and
  claims stay in the item. When a goal's *Still required* empties, write `—`
  and say so in your report; do not delete the goal.
- **Prose only, never checkboxes** — a `- [ ]` there would be read as an item
  by `harness.py todo` and by the dispatcher.
- **It is checked.** `scripts/harness.py todo` prints a red `!` line, and
  `wt.sh verify` fails (`test_the_real_list_keeps_its_own_rules`), when an
  open or in-progress top-level item is cited by no goal, or when a done or
  dropped id still sits under *Still required* (a bullet, or a table's last
  column). Cite the parent id itself — `#120a–#120g` cites only `#120a` and
  `#120g`, never `#120`. Sub-items left unassigned are not checked; keep them
  honest by hand.

When a peer has moved ids in the Goals section since you read it, keep both
moves: each id ends up on the side its item's current state says.

`meridian report` still writes relative to the cwd: run it from the main
checkout, `(cd "$(dirname "$(git rev-parse --path-format=absolute
--git-common-dir)")" && meridian report "...")`, so the master sees it.
That writes only under `.meridian/`, which is ignored — not an edit to the
main checkout.

## Recording a problem

A substantial problem you will not fix inside your current item — a wrong
result, a flow or tool defect, a broken assumption, a gate that passed when it
should not have, a blocker — goes into `PROBLEMS.md` (a link into the private half, like `TODO.md`)
as a `P-NNNN` entry, edited in place and committed there with
`verilax-private/link-private.sh commit`. Not as a sentence in your final report, and not as a note inside a
TODO item: both are where problems have been lost. The entry is written for a
reader with no transcript, and carries the time and the commit it was seen at
(the file's template has the fields). A major blocker — one that outlives the
session or needs the user's decision — also gets a GitHub issue through
`scripts/problem-issue.sh P-NNNN`, run from the main checkout once the entry is
committed; never `gh issue create` directly, since issue text bypasses the
commit hooks. The script runs their checks on the text and refuses an entry that
names a session, a home path or an address: write the issue's public text to a
file and pass `--body-file <file>`. An issue's edit history keeps what an edit
removes, so the text has to be right when it is filed. Your final report lists every `P-*` you opened or resolved.

## Work that is already in the main checkout

The tree may still hold uncommitted work from before this workflow. If some of
it is **yours** (your session made it and still holds it):

```sh
scripts/wt.sh new <slug>
# in the worktree:
scripts/wt.sh adopt <path>...        # copies the main checkout's version of each path here
git add -A && git commit ...         # only once it is really yours and complete
scripts/wt.sh verify && scripts/wt.sh land
```

`land` then finds those paths in the main checkout already holding what it
lands, and carries them across, so the main checkout ends up clean for them.
If someone edited one of them there again since you adopted it, their newer
edit is carried on top as an uncommitted change. If it conflicts, `land`
refuses (exit 5).

If it is **not** yours, it is not yours to move, commit, revert or delete —
whatever it looks like. Ask the user.

## Before a heavy job: estimate its memory, and offload what does not fit

This host (91 GiB) is also the user's desktop. On 2026-10-19 it hung so hard
that not even a console login got through (TODO #127): #122's cva6-ara KLayout
front deck ran under `klayout-capped.sh` at `KLAYOUT_MEM_MAX=76G`, inside a user
slice whose `memory.high` is **72G** with swap uncapped (182 GB). Crossing
`memory.high` never kills anything. It throttles the *whole slice* and swaps
every neighbour out: the desktop, ssh, the login. The job's own scope had swap
off and stayed under its cap, so nothing ever ended it. **A per-job cap above
the slice's `memory.high` is no protection.**

So, before launching any stage that can grow large (synth, pnr, signoff/DRC,
a GDS merge, a model build):

1. **Estimate its peak** from the best evidence there is: the same stage's
   last log (KLayout prints `Memory: NNNNN.00M` per step; DRT-0267 prints MiB),
   a `[klayout-capped] done … peak_bytes=` line, the `MaxRSS` of a cluster run,
   a design's hw README, or the stage table in the cluster skill.
2. **≤ 48 GiB: run it locally if the design is a flagship**, through the host lease and
   under a cap that
   stays below the slice's `memory.high`
   (`cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/memory.high`). 48 GiB is
   what is left under 72G once the desktop and the agent fleet (~20 GiB) are
   paid for. A free lease means only that nothing else heavy is running, not
   that the job fits. **Flagships come first.** `TODO.md`'s G3 names one flagship per
   starting point. Their stages get this host and are dispatched first. Any other design's
   heavy stage goes to the cluster or the big-memory host even when it would fit here.
3. **> 48 GiB, or unknown for a SoC-size job: offload it to the cluster** (its
   own skill; `scripts/slurm/`, and for a block's route or finish
   `designs/xiangshan/hw/pnr/offload-route.sh`). Never run it locally, even
   with the lease free. An unknown peak for a full-SoC DRC deck, GDS merge,
   route or placement counts as too big.
4. **If that stage cannot run on the cluster yet**, which today is signoff
   (KLayout is absent there; see the cluster skill's "What runs there"), do not
   fall back to a local run over 48 GiB. Make the job smaller (split or tiled
   deck, metal subset: #77, #122), or extend the offload. The sibling project
   already ships its KLayout GDS merge to the cluster the same way the route
   goes. Otherwise stop and ask the user.

A stage that did run locally reports its measured peak, so that the next
estimate is a number rather than a guess. If the auto-mode classifier refuses a
cluster sync or submit, do not run the job locally instead. Hand the user the
exact commands.

## Everything else that used to be ritual

These stop being procedures and become facts of the worktree:

- **Commit-only-your-paths, temp-index commits, phantom-revert repairs:** not
  needed. Your index holds only your work.
- **A peer sweep landing your cold, green work:** cannot happen; it is on your
  branch, not in a shared tree. It lands when *you* land it — and only once the
  user has approved it, if the task is one they review.
- **A commit renaming a live run:** cannot happen. Every run reads a frozen
  copy, so a land into the main checkout and a `sync` of your own worktree both
  leave it alone. What a live run still holds is its build root: `land` does
  not fold into a design with a live run, and does not remove a worktree with
  one.
- **Testing a prospective commit in a detached worktree:** that is just
  `verify`.

## Housekeeping

- `scripts/wt.sh ls` — every worktree, its branch, commits ahead of/behind
  main, uncommitted count, and whether a run is live in it.
- `scripts/harness.py worktrees` — the same trees judged and listed in the
  order of a task's life: `empty`, `claimed` (a `todo-<id>` tree whose item is
  still `[~]`), `in progress` (or `live run`, `in use`), `unlanded`, `landed`,
  each with the step it implies; `landed` and `empty` are the ones `rm` may take. `harness.py report` prints it after the TODO burn-down.
- `scripts/wt.sh rm <slug>` removes a worktree whose branch is on `main` — what
  `land` does by itself unless `--keep`. It refuses one holding unlanded
  commits, uncommitted edits, untracked files the main checkout has no copy of,
  or a submodule that is dirty or at a commit only the worktree has; `--force`
  discards them and is for the user to ask for, never for you to reach for.
- Never `git stash` bare — the stash stack is shared by every worktree. Park
  work as a WIP commit on your branch instead.
- Never `git checkout main` or `git switch` in a worktree: `main` belongs to
  the main checkout, and git will refuse anyway.
- A worktree that is left behind is cheap. A worktree removed with work in it
  is not recoverable. When in doubt, leave it and say so.
