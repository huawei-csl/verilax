#!/usr/bin/env bash
#
# Harden one of ringnoc's two blocks on its own: synth -> GDS -> abstract (D-0009).
#
#   designs/ringnoc/hw/pnr/harden.sh VRing                     # the whole block
#   designs/ringnoc/hw/pnr/harden.sh HRing --to floorplan      # stop early
#   designs/ringnoc/hw/pnr/harden.sh VRing --to do-4_1_cts     # ORFS `do-` targets, comma
#                                                              # separated: exactly these
#   designs/ringnoc/hw/pnr/harden.sh VRing --cores 8 --mem-cap 40G
#   designs/ringnoc/hw/pnr/harden.sh VRing --dry-run
#   designs/ringnoc/hw/pnr/harden.sh VRing SKIP_INCREMENTAL_REPAIR=1   # ORFS variables pass through
#
# The reference instance does not place and route flat (P-0030), so it is laid
# out the way ORFS's own hierarchical designs are: pnr/<Block>/config.mk per ring
# kind, and a top over their abstracts. This script hardens one block at a time,
# and writes down the wall clock, the exit code and the memory peak, because the
# top's floorplan and the next period are decided by what the blocks measure.
#
# The netlist is the one the `rtl` stage emits (build/ringnoc_top.v); this script
# refuses to run without it rather than regenerate it.
#
# Outputs land under the design's build root, where the top will look for them:
# build/pnr/{results,logs,reports}/asap7/ringnoc_<Block>/base/. One row per run
# goes to build/pnr/harden-<Block>.tsv, the make log to build/pnr/harden-<Block>.log.
#
# Memory: under a systemd user session the run is a transient scope capped at
# --mem-cap, and the peak is the kernel's. Inside a cluster job (SLURM_JOB_ID set)
# the job's own allocation is the cap and `sacct`'s MaxRSS is the peak, so the
# scope is skipped and the peak column says so.
{   # Parsed whole before it runs: an edit saved mid-run cannot splice in.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"

die()  { printf '\033[31m[harden] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[harden]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

BLOCK=""
TO=generate_abstract
CORES=8
MEM_CAP=40G
DRY=0
EXTRA=()
while [ $# -gt 0 ]; do
    case "$1" in
        --to)      TO=${2:?--to needs an ORFS target}; shift 2 ;;
        --cores)   CORES=${2:?--cores needs a number}; shift 2 ;;
        --mem-cap) MEM_CAP=${2:?--mem-cap needs a size, e.g. 40G}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        -*)        die "unknown argument $1 (try --help)" ;;
        *=*)       EXTRA+=("$1"); shift ;;
        *)         [ -z "$BLOCK" ] || die "one block at a time"; BLOCK=$1; shift ;;
    esac
done
[ -n "$BLOCK" ] || { usage; exit 2; }

CONFIG="$DESIGN_DIR/pnr/$BLOCK/config.mk"
[ -f "$CONFIG" ] || die "no $CONFIG -- a block is hardened from its own config.mk (VRing, HRing)"

