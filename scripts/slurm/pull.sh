#!/usr/bin/env bash
#
# Bring results back from the cluster. The other direction from sync.sh, and
# deliberately a separate script: sync.sh only ever pushes, this only ever pulls,
# and no invocation of either can be talked into going the wrong way.
#
#   scripts/slurm/pull.sh                 # job logs + run records; boards rebuilt here (default)
#   scripts/slurm/pull.sh --build         # + the design's build tree
#   scripts/slurm/pull.sh --build --design fir
#   scripts/slurm/pull.sh --all           # everything a run writes
#   scripts/slurm/pull.sh --job <jobid>   # one job's log, and nothing else
#   scripts/slurm/pull.sh --list          # what is over there, pull nothing
#   scripts/slurm/pull.sh -n              # dry run, itemised
#
# ---------------------------------------------------------------------------
# PULL BEFORE THE NEXT SYNC. THE CLUSTER IS NOT DURABLE STORAGE.
#
# The flow's reports land in reports/status/. Before that directory was
# gitignored and before sync.sh learned to protect it, a following sync deleted
# them -- untracked, not ignored, and `git clean -fd` took them. Both guards
# exist now (RESULT_GLOBS in sync.sh), but the general rule stands: results left only
# on the cluster are results one command away from being gone. There is one
# checkout there and every sync rewrites it. (An earlier version of this comment
# added that the NAS lets any user write inside another's home whatever the mode bits
# say. That was inherited and untested: measured 2026-09-14 the exports are
# NFSv4.1 sec=sys, which does not hand the tree to ordinary users -- it hands it
# to anyone with root on a machine permitted to mount it. The reason to pull is
# the sync, not the neighbours.)
#
# ---------------------------------------------------------------------------
# WHY THIS NEVER CLOBBERS
#
# rsync --update, so a local file NEWER than the cluster's is left alone. Local
# is where the work happens; a pull that silently overwrote a report you had
# just regenerated locally would be the same class of bug this directory exists
# to prevent, only pointing the other way. Anything skipped for that reason is
# named in the summary, so a genuine conflict is visible rather than swallowed.
#
# Nothing is ever deleted locally: no --delete, in either direction.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_DIR}"
. "${HERE}/cluster.env"

die()  { printf '\033[31m[pull] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[pull]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[pull] warn:\033[0m %s\n' "$*" >&2; }
ok()   { printf '\033[32m[pull]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

WANT_BUILD=no
DRY=no
LIST=no
JOB=""
DESIGN="${DESIGN:-cva6-ara}"
while [ $# -gt 0 ]; do
    case "$1" in
        --build)      WANT_BUILD=yes; shift ;;
        --all)        WANT_BUILD=yes; shift ;;
        --design)     DESIGN=${2:?};  shift 2 ;;
        --job)        JOB=${2:?};     shift 2 ;;
        --list)       LIST=yes;       shift ;;
        -n|--dry-run) DRY=yes;        shift ;;
        -h|--help)    usage; exit 0 ;;
        *) die "unknown argument: $1 (see --help)" ;;
    esac
done

REMOTE="${SLURM_HOST}"
RDIR="${SLURM_DIR}"

ssh -o BatchMode=yes "${REMOTE}" "test -d ${RDIR}/.git" 2>/dev/null \
    || die "no checkout at ${REMOTE}:${RDIR} — run scripts/slurm/setup.sh"

# ------------------------------------------------------------------- --list
if [ "${LIST}" = yes ]; then
    step "on ${REMOTE}:${RDIR}"
    ssh -o BatchMode=yes "${REMOTE}" "cd ${RDIR}; \
        echo '-- job logs --'; ls -1t ${SLURM_LOGDIR}/*.out 2>/dev/null | head -20; \
        echo '-- run records --'; ls -1dt designs/*/reports/status/logs/runs/*/ \
            designs/*/build/*/reports/status/logs/runs/*/ 2>/dev/null | head -10; \
        echo '-- build trees --'; du -sh designs/*/build/ 2>/dev/null" | sed 's/^/  /'
    exit 0
fi

# --checksum, not the default size+mtime quick check, and --no-perms: most of
# reports/status/ is already identical on both sides -- a run this pull is not
# interested in left it there, and the cluster's copies differ only in mtime and
# mode. Without both flags a pull "transfers" 127 unchanged files and buries the
# handful that actually came out of the run you asked about. With them, a file
# moves only when its CONTENT differs.
#
# --update never overwrites a newer local file; -i names every transfer, so the
# summary is a list of what actually moved rather than a claim that something did.
RSYNC=(rsync -rltz --checksum --no-perms --update --itemize-changes --human-readable)
[ "${DRY}" = yes ] && RSYNC+=(--dry-run)

