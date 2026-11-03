#!/usr/bin/env bash
# wt.sh — one worktree per agent, and one door onto main.
#
# Several agents work on this repository at once. When they share one working
# tree they share one index too: a peer's `git commit` lands your half-finished
# work, `git commit -- <paths>` takes a peer's edits to a file you both touched,
# and every commit renames whatever flow run is live in that tree. So nobody
# edits the main checkout. Each agent gets its own worktree on its own branch,
# commits there, verifies there, and lands through `land`, which is the only
# thing that moves `main`:
#
#   scripts/wt.sh new <slug> [--sub <path>]...   make .agents/worktrees/<slug> on wt/<slug>
#   scripts/wt.sh sub <path>...                  initialise submodules here, offline
#   scripts/wt.sh adopt <path>...                copy your in-flight edits out of the main checkout
#   scripts/wt.sh sync                           rebase this branch onto main
#   scripts/wt.sh verify                         run the gates; stamp the tree that passed
#   scripts/wt.sh land [--keep] [--no-queue]     sync, re-verify if main moved, fast-forward main,
#                                                then copy untracked files to the main checkout,
#                                                fold flow runs into its status boards (--keep too),
#                                                and remove this worktree (--keep: leave it).
#                                                Under a live run that reads what it lands, it
#                                                queues the fast-forward instead (exit 6)
#   scripts/wt.sh drain                          land every queued worktree whose run has ended
#   scripts/wt.sh kick                           start a detached drain if anything is queued
#   scripts/wt.sh ls                            every worktree, and where it stands
#   scripts/wt.sh rm <slug> [--force]            remove a landed worktree and its branch
#
# The agent's own worktrees (EnterWorktree, `agent --worktree`, a subagent's
# `isolation: "worktree"`) come through here too: `hook-create` and
# `hook-remove` are its WorktreeCreate and WorktreeRemove hooks, so every
# worktree is made from local main with the host-local links in place, and none
# is deleted while it holds work main does not have.
#
# `land` serialises on a lock in the common git dir, so two agents landing at
# once take turns, and the second rebases onto the first. It never pushes.
#
# Exit codes: 0 ok, 1 usage or state, 2 gate failed, 3 rebase stopped on a
# conflict, 4 a live flow run or experiment would be moved (--no-queue only),
# 5 the main checkout refused the fast-forward, 6 queued behind a live run.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die()  { printf 'wt: %s\n' "$*" >&2; exit "${WT_RC:-1}"; }
note() { printf 'wt: %s\n' "$*" >&2; }

COMMON=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || die "not in a git repository"
PRIMARY=$(dirname "$COMMON")                 # the main checkout: .git's parent
WT_ROOT="$PRIMARY/.agents/worktrees"
MAIN=main
WT_SELF=$(readlink -f "$0")
QUEUE="$COMMON/wt-land-queue"               # one file per queued land; <slug>.failed when a drain could not

# Host-local, gitignored things a fresh worktree lacks. Each is symlinked from
# the main checkout when it exists there AND the main checkout ignores it, so
# nothing a peer has merely not committed yet is ever linked (or hidden). The
# links are excluded again without a trailing slash, because a symlink is a
# file to git and `name/` matches directories only; that changes nothing in the
# main checkout, which already ignores each of them.
LINKS=(
  .venv
  hdl/scripts/local.env
  .githooks/forbidden-terms.local.txt
  verilax-private
  docs/reports-internal
  scripts/slurm/cluster.env
)

