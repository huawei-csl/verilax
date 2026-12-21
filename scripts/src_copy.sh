#!/usr/bin/env bash
# src_copy.sh — the frozen copy of a checkout that a flow run reads (TODO #156).
#
#   scripts/src_copy.sh <repo>      prints the copy's absolute path
#   scripts/src_copy.sh --link <repo> <copy> <path>...
#                                   links <repo>/<path> into the copy, creating
#                                   it in <repo> first: a run's output roots
#   scripts/src_copy.sh --prune <repo> [days]
#                                   removes copies unused for <days> (default 30)
#
# A run takes hours and the tree it reads is a live checkout: in the main
# checkout, `wt.sh land` fast-forwards it while runs are going. A run that read
# its scripts, its design and its RTL generators out of that checkout measured
# whichever mix of before and after each stage happened to open, so flow.sh
# used to snapshot the tree at start and end and rename a run `_moved_` when
# the two differed, and `land` queued behind every such run. Most lands touch
# scripts/, so main stood still for the length of every run.
#
# A run now reads a copy instead, taken at its start, and nothing that happens
# to the checkout afterwards reaches it. What is copied is exactly what the
# run's provenance names: every file `git add -A` would see — tracked, plus
# untracked and not ignored — i.e. HEAD plus the patch the report keeps. About
# a thousand files and 13 MB, under a second. It is a real copy, not hardlinks:
# a hardlink shares the inode, and an editor or tool that rewrites a file in
# place (the agent's Edit does, in a worktree whose own run is live) would
# write straight through into the frozen copy.
#
# What is NOT copied is linked: every ignored path of the checkout (build roots,
# status boards, .venv, hdl/scripts/local.env, the nested design clone, the
# private links) and every submodule. Those are either a run's OUTPUT, which
# must land in the real tree, or host-local tools the snapshot never hashed and
# so never froze; linking them keeps both exactly where they were. So a stage
# script that composes `${REPO_DIR}/${DESIGN_BUILD}` from the copy writes into
# the real build root through the link, and nothing in the nine stage scripts
# that do so had to change.
#
# The copy is a git repository of its own, borrowing the checkout's objects
# (objects/info/alternates), with HEAD at the run's commit and the same branch
# name. So `git rev-parse HEAD`, `git describe --dirty`, `git ls-files` (the
# NDF linter's tracked-files rule) and `HEAD:toolchains/pycircuit6` answer for
# the copy exactly as they did for the checkout — and a git command run there
# can never walk up into the live checkout, which is the one way a stage could
# otherwise read the wrong tree without failing.
#
# Copies live in <repo>/.flow-src/<commit12>-<tree12>/ and are kept: a build
# artifact can name a source by absolute path (a Verilator dependency file, an
# ORFS makefile), and a later --reuse of that artifact needs the path to still
# exist. Two runs of the same tree share one copy. `--prune` removes copies not
# used for 30 days; flow.sh runs it at the start of every run.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die() { printf 'src_copy: %s\n' "$*" >&2; exit 1; }