PULLED=0
# Path-PRESERVING pull, for a source that spans more than one design. Plain
# rsync of `designs/*/reports/status/*` into `designs/` flattens the match --
# every design's reports land beside each other with their own directory gone,
# and two designs' files of the same name overwrite. `--relative` keeps the path
# the glob matched, so the destination is the repository root and each file
# lands where it came from. The project this tooling came from had ONE report
# directory and never needed this; here every design owns its own.
pull_rel() {   # <remote-relative source glob> <label>
    local src="$1" label="$2" out
    ssh -o BatchMode=yes "${REMOTE}" "cd ${RDIR} && compgen -G '${src}' >/dev/null" 2>/dev/null || {
        step "${label}: nothing on the cluster"
        return 0
    }
    out="$("${RSYNC[@]}" --relative "${REMOTE}:${RDIR}/./${src}" "${REPO_DIR}/" 2>&1)" || {
        warn "${label}: rsync failed"
        printf '%s\n' "${out}" | sed 's/^/  /' >&2
        return 1
    }
    report_transfers "${out}" "${label}"
}

pull_one() {   # <remote-relative source> <local destination dir> <label>
    local src="$1" dst="$2" label="$3" out
    ssh -o BatchMode=yes "${REMOTE}" "cd ${RDIR} && compgen -G '${src}' >/dev/null" 2>/dev/null || {
        step "${label}: nothing on the cluster"
        return 0
    }
    mkdir -p "${dst}"
    out="$("${RSYNC[@]}" "${REMOTE}:${RDIR}/${src}" "${dst}/" 2>&1)" || {
        warn "${label}: rsync failed"
        printf '%s\n' "${out}" | sed 's/^/  /' >&2
        return 1
    }
    report_transfers "${out}" "${label}" "${dst#"${REPO_DIR}/"}/"
}

# Count REAL transfers only, for either pull. rsync's itemize prefix is the
# update type, and a leading '.' means "no update, some attribute differs" --
# which is what every already-identical report reports, since a sync gave the
# cluster's copy a different mtime. Counting those made a pull that moved
# nothing announce 120 files. One implementation, because two copies of a
# counting rule drift and the drift is a number nobody can check.
report_transfers() {   # <rsync itemized output> <label> [destination shown]
    local out="$1" label="$2" where="${3:-}" n
    n="$(printf '%s' "${out}" | grep -cE '^[<>ch]' || true)"
    if [ "${n}" = 0 ]; then
        step "${label}: nothing new"
    else
        step "${label}: ${n} file(s)${where:+ -> ${where}}"
        printf '%s\n' "${out}" | grep -E '^[<>ch]' | sed 's/^/  /'
    fi
    PULLED=$((PULLED + n))
    return 0
}

# ---------------------------------------------------------------- job logs
# Under build/slurm/, which .gitignore's `build/` covers, so a pulled log never shows up as
# repository drift on this side either.
if [ -n "${JOB}" ]; then
    pull_one "${SLURM_LOGDIR}/*-${JOB}.out" "${REPO_DIR}/${SLURM_LOGDIR}" "job ${JOB} log"
    [ "${PULLED}" = 0 ] && warn "no log for job ${JOB} — check the id with: ssh ${REMOTE} 'sacct -u \$USER'"
    exit 0
fi

pull_one "${SLURM_LOGDIR}/*.out" "${REPO_DIR}/${SLURM_LOGDIR}" "job logs"

