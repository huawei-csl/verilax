#!/usr/bin/env bash
#
# Harden one XSTop block on its own, synth -> GDS -> abstract (TODO #120n, D-0011).
#
#   designs/xiangshan/hw/pnr/harden.sh Frontend                # the whole block
#   designs/xiangshan/hw/pnr/harden.sh Frontend --to floorplan # stop early
#   designs/xiangshan/hw/pnr/harden.sh Frontend --to do-5_3_fillcell,do-5_route,do-5_route.sdc
#       # ORFS `do-` targets, comma separated: run exactly these, no dependency check --
#       # how a block whose detailed route came back from the cluster (offload-route.sh)
#       # is finished without make re-synthesising it over a newer config.mk mtime
#   designs/xiangshan/hw/pnr/harden.sh Frontend --cores 8 --mem-cap 40G
#   designs/xiangshan/hw/pnr/harden.sh Frontend --dry-run
#   designs/xiangshan/hw/pnr/harden.sh Frontend SKIP_INCREMENTAL_REPAIR=1   # ORFS variables pass through
#
# XSTop does not place and route flat on this host (D-0011), so it is built the
# way ORFS's own hierarchical designs are: pnr/<Block>/config.mk per block, and
# a top, pnr/XSTop/config.mk, assembled over their abstracts (#120o). The top
# lists the abstracts itself rather than through ORFS's BLOCKS, which would
# harden a missing block on the host and look for it under the top's variant
# (#144e). This script hardens one block at a time, cgroup-capped, with the
# wall clock and the memory peak written down, because the block order of
# D-0011 is decided by what the first block measures.
#
# The source set is the top's (hw/syn/gen-sources.sh, run by the synth stage);
# this script refuses to run without it rather than regenerate it.
#
# Outputs land where the top's config looks for them, under the top's build
# root: build/pnr/{results,logs,reports}/asap7/xiangshan_<Block>/base/. The
# measurement goes to build/pnr/harden-<Block>.tsv.
{   # Parsed whole before it runs (TODO #113a): an edit saved mid-run cannot splice in.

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
[ -f "$CONFIG" ] || die "no $CONFIG -- a block is hardened from its own config.mk"

[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
ORFS="$ORFS_DIR"
[ -x "${OPENROAD_EXE:-}" ] || die "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
[ -x "${YOSYS_EXE:-}" ]    || die "YOSYS_EXE=${YOSYS_EXE:-} is not executable"

SYN="$DESIGN_DIR/build/syn"
[ -s "$SYN/xstop.files.f" ] || die "no source set under $SYN -- run the synth stage
  (scripts/flow.sh --design xiangshan synth) or hw/syn/gen-sources.sh $SYN first"

WORK="$DESIGN_DIR/build/pnr"
mkdir -p "$WORK"
TSV="$WORK/harden-$BLOCK.tsv"
LOG="$WORK/harden-$BLOCK.log"

# The same command-line discipline as hdl/scripts/pnr.sh: tool paths and
# ISSUE_VARIABLES on the command line, since UNSET_AND_MAKE drops the environment.
make_args=(
    -C "$ORFS"
    DESIGN_CONFIG="$CONFIG"
    WORK_HOME="$WORK"
    NUM_CORES="$CORES"
    OPENROAD_EXE="$OPENROAD_EXE"
    YOSYS_EXE="$YOSYS_EXE"
    ISSUE_VARIABLES=
    -j 1
)
[ -n "${OPENSTA_EXE:-}" ] && make_args+=(OPENSTA_EXE="$OPENSTA_EXE")
[ -n "${KLAYOUT_CMD:-}" ] && make_args+=(KLAYOUT_CMD="$KLAYOUT_CMD")
IFS=, read -ra TARGETS <<<"$TO"
make_args+=(${EXTRA[@]+"${EXTRA[@]}"} "${TARGETS[@]}")

# A transient user scope, so the cap and the peak are the kernel's, not ps's.
UNIT="xs-harden-$BLOCK-$$"
run=(systemd-run --user --scope --quiet --unit="$UNIT"
     -p MemoryMax="$MEM_CAP" -p MemorySwapMax=0 make "${make_args[@]}")

step "block    $BLOCK  ($CONFIG)"
step "cap      $MEM_CAP, --cores $CORES, target $TO${EXTRA[*]+  (${EXTRA[*]})}"
step "log      $LOG"
if [ "$DRY" = 1 ]; then printf '%q ' "${run[@]}"; echo; exit 0; fi

# memory.peak is read while the scope still exists, by a sampler beside it.
CG_DIR="/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice/$UNIT.scope"
peak=0
( while :; do
      p=$(cat "$CG_DIR/memory.peak" 2>/dev/null || echo 0)
      [ "$p" -gt "$peak" ] && peak=$p && echo "$peak" > "$WORK/.harden-$BLOCK.peak"
      sleep 30
  done ) &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT

start=$(date +%s); started=$(date -Iseconds)
set +e
"${run[@]}" > "$LOG" 2>&1
rc=$?
set -e
secs=$(( $(date +%s) - start ))
kill $SAMPLER 2>/dev/null || true
peak=$(cat "$WORK/.harden-$BLOCK.peak" 2>/dev/null || echo 0)
gib=$(awk -v b="$peak" 'BEGIN { printf "%.1f", b / 1073741824 }')

[ -f "$TSV" ] || printf 'started\tblock\ttarget\tcores\tcap\texit\twall_s\tpeak_gib\n' > "$TSV"
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$started" "$BLOCK" "$TO" "$CORES" "$MEM_CAP" \
    "$rc" "$secs" "$gib" >> "$TSV"
step "exit     $rc after ${secs}s, cgroup peak ${gib} GiB  ($TSV)"
exit "$rc"
}; exit
