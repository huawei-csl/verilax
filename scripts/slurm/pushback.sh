#!/usr/bin/env bash
#
# Hand a finished job's results back to the developer host, from the job itself.
# Runs ON the cluster, called by batch.sh once the command has returned.
#
#   scripts/slurm/pushback.sh              # deliver what this run wrote
#   scripts/slurm/pushback.sh --dry-run    # itemise, transfer nothing
#
# ---------------------------------------------------------------------------
# WHY THE JOB PUSHES INSTEAD OF YOU PULLING
#
# `submit.sh` returns when the job is QUEUED, so until now the last step of
# every cluster run was remembering to run `pull.sh` later, and a result that
# nobody remembered to fetch sat on a checkout that the next sync rewrites.
# Polling is the same problem wearing a schedule. The job knows exactly when it
# finished and exactly what it wrote, so it is the right thing to do the copying.
#
# `pull.sh` is NOT replaced and is still the answer for three cases: build trees,
# which are gigabytes and stay opt-in; a job whose push failed or ran before this
# was configured; and anything retrospective.
#
# ---------------------------------------------------------------------------
# THE DIRECTION THIS RUNS IN IS THE WHOLE RISK, SO READ THIS BEFORE EDITING
#
# Every other script here reaches from a trusted developer host into the
# cluster. This one reaches the other way: a batch node writes into the
# repository someone is working in. So the destinations are FIXED IN THIS FILE
# and are never computed from anything the job produced:
#
#   designs/<name>/reports/status/logs/{runs,patches}/   run records, never the board
#   build/slurm/                     the job log
#
# Both are gitignored on both sides, so a delivery can never modify tracked
# content, and `<name>` is matched against the designs actually present rather
# than interpolated from a variable. There is no flag to widen this, on purpose:
# a job that could choose its own destination could write anywhere in the tree,
# and the value of push-back does not come close to justifying that.
#
# rsync runs WITHOUT --delete, in this direction, always. A remote machine
# removing local files is not a behaviour worth having for convenience.
#
# WHAT THE KEY ON THE CLUSTER SHOULD BE ALLOWED TO DO. Everything below is one
# rsync invocation -- no remote shell, no remote mkdir -- so the receiving
# authorized_keys entry can be narrowed to exactly that and nothing more:
#
#   command="/usr/bin/rrsync -wo /path/to/verilax",restrict,from="<node subnet>" ssh-ed25519 AAAA...
#
# `-wo` is write-only, so the key cannot read the tree back; `restrict` removes
# port/agent/pty forwarding; `from=` limits it to the compute nodes. Without
# those options a key held on a shared filesystem is a shell on the developer
# workstation, which is a larger thing to lend than a results copy. This script
# works either way -- the narrowing is a decision for whoever owns the
# workstation, and it is worth making deliberately rather than inheriting.
#
# ---------------------------------------------------------------------------
# THE ONE THING IT CANNOT DELIVER WHOLE
#
# The job log. SLURM is still writing the `.out` file while this runs, so what
# arrives is missing its own tail -- including the lines this script prints and
# batch.sh's final exit line. That is stated where the transfer is announced
# rather than hidden, and `pull.sh --job <id>` fetches the complete one once the
# job has actually ended. A truncated log that says it is truncated is useful; a
# truncated log that looks complete is the failure this repository keeps finding.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_DIR}" || exit 0

step() { printf '\033[36m[pushback]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[pushback] warn:\033[0m %s\n' "$*" >&2; }

DRY=no
[ "${1:-}" = "--dry-run" ] && DRY=yes

# shellcheck disable=SC1091
[ -f "${HERE}/cluster.env" ] && . "${HERE}/cluster.env"

# Unconfigured is not an error. A checkout with no push-back set up should run
# exactly as it did before and say so once, not fail a job over a convenience.
if [ -z "${SLURM_PUSHBACK_HOST:-}" ] || [ -z "${SLURM_PUSHBACK_DIR:-}" ]; then
    step "not configured — results stay here; fetch them with scripts/slurm/pull.sh"
    exit 0
fi

HOST="${SLURM_PUSHBACK_HOST}"
DEST="${SLURM_PUSHBACK_DIR}"

