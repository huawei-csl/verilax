#!/usr/bin/env bash
#
# Sync, then run something on the cluster. The only entry point you need.
#
#   scripts/slurm/submit.sh sim/verif/sweep_traces.sh
#   scripts/slurm/submit.sh --time 3-00:00:00 --cpus 16 scripts/flow.sh --to sweep
#   scripts/slurm/submit.sh --name synth hdl/scripts/synth.sh --corner SS
#   scripts/slurm/submit.sh --alloc bash -i            # interactive shell on a compute node
#   scripts/slurm/submit.sh --now scripts/ndf-check.sh --strict   # login node, no queue
#   scripts/slurm/submit.sh --no-sync ...                         # trust the cluster as-is
#
# Results stay on the cluster. When the job finishes: scripts/slurm/pull.sh
#
#   --time T       wall clock, sbatch syntax           (default 1-00:00:00)
#   --cpus N       cores                               (default 8)
#   --mem M        memory                              (default 16G)
#   --partition P  comma-separated                     (default: cluster.env's SLURM_PARTITION)
#   --name N       job name, also the log name         (default: the command)
#   --alloc        salloc + srun --pty: interactive, on a compute node
#   --now          run on the login node, interactively, instead of queueing
#   --no-sync      skip the sync; refuse anyway if the cluster has drifted
#   --chroot       run the command inside the minted Ubuntu 24.04 userland
#                  (chroot.sh): what `pnr` needs, whose tools the nodes' glibc
#                  cannot run
#   --longrun      run OpenROAD under DMTCP, so a long step can be stopped with an
#                  image and resumed by a later job (TODO #157e): sets
#                  LONGRUN_DMTCP to cluster.env's SLURM_LONGRUN_DMTCP (and
#                  LONGRUN_INTERVAL to SLURM_LONGRUN_INTERVAL, if set)
#   --nodelist N   sbatch -w N: the node a stopped job's image was taken on, for
#                  the job that resumes it (an image restores only on the same
#                  CPU features)
#   --item N       the work item the job serves (`206`, `#141f`): the job's
#                  comment `item=#N`, and FLOW_ITEM in its environment, so that
#                  `harness.py inflight` names the item beside the job (default:
#                  $FLOW_ITEM, else the id of meridian's MERIDIAN_AGENT_ID)
#   --dry-run      print the sbatch line, submit nothing
#
# WHY sbatch AND NOT salloc + ssh, WHICH IS THE OBVIOUS FIRST DESIGN
#
# Three reasons, and the first is the one that bites:
#
#   * the login node reboots weekly. Queued and running SLURM jobs survive it --
#     the controller is on another machine -- but an salloc held FROM the login
#     node does not, and neither does an ssh session, a tmux or a nohup. They
#     die with no sacct record at all, which is the worst way to lose six hours
#     of routing;
#   * an interactive allocation is tied to your terminal. A pnr run is hours,
#     and closing a laptop should not be a decision about it;
#   * `sacct` reports MaxRSS for a batch job. That number is the whole reason to
#     know a stage's real memory cost, and an ssh'd run tells you nothing.
#
# --alloc is still here, because an interactive shell on a big node is the right
# tool for DEBUGGING a stage that fails only there. It is not the way to run one,
# and it prints so.
#
# IT SYNCS FIRST, EVERY TIME, AND REFUSES TO SUBMIT AGAINST A TREE THAT IS NOT
# YOURS. A cluster checkout silently one commit behind is the single most
# expensive failure mode there is: the job runs, it succeeds, it writes a
# plausible number, and the number is from the old code. scripts/slurm/sync.sh
# makes the trees identical and proves it with a tree hash; this script will not
# call sbatch until that check has passed. --no-sync skips the push, not the
# check.
#
# WALL CLOCK: on the cluster this was written for, some partitions cap at two
# days and anything over 2-00:00:00 is ineligible there; others have no limit. Ask for more than two days and keep
# at least one of those in --partition, or the job pends forever.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
cd "${REPO_DIR}"
. "${HERE}/cluster.env"

