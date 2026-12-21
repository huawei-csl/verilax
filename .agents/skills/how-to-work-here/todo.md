# TODO.md and PROBLEMS.md, in detail

Reference for the `how-to-work-here` skill. Read it when you claim, close, add or
drop an item, move ids in the Goals, record a problem, or a commit of the list did
something you did not expect.

## The files are links

`TODO.md` and `PROBLEMS.md` are not tracked here. Each is a link into the private
half (`TODO.md -> verilax-private/TODO.md`), and `wt.sh new` puts the same link in
every worktree: one copy, shared by every session the moment it is saved. A status
change is an edit to that file plus a commit in the private repository; nothing
about it lands.

- **Edit through the link** — the Edit tool, or Python `read_text`/`write_text`.
  `sed -i` (any write-temp-then-rename) replaces the link with a detached file. If
  `ls -l TODO.md` shows a regular file: `diff verilax-private/TODO.md TODO.md`, carry
  the differences into the private file, then `ln -sfn verilax-private/TODO.md TODO.md`.
- **Read the item again right before you edit it.** A peer's close or wait that
  appeared meanwhile changes what is left to do. The Edit tool refuses a file changed since it
  was read: that is a lost race, never something to force. Status lines of items
  you do not own are never yours to change.
- **Commit with `verilax-private/link-private.sh commit -m …`** after every status
  change. It commits only the list files and the archive (`TODO-archive/`), under a lock —
  but the **whole** file, so
  a peer's uncommitted hunk rides along. When `git -C verilax-private diff TODO.md`
  shows hunks that are not yours, commit your hunk alone: under `flock
  .git/link-private.lock`, a private `GIT_INDEX_FILE`, `read-tree HEAD`, `git apply
  --cached mine.patch`, `write-tree`, `commit-tree -p HEAD`, `update-ref` — and first
  `scripts/harness.py todo-cap <(git show HEAD:TODO.md) <your TODO.md>`, the check
  `link-private.sh commit` runs (the cap, below). No agent
  trailers in its messages either. It never pushes.
- **Ids.** New items take the next free id and bump "Next free id" in the same
  edit; if you and a peer allocated the same `#N`, whoever saved second renumbers.

## Claim, wait, close

