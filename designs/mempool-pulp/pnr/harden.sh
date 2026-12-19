#!/usr/bin/env bash
#
# Harden one level of MemPool's physical hierarchy (TODO #141f, D-0031).
#
# COPIED from designs/mempool/pnr/ at 3adf0e1 (TODO #148e), paths renamed and
# nothing else changed but the per-corner abstract libs (_tc/_bc, not _typ);
# D-* and clause references are the mempool tree's.
#
#   designs/mempool-pulp/pnr/harden.sh tile                  # the routed tile's abstract (LEF + lib)
#   designs/mempool-pulp/pnr/harden.sh quad                  # four tiles and their share of the group (D-0013, set aside by D-0014), to its abstract
#   designs/mempool-pulp/pnr/harden.sh groupq                # the group over four quads (D-0013, set aside by D-0014), to its abstract
#   designs/mempool-pulp/pnr/harden.sh group                 # the group over sixteen tiles, to its abstract
#   designs/mempool-pulp/pnr/harden.sh cluster               # the cluster over four groups, to its final GDS
#   designs/mempool-pulp/pnr/harden.sh group --to floorplan  # stop early (ORFS targets, comma separated)
#   designs/mempool-pulp/pnr/harden.sh group --cores 32 --mem-cap 200G
#   designs/mempool-pulp/pnr/harden.sh group --dry-run
#   designs/mempool-pulp/pnr/harden.sh group MP_CHAN=40      # ORFS / config.mk variables pass through
#
# The tile itself is placed and routed by the flow (scripts/flow.sh --design
# mempool --to pnr, pnr/config.mk); `tile` here only writes the abstract the
# group reads, from that run's routed result, without re-running it. `group`
# needs that abstract and stops without it, and `cluster` needs the group's.
# The cluster is the top: it runs to `finish`, not to an abstract.
#
# It runs the same way here and on the cluster:
#
#   scripts/slurm/submit.sh --chroot --mem 200G --cpus 32 designs/mempool-pulp/pnr/harden.sh group --cores 32
#
# Here, make runs in a transient systemd scope capped at --mem-cap (48 GiB is
# this host's rule, how-to-work-here). In a cluster job there is no user
# systemd, and the job's own cgroup is the cap (--mem to submit.sh), so make
# runs directly and --mem-cap is ignored. Either way the wall clock and the
# exit go to build/pnr/harden-<level>.tsv, and the peak where it can be read.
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
EXTRA=()
while [ $# -gt 0 ]; do
    case "$1" in
        --to)      TO=${2:?--to needs an ORFS target}; shift 2 ;;
        --cores)   CORES=${2:?--cores needs a number}; shift 2 ;;
        --mem-cap) MEM_CAP=${2:?--mem-cap needs a size, e.g. 44G}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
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
        CONFIG="$HERE/config.mk"
        [ -s "$TILE_RES/6_final.gds" ] || die "no routed tile under $TILE_RES -- run
  scripts/flow.sh --design mempool-pulp --to pnr first"
        # do-: from the routed result as it is, never a rebuild of the tile
        # over a newer config.mk or source mtime (verilax-worktree-build-copy-resynths).
        TO=${TO:-do-generate_abstract} ;;
    quad)
        # D-0013 (a delta from mempool's copy): mp_quad.sv over four tile
        # abstracts, its sources mp_tile.files.f with pnr/quad/mp_quad.sv after it
        CONFIG="$HERE/quad/config.mk"
        for f in mp_tile.lef mp_tile_tc.lib mp_tile_bc.lib 6_final.gds 6_final.v; do
            [ -s "$TILE_RES/$f" ] || die "no $TILE_RES/$f -- run $0 tile first"
        done
        MACRO=(mp_tile "$TILE_RES/6_final.v")
        SRC_EXTRA=("$HERE/quad/mp_quad.sv")
        SRC_OUT="$WORK/macro-src-quad"
        TO=${TO:-generate_abstract} ;;
    groupq)
        # D-0013 (a delta from mempool's copy): mp_group_q over four quad abstracts
        CONFIG="$HERE/groupq/config.mk"
        QUAD_RES="$WORK/results/asap7/mp_quad/base"
        for f in mp_quad.lef mp_quad_tc.lib mp_quad_bc.lib 6_final.gds 6_final.v; do
            [ -s "$QUAD_RES/$f" ] || die "no $QUAD_RES/$f -- run $0 quad first"
        done
        MACRO=(mp_quad "$QUAD_RES/6_final.v")
        SRC_EXTRA=("$HERE/quad/mp_quad.sv" "$HERE/quad/mp_group_q.sv")
        SRC_OUT="$WORK/macro-src-groupq"
        TO=${TO:-generate_abstract} ;;
    group)
        CONFIG="$HERE/group/config.mk"
        for f in mp_tile.lef mp_tile_tc.lib mp_tile_bc.lib 6_final.gds 6_final.v; do
            [ -s "$TILE_RES/$f" ] || die "no $TILE_RES/$f -- run $0 tile first"
        done
        MACRO=(mp_tile "$TILE_RES/6_final.v")
        TO=${TO:-generate_abstract} ;;
    cluster)
        CONFIG="$HERE/cluster/config.mk"
        GROUP_RES="$WORK/results/asap7/mp_group/base"
        for f in mp_group.lef mp_group_tc.lib mp_group_bc.lib 6_final.gds 6_final.v; do
            [ -s "$GROUP_RES/$f" ] || die "no $GROUP_RES/$f -- run $0 group first"
        done
        MACRO=(mp_group "$GROUP_RES/6_final.v")
        TO=${TO:-finish} ;;
    "") usage; exit 2 ;;
    *)  die "unknown level $LEVEL (tile, quad, groupq, group or cluster)" ;;
