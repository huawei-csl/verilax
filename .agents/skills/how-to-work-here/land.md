# Worktrees and `land`, in detail

Reference for the `how-to-work-here` skill. Read it when you land, resolve a
conflict, adopt work from the main checkout, clean up worktrees, or when `land`
or a worktree surprised you.

## What a new worktree has, and lacks

`scripts/wt.sh new <slug>` (and, through the `WorktreeCreate` hook, `EnterWorktree`
with a `name`, `agent --worktree`, a subagent with `isolation: "worktree"`) gives
the tracked tree plus links to the host-local, gitignored things the gates and the
flow need (`.venv`, `hdl/scripts/local.env`, the forbidden-term list,
`verilax-private`, `docs/reports-internal`, the slurm env). It does **not** have:

- **Submodules.** `hdl/scripts/toolchains.sh` points `PYCIRCUIT_ROOT` and
  `ORFS_DIR` at the main checkout's when the worktree's are empty, and the run
  records which it used. Add one only when your task changes it or needs it at the
  pin: `scripts/wt.sh sub <path>` (offline, from the module store, ~1 s) or `new
  <slug> --sub <path>`. A fresh one has no `pycircuit` built.
- **Build roots** (`designs/*/build`). A run here starts cold. To measure what
  `main` holds, run in the main checkout; for an unlanded change accept the cold
  start or use the cluster. A build `cp`'d in is older than its checkout, so ORFS
  re-synthesises under `--from pnr`.
- **The nested design clone** that is its own repository (`designs/README.md` §
  "A design this repository does not carry"). Its work happens in a worktree of
  *its* repo.

Two ways to drive a worktree from a session: `EnterWorktree` (then Bash refuses
compound commands — one plain command per call, scripts written to the scratchpad)
or prefixing every Bash call with `cd <absolute worktree path> && …`.

## Commit and verify

The index is the worktree's own, so nothing of a peer's rides along. Hooks run on
every commit (forbidden terms, public checks, gitleaks); never `--no-verify`.
Messages read like `git log` here: a subject that states the finding, a body that
says why.

`verify` runs, against the committed tree, everything in README.md's "Gates"
except the design suites: the forbidden-term scan over every tracked file and your
commits, the public checks and secret scanners, `harness.py check`, `design.py
check`, `design-consistency.py check`, `ndf.py --design <d> check` for each NDF tree
the diff touches, and `pytest scripts/tests`. It refuses an uncommitted tree. A
change to a stage is proven by running the stage, not by these gates.

## What `land` does

1. rebases `wt/<slug>` onto the current local `main`;
2. re-runs `verify` if that changed the tree since the last stamp;
3. takes the land lock, re-checks that `main` has not moved (else back to 1);
4. fast-forwards `main`; the main checkout is updated with `git merge --ff-only`,
   which keeps unrelated uncommitted changes there. An uncommitted edit to a path
   you also land on is carried across with a 3-way merge and stays uncommitted on
   top (backups under `.git/wt-carry/`);
5. removes the worktree and its branch. Untracked (not ignored) files are copied
   into the main checkout first. A flow run's ignored board and records are
   **folded**: each record the main checkout lacks is copied with its build root
   (hardlinked, never over a newer file) and `flow_report.py` rebuilds the board.
   A variant's record (`--hdl spire`, under `designs/<d>/build/<variant>/`) is
   folded into the variant's own board, never the design's, and the filelists
   and synth/lec scripts carried with a build root are rewritten to name the main
   checkout. Folding by hand: `flow_report.py --run-dir <record>` already renders
   into the board its `meta.tsv`'s `design_build` names. A design with a live run in the main checkout is not folded, and that, a board
   that will not rebuild, or a path holding something different keeps the
   worktree; the next `land` or `rm` folds it. `land --keep` skips the removal
   (folding still happens).

### When `land` surprises you

- **Exit 5 with no real conflict:** read the lines above the verdict. A stale
  `.git/index.lock` (empty, old, `pgrep -x git` finds nothing) may be removed;
  then land again. Only a real conflicting path is the user's.
- **A green land exits 1:** the worktree, and your cwd with it, is gone; `pwd`
  fails. The `landed: main is now <sha>` line is the verdict. After `EnterWorktree`,
  call `ExitWorktree` (keep) and check `git log -1`.