# Plus whatever the main checkout ignores under .agents/ — host-local skills
# are named nowhere public, so they are found, not listed. (Hooks and settings
# need no link: The agent runs them from the main checkout's
# $AGENT_PROJECT_DIR even inside a worktree.)
local_agent() {
  local d
  for d in "$PRIMARY"/.agents/* "$PRIMARY"/.agents/skills/*; do
    [ -e "$d" ] || continue
    d=${d#"$PRIMARY/"}
    case $d in .agents/worktrees|.agents/skills) continue ;; esac
    printf '%s\n' "$d"
  done
}

ignored_in_primary() { git -C "$PRIMARY" check-ignore -q --no-index -- "$1"; }

here_top() { git rev-parse --show-toplevel; }
in_linked_worktree() { [ "$(git rev-parse --path-format=absolute --git-dir)" != "$COMMON" ]; }
branch() { git symbolic-ref --quiet --short HEAD || true; }

need_worktree() {
  in_linked_worktree || die "run this inside an agent worktree, not the main checkout (scripts/wt.sh new <slug>)"
  [ -n "$(branch)" ] || die "HEAD is detached; land works on a wt/<slug> branch"
  [ "$(branch)" != "$MAIN" ] || die "this worktree has $MAIN checked out"
}

ensure_excluded() {
  local ex="$COMMON/info/exclude" p
  mkdir -p "$COMMON/info"; touch "$ex"
  for p in "$@"; do
    grep -qxF "/$p" "$ex" || printf '/%s\n' "$p" >> "$ex"
  done
}

link_host_local() {
  local top=$1 p links
  mapfile -t links < <(printf '%s\n' "${LINKS[@]}"; local_agent)
  for p in "${!links[@]}"; do ignored_in_primary "${links[$p]}" || unset "links[$p]"; done
  links=("${links[@]}")
  ensure_excluded "${links[@]}"
  for p in "${links[@]}"; do
    [ -e "$PRIMARY/$p" ] || [ -L "$PRIMARY/$p" ] || continue
    [ -e "$top/$p" ] || [ -L "$top/$p" ] && continue
    mkdir -p "$(dirname "$top/$p")"
    if [ -L "$PRIMARY/$p" ]; then
      cp -P "$PRIMARY/$p" "$top/$p"          # a relative link resolves the same way here
    else
      ln -s "$PRIMARY/$p" "$top/$p"
    fi
  done
}

sub_name() {  # sub_name <top> <path> -> the submodule's name in .gitmodules
  git -C "$1" config -f .gitmodules --get-regexp '^submodule\..*\.path$' |
    awk -v p="$2" '$2==p {sub(/^submodule\./,"",$1); sub(/\.path$/,"",$1); print $1}'
}

# Submodules from the main checkout's own module store: no network, objects
# hardlinked. A vendored one gets the same push/commit locks as in the main
# checkout, since its git dir here is new and has neither.
init_subs() {
  local top=$1; shift
  local p name
  for p in "$@"; do
    p=${p%/}
    name=$(sub_name "$top" "$p")
    [ -n "$name" ] || die "no submodule at $p (see .gitmodules)"
    [ -d "$COMMON/modules/$name" ] || die "$p is not initialised in the main checkout either"
    git -C "$top" -c protocol.file.allow=always -c "submodule.$name.url=$COMMON/modules/$name" \
        submodule update --init --quiet -- "$p"
    if git -C "$top" config -f .gitmodules "submodule.$name.ignore" >/dev/null; then
      (cd "$top" && .githooks/protect-submodule.sh "$p" >/dev/null)
    fi
    note "submodule $p at $(git -C "$top/$p" rev-parse --short HEAD)"
  done
}

# Live flow runs and experiments in a tree. Both snapshot the tree against
# HEAD at start and end, so moving that tree's HEAD mid-run renames the run
# `_moved_` and withdraws its numbers.
live_runs() {
  local top=$1 f pid
  for f in "$top"/designs/*/build*/.flow.pid "$top"/designs/*/build*/.experiment.pid \
           "$top"/build/*/.flow.pid "$top"/build/*/.experiment.pid; do
    [ -f "$f" ] || continue
    pid=$(cat "$f" 2>/dev/null) || continue
    [ -n "$pid" ] && grep -aqE 'flow\.sh|experiment\.py' "/proc/$pid/cmdline" 2>/dev/null &&
      printf '%s (pid %s)\n' "${f#"$top/"}" "$pid"
  done
  return 0
}