# ----------------------------------------------------------------- reports
# What comes back is each run's RECORD -- reports/status/logs/runs/<run>/: its
# meta.tsv, run.tsv, stage logs, MANIFEST.tsv and the flow.sh it executed -- the
# patch it measured, and the files its MANIFEST says it created (the ones with a
# sha256: what a stage that ran wrote). The status board does NOT come back.
# status.md/.html, logs/stages.tsv and logs/<stage>.log are rebuilt HERE, by
# folding each new record into this checkout's board, oldest first, over the
# files that actually ended up on this side. A board copied from the cluster
# describes the cluster's tree; one rebuilt here describes this one, and it keeps
# whatever this checkout's board already knew about the stages the job did not run.
#
# WHICH RECORDS ARE NEW is a marker, not a listing: a record this checkout has
# folded carries logs/runs/<run>/.folded (flow.sh writes it for its own runs,
# this script for the ones it folds), and the marker never crosses the wire. So
# a record that pushback.sh already delivered is folded here just the same.
# A record is named by design and commit, so a second clean run at the same
# commit REPLACES the first one's run.tsv and meta.tsv under the same name, and
# the old marker would hide it (job 5833069's conform stages, landing on job
# 5833046's pnr record, TODO #140). So a run.tsv newer than its marker is new
# too: rsync keeps the cluster's mtimes, and the marker is written here after.
# Folding is order-independent besides: a row is never replaced by an older one.
#
# A VARIANT'S RUN (--hdl spire, a --build inside the design's build root) keeps
# its record and its board under that root, designs/<d>/build/<variant>/
# reports/status/, so those records are pulled too and each is folded into the
# board under its own root, never the design's own: before, a cluster's Spire
# record never came back and the variant board here was folded by hand
# (P-0031; wt.sh's fold had the same gap, P-0027). Only the records and patches
# under a variant root come back, not the rest of that build root (--build).
PY="${REPO_DIR}/.venv/bin/python"; [ -x "${PY}" ] || PY=python3
RSYNC+=(--exclude .folded)
pull_rel "designs/*/reports/status/logs/runs" "run records"
pull_rel "designs/*/reports/status/logs/patches" "patches"
pull_rel "designs/*/build/*/reports/status/logs/runs" "variant run records"
pull_rel "designs/*/build/*/reports/status/logs/patches" "variant patches"
NEW_RUNS=()
for r in "${REPO_DIR}"/designs/*/reports/status/logs/runs/*/ \
         "${REPO_DIR}"/designs/*/build/*/reports/status/logs/runs/*/; do
    [ -d "${r}" ] || continue
    [ ! -e "${r}.folded" ] || [ "${r}run.tsv" -nt "${r}.folded" ] && NEW_RUNS+=("$(r="${r%/}"; echo "${r#"${REPO_DIR}/"}")")
done

if [ "${#NEW_RUNS[@]}" = 0 ]; then
    step "no new runs — the local status boards are left as they are"
else
    # Oldest first, so the board ends on the newest run's rows.
    mapfile -t NEW_RUNS < <(for r in "${NEW_RUNS[@]}"; do
        d="$( { [ -f "${REPO_DIR}/${r}/meta.tsv" ] && awk -F'\t' '$1=="date"{print $2}' "${REPO_DIR}/${r}/meta.tsv"; } | tail -1)"
        printf '%s\t%s\n' "${d:-0}" "${r}"
    done | sort | cut -f2)
    for r in "${NEW_RUNS[@]}"; do
        man="${REPO_DIR}/${r}/MANIFEST.tsv"
        if [ "${DRY}" = yes ] || [ ! -f "${man}" ]; then
            step "${r##*/}: would pull the files its MANIFEST created and rebuild its board"
            continue
        fi
        files="$(awk -F'\t' '!/^#/ && $4 ~ /^[0-9a-f]{64}$/ {print $1}' "${man}")"
        if [ -n "${files}" ]; then
            out="$(printf '%s\n' "${files}" | "${RSYNC[@]}" --files-from=- \
                    "${REMOTE}:${RDIR}/" "${REPO_DIR}/" 2>&1)" \
                || warn "${r##*/}: some created files could not be pulled"
            report_transfers "${out}" "${r##*/}: created files"
        fi
        # The directory that owns the board: designs/<d>, or a variant's root
        # designs/<d>/build/<variant>.
        design_dir="${r%%/reports/status/*}"
        if "${PY}" "${REPO_DIR}/scripts/flow_report.py" --run-dir "${REPO_DIR}/${r}" \
               --repo "${REPO_DIR}" --out-dir "${REPO_DIR}/${design_dir}/reports/status" \
               >/dev/null 2>&1; then
            : > "${REPO_DIR}/${r}/.folded"
            ok "${r##*/}: folded into ${design_dir}/reports/status/status.html"
        else
            warn "${r##*/}: the status board could not be rebuilt from this record"
        fi
    done
fi

# -------------------------------------------------------------- build tree
# Opt-in: this is the netlist, the MLIR, the Verilog and the per-stage logs, and
# it grows to gigabytes once synth and the sweep have run. The job logs and the
# reports above are what answers "what happened"; this is for when you need the
# artifact itself.
#
# IT COMES BACK WHOLE, `build/sim/` included, and an object directory is shaped
# to the host that filled it: a `.d` names its source by absolute path, so the
# ones landing here name the cluster's checkout and `make` stops on the first it
# reads (TODO #95). Nothing is filtered out on this side -- the model and its
# objects are legitimately what someone asks for when they ask for the build
# tree -- and nothing needs to be: `hdl/scripts/rtlsim.sh --build` reads the
# `.build-host` marker it leaves in that directory and empties it when the
# answer is not this host.
if [ "${WANT_BUILD}" = yes ]; then
    pull_rel "designs/${DESIGN}/build" "build tree (${DESIGN})"
fi

# ---------------------------------------------------------------- summary
if [ "${DRY}" = yes ]; then
    ok "dry run — ${PULLED} file(s) would be pulled"
else
    ok "${PULLED} file(s) pulled from ${REMOTE}"
fi

# --update is silent about what it declined to overwrite, which would hide a
# real conflict, so ask rsync the opposite question and report the answer.
NEWER="$(rsync -rltn --checksum --no-perms --itemize-changes --existing \
            "${REMOTE}:${RDIR}/reports/status/" "${REPO_DIR}/reports/status/" 2>/dev/null \
         | grep -E '^>f.*c' | awk '{print $2}' | head -10)"
if [ -n "${NEWER}" ]; then
    warn "the cluster has different content for these, kept because the local copy is newer:"
    printf '%s\n' "${NEWER}" | sed 's/^/  /' >&2
    warn "  pull one deliberately with: rsync -a ${REMOTE}:${RDIR}/reports/status/<name> reports/status/"
fi
