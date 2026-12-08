#!/usr/bin/env bash
#
# Make the cluster's checkout identical to this working tree, and prove it.
#
#   scripts/slurm/sync.sh                 # push, then verify; the normal call
#   scripts/slurm/sync.sh --check         # verify only, change nothing; exit 1 on drift
#   scripts/slurm/sync.sh --id            # print this tree's identity and exit
#   scripts/slurm/sync.sh --submodules    # also move the remote submodules onto the pins
#   scripts/slurm/sync.sh --toolchain     # also mirror the built pyCircuit (~350 MB, rsync)
#   scripts/slurm/sync.sh --force         # sync even while a cluster job is live
#   scripts/slurm/sync.sh -n              # say what would happen, do nothing
#
# ---------------------------------------------------------------------------
# THE IDENTITY, AND WHY IT IS A TREE HASH
#
# "The remote is up to date" has to be a fact, not a habit. This script defines
# one string that answers it:
#
#     <HEAD commit> <tree hash of the whole working tree>
#
# The tree hash is `git write-tree` over a throwaway index that holds HEAD plus
# every uncommitted and untracked change -- exactly the construction
# scripts/flow.sh already uses for its report ids, so the two agree by
# construction. It is a real Git tree object: it covers file names, contents and
# modes, and two hosts produce the same hash if and only if their trees are the
# same. That is strictly stronger than comparing HEADs, which is the check that
# lets a dirty tree run stale code, and stronger than `git patch-id`, which
# normalises whitespace away.
#
# Ignored files are outside the identity on purpose: build outputs, .venv,
# hdl/scripts/local.env and toolchains/pycircuit6/.pycircuit_out are per-host by
# definition, and the cluster's copies must be allowed to differ.
#
# ---------------------------------------------------------------------------
# WHY GIT OVER SSH, AND NOT RSYNC OR A GITHUB CLONE
#
# * this repository's remote is not reachable from the cluster and the cluster has no GitHub credential.
#   Nor should one be put there -- though not for the reason this comment used
#   to give. It asserted, inherited and never tested, that the NAS ignores mode
#   bits and any cluster user can read inside another's home. Measured 2026-09-14, the
#   mechanism is narrower and still sufficient: /home and /storage are both
#   NFSv4.1 with sec=sys (AUTH_SYS) from one server, so the server trusts the
#   client's assertion of uid/gid, and mode bits are enforced by the client
#   kernel against a uid the client itself claims. 0600 in a 0700 home DOES
#   stop an ordinary unprivileged user -- the old wording was wrong about that
#   -- and stops nobody with root on a machine permitted to mount the export.
#   A credential there is protected from the people on the cluster and not from
#   the people who run it, which is not the protection a credential needs.
#   Pushing over the SSH alias
#   that already exists needs no credential on the cluster at all. (The five
#   submodules are all public, so those the cluster does fetch for itself.)
#
# * Git carries the version identity; rsync does not. A tree that arrived by
#   rsync cannot answer `git rev-parse` and cannot be diffed against origin.
#
# * The uncommitted work still has to travel -- most of what gets tested here
#   has not been committed yet -- so commits go as a push and the working tree
#   goes as one `git diff --binary` patch applied on the far side. The remote
#   tree is then byte-identical by construction, and the tree hash proves it.
#
# The push goes to refs/sync/<branch>, never to refs/heads/<branch>: pushing
# into a checked-out branch is what trips `receive.denyCurrentBranch`, and this
# way the remote branch is moved by the remote checkout, which cannot fail that
# way.
#
# ---------------------------------------------------------------------------
# WHAT THIS DELETES ON THE CLUSTER, WHICH IS THE ONLY DESTRUCTIVE THING IT DOES
#
# `git clean -fd`, so that a file you deleted locally goes away there too and
# the trees can actually match. It is run WITHOUT -x and WITHOUT -X, so it
# touches only untracked files that Git does not ignore. Every design's build
# root (designs/*/build/), the SLURM logs under build/slurm/, local.env and
# the pyCircuit install are all ignored and all survive. So is designs/*/reports/status/, the
# flow's own output, now that it is gitignored -- the explicit -e below is what
# would keep it alive under a `git clean -x` too; see RESULT_GLOBS below,
# and pull them with scripts/slurm/pull.sh. The removed paths are printed, every
# run. Nothing outside the repository directory is ever touched.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_DIR}"

