#!/usr/bin/env bash
#
# Long stages that can be paused, checkpointed, stopped and resumed (TODO #157).
#
# WHY. ORFS resumes only at stage boundaries: the .odb between stages. One stage
# is one OpenROAD process, and XSTop's flat 5_1_grt ran 8 days at 361 GB as one
# (#155), so stopping it meant losing all of it. This puts the process itself
# under DMTCP (user-space checkpoint/restart, no root), so it can be written to
# disk mid-stage and continued from there. Verified 2026-11-10 inside the cluster
# chroot (unshare -rm + chroot): an 8-thread grt checkpointed at extra
# iteration 5/30, killed, restored in a new namespace, and its 5_1_grt.odb was
# md5-identical to an uninterrupted run's.
#
# COMMANDS
#   longrun.sh wrapper <real-exe> <state-dir>
#       Write <state-dir>/<name-of-exe>, a wrapper with this host's LONGRUN_*
#       settings baked in, and print its path. Hand that path over as
#       OPENROAD_EXE. Baked, not exported: ORFS's UNSET_AND_MAKE drops exported
#       variables between make levels (see pnr.sh), as it would LONGRUN_*.
#   longrun.sh exec <state-dir> -- <cmd> [args...]
#       Run <cmd> under DMTCP. One entry per (cwd, argv) under <state-dir>, so
#       re-running the same make target finds its own checkpoint: if the entry
#       was stopped and holds an image, it is RESTORED instead of started fresh.
#       Without LONGRUN_DMTCP (or for -version/-help) it is a plain exec, so a
#       wrapper left in place costs nothing on a host without DMTCP.
#   longrun.sh ls <state-dir>                 entries: state, argv, image, port
#   longrun.sh checkpoint <entry-dir>         write an image now, keep running
#   longrun.sh stop <entry-dir>               write an image, then end the process:
#                                             frees its memory; exec exits 75, and
#                                             re-running the same command resumes
#   longrun.sh freeze|thaw <scope-or-unit>    pause / continue a systemd --user unit
#                                             (cgroup freezer). CPU only: the memory
#                                             stays resident. Needs no DMTCP.
#
# ENVIRONMENT (where `exec`/`wrapper` run, i.e. inside a chroot if there is one)
#   LONGRUN_DMTCP     DMTCP install prefix (holds bin/dmtcp_launch). Unset: off.
#   LONGRUN_INTERVAL  seconds between automatic checkpoints; 0 or unset: none,
#                     only on demand. Each image is about the process's RSS.
#   LONGRUN_LDPATH    extra library dir for DMTCP itself (a chroot that lacks
#                     the host's libatomic.so.1, for one); default
#                     <LONGRUN_DMTCP>/lib/extra when that exists
#   LONGRUN_GZIP      1 to compress images. Off by default: gzip took 15 s for a
#                     335 MB image; at hundreds of GB it would take hours.
#   LONGRUN_KEEP      1 to keep a finished entry's image (default: deleted)
#
# EXIT CODES of `exec`: the command's own, or 75 when it was stopped by `stop`
# (EX_TEMPFAIL: make fails, and the same command line resumes it).
#
# LIMITS. Same host (or one with the same kernel/CPU features), same paths and
# same binaries: an image restores into the layout it was taken in. A stage must
# be re-entered the same way (same cwd, same argv) to find its image.
#
# ON THE CLUSTER (#157e). `scripts/slurm/submit.sh --chroot --longrun` runs a job
# with LONGRUN_DMTCP set to cluster.env's SLURM_LONGRUN_DMTCP, a DMTCP built on
# the nodes' own release and kept on shared storage, so the same install runs
# inside the chroot (the job) and natively on the node (`stop` from an
# `srun --overlap` step). The state dir must be on shared storage too, which
# <WORK>/longrun under the cluster checkout is; never a node's /tmp. Resume with
# the same command and `--nodelist <the node it stopped on>`.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die() { printf '\033[31m[longrun] error:\033[0m %s\n' "$*" >&2; exit 3; }
say() { printf '\033[36m[longrun]\033[0m %s\n' "$*" >&2; }
SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"

dmtcp_bin() {   # <tool> [entry-dir] -> path, preferring the prefix the entry recorded
    local d="${LONGRUN_DMTCP:-}"
    [ -z "${d}" ] && [ -n "${2:-}" ] && [ -f "$2/dmtcp" ] && d="$(cat "$2/dmtcp")"
    [ -n "${d}" ] && [ -x "${d}/bin/$1" ] || return 1
    printf '%s\n' "${d}/bin/$1"
}
# LONGRUN_LDPATH defaults to <prefix>/lib/extra when the install has one: that is
# where the libatomic.so.1 a 24.04 chroot lacks is kept (#157a, #157e).
[ -z "${LONGRUN_LDPATH:-}" ] && [ -n "${LONGRUN_DMTCP:-}" ] && [ -d "${LONGRUN_DMTCP}/lib/extra" ] && \
    LONGRUN_LDPATH="${LONGRUN_DMTCP}/lib/extra"
