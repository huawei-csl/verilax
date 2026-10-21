#!/usr/bin/env bash
#
# KLayout, under a memory cap it cannot outgrow (TODO #123).
#
#   hdl/scripts/klayout-capped.sh -zz -rd in_gds=... -r deck.lydrc   # as klayout, capped
#   KLAYOUT_MEM_MAX=48G hdl/scripts/klayout-capped.sh ...             # a different cap
#   hdl/scripts/klayout-capped.sh --resolve                           # the binary it would run
#   hdl/scripts/klayout-capped.sh --cap                               # the cap it would apply
#   hdl/scripts/klayout-capped.sh -v                                  # passed straight through
#
# Every KLayout launch in this repository goes through here: signoff.sh, pnr.sh
# and drc-control.sh hand it to ORFS as KLAYOUT_CMD and call it themselves, so
# `make drc`, the GDS merge (6_1_merge) and the metal-subset runs all land in
# it. The real binary travels as KLAYOUT_BIN -- every name starting with KLAYOUT
# survives ORFS's UNSET_AND_MAKE, which drops the rest of the environment -- and
# falls back to local.env's KLAYOUT_CMD, then PATH, skipping this script under
# either name so a local.env that already points KLAYOUT_CMD here cannot recurse.
#
# WHY. On 2026-10-12/13 the full ASAP7 deck over cva6-ara's 1.3 GB GDS ran 24 h
# and had to be killed by hand at more than 260 GB. This host's user slice caps
# RAM at 80 GiB and swap at nothing, so once KLayout outgrew the slice the kernel
# paged it -- and every neighbour in the slice -- through 182 GB of swap, and the
# host spent its last day on page faults. flow.sh's --mem-floor watches
# MemAvailable and never fired: a slice cap keeps MemAvailable above the floor
# while the process grows into swap. Nothing about the process ended it.
#
# WHAT. The binary runs in a transient systemd scope of its own with MemoryMax
# and MemorySwapMax=0, as designs/xiangshan's elaborate.sh and harden.sh already
# run theirs, so it dies alone at a recorded number instead of dragging the host
# through swap. The cap is CHECKED, not assumed: inside the scope, before KLayout
# starts, the cgroup's effective memory.max and memory.swap.max (the smallest on
# the path to the root) are read back and compared with what was asked for, and
# a cap that is not in force is a refusal (exit 78), never a silent uncapped run.
# When no scope can be made -- no user manager: a SLURM job, a container -- the
# same check is asked of the cgroup the process is already in: a job cgroup with
# its own memory.max, on a node with no swap, passes; anything else is refused
# and says why.
#
# After the run the scope's memory.peak, memory.swap.peak and memory.events are
# read while it still exists and written to stderr, so the log that captured
# KLayout's output also says what it cost and whether the cap ended it:
#
#   [klayout-capped] done exit=137 wall_s=87061 peak_bytes=... cap_bytes=... swap_peak_bytes=0 oom_kill=1 scope=1
#   [klayout-capped] KILLED at the 80G cap after 87061 s ...
#
# signoff.sh reads those lines back into signoff.txt. A kill at the cap means
# the deck does not fit, and the levers are the deck's (sections, tiles -- #77,
# #122), not the cap's: raise KLAYOUT_MEM_MAX only when the host can give it.
# The default, 80G, is the slice's own ceiling on this host; it is a stop, not a
# budget, and a run that needs it will push its neighbours out before it dies.
#
# Exit: KLayout's own (137 for a kill at the cap); 78 when the cap could not be
# applied or verified; 127 when no binary could be found.
#
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SELF="${HERE}/$(basename "${BASH_SOURCE[0]}")"
TAG='[klayout-capped]'

say() { printf '%s %s\n' "${TAG}" "$*" >&2; }

same_file() { [ -e "$1" ] && [ "$(readlink -f "$1")" = "$(readlink -f "$2")" ]; }

# The binary: KLAYOUT_BIN, else local.env's KLAYOUT_CMD, else PATH -- never this
# script, whichever of those names it.
resolve_bin() {
    local cand from_env=""
    if [ -f "${HERE}/local.env" ]; then
        from_env=$( . "${HERE}/local.env" >/dev/null 2>&1; printf '%s' "${KLAYOUT_CMD:-}" ) || from_env=""
    fi
    for cand in "${KLAYOUT_BIN:-}" "${from_env}" "$(command -v klayout 2>/dev/null || true)"; do
        [ -n "${cand}" ] || continue
        same_file "${cand}" "${SELF}" && continue
        [ -x "${cand}" ] || continue
        printf '%s\n' "${cand}"
        return 0
    done
    return 1
}