esac

[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
ORFS="$ORFS_DIR"
[ -x "${OPENROAD_EXE:-}" ] || die "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
[ -x "${YOSYS_EXE:-}" ]    || die "YOSYS_EXE=${YOSYS_EXE:-} is not executable"
[ -s "$DESIGN_DIR/build/syn/mp_tile.files.f" ] \
    || "$DESIGN_DIR/hw/syn/gen-sources.sh" "$DESIGN_DIR/build/syn" >/dev/null

mkdir -p "$WORK"
# A level over a macro synthesises a port-only stub of it, not its RTL: see
# macro-sources.py (yosys-slang's blackbox carries parameters its liberty lacks).
# A level whose RTL is outside hw/rtl (SRC_EXTRA) lists it after mp_tile.files.f,
# and gets a directory of its own (SRC_OUT), since the list's name is the macro's.
if [ -n "${MACRO[*]:-}" ]; then
    list="$DESIGN_DIR/build/syn/mp_tile.files.f"
    if [ -n "${SRC_EXTRA[*]:-}" ]; then
        mkdir -p "$SRC_OUT"
        { cat "$list"; printf '%s\n' "${SRC_EXTRA[@]}"; } > "$SRC_OUT/$LEVEL.in.f"
        list="$SRC_OUT/$LEVEL.in.f"
    fi
    src=$(python3 "$HERE/macro-sources.py" "$list" \
        "${MACRO[0]}" "${MACRO[1]}" "${SRC_OUT:-$WORK/macro-src}") || die "macro-sources.py failed"
    step "sources  $src"
fi
TSV="$WORK/harden-$LEVEL.tsv"
LOG="$WORK/harden-$LEVEL.log"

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
IFS=, read -ra TARGETS <<<"$TO"
make_args+=(${EXTRA[@]+"${EXTRA[@]}"} "${TARGETS[@]}")

UNIT="mp-harden-$LEVEL-$$"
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

step "level    $LEVEL  ($CONFIG)"
step "where    $where; --cores $CORES, target $TO${EXTRA[*]+  (${EXTRA[*]})}"
step "log      $LOG"
if [ "$DRY" = 1 ]; then printf '%q ' "${run[@]}"; echo; exit 0; fi

# memory.peak is read while the scope still exists, by a sampler beside it. In
# a cluster job the nodes' kernel has no memory.peak; sacct's MaxRSS is the
# number there, so the column reads `sacct`.
PEAK_FILE="$WORK/.harden-$LEVEL.peak"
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
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$started" "$LEVEL" "$TO" "$CORES" "$cap" \
    "$rc" "$secs" "$gib" >> "$TSV"
step "exit     $rc after ${secs}s, peak ${gib} GiB  ($TSV)"
[ "$rc" = 0 ] || tail -20 "$LOG" >&2
exit "$rc"
}; exit