die()  { printf '\033[31m[sync] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[sync]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[sync] warn:\033[0m %s\n' "$*" >&2; }
ok()   { printf '\033[32m[sync]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

MODE=push
DRY=no
FORCE=no
SUBMODULES=no
TOOLCHAIN=no
while [ $# -gt 0 ]; do
    case "$1" in
        --check)       MODE=check;      shift ;;
        -f|--force)    FORCE=yes;       shift ;;
        --id)          MODE=id;         shift ;;
        --submodules)  SUBMODULES=yes;  shift ;;
        --toolchain)   TOOLCHAIN=yes;   shift ;;
        -n|--dry-run)  DRY=yes;         shift ;;
        -h|--help)     usage; exit 0 ;;
        *) die "unknown argument: $1 (see --help)" ;;
    esac
done

# ------------------------------------------------------------------- results
# Paths a RUN writes, as opposed to paths a developer writes. `scripts/flow.sh`
# drops its status report, that report's artifact directory and the patch it
# measured into reports/status/ -- one directory, and the only thing a run
# leaves behind in the tree at all.
#
# ONE list, three uses, because two copies of it drift and the drift is silent:
#
#   * excluded from the identity   — a report must not change the identity of the
#     tree that produced it, or a flow run would make the cluster look stale the
#     moment it finished;
#   * excluded from the patch      — same reason, from the other direction;
#   * excluded from `git clean`    — and THIS is the one that matters. Without it
#     the next sync deletes the cluster's reports before anyone has pulled them.
#     That is not hypothetical — it silently ate the reports from two flow jobs
#     on 2026-08-28, when they were untracked-but-not-ignored and plain
#     `git clean -fd` took them. reports/status/ is gitignored now, so -fd spares
#     it on its own; the -e stays because it is the only exclusion a `git clean
#     -x` still honours. Pull results with scripts/slurm/pull.sh.
RESULT_GLOBS=('designs/*/reports/status' 'designs/*/build')

result_pathspecs() { local g; for g in "${RESULT_GLOBS[@]}"; do printf '%s\n' ":(exclude)${g}"; done; }
# Single-quoted, because this string is built HERE and parsed by the shell on
# the CLUSTER: an unquoted pattern would glob against the remote cwd
# and hand `git clean` a list of filenames instead of the pattern.
result_clean_args() { local g; for g in "${RESULT_GLOBS[@]}"; do printf -- "-e '%s' " "${g}"; done; }

# ---------------------------------------------------------------- the identity
# HEAD plus the whole working tree, as one Git tree object. Built in a throwaway
# index so the real one is untouched.
tree_id() {
    local idx tree _ex
    idx="$(mktemp)"
    GIT_INDEX_FILE="${idx}" git read-tree HEAD
    mapfile -t _ex < <(result_pathspecs)
    GIT_INDEX_FILE="${idx}" git add -A -- . "${_ex[@]}" >/dev/null 2>&1 || true
    tree="$(GIT_INDEX_FILE="${idx}" git write-tree)"
    rm -f "${idx}"
    printf '%s %s\n' "$(git rev-parse HEAD)" "${tree}"
}

# The same patch, as bytes, for the far side to apply.
worktree_patch() {
    local idx _ex
    idx="$(mktemp)"
    GIT_INDEX_FILE="${idx}" git read-tree HEAD
    mapfile -t _ex < <(result_pathspecs)
    GIT_INDEX_FILE="${idx}" git add -A -- . "${_ex[@]}" >/dev/null 2>&1 || true
    GIT_INDEX_FILE="${idx}" git diff --cached --binary HEAD
    rm -f "${idx}"
}