# The live runs in a tree that moving it from <from> to <to> would withdraw:
# those whose design's inputs the range touches (scripts/run_inputs.sh, the
# list flow.sh's end snapshot applies). The rest finish with their numbers
# standing, so agents can run the flow in the main checkout and peers still
# land. A run outside designs/<d>/ has no design to ask about, so it counts.
live_runs_hit() {
  local top=$1 from=$2 to=$3 line d
  local -a inputs
  [ -f "$PRIMARY/scripts/run_inputs.sh" ] && . "$PRIMARY/scripts/run_inputs.sh"
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    case $line in
      designs/*)
        d=${line#designs/}; d=${d%%/*}
        if declare -F run_inputs >/dev/null; then
          mapfile -t inputs < <(run_inputs "$d")
          [ -z "$(git diff --name-only "$from" "$to" -- "${inputs[@]}")" ] && continue
        fi ;;
    esac
    printf '%s\n' "$line"
  done < <(live_runs "$top")
  return 0
}

refuse_if_live() {
  local top=$1 what=$2 runs
  runs=$(live_runs "$top")
  [ -z "$runs" ] && return 0
  printf 'wt: %s has a live run; %s would rename it _moved_:\n%s\n' "$top" "$what" "$runs" >&2
  WT_RC=4 die "wait for it to finish (or ask the user), then run this again"
}

stamp_file() { printf '%s/wt-verified' "$(git rev-parse --path-format=absolute --git-dir)"; }

# ── gates ────────────────────────────────────────────────────────────────────
#
# All of README.md's "Gates" but the design suites, which need a design's
# generated build/ and are the agent's to run where it has one. Together they
# take well under a minute. Which NDF trees to lint is read off the diff.
run_gates() {
  local top base py d rc=0 msg
  top=$(here_top); cd "$top"
  base=$(git merge-base HEAD "$MAIN")
  py=python3; [ -x .venv/bin/python ] && py=.venv/bin/python

  local log; log=$(git rev-parse --path-format=absolute --git-dir)/wt-gate.log
  gate() {
    if "$@" >"$log" 2>&1; then note "ok    $*"
    else note "FAILED $*"; tail -n 40 "$log" >&2; rc=2; fi
  }

  gate .githooks/scan-forbidden.sh --all
  msg=$(mktemp); git log --format='%B' "$base..HEAD" > "$msg"
  gate .githooks/scan-forbidden.sh --file "$msg"; rm -f "$msg"
  gate "$py" scripts/harness.py check
  gate "$py" scripts/design.py check
  gate "$py" scripts/design-consistency.py check
  for d in $(git diff --name-only "$base" HEAD -- 'designs/*/ndf/*' | cut -d/ -f2 | sort -u); do
    [ -d "designs/$d/ndf" ] && gate "$py" scripts/ndf.py --design "$d" check
  done
  # The harness's own tree is outside designs/ on purpose (docs/ndf-harness D-0004),
  # so the glob above never sees it; it is linted by path.
  if [ -n "$(git diff --name-only "$base" HEAD -- docs/ndf-harness)" ]; then
    gate "$py" scripts/ndf.py --design docs/ndf-harness check
  fi
  gate "$py" -m pytest -q -p no:cacheprovider scripts/tests
  return $rc
}

cmd_verify() {
  need_worktree
  [ -z "$(git status --porcelain --untracked-files=no)" ] ||
    die "uncommitted changes; commit first — verify stamps a commit, not a working tree"
  if run_gates; then
    git rev-parse HEAD^{tree} > "$(stamp_file)"
    note "verified $(git rev-parse --short HEAD)"
  else
    rm -f "$(stamp_file)"
    WT_RC=2 die "a gate failed; fix it, commit, verify again"
  fi
}

# ── commands ─────────────────────────────────────────────────────────────────

cmd_new() {
  local slug=${1:-}; [ -n "$slug" ] || die "usage: wt.sh new <slug> [--sub <path>]..."
  shift
  [[ $slug =~ ^[A-Za-z0-9._-]+$ ]] || die "slug may hold letters, digits, . _ - only"
  local subs=() dir="$WT_ROOT/$slug" br="wt/$slug"
  while [ $# -gt 0 ]; do
    case $1 in --sub) subs+=("${2:?--sub needs a path}"); shift 2 ;; *) die "unknown option $1" ;; esac
  done
  [ -e "$dir" ] && die "$dir exists; pick another slug or scripts/wt.sh rm $slug"
  git show-ref --verify --quiet "refs/heads/$br" && die "branch $br exists; pick another slug"
  git -C "$PRIMARY" worktree add --quiet -b "$br" "$dir" "$MAIN"
  link_host_local "$dir"
  [ ${#subs[@]} -gt 0 ] && init_subs "$dir" "${subs[@]}"
  note "worktree $dir on $br from $MAIN@$(git rev-parse --short "$MAIN")"
  printf '%s\n' "$dir"
}

cmd_sub() { need_worktree; [ $# -gt 0 ] || die "usage: wt.sh sub <path>..."; init_subs "$(here_top)" "$@"; }

cmd_sync() {
  need_worktree
  local top; top=$(here_top)
  [ -d "$(git rev-parse --git-path rebase-merge)" ] || [ -d "$(git rev-parse --git-path rebase-apply)" ] &&
    die "a rebase is in progress: resolve, 'git add', 'git rebase --continue', then sync again"
  [ -z "$(git status --porcelain --untracked-files=no)" ] || die "uncommitted changes; commit (or stash) first"
  if git merge-base --is-ancestor "$MAIN" HEAD; then note "already on top of $MAIN"; return 0; fi
  refuse_if_live "$top" "rebasing this worktree"
  if ! git rebase --quiet "$MAIN"; then
    printf '%s\n' "wt: rebase onto $MAIN stopped on a conflict in:" >&2
    git diff --name-only --diff-filter=U | sed 's/^/  /' >&2
    WT_RC=3 die "resolve each file keeping BOTH sides' intent, 'git add' it, 'git rebase --continue', then run land again"
  fi
  note "rebased onto $MAIN@$(git rev-parse --short "$MAIN")"
}

# The fast-forward refuses any path the main checkout holds uncommitted edits
# to — and TODO.md, README.md and friends nearly always hold some, a peer's
# claim line or the user's half-written paragraph. Refusing on those would mean
# nothing that touches a shared file could land until every peer had. So the
# edits are carried across the fast-forward, file by file, the way `git stash;
# git merge; git stash pop` would, but without the shared stash stack:
#
#   for each path both the landing range changes and the main checkout has
#   modified (unstaged, staged or untracked), 3-way merge the working copy and
#   the staged copy onto the landing blob with `git merge-file`. Any conflict,
#   any add/delete or symlink it cannot reason about, and nothing is touched.
#   Otherwise: back up the working copies under $COMMON/wt-carry/, check none
#   changed since they were read, reset the paths, fast-forward, and write the
#   merged working copy and staged copy back.
#
# The owner's edit survives on top of the new commit, still uncommitted and
# still theirs. The one window is the milliseconds between the re-check and the
# reset; the backup covers it.
carry_forward() {
  local old=$1 new=$2 p O N I L Mw Mi mode tmp bk n=0
  local -a plan=()
  tmp=$(mktemp -d)
  merge3() {  # merge3 <cur-blob-or-file> <base-blob> <other-blob> -> blob id, or fail
    local cur=$1
    [ -f "$cur" ] || { git cat-file blob "$cur" > "$tmp/cur"; cur=$tmp/cur; }
    git cat-file blob "$2" > "$tmp/base"; git cat-file blob "$3" > "$tmp/other"
    cp "$cur" "$tmp/merged"
    git merge-file -q "$tmp/merged" "$tmp/base" "$tmp/other" || return 1
    git hash-object -w "$tmp/merged"
  }
  while IFS= read -r p; do
    [ -n "$p" ] || continue
    O=$(git rev-parse --quiet --verify "$old:$p" || true)
    N=$(git rev-parse --quiet --verify "$new:$p" || true)
    I=$(git -C "$PRIMARY" ls-files -s -- "$p" | awk '{print $2}')
    # A submodule the main checkout already stages at the commit that lands has
    # nothing to carry: the fast-forward keeps an index entry equal to its
    # target, and the directory behind it is the submodule's own checkout.
    if [ -n "$N" ] && [ "$I" = "$N" ] &&
       [ "$(git ls-tree "$new" -- "$p" | awk '{print $1}')" = 160000 ]; then
      continue
    fi
    if [ -L "$PRIMARY/$p" ] || { [ -e "$PRIMARY/$p" ] && [ ! -f "$PRIMARY/$p" ]; }; then
      note "cannot carry $p: not a regular file"; rm -rf "$tmp"; return 1
    fi
    L=gone; [ -f "$PRIMARY/$p" ] && L=$(git -C "$PRIMARY" hash-object --path="$p" -- "$p")
    if [ -z "$O" ] || [ -z "$N" ] || [ "$L" = gone ]; then
      # An add or a delete on either side: carry it only when both sides agree.
      if [ "$L" = "${N:-gone}" ] && { [ -z "$I" ] || [ "$I" = "$O" ] || [ "$I" = "$N" ]; }; then
        plan+=("$p	$L	${N:-gone}	$L"); continue
      fi
      note "cannot carry $p: added or deleted on one side only"; rm -rf "$tmp"; return 1
    fi
    case $L in "$O"|"$N") Mw=$N ;; *) Mw=$(merge3 "$PRIMARY/$p" "$O" "$N") ||
      { note "cannot carry $p: the main checkout's edit conflicts with what lands"; rm -rf "$tmp"; return 1; } ;; esac
    case ${I:-$O} in "$O"|"$N") Mi=$N ;; "$L") Mi=$Mw ;; *) Mi=$(merge3 "$I" "$O" "$N") ||
      { note "cannot carry $p: its staged copy conflicts with what lands"; rm -rf "$tmp"; return 1; } ;; esac
    plan+=("$p	$Mw	$Mi	$L")
  done < <(comm -12 <(git diff --name-only "$old" "$new" | sort) \
                    <({ git -C "$PRIMARY" diff --name-only
                        git -C "$PRIMARY" diff --cached --name-only
                        git -C "$PRIMARY" ls-files --others --exclude-standard; } | sort -u))
  rm -rf "$tmp"
  [ ${#plan[@]} -gt 0 ] || return 1

  bk="$COMMON/wt-carry/$(date +%Y%m%d-%H%M%S)-$$"
  local -a paths=()
  for line in "${plan[@]}"; do
    IFS=$'\t' read -r p Mw Mi L <<<"$line"
    paths+=("$p")
    if [ "$L" != gone ]; then
      [ "$(git -C "$PRIMARY" hash-object --path="$p" -- "$p")" = "$L" ] ||
        { note "$p changed while landing; not touching it"; return 1; }
      mkdir -p "$(dirname "$bk/$p")"; cp -p "$PRIMARY/$p" "$bk/$p"
    fi
  done
  # Back to the old commit's state for exactly these paths, so the
  # fast-forward has nothing in its way; then the merged copies go back on top.
  for p in "${paths[@]}"; do
    if git cat-file -e "$old:$p" 2>/dev/null; then
      git -C "$PRIMARY" restore --source="$old" --staged --worktree -- "$p"
    else
      git -C "$PRIMARY" rm -q --cached --ignore-unmatch -- "$p"; rm -f "$PRIMARY/$p"
    fi
  done
  if ! git -C "$PRIMARY" merge --ff-only --quiet "$new" >&2; then
    for p in "${paths[@]}"; do [ -f "$bk/$p" ] && cp -p "$bk/$p" "$PRIMARY/$p"; done
    note "fast-forward still refused; working copies restored from $bk (staged copies of these paths are now unstaged)"
    return 1
  fi
  for line in "${plan[@]}"; do
    IFS=$'\t' read -r p Mw Mi L <<<"$line"
    [ "$Mw" = gone ] && continue
    mode=$(git ls-tree "$new" -- "$p" | awk '{print $1}'); mode=${mode:-100644}
    git cat-file blob "$Mw" > "$PRIMARY/$p"
    [ "$mode" = 100755 ] && chmod +x "$PRIMARY/$p"
    [ "$Mi" = gone ] || git -C "$PRIMARY" update-index --cacheinfo "$mode,$Mi,$p"
    [ "$Mw" != "$(git rev-parse "$new:$p" 2>/dev/null)" ] && n=$((n + 1))
  done
  if [ $n -gt 0 ]; then
    note "carried $n uncommitted edit(s) in the main checkout across the fast-forward (backup: ${bk#"$PRIMARY/"})"
  else
    note "the main checkout already held what landed for ${#plan[@]} path(s); they are clean there now"
  fi
  return 0
}

cmd_adopt() {
  need_worktree
  [ $# -gt 0 ] || die "usage: wt.sh adopt <path>..."
  local top p; top=$(here_top)
  for p in "$@"; do
    p=${p%/}
    if [ -e "$PRIMARY/$p" ] || [ -L "$PRIMARY/$p" ]; then
      mkdir -p "$(dirname "$top/$p")"; rm -rf "${top:?}/$p"; cp -a "$PRIMARY/$p" "$top/$p"
    elif git ls-files --error-unmatch -- "$p" >/dev/null 2>&1; then
      git rm -rq -- "$p"
    else
      die "$p is in neither checkout"
    fi
    note "adopted $p"
  done
  note "the main checkout keeps its copy; land carries it across, and it then matches what landed"
}

cmd_land() {
  local keep=0 queue=1 a
  for a in "$@"; do
    case $a in --keep) keep=1 ;; --no-queue) queue=0 ;; *) die "usage: wt.sh land [--keep] [--no-queue]" ;; esac
  done
  need_worktree
  local top br head old tries=0 stamp
  top=$(here_top); br=$(branch)
  [ -z "$(git status --porcelain --untracked-files=no)" ] || die "uncommitted changes; commit first"
  if git merge-base --is-ancestor HEAD "$MAIN"; then
    note "nothing to land: $br has no commits $MAIN lacks"
    finish_worktree "$top" "$br" "$keep"; return 0
  fi

  exec 9>"$COMMON/wt-land.lock"
  while :; do
    tries=$((tries + 1)); [ $tries -le 5 ] || die "main kept moving; try again"
    cmd_sync
    stamp=$(cat "$(stamp_file)" 2>/dev/null || true)
    if [ "$stamp" != "$(git rev-parse HEAD^{tree})" ]; then
      note "this tree has not passed verify (new commits, or main moved underneath) — verifying"
      cmd_verify
    fi
    note "waiting for the land lock"
    flock 9
    old=$(git rev-parse "$MAIN")
    if ! git merge-base --is-ancestor "$old" HEAD; then
      flock -u 9; note "$MAIN moved to $(git rev-parse --short "$old") meanwhile; going round again"; continue
    fi
    head=$(git rev-parse HEAD)
    if [ "$(git -C "$PRIMARY" symbolic-ref --quiet --short HEAD || true)" = "$MAIN" ]; then
      local hit; hit=$(live_runs_hit "$PRIMARY" "$old" "$head")
      if [ -n "$hit" ]; then
        printf 'wt: the main checkout has a live run whose inputs this lands on; moving %s would rename it _moved_:\n%s\n' "$MAIN" "$hit" >&2
        [ $queue = 1 ] || WT_RC=4 die "wait for it to finish (or ask the user), then land again"
        flock -u 9
        queue_land "$top" "$br" "$keep" "$hit"
        WT_RC=6 die "queued: rebased and verified; $MAIN moves when the run ends (scripts/wt.sh drain, run by flow.sh on exit). Commit nothing more here; that would land with it"
      fi
      [ -z "$(live_runs "$PRIMARY")" ] ||
        note "runs live in the main checkout read none of what this lands; they carry on"
      # A fast-forward keeps every unrelated local change in the main checkout,
      # staged or not, and refuses rather than overwrite one it would touch.
      if ! out=$(git -C "$PRIMARY" merge --ff-only --quiet "$head" 2>&1) && ! carry_forward "$old" "$head"; then
        flock -u 9
        printf '%s\n' "$out" >&2
        WT_RC=5 die "the main checkout has uncommitted edits that conflict with what this lands. $MAIN did not move. Tell the user which paths; do not touch the main checkout's files."
      fi
    else
      git update-ref "refs/heads/$MAIN" "$head" "$old"
    fi
    flock -u 9
    break
  done
  note "landed: $MAIN is now $(git rev-parse --short "$MAIN") ($(git rev-list --count "$old..$head") commit(s) from $br). Not pushed."
  rm -f "$QUEUE/${br#wt/}" "$QUEUE/${br#wt/}.failed"
  finish_worktree "$top" "$br" "$keep"
  kick_drain
}

# ── the land queue ───────────────────────────────────────────────────────────
#
# A run in the main checkout snapshots the tree at its start and end, so `land`
# must not move main under a run that reads what it lands (live_runs_hit). Most
# lands touch scripts/, which every run reads, and runs last hours: refusing
# meant nearly every land waited on someone's run. So the refusal became a
# queue. The rebase and the gates are done at once; only the fast-forward
# waits. `drain` runs `land` again for each entry — flow.sh starts it when a run
# exits, and every green land starts one too, which covers a run killed -9.
# A land that is still blocked queues itself again; one that fails (a rebase
# conflict after main moved, a gate) leaves <slug>.failed with its output, the
# rebase aborted, and `harness.py worktrees` shows it to the owner.
queue_land() {
  local top=$1 br=$2 keep=$3 hit=$4 slug=${2#wt/} tmp
  mkdir -p "$QUEUE"
  tmp=$(mktemp "$QUEUE/.tmp.XXXXXX")
  printf '%s\t%s\t%s\t%s\n' "$top" "$keep" "$(date -Is)" "$(printf '%s' "$hit" | tr '\n' ';')" > "$tmp"
  mv -f "$tmp" "$QUEUE/$slug"
  rm -f "$QUEUE/$slug.failed"
}

# Detached, so it outlives the shell that starts it and holds no terminal.
kick_drain() {
  [ -n "${WT_DRAINING:-}" ] && return 0
  compgen -G "$QUEUE/[!.]*" >/dev/null || return 0
  ( cd "$PRIMARY" && setsid nohup bash "$WT_SELF" drain --if-free \
      >>"$QUEUE/.drain.log" 2>&1 </dev/null & ) || true
  return 0
}

cmd_drain() {
  mkdir -p "$QUEUE"
  exec 8>"$QUEUE/.lock"
  # A kicked drain gives way to one already running; one asked for by hand waits for it.
  if [ "${1:-}" = --if-free ]; then flock -n 8 || { note "a drain is already running"; return 0; }; else flock 8; fi
  export WT_DRAINING=1
  local f slug top keep out rc
  for f in "$QUEUE"/*; do
    [ -f "$f" ] || continue
    slug=${f##*/}
    case $slug in *.failed) continue ;; esac
    IFS=$'\t' read -r top keep _ _ < "$f" || { rm -f "$f"; continue; }
    note "$(date -Is) draining $slug"
    if [ ! -d "$top" ] || ! git show-ref --verify --quiet "refs/heads/wt/$slug"; then
      note "$slug: worktree or branch gone; dropped"; rm -f "$f"; continue
    fi
    rm -f "$f"                              # land queues it again if it is still blocked
    rc=0
    out=$(cd "$top" && bash "$WT_SELF" land $([ "$keep" = 1 ] && echo --keep) 2>&1) || rc=$?
    printf '%s\n' "$out" | sed "s/^/  [$slug] /" >&2
    case $rc in
      0|6) ;;
      *) if [ -d "$top" ] && { [ -d "$(git -C "$top" rev-parse --git-path rebase-merge)" ] ||
                               [ -d "$(git -C "$top" rev-parse --git-path rebase-apply)" ]; }; then
           git -C "$top" rebase --abort 2>/dev/null || true
         fi
         printf 'exit %s at %s; the rebase, if any, was aborted. Run scripts/wt.sh land in %s yourself.\n%s\n' \
           "$rc" "$(date -Is)" "$top" "$out" > "$QUEUE/$slug.failed"
         note "$slug: queued land failed (exit $rc); see $QUEUE/$slug.failed" ;;
    esac
  done
  return 0
}