# under_link <root> <path>: is a proper ancestor of <path> a link in <root>?
under_link() {
    local root=$1 up=$2
    while [ "${up}" != "${up%/*}" ]; do
        up=${up%/*}
        [ -L "${root}/${up}" ] && return 0
    done
    return 1
}

# Is every entry under $1 either a plain directory or a link to the same
# relative path under $2? Plain files, or a link anywhere else, say no.
only_links_into() {
    local dir=$1 target=$2 e rel
    while IFS= read -r -d '' e; do
        rel=${e#"${dir}"/}
        if [ -L "${e}" ]; then
            [ "$(readlink "${e}")" = "${target}/${rel}" ] || return 1
        elif [ ! -d "${e}" ]; then
            return 1
        fi
    done < <(find "${dir}" -mindepth 1 -print0)
    return 0
}

prune() {
    local repo=$1 days=${2:-30} d
    [ -d "${repo}/.flow-src" ] || return 0
    for d in "${repo}"/.flow-src/*/; do
        d=${d%/}
        [ -f "${d}/.flow-src-used" ] || continue
        # A copy a live run reads is never removed, however old its stamp.
        [ -n "$(find "${d}/.flow-src-used" -mtime "+${days}" 2>/dev/null)" ] || continue
        if [ -f "${d}/.flow-src-pids" ]; then
            local live=0 p
            while read -r p; do kill -0 "${p}" 2>/dev/null && live=1; done < "${d}/.flow-src-pids"
            [ "${live}" = 1 ] && continue
        fi
        chmod -R u+w "${d}" 2>/dev/null || true
        rm -rf "${d}"
    done
    # Half-built copies a killed run left behind.
    find "${repo}/.flow-src" -maxdepth 1 -name '.tmp.*' -mmin +60 -exec rm -rf {} + 2>/dev/null || true
}

# A run's own output roots. Linked by flow.sh once it knows them, and created
# in the checkout if no run has written there yet: a root that is not linked is
# a plain directory of the copy, and what a stage writes there would never
# reach the checkout. A path the copy holds as real content is refused — that
# would be a build root inside tracked sources.
#
# Two runs of one tree share one copy, so two can link into it at once: every
# run links `build`, and parallel tests start several flow runs in a fresh
# worktree. Checking for the link and then making it is two steps, and between
# them the other run makes it: `ln -s` then fails (the run dies) or, finding a
# link to a directory, follows it and writes a link to itself INTO the checkout
# (P-0036). So linking holds a lock on the copy, and `ln -T` never follows one.
link_outputs() {
    local repo copy p
    repo=$(cd "$1" && pwd); copy=$(cd "$2" && pwd); shift 2
    [ -f "${copy}/.flow-src-complete" ] || die "${copy} is not a frozen copy"
    exec 8>"${copy}/.flow-src-link.lock"
    flock 8
    for p in "$@"; do
        p=${p%/}; p=${p#./}
        [ -n "${p}" ] || continue
        case "${p}" in /*|..|../*) die "--link ${p}: not a path inside the checkout" ;; esac
        [ -L "${copy}/${p}" ] && continue
        # Under a path that is already linked (designs/<d>/build/x under the
        # build root's link, designs/<d>/reports/status under a wholly ignored
        # designs/<d>/reports): reached through that link, nothing to do, and a
        # link made through it would be made in the checkout.
        under_link "${copy}" "${p}" && continue
        # A directory an earlier, deeper link made (`--hdl spire` links
        # designs/<d>/build/spire, and `mkdir -p` below makes designs/<d>/build
        # a plain directory of the copy to hold it): nothing in it but links to
        # the same place in the checkout, so the link this run asks for reaches
        # all of them. Without this, whichever run used the copy first decided
        # whether a default run on it could start at all.
        if [ -d "${copy}/${p}" ] && only_links_into "${copy}/${p}" "${repo}/${p}" \
                && [ -z "$(git -C "${copy}" ls-files -- "${p}" 2>/dev/null)" ]; then
            rm -r "${copy:?}/${p}"
        fi
        [ -e "${copy}/${p}" ] && die "--link ${p}: the copy holds it as content, not output"
        mkdir -p "${repo}/${p}" "$(dirname "${copy}/${p}")"
        ln -sT "${repo}/${p}" "${copy}/${p}"
        grep -qxF "/${p}" "${copy}/.git/info/exclude" 2>/dev/null \
            || printf '/%s\n' "${p}" >> "${copy}/.git/info/exclude"
    done
}

if [ "${1:-}" = --link ]; then
    [ $# -ge 3 ] || die "usage: src_copy.sh --link <repo> <copy> <path>..."
    shift; link_outputs "$@"; exit 0
fi

if [ "${1:-}" = --prune ]; then
    [ -n "${2:-}" ] || die "usage: src_copy.sh --prune <repo> [days]"
    prune "$(cd "$2" && pwd)" "${3:-30}"
    exit 0
fi

[ $# -eq 1 ] || die "usage: src_copy.sh <repo>"
REPO=$(cd "$1" && pwd)
cd "${REPO}"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "${REPO} is not a git checkout"
[ "$(git rev-parse --show-toplevel)" = "${REPO}" ] || die "${REPO} is not the top of its checkout"
COMMON=$(git rev-parse --path-format=absolute --git-common-dir)
OBJECTS="${COMMON}/objects"

# The land lock: `wt.sh land` moves the main checkout while holding it, so a
# copy taken under it is never torn between two commits. Held only while
# listing and copying — about a second — never for the run.
exec 9>"${COMMON}/wt-land.lock"
flock 9

COMMIT=$(git rev-parse HEAD)
BRANCH=$(git symbolic-ref --quiet --short HEAD || true)

# The content id: the same tree object flow.sh's snapshot computes, so a copy
# is named by what is in it. Status boards are excluded there and here alike.
tmp_index=$(mktemp)
trap 'rm -f "${tmp_index}"' EXIT
GIT_INDEX_FILE="${tmp_index}" git read-tree HEAD
GIT_INDEX_FILE="${tmp_index}" git add -A -- . ':(exclude)designs/*/reports/status/*' >/dev/null 2>&1 || true
TREE=$(GIT_INDEX_FILE="${tmp_index}" git write-tree)
ID="${COMMIT:0:12}-${TREE:0:12}"
DEST="${REPO}/.flow-src/${ID}"

if [ -f "${DEST}/.flow-src-complete" ]; then
    flock -u 9
    touch "${DEST}/.flow-src-used"
    printf '%s\n' "${DEST}"
    exit 0
fi

mkdir -p "${REPO}/.flow-src"
WORK=$(mktemp -d "${REPO}/.flow-src/.tmp.XXXXXX")

# The files: what the snapshot above hashed, minus the submodules (gitlinks are
# directories, linked below). `-z` throughout: a path with a space is a path.
git ls-files -s -z | awk -v RS='\0' -v ORS='\0' '$1 == "160000" { sub(/^[^\t]*\t/, ""); print }' \
    > "${WORK}.gitlinks"
git ls-files -co --exclude-standard -z -- . ':(exclude)designs/*/reports/status/*' \
    | grep -zvxF -f <(tr '\0' '\n' < "${WORK}.gitlinks") \
    > "${WORK}.files" || true
# `--files-from` with -0, relative to the checkout: directories are created as
# needed, symlinks are copied as symlinks, modes are kept. A path deleted in the
# working tree but still in the index is skipped by --ignore-missing-args, which
# is what the snapshot did with it too.
# Where there is no rsync — the cluster's chroot (scripts/slurm/chroot.sh)
# carries none — tar copies the same list the same way, the missing paths
# dropped from it first.
if command -v rsync >/dev/null 2>&1; then
    rsync -a --from0 --files-from="${WORK}.files" --ignore-missing-args ./ "${WORK}/"
else
    while IFS= read -r -d '' f; do
        if [ -e "$f" ] || [ -L "$f" ]; then printf '%s\0' "$f"; fi
    done < "${WORK}.files" > "${WORK}.present"
    tar -cf - --null --no-recursion -T "${WORK}.present" | tar -xpf - -C "${WORK}"
    rm -f "${WORK}.present"
fi
flock -u 9

# Its own git: the checkout's objects, the run's commit, the run's branch name.
git -C "${WORK}" init -q
# A git with no templates (the host's, bound into the cluster's chroot) makes
# no .git/info; the exclude file below goes there.
mkdir -p "${WORK}/.git/info"
printf '%s\n' "${OBJECTS}" > "${WORK}/.git/objects/info/alternates"
if [ -n "${BRANCH}" ]; then
    git -C "${WORK}" symbolic-ref HEAD "refs/heads/${BRANCH}"
    git -C "${WORK}" update-ref "refs/heads/${BRANCH}" "${COMMIT}"
else
    git -C "${WORK}" update-ref --no-deref HEAD "${COMMIT}"
fi
git -C "${WORK}" read-tree HEAD

# The links. Ignored paths come out of `--directory` as their top-most ignored
# directory, so one link covers a whole build root. Skipped: the copies
# themselves, the agent worktrees, and Python's own caches (a cache linked from
# the live tree would hand the copy bytecode compiled from other sources).
links=()
while IFS= read -r -d '' p; do
    p=${p%/}
    case "/${p}" in
        /.flow-src|/.agents/worktrees|*/__pycache__|*/.pytest_cache|*.pyc) continue ;;
    esac
    links+=("${p}")
done < <(git ls-files -o -i --exclude-standard --directory -z)
while IFS= read -r -d '' p; do links+=("${p}"); done < "${WORK}.gitlinks"

: > "${WORK}/.git/info/exclude"
# Parents first, and nothing under a path already linked: git can list both a
# wholly ignored directory and an ignored one inside it, and a second link made
# THROUGH the first lands in the checkout itself. Nothing here is ever removed
# from the copy for the same reason -- a path that exists already is skipped,
# because an `rm` that follows a link deletes the checkout's own output.
mapfile -d '' -t links < <(printf '%s\0' "${links[@]}" | sort -zu)
for p in "${links[@]}"; do
    [ -e "${REPO}/${p}" ] || [ -L "${REPO}/${p}" ] || continue
    under_link "${WORK}" "${p}" && continue
    if [ -e "${WORK}/${p}" ] || [ -L "${WORK}/${p}" ]; then
        printf 'src_copy: %s is both copied and ignored; left as copied\n' "${p}" >&2
        continue
    fi
    mkdir -p "$(dirname "${WORK}/${p}")"
    ln -s "${REPO}/${p}" "${WORK}/${p}"
    # A link is a file to git, and `build/` matches directories only, so each
    # one is excluded by its own name, as wt.sh does for a worktree's links.
    printf '/%s\n' "${p}" >> "${WORK}/.git/info/exclude"
done
printf '/.flow-src-*\n' >> "${WORK}/.git/info/exclude"
# A submodule's path is a link here, not the gitlink's directory; without this
# every one reads as a type change and the copy as dirty.
while IFS= read -r -d '' p; do
    git -C "${WORK}" update-index --skip-worktree -- "${p}"
done < "${WORK}.gitlinks"
git -C "${WORK}" update-index -q --refresh >/dev/null 2>&1 || true
rm -f "${WORK}.files" "${WORK}.gitlinks"

{
    printf 'repo\t%s\n' "${REPO}"
    printf 'commit\t%s\n' "${COMMIT}"
    printf 'branch\t%s\n' "${BRANCH:-(detached)}"
    printf 'tree\t%s\n' "${TREE}"
    printf 'date\t%s\n' "$(date -u '+%Y-%m-%d %H:%M UTC')"
} > "${WORK}/.flow-src-complete"
touch "${WORK}/.flow-src-used"

# Atomic: a concurrent run that built the same copy first wins, and ours goes.
if mv -T "${WORK}" "${DEST}" 2>/dev/null; then :; else rm -rf "${WORK}"; fi
[ -f "${DEST}/.flow-src-complete" ] || die "could not create ${DEST}"
printf '%s\n' "${DEST}"
}; exit