if [ "${MODE}" = id ]; then tree_id; exit 0; fi

# cluster.env is read HERE and not at the top, and the ordering is load-bearing.
# --id is answered by this repository alone -- a tree hash over local git
# objects -- and the CLUSTER runs `sync.sh --id` to report its own identity. A
# checkout that has been seeded but not yet handed a cluster.env must still be
# able to answer, or compare() gets silence where it expects a hash and reports
# "could not report an identity" for a tree that is in fact correct. That is the
# failure the first end-to-end setup run hit.
[ -f "${HERE}/cluster.env" ] || die "no scripts/slurm/cluster.env — it is untracked on purpose:
  cp scripts/slurm/cluster.env.example scripts/slurm/cluster.env
  \$EDITOR scripts/slurm/cluster.env"
# shellcheck disable=SC1091
. "${HERE}/cluster.env"

REMOTE="${SLURM_HOST}"
RDIR="${SLURM_DIR}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
[ "${BRANCH}" = HEAD ] && die "detached HEAD; check out a branch before syncing"
SHA="$(git rev-parse HEAD)"

remote_sh() { ssh -o BatchMode=yes "${REMOTE}" "cd ${RDIR} 2>/dev/null || exit 66; $*"; }

LOCAL_ID="$(tree_id)"

# ------------------------------------------------------------------ verify only
compare() {
    local rid
    rid="$(remote_sh "git rev-parse --git-dir >/dev/null 2>&1 && scripts/slurm/sync.sh --id 2>/dev/null" 2>/dev/null)"
    case $? in
        66) warn "no checkout at ${REMOTE}:${RDIR} — run scripts/slurm/setup.sh"; return 2 ;;
    esac
    if [ -z "${rid}" ]; then
        warn "${REMOTE}:${RDIR} could not report an identity (no repo, or no scripts/slurm/ in it)"
        return 2
    fi
    printf '  local  %s\n  remote %s\n' "${LOCAL_ID}" "${rid}"
    if [ "${rid}" = "${LOCAL_ID}" ]; then
        ok "identical — the cluster is running this exact tree"
        return 0
    fi
    local lc rc lt rt
    lc=${LOCAL_ID%% *}; lt=${LOCAL_ID##* }
    rc=${rid%% *};      rt=${rid##* }
    [ "${lc}" != "${rc}" ] && warn "different commit: remote is at ${rc:0:12}, local at ${lc:0:12}"
    if [ "${lc}" = "${rc}" ] && [ "${lt}" != "${rt}" ]; then
        warn "same commit, different working tree — uncommitted work has not been carried over"
    fi
    return 1
}

if [ "${MODE}" = check ]; then
    step "checking ${REMOTE}:${RDIR}"
    compare; exit $?
fi

# ----------------------------------------------------------------------- push
if [ "${DRY}" = yes ]; then
    step "would push ${SHA:0:12} to ${REMOTE}:${RDIR} as refs/sync/${BRANCH}"
    PATCH_BYTES="$(worktree_patch | wc -c)"
    step "would apply a ${PATCH_BYTES}-byte working-tree patch on top"
    step "would run: git clean -fd  (untracked, NOT ignored — build outputs survive)"
    # `git clean -fdn` only. NOT the `git reset --hard` the real path runs first:
    # a dry run that reverts the cluster's working tree is not a dry run, and it
    # would silently throw away the uncommitted work a previous sync put there.
    # The list below is therefore what clean would remove from the tree AS IT IS
    # NOW, which is what the question "what would this delete" actually means.
    remote_sh "git clean -fdn $(result_clean_args)" 2>/dev/null | sed 's/^/  /'
    exit 0
fi

# The push target is a git remote named `bz` pointing at the cluster checkout
# over SSH. Created here if it is missing, and corrected if it points elsewhere,
# so a fresh clone needs no manual `git remote add`. It is hardcoded to the
# cluster: this script can push to no other host, GitHub included.
BZ_URL="${REMOTE}:${RDIR}"
if [ "$(git remote get-url bz 2>/dev/null)" != "${BZ_URL}" ]; then
    git remote remove bz 2>/dev/null
    git remote add bz "${BZ_URL}"
    step "remote   bz -> ${BZ_URL}"
fi

# A sync REWRITES THE WORKING TREE A RUNNING JOB IS READING FROM. There is only
# one checkout on the cluster, and a job that started an hour ago is still
# opening scripts, fixtures and Python modules out of it; move them and it
# either dies with a traceback nothing explains or, worse, finishes having read
# half of one revision and half of another. So a sync stops while work is in
# flight, and says which jobs. --force is for when you know the queued job does
# not care -- it has not started, or it reads nothing you touched.
INFLIGHT="$(ssh -o BatchMode=yes "${REMOTE}" \
    "squeue -u \$USER -h -o '%i %T %Z' 2>/dev/null | grep -F '/${RDIR}' || true" 2>/dev/null)"
if [ -n "${INFLIGHT}" ]; then
    printf '%s\n' "${INFLIGHT}" | sed 's/^/  /'
    if [ "${FORCE}" = yes ]; then
        warn "syncing anyway (--force) — the job(s) above will see the new tree mid-run"
    else
        die "job(s) above are live in ${REMOTE}:${RDIR}; wait, scancel, or pass --force"
    fi
fi

step "push     ${SHA:0:12} (${BRANCH}) -> ${REMOTE}:${RDIR}"
git push --force --quiet bz "HEAD:refs/sync/${BRANCH}" \
    || die "push to ${BZ_URL} failed — is there a checkout there? run scripts/slurm/setup.sh"

PATCH="$(mktemp)"; trap 'rm -f "${PATCH}"' EXIT
worktree_patch > "${PATCH}"
PATCH_BYTES="$(wc -c < "${PATCH}")"
PATCH_FILES="$(grep -c '^diff --git' "${PATCH}" 2>/dev/null || echo 0)"

# core.fileMode must be true on the cluster or the identity can never match:
# with it false, checkout does not restore the executable bit, `git add -A`
# records 100644 where this host has 100755, and the tree hashes differ over
# permissions alone. The cluster's NFS home does hold exec bits, so this is
# safe; it is set every sync because a repaired-by-hand checkout tends to lose
# it.
#
# Move the remote onto the commit, drop anything left over from the last sync,
# then lay the uncommitted work back on top. The patch is kept inside .git/ on
# the far side: provenance for what is actually running there, and a location
# no `git clean` and no identity computation can ever see.
step "checkout ${BRANCH} on the cluster, and clean what git does not ignore"
CLEANED="$(remote_sh "
    set -e
    git config core.fileMode true
    git reset -q --hard HEAD 2>/dev/null || true
    git checkout -q -B '${BRANCH}' 'refs/sync/${BRANCH}'
    git clean -fd $(result_clean_args)
    mkdir -p .git/slurm-sync
")" || die "could not move ${REMOTE}:${RDIR} onto ${SHA:0:12}"
[ -n "${CLEANED}" ] && printf '%s\n' "${CLEANED}" | sed 's/^/  /'

if [ "${PATCH_BYTES}" -gt 0 ]; then
    step "apply    ${PATCH_FILES} uncommitted file(s), ${PATCH_BYTES} B"
    ssh -o BatchMode=yes "${REMOTE}" \
        "cd ${RDIR} && cat > .git/slurm-sync/worktree.patch && \
         git apply --binary --whitespace=nowarn .git/slurm-sync/worktree.patch" \
        < "${PATCH}" || die "the working-tree patch did not apply on the cluster"
else
    step "apply    nothing — the tree is clean at ${SHA:0:12}"
    remote_sh "rm -f .git/slurm-sync/worktree.patch" >/dev/null 2>&1
fi

# --------------------------------------------------------------- cluster.env
# The config is UNTRACKED (it names the host and this repository is public), so
# it is in neither the push nor the working-tree patch -- and the job script on
# the far side sources it for SLURM_CONDA. It therefore travels on its own, by
# scp, every sync: one small file, and the alternative is a cluster whose jobs
# cannot find their environment.
if [ -f "${HERE}/cluster.env" ]; then
    step "config   scripts/slurm/cluster.env -> the cluster (untracked, so it travels alone)"
    scp -q -o BatchMode=yes "${HERE}/cluster.env" "${REMOTE}:${RDIR}/scripts/slurm/cluster.env" \
        || warn "could not copy cluster.env — jobs there will not find their conda env"
    # And the far side has to IGNORE it the same way this side does, or the two
    # identities cannot agree: the tree id covers untracked files, `.git/info/exclude`
    # is what keeps this one out of the local id, and `.git/` does not travel. Without
    # this line the sync pushes correctly and then reports drift it caused itself.
    remote_sh "grep -qxF 'scripts/slurm/cluster.env' .git/info/exclude 2>/dev/null ||
               printf '%s\n' 'scripts/slurm/cluster.env' >> .git/info/exclude" >/dev/null
fi

# ----------------------------------------------------------------- submodules
# The gitlinks are part of the identity, so a moved pin shows up as drift. The
# fetch is from the public GitHub URLs in .gitmodules and needs no credential;
# only already-initialised submodules are touched, so the cluster never has to
# clone 1.1 GB of ASAP7 it was not asked for.
# `git submodule update --init` with NO paths stops at the first submodule it
# cannot clone and leaves every later one wherever it was -- and one of ours is
# unreachable from the cluster by construction: a private remote with no
# credential there, and none should ever be put there: both /home and /storage
# are NFSv4.1 sec=sys, so a secret placed on either is protected from the
# cluster's users and not from anyone with root on a machine that can mount it.
# minus SLURM_SKIP_SUBMODULES. A submodule nobody can fetch is a fact about the
# cluster, not a failure of the sync, and it must not take the others with it.
submodule_paths() {
    local p skip s
    while read -r _ p; do
        skip=no
        for s in ${SLURM_SKIP_SUBMODULES:-}; do [ "${p}" = "${s}" ] && skip=yes; done
        [ "${skip}" = no ] && printf '%s ' "${p}"
    done < <(git config -f .gitmodules --get-regexp '^submodule\..*\.path$')
}

if [ "${SUBMODULES}" = yes ]; then
    step "submodules -> the pins in ${SHA:0:12}"
    WANT="$(submodule_paths)"
    [ -n "${SLURM_SKIP_SUBMODULES:-}" ] && \
        step "         skipping ${SLURM_SKIP_SUBMODULES} — not reachable from the cluster"
    remote_sh "git submodule update --init ${WANT} 2>&1 | tail -20" | sed 's/^/  /'
else
    DRIFT="$(remote_sh "git submodule status 2>/dev/null | grep -c '^+' || true")"
    [ "${DRIFT:-0}" != 0 ] && warn "${DRIFT} remote submodule(s) are off their pin — rerun with --submodules"
fi

# ------------------------------------------------------------------ toolchain
# pyCircuit's tools and their bundled LLVM: gitignored, ~350 MB, and not something
# the cluster can build for itself without an MLIR prefix. -H because the install
# tree is hardlinked (see hdl/scripts/local.env) and without it the copy is
# several times the size.
if [ "${TOOLCHAIN}" = yes ]; then
    SRC="${REPO_DIR}/toolchains/pycircuit6/.pycircuit_out/"
    [ -d "${SRC}" ] || die "no pyCircuit build at ${SRC} — nothing to mirror"
    step "toolchain -> ${REMOTE}:${RDIR}/toolchains/pycircuit6/.pycircuit_out/"
    rsync -aHz --delete --info=stats1 "${SRC}" \
        "${REMOTE}:${RDIR}/toolchains/pycircuit6/.pycircuit_out/" | sed 's/^/  /'
fi

# --------------------------------------------------------------------- verify
# Not optional. The whole point of the identity is that the sync ends by proving
# it worked, rather than by having run without an error message.
step "verify"
compare