- **Claim — not in this file.** Meridian keeps claims in `.meridian/claims/<id>.json`
  (#236: 305 of 329 private commits in a week touched TODO.md, half of them claims and
  releases, and each reset meridian's back-off). A dispatched agent is claimed when it
  starts; an interactive session runs `meridian claim <id>` (`release <id>` to give it
  back); `meridian claims verilax` lists the holders. A claim holds while its `mer-`
  session lives, or while an interactive session's process lives and it has spoken in
  6 h; `report --state done` releases it. The box stays `[ ]` until the close. A `[~]`
  already in the file still counts as a claim; do not write new ones.
- **Waiting:** an item that can only wait carries one `(waiting: slurm|file|#id|user …)`
  field in its text (the skill's blocked-item rule); whoever picks it up deletes it
  first. A slurm field may end in `check-by YYYY-MM-DD`: from then (without one, 48 h
  after the line holding it was last committed) meridian dispatches a read-only progress
  check while the job runs, which rewrites the status line and moves the date (#237). Never on a parent naming its own sub-items: an open sub-item already holds its
  parent, and a lettered sub-item goes out only through its parent, so that wait holds
  them all (`verify` and meridian refuse it).
- **Recurring items** keep one cadence, `— every <hour|day|week|month>; last
  <date>`, updated by each run; `harness.py todo` prints a late one **OVERDUE**.
- **`▶ agent …` on a row** means meridian has an agent on that item now (its
  `mer-<project>-<id>` session, with the state and task the agent reported), or
  `▶ agent claimed: by …` a live holder of a claim in `.meridian/claims/`. An OVERDUE
  chore marked ▶ is being run: do not start a second run of it.
- **Waiting on the user:** one line under **🚧 NEEDS USER INPUT** —
  `- ⏳ YYYY-MM-DD HH:MM · #<id> · <what is asked>` (since when, local; the item it
  holds, or `no item`; the question). Add it when you stop for the user, remove it and
  write the decision into the item when answered. `harness.py todo` prints the list
  first; `verify` fails on an item `(waiting: user)` with no line, or a line whose
  items have all closed. A timer (`scripts/notify_user.py --install-timer`) messages
  the user once per line after 30 min, 08:00–18:00 Mon–Fri — agents never message
  the user themselves.
- **Close after you land:** `— done YYYY-MM-DD, <sha>: <one line>`, with the sha
  from `land`'s `landed:` line (main's, never your branch's). Several commits:
  name the last or list them. No tracked file changed: `no commit` in the sha's
  place; work only in the private half: `no commit in verilax: verilax-private
  <sha> …` (`no commit` first — `harness.py todo` checks the first hex word
  against main). `harness.py todo` and `wt.sh verify` fail on a close that names
  no commit or one main lacks. Session ids, meridian names and TODO ids never go
  into tracked files.
- **Dangling relative links in TODO.md are deliberate** — markers for trees not yet
  carried into this repository. Never "fix" them; a link gate is scoped to
  `designs/ scripts/ hdl/ toolchains/`.

## The archive, and the cap on an open item

`TODO.md` is the plan; the history is `TODO-archive/YYYY-MM.md` beside the private file,
one per month items closed in.

- **Closed items leave once a month** (#R8's fourth task): `scripts/harness.py
  todo-archive -n` says what would move, without `-n` it moves every `[x]`/`[-]` item whose
  block holds nothing open — a closed sub-item of an item that stays is filed under that
  item's id. It never touches #141's block (the clean-room hook bars most sessions from it).
  Do not archive by hand between runs; close in place as before.
- **An archived id stays allocated and resolves.** `harness.py todo` reads the archive: a
  Goals citation found nowhere, an id allocated twice, or an archived item still listed as
  *still required* is a problem. A need on an item that left is rewritten in place to
  `(needed #N — met)`, because meridian holds an item whose need is not in the file.
- **An open item is about 40 lines** of 100 columns: spec, sub-items, a **So far:**
  paragraph, and the **last** status line. Write a new status line in place of the last, not
  after it; older runs go to the archive's *Run logs moved out of open items* or the design's
  ITERATIONS. `harness.py todo` warns (`~`) past the cap, never fails.
- **Over 80 lines an open item takes no new lines** (the cap that bites). `link-private.sh
  commit` runs `harness.py todo-cap` and refuses a commit that grows an open top-level item
  already over 80 lines, or adds one born over it; an edit in place that keeps the size, a
  trim, or closing the item passes. Refused: trim the item first, as below, then add your
  line. A trim of an item you do not own is #R8's (a clean-room item's, #141's, is a clean
  session's); if the over-cap item is yours, the trim is yours. `TODO_CAP_SKIP=#N` lets one
  item through, and only when the user said so.
- **What leaves is summarised, not just cut.** A trim, or a status line you replace that
  recorded something achieved, folds into one `So far:` paragraph of 3–5 lines above the last
  status line: which sub-items and runs closed (ids and shas), the numbers that still hold, what
  was tried and abandoned and why, and where the full log went (`TODO-archive/YYYY-MM.md`, or
  the design's ITERATIONS). Rewrite the paragraph rather than appending to it. A reader of the
  item alone must learn what it has done, not only where it stands. #R3 is trimmed like the
  rest (user, 2026-12-21); #141 (clean-room) only by a session its hook allows.

## Keeping the Goals in step

`TODO.md` opens with **🎯 Goals**: six-odd goals, each with *Achieved* and *Still
required*, citing item ids. It is the map a reader uses instead of thousands of
lines of items.

- **The edit that changes an item's status changes its goal too.** Closing,
  dropping, opening or re-scoping a top-level item, or a sub-item a goal names,
  moves its id between *Still required* and *Achieved* in the same edit, and
  bumps the section's `Reviewed` date. A claim alone needs no goal edit.
- **Every open or in-progress top-level item is cited under exactly one goal.** One
  that fits none goes under *Unassigned*; a new goal is the user's call.
- **One sentence and a list of ids per line**, prose only — never checkboxes
  there. When *Still required* empties, write `—` and say so; never delete a goal.
- **It is checked:** `harness.py todo` prints a red `!` and `wt.sh verify` fails when
  an open item is cited by no goal or a done one sits under *Still required*. Cite
  the parent id itself (`#120a–#120g` cites only those two).
- **G3's rows are held to the boards.** A row whose *still required* is `—` fails
  the same way when its design's board (main checkout's `logs/stages.tsv` and the
  candidate `RESULTS.tsv` beside it) has a stage FAIL, MISSING, KILLED or PARTIAL,
  a stage its own `design.yaml` leaves `unserved`, or is not signed off by G3's bar
  (zero own-cell DRC violations, glsim pass, `pnr` closing outside its noise floor —
  the bar `signoff.sh` applies, `hdl/README.md`; a "DRC-clean" claim needs only the first two). The PARTIALs that are a stage's
  ceiling here (`signoff` without LVS, `ir-em` without dynamic analysis,
  report-only `drift`) do not count. An absent board, or an *achieved* cell saying
  "signed off", "DRC-clean" or "closed" over a board that is not, is a yellow `~`.
  Write what is left in the cell; never `—` past the board.
- A peer moved ids since you read it: keep both moves.

## Recording a problem

A substantial problem you will not fix inside your item — a wrong result, a flow or
tool defect, a broken assumption, a gate that passed when it should not have, a
blocker — becomes a `P-NNNN` entry in `PROBLEMS.md` (same link rules), written for
a reader with no transcript, with the time and commit it was seen at (the file's
template has the fields). **Every open entry is owned:** its `Related:`
cites an open or in-progress item that will fix it, and `verify` fails otherwise. A
recurring chore (`#R*`) finds problems but never owns one: it never closes, so a problem
it alone cited looked owned forever. An open entry no line of which changed in 21 days
(blame of the private file) is flagged `~` by `todo`: its owner writes what is known now,
or resolves it.
Closing an item that owns an open problem means handing the problem to another item
(or opening one) in the same edit, or resolving it; an entry sits under the section
its `Status:` says. Not a sentence in your final report, not a note in an
item. A major blocker (outlives the session, or needs the user's decision) also
gets a GitHub issue through `scripts/problem-issue.sh P-NNNN`, run from the main
checkout once the entry is committed — never `gh issue create`; for public text,
`--body-file <file>`. An issue's edit history keeps what an edit removes. Your
final report lists every `P-*` you opened or resolved.