die()  { printf '\033[31m[submit] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[submit]\033[0m %s\n' "$*"; }
ok()   { printf '\033[32m[submit]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

NAME=""
NOW=no
ALLOC=no
SYNC=yes
DRY=no
CHROOT=no
LONGRUN=no
NODELIST=""
ITEM=""
while [ $# -gt 0 ]; do
    case "$1" in
        --time)      SLURM_TIME=${2:?};      shift 2 ;;
        --cpus)      SLURM_CPUS=${2:?};      shift 2 ;;
        --mem)       SLURM_MEM=${2:?};       shift 2 ;;
        --partition) SLURM_PARTITION=${2:?}; shift 2 ;;
        --name)      NAME=${2:?};            shift 2 ;;
        --alloc)     ALLOC=yes; shift ;;
        --now)       NOW=yes;   shift ;;
        --no-sync)   SYNC=no;   shift ;;
        --dry-run)   DRY=yes;   shift ;;
        --chroot)    CHROOT=yes; shift ;;
        --longrun)   LONGRUN=yes; shift ;;
        --nodelist)  NODELIST=${2:?};        shift 2 ;;
        --item)      ITEM="#${2#\#}";       shift 2 ;;
        -h|--help)   usage; exit 0 ;;
        --)          shift; break ;;
        -*)          die "unknown option: $1 (see --help)" ;;
        *)           break ;;
    esac