[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
ORFS="$ORFS_DIR"
[ -f "$ORFS/Makefile" ]    || die "no ORFS at $ORFS -- initialise toolchains/openroad, or set ORFS_DIR"
[ -x "${OPENROAD_EXE:-}" ] || die "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
[ -x "${YOSYS_EXE:-}" ]    || die "YOSYS_EXE=${YOSYS_EXE:-} is not executable"

NETLIST="$DESIGN_DIR/build/ringnoc_top.v"
[ -s "$NETLIST" ] || die "no $NETLIST -- run the rtl stage first (scripts/flow.sh --design ringnoc rtl)"

WORK="$DESIGN_DIR/build/pnr"
mkdir -p "$WORK"
TSV="$WORK/harden-$BLOCK.tsv"
LOG="$WORK/harden-$BLOCK.log"

# The same command-line discipline as hdl/scripts/pnr.sh: tool paths and
# ISSUE_VARIABLES on the command line, since ORFS's UNSET_AND_MAKE drops the
# environment.
make_args=(
    -C "$ORFS"
    DESIGN_CONFIG="$CONFIG"
    WORK_HOME="$WORK"
    NUM_CORES="$CORES"
    OPENROAD_EXE="$OPENROAD_EXE"
    YOSYS_EXE="$YOSYS_EXE"
    ISSUE_VARIABLES=
    TC_TEMPERATURE=25C BC_TEMPERATURE=0C WC_TEMPERATURE=100C
    -j 1
)
[ -n "${OPENSTA_EXE:-}" ] && make_args+=(OPENSTA_EXE="$OPENSTA_EXE")
[ -n "${KLAYOUT_CMD:-}" ] && make_args+=(KLAYOUT_CMD="$KLAYOUT_CMD")
IFS=, read -ra TARGETS <<<"$TO"
make_args+=(${EXTRA[@]+"${EXTRA[@]}"} "${TARGETS[@]}")

SCOPED=0
if [ -z "${SLURM_JOB_ID:-}" ] && command -v systemd-run >/dev/null 2>&1 \
   && systemctl --user is-system-running >/dev/null 2>&1; then
    SCOPED=1
fi
UNIT="ringnoc-harden-$BLOCK-$$"
if [ "$SCOPED" = 1 ]; then
    run=(systemd-run --user --scope --quiet --unit="$UNIT"
         -p MemoryMax="$MEM_CAP" -p MemorySwapMax=0 make "${make_args[@]}")
    cap="$MEM_CAP"
else
    run=(make "${make_args[@]}")
    cap="job ${SLURM_JOB_ID:-none}"
fi

step "block    $BLOCK  ($CONFIG)"
step "netlist  $NETLIST  (md5 $(md5sum "$NETLIST" | cut -c1-8))"
step "cap      $cap, --cores $CORES, target $TO${EXTRA[*]+  (${EXTRA[*]})}"
step "log      $LOG"
if [ "$DRY" = 1 ]; then printf '%q ' "${run[@]}"; echo; exit 0; fi

PEAK_FILE="$WORK/.harden-$BLOCK.peak"
rm -f "$PEAK_FILE"
SAMPLER=""
if [ "$SCOPED" = 1 ]; then
    # memory.peak is read while the scope still exists, by a sampler beside it.
    CG_DIR="/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice/$UNIT.scope"
    ( peak=0
      while :; do
          p=$(cat "$CG_DIR/memory.peak" 2>/dev/null || echo 0)
          [ "$p" -gt "$peak" ] && peak=$p && echo "$peak" > "$PEAK_FILE"
          sleep 30
      done ) &
    SAMPLER=$!
    trap 'kill $SAMPLER 2>/dev/null || true' EXIT
fi

start=$(date +%s); started=$(date -Iseconds)
set +e
"${run[@]}" > "$LOG" 2>&1
rc=$?
set -e
secs=$(( $(date +%s) - start ))
[ -n "$SAMPLER" ] && kill "$SAMPLER" 2>/dev/null || true
if [ "$SCOPED" = 1 ]; then
    peak=$(cat "$PEAK_FILE" 2>/dev/null || echo 0)
    gib=$(awk -v b="$peak" 'BEGIN { printf "%.1f", b / 1073741824 }')
else
    gib="sacct"
fi

[ -f "$TSV" ] || printf 'started\tblock\ttarget\tcores\tcap\texit\twall_s\tpeak_gib\tcommit\n' > "$TSV"
commit=$(git -C "$REPO_DIR" rev-parse --short=8 HEAD 2>/dev/null || echo unknown)
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$started" "$BLOCK" "$TO" "$CORES" "$cap" \
    "$rc" "$secs" "$gib" "$commit" >> "$TSV"
step "exit     $rc after ${secs}s, peak ${gib} GiB  ($TSV)"
exit "$rc"
}; exit
