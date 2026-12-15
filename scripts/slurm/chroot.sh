#!/usr/bin/env bash
#
# Run one command inside the minted Ubuntu 24.04 userland, on a compute node,
# with the repository at the path it has on the cluster. What `submit.sh
# --chroot` puts in front of a job's command (TODO #140):
#
#   scripts/slurm/submit.sh --chroot --mem 160G --cpus 32 --time 3-00:00:00 \
#       --partition bigmem scripts/flow.sh --design cva6-ara --to conform-pnr
#
# WHY. `pnr` cannot run on the nodes directly: the OpenROAD and yosys builds
# hdl/scripts/local.env names on the developer host link a newer glibc (2.39)
# than the nodes carry (2.35). #120n solved that for XiangShan's block routes
# (designs/xiangshan/hw/pnr/offload-route.sh): a docker image of the release
# the binaries were built on, minted ONCE into a plain directory tree on shared
# storage, entered with `unshare -rm` + bind mounts + `chroot`. That driver runs
# ORFS's make by itself, so what it produces is a layout and not a run record.
# This runs the flow itself in the same userland, so a cluster `pnr` is a
# `scripts/flow.sh` run like any other: its record comes home through
# pushback.sh / pull.sh and folds onto the design's board.
#
# WHAT IS MOUNTED. Everything comes from cluster.env, which is untracked (it
# names the cluster's paths), so this script names none:
#   SLURM_CHROOT_ROOTFS  the minted tree (offload-route.sh's smoke mints it;
#                        it must hold .minted)
#   SLURM_CHROOT_BINDS   space-separated src:dst[:ro], each mounted at dst
#                        inside. Shared storage at its own path (the checkout,
#                        the conda env, the cross compiler), the OpenROAD tool
#                        tree at the absolute path its RUNPATH names, the
#                        KLayout env at its prefix, and the node's own git,
#                        which the userland lacks and flow.sh needs for the
#                        run's commit (it links only libc, libz and pcre2)
#   SLURM_CHROOT_ENV     space-separated NAME=value set inside, after
#                        batch.sh's environment: OPENROAD_EXE, YOSYS_EXE and
#                        the rest, which outside would name binaries the node
#                        cannot run
# The node's /proc, /sys and /dev, and its /tmp (scratch only: what must
# outlive the job is written under the checkout, on shared storage).
#
# CHECKPOINTS (TODO #157e). With LONGRUN_DMTCP in the job's environment
# (`submit.sh --longrun`) it is passed in, and pnr.sh runs every OpenROAD step
# under DMTCP. The install lives on shared storage (bound in with it) and was
# built on the nodes' release, so `longrun.sh stop` also runs outside, from an
# `srun --overlap --jobid` step on the node. Images go to <WORK>/longrun, under
# the checkout: shared storage, so the next job finds them.
#
# NOT FOR THE VERILATOR STAGES. The userland carries no C/C++ compiler, so
# rtlsim and the conform-* model builds fail in it (`g++: No such file`, job
# 5807621). They need nothing the nodes lack: run them in an ordinary job,
# without --chroot, and keep --chroot for synth/pnr/signoff.
#
# THE CAP is the job's own SLURM cgroup (`--mem`), which the chroot does not
# leave. KLayout's wrapper finds no systemd scope here and says so; it then
# reads the cgroup it is already in (hdl/scripts/klayout-capped.sh), which on
# the nodes has memory.max = --mem and memory.swap.max 0, so KLAYOUT_MEM_MAX is
# set to the job's memory.
{   # Parsed whole before it runs (TODO #113a): an edit saved mid-run cannot splice in.

set -euo pipefail

die() { printf '\033[31m[chroot] error:\033[0m %s\n' "$*" >&2; exit 3; }
say() { printf '\033[36m[chroot]\033[0m %s\n' "$*" >&2; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/../.." && pwd)"
. "${HERE}/cluster.env"

R="${SLURM_CHROOT_ROOTFS:-}"
[ -n "${R}" ] || die "cluster.env sets no SLURM_CHROOT_ROOTFS"
[ -e "${R}/.minted" ] || die "no minted userland at ${R} (designs/xiangshan/hw/pnr/offload-route.sh <Block> smoke mints it)"
[ $# -gt 0 ] || die "usage: chroot.sh <command> [args...]"

# ---------------------------------------------------- outside: enter a namespace
if [ "${VERILAX_CHROOT_STAGE:-}" != ns ]; then
    command -v unshare >/dev/null || die "no unshare on $(hostname)"
    say "entering ${R} (minted $(cat "${R}/.minted")) on $(hostname)"
    VERILAX_CHROOT_STAGE=ns exec unshare -rm bash "${BASH_SOURCE[0]}" "$@"
fi

# ------------------------------------- inside the namespace: mount, then chroot
# Mount points are made in the tree BEFORE it goes read-only; making one is the
# only write this script does to the shared userland, and an empty directory or
# file there changes nothing a job sees.
binds=()
for b in ${SLURM_CHROOT_BINDS:-}; do
    IFS=: read -r src dst mode <<<"${b}"
    [ -n "${src}" ] && [ -n "${dst}" ] || die "SLURM_CHROOT_BINDS entry '${b}' is not src:dst[:ro]"
    [ -e "${src}" ] || die "bind source ${src} does not exist on $(hostname)"
    if [ -d "${src}" ]; then mkdir -p "${R}${dst}"
    else mkdir -p "$(dirname "${R}${dst}")"; [ -e "${R}${dst}" ] || : >"${R}${dst}"; fi
    binds+=("${src}|${dst}|${mode}")
done
mkdir -p "${R}${REPO_DIR}"

mount --rbind "${R}" "${R}"
mount -o remount,bind,ro "${R}"
for m in proc sys dev tmp; do mount --rbind "/${m}" "${R}/${m}"; done
for b in "${binds[@]}"; do
    IFS='|' read -r src dst mode <<<"${b}"
    mount --rbind "${src}" "${R}${dst}"
    [ "${mode}" = ro ] && mount -o remount,bind,ro "${R}${dst}"
done
# The checkout last, so a bind of its parent (shared storage) cannot shadow it.
mountpoint -q "${R}${REPO_DIR}" || mount --bind "${REPO_DIR}" "${R}${REPO_DIR}"

# The environment batch.sh built, plus the chroot's own overrides. PATH keeps
# batch.sh's entries (conda env, cross compiler: shared storage, mounted at
# their own paths) ahead of the userland's.
envs=(VERILAX_CHROOT=1 "PATH=${PATH}:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
      QT_QPA_PLATFORM=offscreen
      # The job inherits the node's /run/user/<uid>, which the userland has
      # not got, and OpenROAD's Qt (final_report.tcl's images) refuses to
      # start without it: GUI-0077 ended 6_report in job 5807621. A private
      # one under the node's /tmp, made below.
      "XDG_RUNTIME_DIR=/tmp/xdg-runtime-${SLURM_JOB_ID:-$$}")
# KLayout's wrapper refuses a cgroup cap above the one it asks for, and here the
# cap is the job's --mem (SLURM sets memory.max to it, swap 0): ask for that.
[ -n "${SLURM_MEM_PER_NODE:-}" ] && envs+=("KLAYOUT_MEM_MAX=${KLAYOUT_MEM_MAX:-${SLURM_MEM_PER_NODE}M}")
for e in ${SLURM_CHROOT_ENV:-}; do envs+=("${e}"); done
# DMTCP checkpoint/restart (hdl/scripts/longrun.sh, TODO #157e): submit.sh
# --longrun exports LONGRUN_DMTCP (and LONGRUN_INTERVAL) into the job. Named
# here, after SLURM_CHROOT_ENV, so a job's own choice wins over a default.
# FLOW_ITEM (submit.sh --item) is what the run is for, recorded in its meta.tsv.
for v in LONGRUN_DMTCP LONGRUN_LDPATH LONGRUN_INTERVAL LONGRUN_GZIP LONGRUN_KEEP FLOW_ITEM; do
    [ -n "${!v:-}" ] && envs+=("${v}=${!v}")
done
unset VERILAX_CHROOT_STAGE
exec chroot "${R}" /usr/bin/env "${envs[@]}" bash -c 'mkdir -p -m 700 "$XDG_RUNTIME_DIR" && cd "$1" && shift && {
    printf "[chroot] in %s: openroad %s, yosys %s, git %s\n" "$(. /etc/os-release; echo "$PRETTY_NAME")" \
        "$("${OPENROAD_EXE:-openroad}" -version 2>/dev/null | head -1)" \
        "$("${YOSYS_EXE:-yosys}" -V 2>/dev/null | cut -d" " -f2)" \
        "$(git --version 2>/dev/null | cut -d" " -f3)" >&2
    exec "$@"; }' _ "${PWD}" "$@"
}; exit