with_ld() { if [ -n "${LONGRUN_LDPATH:-}" ]; then LD_LIBRARY_PATH="${LONGRUN_LDPATH}${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}" "$@"; else "$@"; fi; }
state() { cat "$1/state" 2>/dev/null || echo none; }
setstate() { printf '%s\n' "$2" >"$1/state.tmp" && mv -f "$1/state.tmp" "$1/state"; }
images() { compgen -G "$1/ckpt/ckpt_*.dmtcp" || true; }
port() { [ -s "$1/port" ] || die "$1 has no coordinator port (not running under DMTCP?)"; cat "$1/port"; }

cmd="${1:-}"; shift || true
case "${cmd}" in

wrapper)
    [ $# = 2 ] || die "usage: longrun.sh wrapper <real-exe> <state-dir>"
    real="$1"; dir="$2"
    [ -x "${real}" ] || die "${real} is not executable"
    mkdir -p "${dir}"
    w="${dir}/$(basename "${real}")"
    {   printf '#!/usr/bin/env bash\n# Written by longrun.sh wrapper (TODO #157); regenerated on every run.\n'
        for v in LONGRUN_DMTCP LONGRUN_INTERVAL LONGRUN_LDPATH LONGRUN_GZIP LONGRUN_KEEP; do
            [ -n "${!v:-}" ] && printf 'export %s=%q\n' "${v}" "${!v}"
        done
        printf 'exec %q exec %q -- %q "$@"\n' "${SELF}" "$(cd "${dir}" && pwd)" "${real}"
    } >"${w}.tmp"
    chmod +x "${w}.tmp"; mv -f "${w}.tmp" "${w}"
    printf '%s\n' "${w}"
    ;;

exec)
    [ $# -ge 3 ] && [ "$2" = -- ] || die "usage: longrun.sh exec <state-dir> -- <cmd> [args...]"
    dir="$1"; shift 2
    for a in "$@"; do case "${a}" in -version|--version|-help|--help) exec "$@";; esac; done
    launch="$(dmtcp_bin dmtcp_launch)" || exec "$@"
    restart="$(dmtcp_bin dmtcp_restart)" || die "${LONGRUN_DMTCP}/bin has dmtcp_launch but no dmtcp_restart"
    key="$( { pwd; printf '%s\0' "$@"; } | sha1sum | cut -c1-12)"
    e="${dir}/${key}"; mkdir -p "${e}/ckpt"
    opts=(--new-coordinator --coord-port 0 --port-file "${e}/port" --ckptdir "${e}/ckpt"
          --interval "${LONGRUN_INTERVAL:-0}")
    imgs=($(images "${e}"))
    rm -f "${e}/port"
    resumed=0
    if [ "$(state "${e}")" = stopped ] && [ ${#imgs[@]} -gt 0 ]; then
        say "resuming ${e} from $(du -sh "${e}/ckpt" | cut -f1) of images ($(date -r "${imgs[0]}" '+%F %T'))"
        setstate "${e}" running; resumed=1
        # No --gzip/--no-gzip here: dmtcp_restart refuses them ("Invalid Argument"),
        # and the restored process keeps the setting it was launched with.
        run=("${restart}" "${opts[@]}" "${imgs[@]}")
    else
        [ "${LONGRUN_GZIP:-0}" = 1 ] && opts+=(--gzip) || opts+=(--no-gzip)
        rm -f "${e}"/ckpt/*
        { pwd; printf '%q ' "$@"; echo; } >"${e}/argv"
        printf '%s\n' "${LONGRUN_DMTCP}" >"${e}/dmtcp"
        date '+%F %T' >"${e}/started"
        setstate "${e}" running
        say "under DMTCP: ${e} (interval ${LONGRUN_INTERVAL:-0} s; longrun.sh checkpoint|stop ${e})"
        run=("${launch}" "${opts[@]}" "$@")
    fi
    if [ "${resumed}" = 1 ]; then
        # A restored process puts its stdout/stderr back at the file offsets it
        # had when the image was taken. If they are now a regular file opened
        # without O_APPEND (a new SLURM job's log), it writes over that file's
        # start: cluster job 6140741 lost its own header lines that way (#157e).
        # Pipes have no offset.
        with_ld "${run[@]}" > >(cat) 2> >(cat >&2) & pid=$!
    else
        with_ld "${run[@]}" & pid=$!
    fi
    for s in TERM INT HUP; do trap "kill -${s} ${pid} 2>/dev/null || true" "${s}"; done
    rc=0; while :; do wait "${pid}" && rc=0 || rc=$?; kill -0 "${pid}" 2>/dev/null || break; done
    if [ "$(state "${e}")" = stopping ]; then
        setstate "${e}" stopped
        say "stopped with an image in ${e}/ckpt; run the same command again to resume"
        exit 75
    fi
    rm -f "${e}/port"
    if [ "${rc}" != 0 ]; then
        # Never delete an image on a failure: a restore that failed is retried by
        # running the same command again, and a crashed run's last periodic image
        # is the only thing left of it. A fresh launch replaces it.
        if [ "${resumed}" = 1 ]; then setstate "${e}" stopped; say "resume failed (rc ${rc}); image kept, state back to stopped"
        else setstate "${e}" "failed rc=${rc} $(date '+%F %T')"; fi
        exit "${rc}"
    fi
    setstate "${e}" "done rc=0 $(date '+%F %T')"
    [ "${LONGRUN_KEEP:-0}" = 1 ] || rm -rf "${e}/ckpt"
    exit 0
    ;;

ls)
    [ $# = 1 ] || die "usage: longrun.sh ls <state-dir>"
    for e in "$1"/*/; do
        e="${e%/}"; [ -f "${e}/argv" ] || continue
        imgs=($(images "${e}"))
        img="none"; [ ${#imgs[@]} -gt 0 ] && img="$(du -shc "${imgs[@]}" | tail -1 | cut -f1) at $(date -r "${imgs[0]}" '+%F %T')"
        printf '%s\n  state: %s   started: %s   port: %s\n  image: %s\n  argv:  %s\n' \
            "${e}" "$(state "${e}")" "$(cat "${e}/started" 2>/dev/null)" "$(cat "${e}/port" 2>/dev/null || echo -)" \
            "${img}" "$(sed -n 2p "${e}/argv")"
    done
    ;;

checkpoint|stop)
    [ $# = 1 ] || die "usage: longrun.sh ${cmd} <entry-dir>"
    e="${1%/}"
    [ "$(state "${e}")" = running ] || die "${e} is $(state "${e}"), not running"
    c="$(dmtcp_bin dmtcp_command "${e}")" || die "no dmtcp_command: set LONGRUN_DMTCP"
    p="$(port "${e}")"
    # The image is about the process's resident size; refuse a write that cannot fit.
    need=0
    for pid in $(with_ld "${c}" -p "${p}" --list 2>/dev/null | grep -oE 'PID[: ]+[0-9]+' | grep -oE '[0-9]+$' || true); do
        r=$(awk '/^VmRSS/{print $2}' "/proc/${pid}/status" 2>/dev/null || echo 0); need=$((need + r))
    done
    avail=$(df -Pk "${e}/ckpt" | awk 'NR==2{print $4}')
    [ "${need}" -gt 0 ] && [ "${avail}" -lt $((need + need / 10)) ] && \
        die "image needs ~$((need / 1048576)) GiB, ${e}/ckpt has $((avail / 1048576)) GiB free"
    t0=$(date +%s)
    if [ "${cmd}" = stop ]; then
        setstate "${e}" stopping
        with_ld "${c}" -p "${p}" --kcheckpoint >/dev/null || { setstate "${e}" running; die "dmtcp_command --kcheckpoint failed"; }
        for _ in $(seq 1 600); do [ "$(state "${e}")" = stopped ] && break; sleep 2; done
        say "$(state "${e}") after $(( $(date +%s) - t0 )) s; image: $(du -sh "${e}/ckpt" | cut -f1)"
    else
        with_ld "${c}" -p "${p}" --bcheckpoint >/dev/null || die "dmtcp_command --bcheckpoint failed"
        date '+%F %T' >"${e}/last-checkpoint"
        say "checkpointed in $(( $(date +%s) - t0 )) s; image: $(du -sh "${e}/ckpt" | cut -f1)"
    fi
    ;;

freeze|thaw)
    [ $# = 1 ] || die "usage: longrun.sh ${cmd} <scope-or-unit>"
    u="$1"; case "${u}" in *.*) ;; *) u="${u}.scope";; esac
    systemctl --user "${cmd}" "${u}"
    say "${u}: $(systemctl --user show -p FreezerState --value "${u}")"
    ;;

*) die "usage: longrun.sh wrapper|exec|ls|checkpoint|stop|freeze|thaw ... (see the header)";;
esac
}; exit
