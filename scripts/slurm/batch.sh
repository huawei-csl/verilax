#!/usr/bin/env bash
#
# The job script. Runs ON a compute node, under sbatch, submitted by
# scripts/slurm/submit.sh -- it is not meant to be run by hand, though it can be
# (`bash scripts/slurm/batch.sh <command>` runs the command in the same
# environment on the login node).
#
# The #SBATCH lines below are defaults only: submit.sh passes -J, -o, -t, -p,
# -c and --mem on the command line, and a command-line flag beats an in-script
# directive. They exist so that a bare `sbatch scripts/slurm/batch.sh ...` still
# lands somewhere sane.
#
#SBATCH -J verilax
#SBATCH -o build/slurm/slurm-%A.out
#SBATCH -t 1-00:00:00
#SBATCH -c 8
#SBATCH --mem=16G

set -uo pipefail

# SLURM does not run this file where it lives: it copies the batch script into
# /var/spool/slurmd/job<id>/slurm_script and runs the copy, so BASH_SOURCE
# points at the spool and the usual dirname walk lands nowhere. SLURM_SUBMIT_DIR
# is the directory sbatch was invoked from, which submit.sh guarantees is the
# repository. Fall back to BASH_SOURCE so a direct `bash scripts/slurm/batch.sh`
# still works, and check either answer rather than trusting it.
# The marker is a TRACKED file. `cluster.env` is not one here -- it names an
# internal host and this repository is public -- so probing for it conflated two
# different failures: "this is not the repository" and "the repository is here
# and its config never arrived". They need different messages, because the fix
# for the second is a sync and the fix for the first is a path.
REPO_DIR="${SLURM_SUBMIT_DIR:-}"
if [ -z "${REPO_DIR}" ] || [ ! -f "${REPO_DIR}/harness.yaml" ]; then
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd)"
fi
[ -f "${REPO_DIR}/harness.yaml" ] || {
    printf '[batch] error: cannot find the repository (tried SLURM_SUBMIT_DIR=%s)\n' \
        "${SLURM_SUBMIT_DIR:-<unset>}" >&2
    exit 1
}
[ -f "${REPO_DIR}/scripts/slurm/cluster.env" ] || {
    printf '[batch] error: %s/scripts/slurm/cluster.env is missing.\n' "${REPO_DIR}" >&2
    printf '        It is untracked by design, so it travels by scp, not by git:\n' >&2
    printf '        run scripts/slurm/sync.sh from the local checkout.\n' >&2
    exit 1
}
HERE="${REPO_DIR}/scripts/slurm"
cd "${REPO_DIR}"
. "${HERE}/cluster.env"

# SSH forwards the client's LC_* into the job and the cluster has none of those
# locales, so perl -- which yosys and verilator call -- warns on every single
# invocation and buries the real log. One line, and the logs are readable.
export LC_ALL=C.UTF-8 LANG=C.UTF-8

# Activate properly rather than prepending PATH: conda's verilator and yosys
# read VERILATOR_ROOT and friends from the activation hooks, and a PATH-only
# setup finds the binary but not its data files.
if [ -f "${SLURM_CONDA}/../../etc/profile.d/conda.sh" ]; then
    # shellcheck disable=SC1091
    . "${SLURM_CONDA}/../../etc/profile.d/conda.sh"
    conda activate "${SLURM_CONDA}" 2>/dev/null || export PATH="${SLURM_CONDA}/bin:${PATH}"
else
    export PATH="${SLURM_CONDA}/bin:${PATH}"
fi

# Tools that are NOT in the conda env and cannot be: the RISC-V cross compiler
# is a 1.6 GB xPack release, which conda-forge does not carry, and the `fw`
# stage needs it on PATH by name (CROSS defaults to riscv-none-elf-). Declared
# in cluster.env rather than hardcoded here, because where a host keeps such a
# thing is a property of the host -- the same reason hdl/scripts/local.env
# exists for the local one.
if [ -n "${SLURM_PATH_EXTRA:-}" ]; then
    export PATH="${SLURM_PATH_EXTRA}:${PATH}"
fi

# hdl/scripts/local.env is what points PYTHON and YOSYS_EXE at that env. The
# hdl/ scripts source it themselves; sim/ and the Python stages do not, so do it
# here for them, exactly as scripts/flow.sh does on a developer box.
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
export PYTHON PYCIRCUIT_ROOT PYCC MLIR_PREFIX

# Parallelism: honour what SLURM actually granted rather than the node's core
# count, or a -c 8 job will fork 96 compilers on a big node.
if [ -n "${SLURM_CPUS_PER_TASK:-}" ]; then
    export JOBS="${JOBS:-${SLURM_CPUS_PER_TASK}}"
    export MAKEFLAGS="${MAKEFLAGS:--j${SLURM_CPUS_PER_TASK}}"
    # OpenROAD's own threads (pnr.sh, signoff.sh): nproc can see the whole node.
    export PNR_CORES="${PNR_CORES:-${SLURM_CPUS_PER_TASK}}"
fi

# Provenance in the log itself. A result whose log cannot say which tree and
# which tools produced it is a result that has to be re-run to be trusted.
printf '=== verilax cluster job ============================================\n'
printf 'job        %s on %s\n' "${SLURM_JOB_ID:-<none>}" "$(hostname)"
printf 'repo       %s\n' "${REPO_DIR}"
printf 'identity   %s\n' "$(scripts/slurm/sync.sh --id 2>/dev/null || echo '<unavailable>')"
printf 'branch     %s\n' "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
printf 'python     %s\n' "$(${PYTHON:-python3} -V 2>&1)"
printf 'yosys      %s\n' "$(${YOSYS_EXE:-yosys} -V 2>/dev/null | head -1 | cut -d' ' -f1-2)"
printf 'verilator  %s\n' "$(verilator --version 2>/dev/null)"
printf 'started    %s\n' "$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
printf 'command    %s\n' "$*"
printf '====================================================================\n\n'

"$@"
rc=$?

printf '\n=== finished %s, exit %d ===\n' "$(date -u '+%Y-%m-%d %H:%M:%S UTC')" "${rc}"

# Hand the results back, so the run ends by DELIVERING rather than by leaving
# something for someone to remember to fetch. Guarded twice on purpose: `|| true`
# because a push that failed must never change what the job reports about the
# command it ran, and pushback.sh exits 0 on every internal failure for the same
# reason. It is a no-op when push-back is not configured, and it runs after the
# exit line above rather than before, so the log's own account of the job is
# complete before anything is copied.
bash scripts/slurm/pushback.sh || true

exit "${rc}"