- **A live run in the worktree:** a plain `land` deletes the tree under a detached
  run, which then dies writing into a deleted cwd. Check first (`pgrep -af <slug>`,
  `ls -l /proc/*/cwd`); land a claim or note from a separate worktree, or
  `--keep`.
- **Your own detached run writes records mid-session:** stage by path, not
  `add -A`, while it is live.
- **Generated output you will not commit from this worktree** (a campaign's
  `results/`) is copied into the main checkout as untracked files, and a later
  land that commits newer files at those paths then exits 5. Move such output to
  the scratchpad before landing, or write it there from the start.
- **`land` kept the worktree because of `designs/cva6-ara/hw/ara`:** anything
  that reads cva6-ara's sources runs `hw/syn/gen-sources.sh`, which applies
  `hw/ara-patches` to that submodule in place. Check the diff is only the
  patches, `git -C <wt>/designs/cva6-ara/hw/ara checkout -- .`, then `wt.sh rm`.

## After a land that changes what a board says

User rule, 2026-12-14: a land touching `designs/<d>/design.yaml` or
`designs/<d>/ndf/` leaves the design's main board as it was, because `land` folds
only run records. Run `scripts/flow.sh --design <d> --reuse -k --allow-missing` in
the main checkout afterwards so rows the change made invalid (a closed `Q-*` still
cited) do not stay up. It takes seconds when no heavy stage is stale; if heavy
stages are stale, `--reuse` would rerun them, so ask first.
- **A backgrounded `cd <worktree> && scripts/flow.sh …` once ran in the main
  checkout.** Launch as `W=<abs>; cd "$W" && git rev-parse --show-toplevel &&
  exec "$W/scripts/flow.sh" …`, and within a minute check the run header names
  `wt/<slug> @ <commit>`; if it names main, kill it at once.

## Resolving a conflict with a peer

A conflict means a peer landed first on the same lines. **You** own the
resolution: never abort, never ask them to redo theirs, never take a side
wholesale (`checkout --ours/--theirs` on a file is almost always wrong).

- Read what they landed: `git log -p $(git merge-base ORIG_HEAD main)..main -- <file>`.
- Keep **both** intents; where yours supersedes theirs, the commit message says so.
- NDF clause IDs, `D-`/`Q-` numbers and change-log entries collide the same way:
  the second lander renumbers and updates every reference.
- `git rebase --continue`, then `land` again; it re-verifies the merged result.

## Work that is already in the main checkout

If uncommitted work there is **yours** (your session made it and still holds it):

```sh
scripts/wt.sh new <slug>
scripts/wt.sh adopt <path>...        # in the worktree: copies the main checkout's version here
git add -A && git commit ...         # only once it is really yours and complete
scripts/wt.sh verify && scripts/wt.sh land
```

`land` then finds those paths already holding what it lands and leaves the main
checkout clean for them. If it is **not** yours, it is not yours to move, commit,
revert or delete. Ask the user.

## Housekeeping

- `scripts/wt.sh ls` — every worktree, ahead/behind, uncommitted count, live run.
- `scripts/harness.py worktrees` — the same trees judged (`empty`, `claimed`, `in
  progress`/`live run`, `unlanded`, `landed`), each with the step it implies.
  Who is in a tree: `tmux -L meridian ls`, `capture-pane -p -t mer-verilax-<item>`.
  Before saying a tool is missing, read README.md's "Making a change".
- `scripts/wt.sh rm <slug>` removes a landed worktree; it refuses unlanded commits,
  uncommitted edits, untracked files the main checkout lacks, a dirty submodule.
  `--force` discards them and is the user's to ask for.
- Never bare `git stash` (the stack is shared by every worktree; park work as a WIP
  commit), never `git checkout main` / `git switch` in a worktree.
- A worktree left behind is cheap; one removed with work in it is not recoverable.

## Rituals that are gone

Commit-only-your-paths, temp-index commits, phantom-revert repairs, intent-to-add
shields, a peer sweep landing your work, a commit renaming a live run `_moved_`,
testing a prospective commit in a detached worktree: all were the shared index's
failures. In a worktree they cannot happen, and `verify` is the prospective test.