# Untracked files in a worktree (not ignored ones: builds, the host-local
# links) go to the main checkout before the worktree is removed, so removing it
# loses nothing. A path the main checkout already holds is left alone when it is
# identical; when it differs, nothing is copied at all and the caller keeps the
# worktree. The copies arrive untracked, for the user to commit or delete.
carry_untracked() {
  local top=$1 p d
  local -a files clash=()
  mapfile -d '' -t files < <(git -C "$top" ls-files -z --others --exclude-standard)
  [ ${#files[@]} -gt 0 ] || return 0
  for p in "${files[@]}"; do
    d=$(dirname "$PRIMARY/$p")
    while [ ! -e "$d" ] && [ "$d" != "$PRIMARY" ]; do d=$(dirname "$d"); done
    if [ ! -d "$d" ]; then clash+=("$p")
    elif [ -e "$PRIMARY/$p" ] || [ -L "$PRIMARY/$p" ]; then
      cmp -s "$top/$p" "$PRIMARY/$p" || clash+=("$p")
    fi
  done
  if [ ${#clash[@]} -gt 0 ]; then
    note "untracked files here differ from what the main checkout has at the same path; copied none:"
    printf '  %s\n' "${clash[@]}" >&2
    return 1
  fi
  local -a copied=()
  for p in "${files[@]}"; do
    [ -e "$PRIMARY/$p" ] || [ -L "$PRIMARY/$p" ] && continue
    mkdir -p "$(dirname "$PRIMARY/$p")"; cp -a "$top/$p" "$PRIMARY/$p"; copied+=("$p")
  done
  if [ ${#copied[@]} -gt 0 ]; then
    note "copied ${#copied[@]} untracked file(s) to the main checkout, where they stay untracked:"
    printf '  %s\n' "${copied[@]}" >&2
  fi
  return 0
}

# A flow run writes its board and its run record under designs/*/reports/status/,
# which is ignored, so carry_untracked passes them by and removing the worktree
# lost them: #124e's 250 ps run landed and main's board still showed 600 ps
# (TODO #126). So every record the main checkout has not folded is folded into
# its board there, the way scripts/slurm/pull.sh folds a cluster's: the record
# and its patch, its design's build root (never over a newer file), then
# flow_report.py rebuilds the board over the main checkout's files. Oldest
# first; a row is never replaced by an older one.
unfolded_runs() {
  local top=$1 r d
  for r in "$top"/designs/*/reports/status/logs/runs/*/; do
    [ -f "$r/meta.tsv" ] || continue
    r=${r%/}; r=${r#"$top/"}
    [ -e "$PRIMARY/$r/.folded" ] && continue
    d=$(awk -F'\t' '$1=="date"{print $2}' "$top/$r/meta.tsv" | tail -1)
    printf '%s\t%s\n' "${d:-0}" "$r"
  done | sort | cut -f2
}

fold_runs() {
  local top=$1 r design build py rc=0
  local -a runs
  mapfile -t runs < <(unfolded_runs "$top")
  [ ${#runs[@]} -gt 0 ] || return 0
  py=python3; [ -x "$PRIMARY/.venv/bin/python" ] && py=$PRIMARY/.venv/bin/python
  for r in "${runs[@]}"; do
    design=${r%%/reports/status/*}
    # A design whose run is live in the main checkout is writing that board
    # and that build root now; its records wait for the next land or rm.
    if live_runs "$PRIMARY" | grep -qF "$design/"; then
      note "${r##*/}: $design has a live run in the main checkout; not folded yet"; rc=1; continue
    fi
    mkdir -p "$PRIMARY/$r" "$PRIMARY/${r%/runs/*}/patches"
    rsync -a --exclude .folded "$top/$r/" "$PRIMARY/$r/"
    [ -d "$top/${r%/runs/*}/patches" ] &&
      rsync -a --ignore-existing "$top/${r%/runs/*}/patches/" "$PRIMARY/${r%/runs/*}/patches/"
    # The whole build root, not the MANIFEST's files: the MANIFEST does not
    # list pnr's or signoff's outputs, flow_report.py reads them from the build
    # tree, and #126b's fold so left 2026-10-05's 1710 MHz under the new run's
    # date. A newer file in the main checkout wins; the rest are hardlinked,
    # since the worktree is removed next. Verilator's obj_dir is a cache, not a
    # result, and its makefiles name the worktree's absolute paths: carried
    # over, the next build in main asks make for a file the removed worktree
    # held (fir10ghz's impl-gate, 2026-10-23). It rebuilds there instead.
    # ORFS's klayout.lyt names its LEFs by a path relative to the tree it was
    # written in, three directories deeper in a worktree, so in main it climbs
    # past the home directory (fir10ghz's GDS merge, the same day). ORFS
    # regenerates it when it is missing. And no symlink is carried at all: a
    # worktree's build root links into other worktrees and the main checkout,
    # and on 2026-10-23 #122's land wrote 106 links into a removed worktree
    # over main's real cva6-ara pnr results (6_final.gds among them).
    build=$(awk -F'\t' '$1=="design_build"{print $2}' "$top/$r/meta.tsv" | tail -1)
    case $build in
      "" | /* | *..*) note "${r##*/}: no build root inside the worktree to carry ('$build')" ;;
      *) [ ! -d "$top/$build" ] ||
           rsync -a --update --exclude .flow.pid --exclude .experiment.pid --exclude obj_dir/ --exclude klayout.lyt --no-links \
             --link-dest="$top/$build/" "$top/$build/" "$PRIMARY/$build/" ||
           note "${r##*/}: some of $build could not be copied"
         # A Verilator build directory by another name (cva6-ara's build/sim)
         # carries the same paths. Its make state goes, so the next build in
         # main starts clean; its results (logs, traces) stay.
         grep -rlI --include='*.d' --include='*.mk' -F "$top/" "$PRIMARY/$build" 2>/dev/null |
           xargs -r -n1 dirname | sort -u | while IFS= read -r dir; do
             find "$dir" -maxdepth 1 -type f \( -name '*.d' -o -name '*.mk' -o -name '*.o' -o -name '*.a' \) -delete
           done ;;
    esac
    if "$py" "$PRIMARY/scripts/flow_report.py" --run-dir "$PRIMARY/$r" --repo "$PRIMARY" \
         --out-dir "$PRIMARY/$design/reports/status" >/dev/null 2>&1; then
      : > "$PRIMARY/$r/.folded"
      note "folded ${r##*/} into $design/reports/status/status.md"
    else
      note "${r##*/}: $design's board could not be rebuilt from this record"; rc=1
    fi
  done
  return $rc
}

# A landed worktree has done its job: its untracked files go to the main
# checkout, then it goes with its branch. Anything in the way keeps it on disk,
# and says why; main has moved either way.
finish_worktree() {
  local top=$1 br=$2 keep=$3 slug=${2#wt/}
  # Every land folds, --keep too: a worktree kept for weeks otherwise holds the
  # only record of its runs, and main's boards go stale behind it.
  fold_runs "$top" || note "some run records here are not folded yet; the next land or rm folds them"
  if [ "$keep" = 1 ]; then note "kept $top (--keep); scripts/wt.sh rm $slug when done"; return 0; fi
  [ "$top" = "$WT_ROOT/$slug" ] || { note "kept $top: not $WT_ROOT/$slug, so not wt.sh's to remove"; return 0; }
  # What would make rm refuse is checked before anything is copied, so a
  # refusal never leaves the untracked files in both trees.
  local subs runs; subs=$(checked_out_subs "$top"); runs=$(live_runs "$top")
  [ -z "$runs" ] || note "a run is live here: $runs"
  if [ -z "$runs" ] && { [ -z "$subs" ] || ( subs_disposable "$top" "$subs" ); } &&
     carry_untracked "$top" && ( cmd_rm "$slug" ); then
    note "this worktree is gone, and your shell's directory with it. More work: scripts/wt.sh new <slug> — never the main checkout"
  else
    note "kept $top; resolve the above, then scripts/wt.sh rm $slug"
  fi
}

cmd_ls() {
  local path="" head="" br="" line
  while IFS= read -r line; do
    case $line in
      worktree\ *) path=${line#worktree } ;;
      HEAD\ *) head=${line#HEAD } ;;
      branch\ *) br=${line#branch refs/heads/} ;;
      detached) br="(detached)" ;;
      "")
        [ -n "$path" ] || continue
        local ahead behind dirty
        ahead=$(git rev-list --count "$MAIN..$head"); behind=$(git rev-list --count "$head..$MAIN")
        dirty=$(git -C "$path" status --porcelain --untracked-files=no 2>/dev/null | wc -l)
        printf '%-50s %-24s +%-3s -%-4s %s dirty%s\n' "${path#"$PRIMARY/"}" "$br" "$ahead" "$behind" "$dirty" \
          "$([ -n "$(live_runs "$path")" ] && echo '  LIVE RUN')"
        path="" head="" br="" ;;
    esac
  done < <(git worktree list --porcelain; echo)
  return 0
}

cmd_rm() {
  local slug=${1:-} force=0; [ -n "$slug" ] || die "usage: wt.sh rm <slug> [--force]"
  [ "${2:-}" = --force ] && force=1
  local dir="$WT_ROOT/$slug" br="wt/$slug"
  [ -d "$dir" ] || die "no worktree at $dir"
  local subs untracked lost
  subs=$(checked_out_subs "$dir"); untracked=$(git -C "$dir" ls-files --others --exclude-standard)
  if [ $force = 0 ]; then
    git merge-base --is-ancestor "$br" "$MAIN" || die "$br has commits not on $MAIN; land it, or --force to discard them"
    [ -z "$(git -C "$dir" status --porcelain --untracked-files=no)" ] || die "$dir has uncommitted changes; --force discards them"
    lost=$(while IFS= read -r p; do
             [ -n "$p" ] && ! cmp -s "$dir/$p" "$PRIMARY/$p" && printf '  %s\n' "$p"
           done <<<"$untracked"; true)
    [ -z "$lost" ] ||
      die "$dir has untracked files the main checkout lacks (land copies them there); --force discards them:
$lost"
    [ -z "$subs" ] || subs_disposable "$dir" "$subs"
  fi
  [ -z "$(live_runs "$dir")" ] || die "$dir has a live run"
  [ $force = 1 ] || fold_runs "$dir" ||
    die "$dir holds flow results the main checkout's status board lacks; run this again once that is fixed, or --force to discard them"
  # git will not remove a worktree with a submodule checked out, clean or not,
  # or with untracked files, without --force. The checks above are what make
  # that --force safe: each submodule is disposable, each file has a copy.
  git -C "$PRIMARY" worktree remove $({ [ $force = 1 ] || [ -n "$subs$untracked" ]; } && echo --force) "$dir" ||
    die "git would not remove $dir"
  git -C "$PRIMARY" branch -q $([ $force = 1 ] && echo -D || echo -d) "$br"
  note "removed $dir and $br"
}

# A submodule checkout in a worktree has its own git dir, which goes with the
# worktree. So each must be clean, at the commit the superproject records, and
# that commit must be in the main checkout's module store.
subs_disposable() {
  local dir=$1 line sha p name
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    read -r sha p _ <<<"${line:1}"
    case ${line:0:1} in " ") ;; *) die "$dir/$p is not at the commit $dir records; --force discards it" ;; esac
    [ -z "$(git -C "$dir/$p" status --porcelain)" ] || die "$dir/$p has uncommitted or untracked files; --force discards them"
    name=$(sub_name "$dir" "$p")
    git --git-dir="$COMMON/modules/$name" cat-file -e "$sha^{commit}" 2>/dev/null ||
      die "$dir/$p is at ${sha:0:9}, which the main checkout's module store lacks; --force discards it"
  done <<<"$2"
}

checked_out_subs() { git -C "$1" submodule status 2>/dev/null | grep -v '^-' || true; }

# The agent's WorktreeCreate hook: JSON on stdin, the new path on stdout.
cmd_hook_create() {
  local name
  name=$(jq -r '.name // empty' | tr '/' '-')
  [ -n "$name" ] || name="agent-$(date +%m%d-%H%M%S)"
  cmd_new "$name"
}

# The agent's WorktreeRemove hook. Removes only what has nothing to lose;
# anything else stays on disk, and the exit status says it did.
cmd_hook_remove() {
  local path slug
  path=$(jq -r '.worktree_path // empty')
  case $path in "$WT_ROOT"/*) slug=${path#"$WT_ROOT/"} ;; *) die "not a wt.sh worktree: $path" ;; esac
  [ -d "$path" ] || { git -C "$PRIMARY" worktree prune; return 0; }
  ( cmd_rm "$slug" ) || die "kept $path: it holds work $MAIN does not have. Land it (scripts/wt.sh land), or 'scripts/wt.sh rm $slug --force' to discard it"
}

case ${1:-} in
  new) shift; cmd_new "$@" ;;
  sub) shift; cmd_sub "$@" ;;
  adopt) shift; cmd_adopt "$@" ;;
  sync) shift; cmd_sync ;;
  verify) shift; cmd_verify "$@" ;;
  land) shift; cmd_land "$@" ;;
  drain) shift; cmd_drain "$@" ;;
  kick) kick_drain ;;
  ls) cmd_ls ;;
  rm) shift; cmd_rm "$@" ;;
  hook-create) cmd_hook_create ;;
  hook-remove) cmd_hook_remove ;;
  *) sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
}; exit
