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
#   scripts/wt.sh land                           sync, re-verify if main moved, fast-forward main
#   scripts/wt.sh ls                             every worktree, and where it stands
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
# conflict, 4 a live flow run or experiment would be moved, 5 the main
# checkout refused the fast-forward.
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

# Submodules from the main checkout's own module store: no network, objects
# hardlinked. A vendored one gets the same push/commit locks as in the main
# checkout, since its git dir here is new and has neither.
init_subs() {
  local top=$1; shift
  local p name
  for p in "$@"; do
    p=${p%/}
    name=$(git -C "$top" config -f .gitmodules --get-regexp '^submodule\..*\.path$' |
           awk -v p="$p" '$2==p {sub(/^submodule\./,"",$1); sub(/\.path$/,"",$1); print $1}')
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
  need_worktree
  local top br head old tries=0 stamp
  top=$(here_top); br=$(branch)
  [ -z "$(git status --porcelain --untracked-files=no)" ] || die "uncommitted changes; commit first"
  [ -n "$(git status --porcelain --untracked-files=normal | grep '^??' || true)" ] &&
    note "warning: untracked files stay behind: $(git status --porcelain | grep '^??' | cut -c4- | tr '\n' ' ')"
  git merge-base --is-ancestor HEAD "$MAIN" && { note "nothing to land: $br has no commits $MAIN lacks"; return 0; }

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
      refuse_if_live "$PRIMARY" "moving $MAIN"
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
  note "done with this worktree? scripts/wt.sh rm ${br#wt/}"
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
  if [ $force = 0 ]; then
    git merge-base --is-ancestor "$br" "$MAIN" || die "$br has commits not on $MAIN; land it, or --force to discard them"
    [ -z "$(git -C "$dir" status --porcelain --untracked-files=no)" ] || die "$dir has uncommitted changes; --force discards them"
  fi
  [ -z "$(live_runs "$dir")" ] || die "$dir has a live run"
  git -C "$PRIMARY" worktree remove $([ $force = 1 ] && echo --force) "$dir"
  git -C "$PRIMARY" branch -q $([ $force = 1 ] && echo -D || echo -d) "$br"
  note "removed $dir and $br"
}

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
  land) shift; cmd_land ;;
  ls) cmd_ls ;;
  rm) shift; cmd_rm "$@" ;;
  hook-create) cmd_hook_create ;;
  hook-remove) cmd_hook_remove ;;
  *) sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
}; exit
