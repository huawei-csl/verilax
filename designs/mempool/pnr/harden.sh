#!/usr/bin/env bash
#
# Harden one level of MemPool's physical hierarchy (TODO #141f, D-0031).
#
#   designs/mempool/pnr/harden.sh tile                  # the routed tile's abstract (LEF + lib)
#   designs/mempool/pnr/harden.sh group                 # the group over sixteen tiles, to its abstract
#   designs/mempool/pnr/harden.sh cluster               # the cluster over four groups, to its final GDS
#   designs/mempool/pnr/harden.sh group --to floorplan  # stop early (ORFS targets, comma separated)
#   designs/mempool/pnr/harden.sh group --cores 32 --mem-cap 200G
#   designs/mempool/pnr/harden.sh group --dry-run
#   designs/mempool/pnr/harden.sh group --variant rtoff GPL_ROUTABILITY_DRIVEN=0
#   designs/mempool/pnr/harden.sh group MP_CHAN=40      # ORFS / config.mk variables pass through
#
# The tile itself is placed and routed by the flow (scripts/flow.sh --design
# mempool --to pnr, pnr/config.mk); `tile` here only writes the abstract the
# group reads, from that run's routed result, without re-running it. `group`
# needs that abstract and stops without it, and `cluster` needs the group's.
# The cluster is the top: it runs to `finish`, not to an abstract.
#
# It runs the same way here and on the cluster:
#
#   scripts/slurm/submit.sh --chroot --mem 200G --cpus 32 designs/mempool/pnr/harden.sh group --cores 32
#
# Here, make runs in a transient systemd scope capped at --mem-cap (48 GiB is
# this host's rule, how-to-work-here). In a cluster job there is no user
# systemd, and the job's own cgroup is the cap (--mem to submit.sh), so make
# runs directly and --mem-cap is ignored. Either way the wall clock and the
# exit go to build/pnr/harden-<level>.tsv, and the peak where it can be read.
#
# --variant NAME passes ORFS's FLOW_VARIANT, so the run's logs, objects and
# results land under <design>/NAME instead of <design>/base, and its log and
# record are harden-<level>.NAME.{log,tsv}. Two variants of one level can run
# at once: the shared source list and the macro's stub are rewritten only when
# their content changes, through a rename, so a second run starting neither
# truncates them under the first nor makes its sources look newer. `cluster`
# always reads the group from mp_group/base; a winning variant's results are
# copied there by hand.
{   # Parsed whole before it runs (TODO #113a): an edit saved mid-run cannot splice in.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"

die()  { printf '\033[31m[harden] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[harden]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

LEVEL=""
TO=""
CORES=8
MEM_CAP=44G
DRY=0
VARIANT=""
EXTRA=()
while [ $# -gt 0 ]; do
    case "$1" in
        --to)      TO=${2:?--to needs an ORFS target}; shift 2 ;;
        --cores)   CORES=${2:?--cores needs a number}; shift 2 ;;
        --mem-cap) MEM_CAP=${2:?--mem-cap needs a size, e.g. 44G}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        --variant) VARIANT=${2:?--variant needs a name}; shift 2
                   [[ $VARIANT =~ ^[A-Za-z0-9_-]+$ && $VARIANT != base ]] \
                       || die "--variant $VARIANT: letters, digits, - and _ only, and not base" ;;
        -h|--help) usage; exit 0 ;;
        -*)        die "unknown argument $1 (try --help)" ;;
        *=*)       EXTRA+=("$1"); shift ;;
        *)         [ -z "$LEVEL" ] || die "one level at a time"; LEVEL=$1; shift ;;
    esac
done

WORK="$DESIGN_DIR/build/pnr"
TILE_RES="$WORK/results/asap7/mp_tile/base"
case "$LEVEL" in
    tile)
        [ -z "$VARIANT" ] || die "--variant is for group and cluster; the tile is the flow's own run"
        CONFIG="$HERE/config.mk"
        [ -s "$TILE_RES/6_final.gds" ] || die "no routed tile under $TILE_RES -- run
  scripts/flow.sh --design mempool --to pnr first"
        # do-: from the routed result as it is, never a rebuild of the tile
        # over a newer config.mk or source mtime (verilax-worktree-build-copy-resynths).
        TO=${TO:-do-generate_abstract} ;;
    group)
        CONFIG="$HERE/group/config.mk"
        for f in mp_tile.lef mp_tile_tc.lib mp_tile_bc.lib 6_final.gds; do
            [ -s "$TILE_RES/$f" ] || die "no $TILE_RES/$f -- run $0 tile first"
        done
        TO=${TO:-generate_abstract} ;;
    cluster)
        CONFIG="$HERE/cluster/config.mk"
        GROUP_RES="$WORK/results/asap7/mp_group/base"
        for f in mp_group.lef mp_group_tc.lib mp_group_bc.lib 6_final.gds; do
            [ -s "$GROUP_RES/$f" ] || die "no $GROUP_RES/$f -- run $0 group first"
        done
        TO=${TO:-finish} ;;
    "") usage; exit 2 ;;
    *)  die "unknown level $LEVEL (tile, group or cluster)" ;;
