#!/usr/bin/env bash
#
# What XSTop's hierarchical place-and-route has produced, block by block, read
# from the build root (TODO #120q). This is xiangshan's `pnr` stage: flow.sh's
# stage_pnr runs it instead of hdl/scripts/pnr.sh when it exists, because
# XSTop is not placed and routed flat (D-0011). Its blocks are hardened by
# hw/pnr/offload-route.sh on the cluster and finished by hw/pnr/harden.sh, and
# the top is assembled over their abstracts (pnr/XSTop/config.mk, #120o).
#
#   designs/xiangshan/hw/pnr/blocks-status.sh            # report; exit 0 all done, 2 partial
#
# It runs no tool and changes no file. Every line names the file it read, so a
# claim on the board can be checked against its evidence. Exit 0 only when every
# block has its LEF, LIB and GDS and the assembled top has a GDS; 2 (PARTIAL)
# otherwise; 1 when the build root holds nothing of the block flow at all.
{   # Parsed whole before it runs (TODO #113a): an edit saved mid-run cannot splice in.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"
PNR="$DESIGN_DIR/build/pnr"
rel() { printf '%s' "${1#"$REPO_DIR"/}"; }

TOP_CFG="$DESIGN_DIR/pnr/XSTop/config.mk"
BLOCKS="$(sed -n 's/^XS_BLOCKS *= *//p' "$TOP_CFG" 2>/dev/null)"
[ -n "$BLOCKS" ] || { echo "[blocks] no XS_BLOCKS in $(rel "$TOP_CFG")"; exit 1; }
# The assembly's own FLOW_VARIANT: base under the top's nickname is the flat run's (#144e).
TOP_VARIANT="$(sed -n 's/^export FLOW_VARIANT *= *//p' "$TOP_CFG" 2>/dev/null)"
[ -d "$PNR/results/asap7" ] || { echo "[blocks] $(rel "$PNR")/results/asap7 does not exist: no block has been hardened in this build root"; exit 1; }

size() { du -h "$1" 2>/dev/null | cut -f1; }
metric() {  # metric <json> <key>
    python3 - "$1" "$2" <<'PY' 2>/dev/null
import json, sys
try:
    v = json.load(open(sys.argv[1])).get(sys.argv[2])
except Exception:
    v = None
print("" if v is None else v)
PY
}

hardened=0; total=0; lines=(); pending=()
echo "[blocks] XSTop is hardened by block (D-0011, 500 ps per D-0012); blocks from $(rel "$TOP_CFG"): $BLOCKS"
for b in $BLOCKS; do
    total=$((total + 1))
    res="$PNR/results/asap7/xiangshan_$b/base"
    log="$PNR/logs/asap7/xiangshan_$b/base"
    jid="$(cat "$PNR/.offload-$b-jobid" 2>/dev/null || echo -)"
    lef="$res/$b.lef"; lib="$res/${b}_typ.lib"; gds="$res/6_final.gds"
    echo "[blocks] --- $b (last cluster job $jid)"
    for f in "$lef" "$lib" "$gds" "$res/6_final.odb" "$res/5_route.odb"; do
        if [ -f "$f" ]; then
            printf '[blocks]     have %-60s %6s  %s\n' "$(rel "$f")" "$(size "$f")" "$(date -r "$f" '+%F %H:%M')"
        else
            printf '[blocks]     no   %s\n' "$(rel "$f")"
        fi
    done
    viol="$(grep -h 'Number of violations' "$log/5_2_route.log" 2>/dev/null | tail -1 | grep -oE '[0-9]+\.?$' | tr -d .)"
    if [ -f "$log/6_report.json" ]; then
        j="$log/6_report.json"
        fmax="$(metric "$j" finish__timing__fmax)"; area="$(metric "$j" finish__design__instance__area)"
        ws="$(metric "$j" finish__timing__setup__ws)"
        mhz="$(python3 -c "print(f'{float(\"$fmax\")/1e6:.0f}')" 2>/dev/null || echo ?)"
        ps="$(python3 -c "print(f'{1e12/float(\"$fmax\"):.0f}')" 2>/dev/null || echo ?)"
        echo "[blocks]     finish ($(rel "$j")): ${area} um2 of instances, minimum period ${ps} ps (${mhz} MHz) against the 500 ps target, setup WS ${ws} ps with the SDC's placeholder 20 % port budget; detailed route ended at ${viol:-?} violations ($(rel "$log")/5_2_route.log)"
    fi
    if [ -f "$lef" ] && [ -f "$lib" ] && [ -f "$gds" ]; then
        hardened=$((hardened + 1)); lines+=("$b")
        echo "[blocks]     $b: HARDENED -- abstract (LEF, LIB) and GDS"
    else
        pending+=("$b")
    fi
    if [ -f "$lef" ] && [ -f "$lib" ] && [ -f "$gds" ]; then :
    elif [ -f "$res/5_route.odb" ]; then
        echo "[blocks]     $b: ROUTED, finish or GDS owed"
    else
        last="$(ls -t "$log" 2>/dev/null | head -1)"
        echo "[blocks]     $b: NOT HARDENED -- on the cluster (offload-route.sh $b status); latest local log ${last:-none}"
        [ -f "$lef" ] && echo "[blocks]     $b: its LEF/LIB here is an EARLY abstract (from pin placement, build/pnr/offload-$b/early-abstract), for the top's floorplan, not a hardened block"
    fi
done

top_res="$PNR/results/asap7/xiangshan/${TOP_VARIANT:-assembly}"
top_jid="$(cat "$PNR/.offload-XSTop-jobid" 2>/dev/null || echo -)"
echo "[blocks] --- XSTop, assembled over the blocks' abstracts (pnr/XSTop/config.mk, #120o; cluster job $top_jid)"
stat="$PNR/offload-XSTop/reports/synth_stat.txt"
if [ -f "$stat" ]; then
    cells="$(awk '/=== design hierarchy ===/{h=1} h && $NF=="XSTop" {print $1; exit}' "$stat")"
    echo "[blocks]     synth of the top with the blocks as black boxes: ${cells:-?} cells ($(rel "$stat"))"
fi
out="$(ls -t "$PNR"/offload-XSTop/route-*.out 2>/dev/null | head -1)"
[ -n "$out" ] && grep -E '^=== .* rc=[0-9]+  wall' "$out" | sed "s|^===|[blocks]     stage:|; s|\$| ($(rel "$out"))|"
top_gds=0
[ -f "$top_res/6_final.gds" ] && [ -f "$top_res/6_final.def" ] && top_gds=1
[ "$top_gds" = 1 ] && echo "[blocks]     XSTop: GDS present" || echo "[blocks]     XSTop: ASSEMBLY IN PROGRESS -- no top layout fetched yet"

echo "[blocks] power and timing above are OpenROAD's report at each block's finish (default activity, placeholder port budget): not the power stage's claim"
pend=$((total - hardened))
summary="${hardened}/${total} blocks reached 6_final.gds at 500 ps"
[ "$pend" -gt 0 ] && summary="$summary; ${pending[*]} routing"
[ "$top_gds" = 1 ] || summary="$summary; XSTop assembling"
echo "[blocks] $summary"
[ "$hardened" = "$total" ] && [ "$top_gds" = 1 ] && exit 0
exit 2
}
