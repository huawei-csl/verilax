# The clean-room audit of `designs/mempool/`, 2026-11-12

`designs/mempool/` reproduces MemPool from its TC 2023 paper, and no
repository named after the design may be read (the tree's D-0001). "The paper"
is the published article and its arXiv version, including the arXiv source:
the plot data of Figs. 4 and 5 was read from it to compare against (D-0032).
The reference implementation was never read. The one breach found, a relay of
flow fixes through TODO text, is in the findings below; D-0036 records it.
`designs/mempool-pulp/` admits more sources. Facts may flow from the clean tree
to the pulp tree, never back (the user, 2026-10-27). The PreToolUse hook
`.agents/hooks/clean-room.py` enforced the second rule only for Edit and Write.
On 2026-11-12 a session's Bash edit reached the clean tree after it had read the
pulp tree. It was discarded before any commit. The user asked whether the clean
tree had been contaminated, and to tighten the guard.

## What was checked

1. **Every session transcript** under `~/.agents/projects/` (all sessions and
   their subagents) up to 2026-11-12: which sessions read files of the pulp tree
   and afterwards wrote the clean tree?
2. **Every line added to `designs/mempool/` in git**, in commit order: was it
   new to the clean tree and already present in the pulp tree?
   (`scripts/clean-room-audit.py --history`, below.)

## Findings

**No content from the upstream repository is in the clean tree**, and no session
read the pulp tree and then made an Edit or Write in the clean tree. The pulp
tree's own decisions that touch the shared lines cite the user and this
repository's runs, not the upstream source.

The one-way rule was still broken in form, through TODO.md rather than through
file reads:

| commit | what | route | verdict |
|---|---|---|---|
| `245ddd4` (#141f, 2026-11-05) | per-corner liberty names, the macro-cut source script, the RO cache as `fakeram7_128x512m` (`g_roc` in `mp_bank.sv`, `srams.cfg`, macro placement), `harden.sh` checks | The pulp tree's #148e fixed these on 11-04. #141f's TODO entry then described them ("Fix, as `mempool-pulp`'s copy now does…"), and session 43563dd0 rewrote them from that text without opening a pulp file. | A relay. The content is ORFS/yosys mechanics plus a macro cut the user chose again for this tree, from the paper's cache geometry. The clean tree owes a provenance line in D-0036 (TODO #141t). |
| `63525fe` (2026-11-03) | the tile SDC's `-reference_pin` port timing | Session eea5c53e measured it on this tree's own `3_place.odb` and wrote the Tcl into TODO #141f on 10-30. The pulp tree copied it on 11-02, and the clean tree applied it on 11-03. | Began in the clean tree. Not a leak. |
| `2b2fbc3f5`, `3e8f5e65d`, `d6c0444b1` | a generate loop and two matplotlib calls | Idioms, or a figure script the pulp tree had copied from the clean one. | Not a leak. |

The transcript pass also marked sessions that only *named* the pulp tree in
TODO text, or a peer's worktree. None of them wrote the clean tree from such a
read.

## The holes, and what closes them

| hole | before | now |
|---|---|---|
| Bash writes | A marked session could `sed -i`, redirect, `cp` or run an interpreter into `designs/mempool/`. | Refused when the command names the clean tree, or runs inside it, and can write. |
| Commits | Not checked. | `git add`/`commit`/`push` and `wt.sh land` are refused when the checkout's changes or branch touch `designs/mempool/`. |
| What marks a session | A tool call naming `designs/mempool-pulp`. | Naming **any** other design (`designs/<dir>/` for a design directory other than `mempool`, or a glob over `designs/`), or a recursive search rooted at the repo, a worktree or `designs/` (Grep, Glob, `grep -r`, `rg`, `git grep`, `find -exec`, `find \| xargs`). Commands that only list or print names (`ls`, `echo`) do not mark. |
| The TODO relay | A marked session could write another tree's fixes into #141 for a clean session to act on. | A marked session may not edit TODO #141's block (Edit, Write, or a Bash write naming `#141`). Findings go under the item of the tree that was read (#148). |
| The result | Not checked. | `scripts/clean-room-audit.py --range main..HEAD` is a `wt.sh verify` gate. It refuses a line that reaches `designs/mempool/` after the pulp tree had it, whatever route it took. Idioms and lines that began in the clean tree are cleared with a reason in `.agents/clean-room-allow.txt`. |

**Measured on the transcripts:** of the 17 sessions that ever wrote the clean
tree, 6 would have been marked before their first write. Each had read another
design (the pulp tree, xiangshan's pnr scripts, or a glob over every design's
reports), so the rule as the user stated it covers them. None was marked by a
search that stayed inside the clean tree or outside the repo. Tests:
`scripts/tests/test_clean_room.py`.

**Still open:** a subagent may carry its own session id, so its reads may not
mark its parent. And text a marked session writes anywhere other than #141's
block (a memory file, another item) can still be read by a clean session. The
audit gate is the backstop for both.

## Exceptions

- **2026-12-02, history only: the paper drafts.** `reports/paper/paper.tex` and `paper.pdf`
  (in this tree and in the pulp tree) were drafts built on the published paper's
  IEEE-copyright text; they had already left the tree on 2026-10-28. For the open-source
  release they were removed from every commit and replaced, where they stood, by
  `paper.txt`, a citation of the published paper (doi:10.1109/TC.2023.3307796). The commits
  that touched them carry a history note. A session marked for having named other designs
  made the change, with the owner's explicit approval. It removes material and adds a
  citation; no fact from another tree entered the clean tree, and nothing in the current
  tree changed.