# NO reachability probe, and no `ssh <host> mkdir`, for a reason that is about
# the key rather than about tidiness. This script runs on a machine whose home
# directory the project does not consider private, so the key it uses should buy
# as little as possible: every remote operation here is a single rsync, which
# means the authorized_keys entry on the receiving side can be narrowed to a
# forced rsync command and nothing else. A `ssh <host> true` probe or a remote
# mkdir would each require shell, and would be the reason the key had to stay
# general. Directories come from rsync's own --mkpath instead.
#
# Unreachability is therefore discovered by the first transfer timing out, which
# reports it just as clearly and costs one message rather than one capability.

# --update, in THIS direction too. pull.sh never overwrites a newer local file,
# and the hazard is identical pointed the other way: a job that finished at 16:05
# must not overwrite a report the developer regenerated locally at 16:10. The
# cluster is not the authority on a file just because it finished last.
RSYNC=(rsync -rltz --checksum --no-perms --update --itemize-changes --human-readable)
[ "${DRY}" = yes ] && RSYNC+=(--dry-run)

SENT=0
send() {   # <local source> <remote destination dir> <label>
    local src="$1" dst="$2" label="$3" out n
    [ -e "${src}" ] || return 0
    # A workstation that is asleep, off, or behind a changed address makes ssh
    # sit rather than fail. Without this, a lost machine costs the job its
    # remaining wall clock; with it, two minutes and a warning.
    out="$(timeout 120 "${RSYNC[@]}" --mkpath -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
             "${src}" "${HOST}:${dst}/" 2>&1)" || {
        warn "${label}: rsync failed or timed out after 120s"
        printf '%s\n' "${out}" | sed 's/^/  /' >&2
        return 0
    }
    # Same counting rule as pull.sh: a leading '.' means an attribute differed and
    # nothing moved, which is what every already-delivered file reports.
    n="$(printf '%s' "${out}" | grep -cE '^[<>ch]' || true)"
    [ "${n}" = 0 ] && { step "${label}: nothing new"; return 0; }
    step "${label}: ${n} file(s) -> ${HOST}:${dst#"${DEST}/"}/"
    SENT=$((SENT + n))
}

# ---- the run's own reports, per design that actually has one --------------
# Iterated over the designs on disk rather than taking a design name from the
# environment: the destination must not be something the job can choose.
# Run RECORDS only -- logs/runs/<run>/ and the patches they name -- never the
# board. status.md/.html, logs/stages.tsv and logs/<stage>.log describe the tree
# they were rendered in; the developer host rebuilds its own board from these
# records, over the files that ended up there, when scripts/slurm/pull.sh runs
# (which also fetches the files each record's MANIFEST created; those live under
# build/, outside the two destinations this script may write). .folded is this
# side's bookkeeping and stays here.
RSYNC+=(--exclude .folded)
for d in designs/*/; do
    d="${d%/}"; name="${d##*/}"
    for sub in runs patches; do
        [ -d "${d}/reports/status/logs/${sub}" ] || continue
        send "${d}/reports/status/logs/${sub}/" "${DEST}/designs/${name}/reports/status/logs/${sub}" \
             "${sub} (${name})"
    done
done

# ---- the job log, best effort and honest about it -------------------------
LOGDIR="${SLURM_LOGDIR:-build/slurm}"
if [ -n "${SLURM_JOB_ID:-}" ]; then
    log="$(ls -1 "${LOGDIR}"/*-"${SLURM_JOB_ID}".out 2>/dev/null | head -1)"
    if [ -n "${log}" ]; then
        step "log: sending ${log##*/} — TRUNCATED, the job is still writing it"
        step "     complete copy: scripts/slurm/pull.sh --job ${SLURM_JOB_ID}"
        send "${log}" "${DEST}/${LOGDIR}" "job log"
    fi
fi

if [ "${DRY}" = yes ]; then
    step "dry run — ${SENT} file(s) would be delivered to ${HOST}"
else
    step "${SENT} file(s) delivered to ${HOST}:${DEST}"
    [ "${SENT}" = 0 ] && step "nothing new to deliver — this run wrote no record"
    [ "${SENT}" != 0 ] && step "on ${HOST}: scripts/slurm/pull.sh folds them into the status board and fetches the files they created"
fi
exit 0