# systemd's own units: K, M, G, T are powers of 1024 (MemoryMax=80G is 85899345920).
to_bytes() {
    local n unit
    [[ "$1" =~ ^([0-9]+)([KMGT]?)$ ]] || return 1
    n="${BASH_REMATCH[1]}"; unit="${BASH_REMATCH[2]}"
    case "${unit}" in
        '') printf '%s\n' "${n}" ;;
        K)  printf '%s\n' $((n * 1024)) ;;
        M)  printf '%s\n' $((n * 1024 * 1024)) ;;
        G)  printf '%s\n' $((n * 1024 * 1024 * 1024)) ;;
        T)  printf '%s\n' $((n * 1024 * 1024 * 1024 * 1024)) ;;
    esac
}

CAP="${KLAYOUT_MEM_MAX:-80G}"
CAP_BYTES=$(to_bytes "${CAP}") \
    || { say "KLAYOUT_MEM_MAX='${CAP}' is not a size — digits with an optional K, M, G or T (systemd's units)"; exit 78; }

case "${1:-}" in
    --cap)     printf '%s\n' "${CAP}"; exit 0 ;;
    --resolve) resolve_bin && exit 0
               say "no KLayout found — set KLAYOUT_BIN, or KLAYOUT_CMD in hdl/scripts/local.env (TODO #15 pins 0.28.12)"
               exit 127 ;;
esac

BIN=$(resolve_bin) \
    || { say "no KLayout found — set KLAYOUT_BIN, or KLAYOUT_CMD in hdl/scripts/local.env (TODO #15 pins 0.28.12)"; exit 127; }

# A version or help query is not a run: ORFS asks `-v` of KLAYOUT_CMD at every
# make parse and before every call, and a scope per question would be noise.
if [ $# -eq 1 ]; then
    case "$1" in -v|-h|--version|--help) exec "${BIN}" "$1" ;; esac
fi

# The body that runs INSIDE the cap. It is handed to a bash of its own as a
# string, so it is the same whether the scope could be made or not; $3 is the
# scope's unit name, or empty when the check is being asked of an inherited
# cgroup. It does not `set -e`: KLayout's exit code is the result, and the
# measurements after it are the point.
INNER='
set -u
tag="[klayout-capped]"
cap_bytes="$1"; cap="$2"; unit="$3"; shift 3
root=/sys/fs/cgroup
rel=$(awk -F: "\$1==\"0\"{print \$3}" /proc/self/cgroup)
cg="${root}${rel}"
[ -d "${cg}" ] || { echo "$tag refused: this process cgroup ${rel} is not visible under ${root} (cgroup v2 is needed)" >&2; exit 78; }

# The effective limits: the smallest memory.max and memory.swap.max on the path
# from this cgroup to the root. A scope under a capped slice is bound by both.
eff_max=max; eff_swap=max; d="${cg}"
while :; do
    v=$(cat "${d}/memory.max" 2>/dev/null) && [ "${v}" != max ] \
        && { [ "${eff_max}" = max ] || [ "${v}" -lt "${eff_max}" ]; } && eff_max="${v}"
    v=$(cat "${d}/memory.swap.max" 2>/dev/null) && [ "${v}" != max ] \
        && { [ "${eff_swap}" = max ] || [ "${v}" -lt "${eff_swap}" ]; } && eff_swap="${v}"
    [ "${d}" = "${root}" ] && break
    d="${d%/*}"
done
if [ "${eff_max}" = max ] || [ "${eff_max}" -gt "${cap_bytes}" ]; then
    echo "$tag refused: no memory cap of ${cap} is in force on ${rel} (effective memory.max ${eff_max}) — KLayout is not started uncapped. On a host with a user systemd this means the scope could not be made; under SLURM, give the job --mem" >&2
    exit 78
fi
swaps=$(awk "NR>1" /proc/swaps 2>/dev/null | wc -l)
if [ "${eff_swap}" != 0 ] && [ "${swaps}" -gt 0 ]; then
    echo "$tag refused: swap is not shut off on ${rel} (effective memory.swap.max ${eff_swap}, and this host has swap) — a capped KLayout that can still page would take the host with it" >&2
    exit 78
