#!/usr/bin/env bash
#
# Probe one fixed global-placement density for MemPool's group (TODO #141f).
#
#   designs/mempool/pnr/group/density-probe.sh 0.50
#   designs/mempool/pnr/group/density-probe.sh 0.50 --cores 8 --from <results dir> --tile <results dir>
#   designs/mempool/pnr/group/density-probe.sh 0.50 --dry-run
#
# The user's probe of 2026-12-15: before another multi-day group run, place
# the group at a fixed PLACE_DENSITY (in place of PLACE_DENSITY_LB_ADDON) and
# see what one global route leaves. Three steps, each the flow's own except
# where the probe says otherwise:
#
#   1. global placement (ORFS's global_place.tcl, timing-driven as in the
#      flow) at PLACE_DENSITY=<density>, from a group run's 3_2_place_iop.odb:
#      the same synthesis, floorplan, power grid and pins;
#   2. detailed placement (detail_place.tcl) straight after it: no resize
#      (3_4 is 3_3, copied), no CTS;
#   3. one global route with -congestion_iterations 0 (probe-grt.tcl), which
#      writes the overflow per bin, uncapped, and the blocks' boxes, read by
#      probe-summary.py.
#
# The run is FLOW_VARIANT pd<digits> (0.5 -> pd500, 0.209 -> pd209) of mp_group under --work
# (default the design's build/pnr, beside base), so a probe never touches
# base. --from is the run whose floorplan it starts from (default
# build/pnr/results/asap7/mp_group/base); --tile is the tile's results, which
# the group's config.mk reads for its LEF and liberty views (MP_TILE_RES).
# Both may sit in another checkout: the probe only reads them.
#
# Memory: here make runs in a transient systemd scope capped at --mem-cap; in
# a cluster job the job's cgroup is the cap (as harden.sh). One summary row per
# probe is appended to <work>/density-probe.tsv.
{   # Parsed whole before it runs: an edit saved mid-run cannot splice in.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"

die()  { printf '\033[31m[probe] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[probe]\033[0m %s\n' "$*"; }
usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

DENSITY=""
CORES=8
MEM_CAP=44G
DRY=0
WORK="$DESIGN_DIR/build/pnr"
FROM=""
TILE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --cores)   CORES=${2:?}; shift 2 ;;
        --mem-cap) MEM_CAP=${2:?}; shift 2 ;;
        --work)    WORK=${2:?}; shift 2 ;;
        --from)    FROM=${2:?}; shift 2 ;;
        --tile)    TILE=${2:?}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        -*)        die "unknown argument $1 (try --help)" ;;
        *)         [ -z "$DENSITY" ] || die "one density per run"; DENSITY=$1; shift ;;
    esac
done
[ -n "$DENSITY" ] || { usage; exit 2; }
[[ $DENSITY =~ ^0\.[0-9]{1,3}$ ]] || die "density $DENSITY: a number in (0, 1), e.g. 0.50"
FROM=${FROM:-$DESIGN_DIR/build/pnr/results/asap7/mp_group/base}
TILE=${TILE:-$DESIGN_DIR/build/pnr/results/asap7/mp_tile/base}
VARIANT="pd$(awk -v d="$DENSITY" 'BEGIN { printf "%03d", d * 1000 + 0.5 }')"  # 0.5 -> pd500

for f in 2_floorplan.odb 2_floorplan.sdc 3_2_place_iop.odb; do
    [ -s "$FROM/$f" ] || die "no $FROM/$f -- give --from a group run that placed its pins"
done
for f in mp_tile.lef mp_tile_tc.lib mp_tile_bc.lib; do
    [ -s "$TILE/$f" ] || die "no $TILE/$f -- give --tile the tile's results"
done

[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
[ -x "${OPENROAD_EXE:-}" ] || die "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
PY=${PYTHON:-python3}

RES="$WORK/results/asap7/mp_group/$VARIANT"
REP="$WORK/reports/asap7/mp_group/$VARIANT"
LOGD="$WORK/logs/asap7/mp_group/$VARIANT"
LOG="$WORK/density-probe.$VARIANT.log"

make_args=(
    -C "$ORFS_DIR"
    DESIGN_CONFIG="$HERE/config.mk"
    WORK_HOME="$WORK"
    FLOW_VARIANT="$VARIANT"
    NUM_CORES="$CORES"
    OPENROAD_EXE="$OPENROAD_EXE"
    YOSYS_EXE="${YOSYS_EXE:-yosys}"
    ISSUE_VARIABLES=
    MP_TILE_RES="$TILE"
    PLACE_DENSITY="$DENSITY"
    PLACE_DENSITY_LB_ADDON=
    -j 1
)
[ -n "${OPENSTA_EXE:-}" ] && make_args+=(OPENSTA_EXE="$OPENSTA_EXE")

if [ -n "${SLURM_JOB_ID:-}" ]; then
    where="cluster job $SLURM_JOB_ID on $(hostname -s), its cgroup the cap"
    wrap=()
else
    where="this host, capped at $MEM_CAP"
    wrap=(systemd-run --user --scope --quiet --unit="mp-probe-$VARIANT-$$"
          -p MemoryMax="$MEM_CAP" -p MemorySwapMax=0)
fi

step "density  $DENSITY  (variant $VARIANT, from $FROM)"
step "where    $where; --cores $CORES"
step "log      $LOG"
if [ "$DRY" = 1 ]; then
    printf '%q ' ${wrap[@]+"${wrap[@]}"} make "${make_args[@]}" do-3_3_place_gp; echo
    exit 0
fi

mkdir -p "$RES" "$REP" "$LOGD"
for f in 2_floorplan.odb 2_floorplan.sdc 3_2_place_iop.odb; do
    cp -f "$FROM/$f" "$RES/$f"
done

run() {  # <label> <make target and args...>
    local label=$1; shift
    local t=$(date +%s)
    step "$label ..."
    if ! ${wrap[@]+"${wrap[@]}"} make "${make_args[@]}" "$@" >> "$LOG" 2>&1; then
        die "$label failed after $(( $(date +%s) - t )) s (see $LOG)"
    fi
    step "$label done in $(( $(date +%s) - t )) s"
}

: > "$LOG"
start=$(date +%s)
run "global placement at $DENSITY" do-3_3_place_gp
# No resize: the probe measures the placement, not the buffering after it.
cp -f "$RES/3_3_place_gp.odb" "$RES/3_4_place_resized.odb"
run "detailed placement" do-3_5_place_dp
run "global route, no congestion iterations" run \
    RUN_SCRIPT="$HERE/probe-grt.tcl" RUN_LOG_NAME_STEM=probe_grt
# `make run` pipes OpenROAD through tee, so its exit is tee's: the files are the check.
grep -q '^probe: done' "$LOGD/probe_grt.log" \
    || die "the global route did not finish (see $LOGD/probe_grt.log)"

"$PY" "$HERE/probe-summary.py" "$REP" --name "$VARIANT" \
    --tsv "$WORK/density-probe.tsv" | tee -a "$LOG"
grep -E 'GPL-0019|GPL-0023|Placement violations|GRT-0096' -A0 \
    "$LOGD/3_3_place_gp.log" "$LOGD/3_5_place_dp.log" "$LOGD/probe_grt.log" | tee -a "$LOG" || true
step "finished in $(( $(date +%s) - start )) s"

exit 0
}