done
[ $# -gt 0 ] || { usage; exit 1; }
[ "${ALLOC}" = yes ] && [ "${NOW}" = yes ] && die "--alloc and --now are two different places to run; pick one"

# --longrun: what the job's environment carries into chroot.sh and pnr.sh. The
# job inherits the environment sbatch is called with, so it is set on that call.
JOBENV=()
if [ "${LONGRUN}" = yes ]; then
    [ -n "${SLURM_LONGRUN_DMTCP:-}" ] || die "--longrun: cluster.env sets no SLURM_LONGRUN_DMTCP (a DMTCP install on shared storage)"
    JOBENV=(env "LONGRUN_DMTCP=${SLURM_LONGRUN_DMTCP}")
    [ -n "${SLURM_LONGRUN_INTERVAL:-}" ] && JOBENV+=("LONGRUN_INTERVAL=${SLURM_LONGRUN_INTERVAL}")
fi

if [ -z "${ITEM}" ]; then
    if [ -n "${FLOW_ITEM:-}" ]; then ITEM="#${FLOW_ITEM#\#}"
    elif [[ "${MERIDIAN_AGENT_ID:-}" =~ -(R?[0-9]+[a-z0-9]*)$ ]]; then ITEM="#${BASH_REMATCH[1]}"
    fi
fi
# --item: the job's comment, and FLOW_ITEM for a flow run inside it (chroot.sh
# carries it in). An id only — no spaces, nothing a shell would read twice.
if [ -n "${ITEM}" ]; then
    [[ "${ITEM}" =~ ^#R?[0-9]+[a-z0-9]*$ ]] || die "--item takes an item id such as 206 or 141f, not '${ITEM#\#}'"
    [ ${#JOBENV[@]} -gt 0 ] || JOBENV=(env)
    JOBENV+=("FLOW_ITEM=${ITEM}")
fi

# Default job name: the command's basename, minus its extension, so a log is
# findable by what it ran rather than by its job id alone.
if [ -z "${NAME}" ]; then
    NAME="$(basename "$1")"; NAME="${NAME%.*}"
fi

# The wrapper goes in front of the command after the name is taken from it, so
# a job is still named for what it runs.
[ "${CHROOT}" = yes ] && set -- scripts/slurm/chroot.sh "$@"

# ------------------------------------------------------------------ the sync
if [ "${SYNC}" = yes ]; then
    "${HERE}/sync.sh" || die "sync failed — not submitting against an unknown tree"
else
    step "sync skipped — checking the cluster anyway"
    "${HERE}/sync.sh" --check \
        || die "the cluster is NOT running this tree; drop --no-sync, or fix it deliberately"
fi

# ------------------------------------------------------------------- submit
LOG="${SLURM_LOGDIR}/${NAME}-%A.out"
SBATCH=("${JOBENV[@]}" sbatch
    ${NODELIST:+-w "${NODELIST}"}
    -J "${NAME}"
    ${ITEM:+--comment "item=${ITEM}"}
    -o "${LOG}"
    -t "${SLURM_TIME}"
    -p "${SLURM_PARTITION}"
    -c "${SLURM_CPUS}"
    --mem "${SLURM_MEM}"
    scripts/slurm/batch.sh "$@")

if [ "${ALLOC}" = yes ]; then
    step "salloc   -t ${SLURM_TIME} -p ${SLURM_PARTITION} -c ${SLURM_CPUS} --mem ${SLURM_MEM}"
    step "this holds the allocation from YOUR terminal — it dies if the session drops,"
    step "and so does the login node's weekly reboot. For a real run, drop --alloc."
    # Through batch.sh, not a bare shell: the point of an interactive allocation
    # is to reproduce what the job would see, and that is the environment
    # batch.sh builds. `--alloc bash -i` therefore lands in a shell that already
    # has the conda env, local.env and the granted core count in it.
    exec ssh -tt "${SLURM_HOST}" \
        "cd ${SLURM_DIR} && salloc -J ${NAME} -t ${SLURM_TIME} -p ${SLURM_PARTITION} \
         -c ${SLURM_CPUS} --mem ${SLURM_MEM} \
         ${NODELIST:+-w ${NODELIST}} ${JOBENV[*]:+$(printf '%q ' "${JOBENV[@]}")}srun --pty bash scripts/slurm/batch.sh $(printf '%q ' "$@")"
fi

if [ "${NOW}" = yes ]; then
    step "running on the login node — no queue, dies if the session drops"
    exec ssh -tt -o BatchMode=yes "${SLURM_HOST}" \
        "cd ${SLURM_DIR} && ${JOBENV[*]:+$(printf '%q ' "${JOBENV[@]}")}bash scripts/slurm/batch.sh $(printf '%q ' "$@")"
fi

if [ "${DRY}" = yes ]; then
    printf '%q ' "${SBATCH[@]}"; printf '\n'
    exit 0
fi

step "sbatch   ${NAME}: -t ${SLURM_TIME} -p ${SLURM_PARTITION} -c ${SLURM_CPUS} --mem ${SLURM_MEM}"
OUT="$(ssh -o BatchMode=yes "${SLURM_HOST}" \
    "cd ${SLURM_DIR} && mkdir -p ${SLURM_LOGDIR} && $(printf '%q ' "${SBATCH[@]}")" 2>&1)" \
    || die "sbatch refused the job:
${OUT}"

printf '%s\n' "${OUT}"
JOB="$(printf '%s' "${OUT}" | grep -oE '[0-9]+$' | tail -1)"
[ -n "${JOB}" ] || exit 0

ok "job ${JOB} — log ${SLURM_LOGDIR}/${NAME}-${JOB}.out"
cat <<EOF

  watch     ssh ${SLURM_HOST} 'tail -f ${SLURM_DIR}/${SLURM_LOGDIR}/${NAME}-${JOB}.out'
  queue     ssh ${SLURM_HOST} 'squeue -u \$USER'
  why       ssh ${SLURM_HOST} 'scontrol show job ${JOB}'
  after     ssh ${SLURM_HOST} 'sacct -j ${JOB} --format=JobID,Partition,Elapsed,Timelimit,State,MaxRSS -P'
  cancel    ssh ${SLURM_HOST} 'scancel ${JOB}'

  and then  scripts/slurm/pull.sh --job ${JOB}      # nothing comes back on its own
EOF