fi
gib() { awk -v b="${1:-0}" "BEGIN { printf \"%.1f\", b / 1073741824 }"; }
oom0=$(awk "\$1==\"oom_kill\"{print \$2}" "${cg}/memory.events" 2>/dev/null); oom0=${oom0:-0}
if [ -n "${unit}" ]; then
    echo "$tag cap ${cap} (memory.max ${eff_max}), swap off (memory.swap.max ${eff_swap}) — scope ${unit}, cgroup ${rel}" >&2
else
    echo "$tag cap $(gib "${eff_max}") GiB inherited (memory.max ${eff_max}), swap ${eff_swap} with ${swaps} swap device(s) — no scope of its own; cgroup ${rel}" >&2
fi

t0=$(date +%s)
"$@" & child=$!
trap "kill -TERM ${child} 2>/dev/null" TERM INT HUP
wait "${child}"; rc=$?
# a signal to this shell lands in the trap and returns from wait early; the child
# is still the result, so wait for it until it is gone
while kill -0 "${child}" 2>/dev/null; do wait "${child}"; rc=$?; done
trap - TERM INT HUP
secs=$(( $(date +%s) - t0 ))

peak=$(cat "${cg}/memory.peak" 2>/dev/null); peak=${peak:-0}
swap_peak=$(cat "${cg}/memory.swap.peak" 2>/dev/null); swap_peak=${swap_peak:-0}
oom1=$(awk "\$1==\"oom_kill\"{print \$2}" "${cg}/memory.events" 2>/dev/null); oom1=${oom1:-0}
oom=$(( oom1 - oom0 ))
scope=1; [ -n "${unit}" ] || scope=0
echo "$tag done exit=${rc} wall_s=${secs} peak_bytes=${peak} cap_bytes=${cap_bytes} swap_peak_bytes=${swap_peak} oom_kill=${oom} scope=${scope}" >&2
if [ "${oom}" -gt 0 ]; then
    echo "$tag KILLED at the ${cap} cap after ${secs} s (memory.events oom_kill ${oom}, peak $(gib "${peak}") GiB) — the deck does not fit this cap. The levers are the deck own: a split deck, signoff-drc in design.yaml (#77, #122); raise KLAYOUT_MEM_MAX only if the host can give it" >&2
elif [ "${scope}" = 0 ]; then
    echo "$tag peak is the inherited cgroup own since it was made, which this process shared" >&2
fi
exit "${rc}"
'

UNIT="klayout-$$-${RANDOM}"
# systemd before 253 has no OOMPolicy for a scope ("Unknown assignment", and
# systemd-run refuses the whole unit), so a host on systemd 249 (Ubuntu 22.04)
# would fall through to the refusal below with a working user manager. There
# the scope is made without it, and the TERM race the comment below describes
# is the price: an exit 143 that oom_kill=1 on the record still names.
scope_ok() {
    systemd-run --user --scope --quiet -p "MemoryMax=${CAP}" -p MemorySwapMax=0 "$@" -- true >/dev/null 2>&1
}
OOMP=(-p OOMPolicy=continue)
if command -v systemd-run >/dev/null 2>&1 && ! scope_ok "${OOMP[@]}" && scope_ok; then
    OOMP=()
    say "this systemd has no OOMPolicy for a scope; capped without it (an OOM kill may report 143, not 137)"
fi
if command -v systemd-run >/dev/null 2>&1 \
   && scope_ok ${OOMP[@]+"${OOMP[@]}"}; then
    # --scope: systemd-run moves ITSELF into the new unit and execs the command,
    # so this stays one process, with KLayout's exit code, and the scope ends
    # with it.
    #
    # OOMPolicy=continue: systemd's default for a unit is `stop`, under which an
    # OOM kill inside the scope makes systemd stop the whole scope -- a SIGTERM to
    # the inner shell, racing its `wait` on the kernel-killed child. Measured
    # 2026-10-13: one run in three reported exit 143 (TERM) instead of KLayout's
    # own 137, with `oom_kill=1` on the record either way. The kernel's kill is
    # the kill; nothing else in the scope needs stopping, and the exit code has
    # to be the process's own for signoff.sh to read it.
    exec systemd-run --user --scope --quiet --unit="${UNIT}" \
        -p "MemoryMax=${CAP}" -p MemorySwapMax=0 ${OOMP[@]+"${OOMP[@]}"} \
        -- bash -c "${INNER}" _ "${CAP_BYTES}" "${CAP}" "${UNIT}" "${BIN}" "$@"
fi
say "no transient user scope here (systemd-run --user --scope failed) — asking the cgroup this process is already in"
exec bash -c "${INNER}" _ "${CAP_BYTES}" "${CAP}" "" "${BIN}" "$@"
}; exit