esac

[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
ORFS="$ORFS_DIR"
[ -x "${OPENROAD_EXE:-}" ] || die "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
[ -x "${YOSYS_EXE:-}" ]    || die "YOSYS_EXE=${YOSYS_EXE:-} is not executable"
[ -s "$DESIGN_DIR/build/syn/mp_tile.files.f" ] \
    || "$DESIGN_DIR/hw/syn/gen-sources.sh" "$DESIGN_DIR/build/syn" >/dev/null

mkdir -p "$WORK"

# A level over a hardened macro reads a source set in which the macro is the
# abstract's fixed port list, not its parameterised RTL (hard-macro-sources.py
# says why). The stub is the liberty view's ports, as yosys reads them. It is
# written beside its place and renamed over it only when it differs, so a
# variant running beside this one keeps its file and its mtime.
macro_sources() {  # <macro> <its results dir> <level's top>
    local stub="$WORK/$1.stub.v" tmp="$WORK/.$1.stub.v.$$"
    "$YOSYS_EXE" -q -p "read_liberty -lib $2/$1_tc.lib; write_verilog -noattr -blackboxes $tmp" \
        || { rm -f "$tmp"; die "could not write $1's stub from $2/$1_tc.lib"; }
    if cmp -s "$tmp" "$stub"; then rm -f "$tmp"; else mv -f "$tmp" "$stub"; fi
    python3 "$HERE/hard-macro-sources.py" --macro "$1" --stub "$stub" \
        --files "$DESIGN_DIR/build/syn/mp_tile.files.f" --out "$WORK/$3.files.f" >/dev/null
}
case "$LEVEL" in
    group)   macro_sources mp_tile  "$TILE_RES"  mp_group ;;
    cluster) macro_sources mp_group "$GROUP_RES" mempool_cluster ;;
esac

RUN_NAME="$LEVEL${VARIANT:+.$VARIANT}"
TSV="$WORK/harden-$RUN_NAME.tsv"
LOG="$WORK/harden-$RUN_NAME.log"

# The command-line discipline of hdl/scripts/pnr.sh: tool paths and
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
[ -n "$VARIANT" ] && make_args+=(FLOW_VARIANT="$VARIANT")
IFS=, read -ra TARGETS <<<"$TO"
make_args+=(${EXTRA[@]+"${EXTRA[@]}"} "${TARGETS[@]}")

UNIT="mp-harden-$LEVEL${VARIANT:+-$VARIANT}-$$"
CG_DIR=""
if [ -n "${SLURM_JOB_ID:-}" ]; then
    where="cluster job $SLURM_JOB_ID on $(hostname -s), its cgroup the cap"
    run=(make "${make_args[@]}")
else
    where="this host, capped at $MEM_CAP"
    run=(systemd-run --user --scope --quiet --unit="$UNIT"
         -p MemoryMax="$MEM_CAP" -p MemorySwapMax=0 make "${make_args[@]}")
    CG_DIR="/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice/$UNIT.scope"
fi

step "level    $LEVEL${VARIANT:+, variant $VARIANT}  ($CONFIG)"
step "where    $where; --cores $CORES, target $TO${EXTRA[*]+  (${EXTRA[*]})}"
step "log      $LOG"
if [ "$DRY" = 1 ]; then printf '%q ' "${run[@]}"; echo; exit 0; fi

# memory.peak is read while the scope still exists, by a sampler beside it. In
# a cluster job the nodes' kernel has no memory.peak; sacct's MaxRSS is the
# number there, so the column reads `sacct`.
PEAK_FILE="$WORK/.harden-$RUN_NAME.peak"
echo 0 > "$PEAK_FILE"
SAMPLER=""
if [ -n "$CG_DIR" ]; then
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
if [ -n "$CG_DIR" ]; then
    gib=$(awk -v b="$(cat "$PEAK_FILE")" 'BEGIN { printf "%.1f", b / 1073741824 }')
    cap=$MEM_CAP
else
    gib=sacct; cap="job:${SLURM_JOB_ID}"
fi

[ -f "$TSV" ] || printf 'started\tlevel\ttarget\tcores\tcap\texit\twall_s\tpeak_gib\n' > "$TSV"
# The level column carries the variant and the target column its variables,
# so a row read alone still says what ran.
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$started" "$RUN_NAME" "$TO${EXTRA[*]+ ${EXTRA[*]}}" "$CORES" "$cap" \
    "$rc" "$secs" "$gib" >> "$TSV"
step "exit     $rc after ${secs}s, peak ${gib} GiB  ($TSV)"
[ "$rc" = 0 ] || tail -20 "$LOG" >&2
exit "$rc"
}; exit
