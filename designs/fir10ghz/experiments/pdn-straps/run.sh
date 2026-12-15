#!/usr/bin/env bash
#
# fir6_top's power grid at a denser M5/M6 strap pitch, routed at the design's
# 113 ps target and at 119 ps (the period it closes outside its noise floor),
# and the static IR drop ORFS's final report measures on each.
#
#   scripts/experiment.py run fir10ghz/pdn-straps
#   scripts/experiment.py run fir10ghz/pdn-straps -- --pitches 2.7 --periods 113
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# (pitch, period). The grid is the asap7 platform's grid_strategy-M1-M2-M5-M6.tcl
# with the M5 and M6 stripe pitch changed from 5.4 µm and nothing else: same
# widths, spacings, offsets and connects. It reaches ORFS through PDN_TCL, which
# the platform sets with `?=`, so the design's config.mk is not edited. Each point
# is HEAD checked out detached under <out>/tree (a git worktree), the design's
# emitted Verilog copied in from the main build root, and hdl/scripts/pnr.sh run
# there with --clock-ns: the design's own build root and board are not opened.
# A point's variant is wiped before it runs, because a grid change is no make
# prerequisite and ORFS would otherwise reuse the previous point's layout.
#
# The figures: setup slack and closure from pnr.txt, and the VDD and VSS
# `Percentage drop` of 6_report.log -- the same numbers hdl/scripts/orfs_checks.py
# ir-em holds to CON-IR-001. Written to <out>/points.tsv.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"

step() { printf '\033[36m[pdn]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[pdn]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="designs/fir10ghz/experiments/pdn-straps"
PITCHES="2.7,3.6"
PERIODS="113,119"
CORES=8
while [ $# -gt 0 ]; do
    case "$1" in
        --pitches) PITCHES=${2:?}; shift 2 ;;
        --periods) PERIODS=${2:?}; shift 2 ;;
        --cores)   CORES=${2:?}; shift 2 ;;
        *) die "unknown argument $1" ;;
    esac
done

eval "$("${PYTHON:-python3}" scripts/design.py env fir10ghz)"
OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/pdn-straps"
SRC_V="${REPO_DIR}/${DESIGN_BUILD}/${DESIGN_TOP}.v"
[ -f "${SRC_V}" ] || die "no ${DESIGN_BUILD}/${DESIGN_TOP}.v — run the flow's rtl stage first"
PLATFORM_PDN="${ORFS_DIR:-${REPO_DIR}/toolchains/openroad/flow}/platforms/asap7/openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl"
[ -f "${PLATFORM_PDN}" ] || die "no ${PLATFORM_PDN}"
TARGET_PS=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' \
    "${DESIGN_DIR}/pnr/constraint.sdc" | head -1)

mkdir -p "${OUT}"
TREE="${OUT}/tree"
git worktree remove --force "${TREE}" 2>/dev/null || rm -rf "${TREE}"
git worktree add --detach "${TREE}" HEAD >/dev/null || die "could not check HEAD out"
trap 'git worktree remove --force "${TREE}" 2>/dev/null' EXIT
mkdir -p "${TREE}/${DESIGN_BUILD}"
cp "${SRC_V}" "${REPO_DIR}/${DESIGN_BUILD}/${DESIGN_TOP}.f" "${TREE}/${DESIGN_BUILD}/" 2>/dev/null

TSV="${OUT}/points.tsv"
printf 'pitch_um\tperiod_ps\trc\tsetup_slack_ns\tclosure\tarea_um2\tvdd_ir_pct\tvss_ir_pct\tdrc\n' > "${TSV}"
W="${TREE}/${DESIGN_BUILD}/pnr"
for p in ${PITCHES//,/ }; do
    tcl="${OUT}/pdn-p${p}.tcl"
    sed -e "s/-pitch {5.4} -offset {0.300}/-pitch {${p}} -offset {0.300}/" \
        -e "s/-pitch {5.4} -offset {0.513}/-pitch {${p}} -offset {0.513}/" "${PLATFORM_PDN}" > "${tcl}"
    [ "$(grep -c "pitch {${p}}" "${tcl}")" = 2 ] || die "the platform grid moved: ${PLATFORM_PDN}"
    for T in ${PERIODS//,/ }; do
        v="clk${T}ps"; rec="${W}/pnr-${v}.txt"
        if [ "${T}" = "${TARGET_PS%.*}" ]; then v=base; rec="${W}/pnr.txt"; fi
        rm -rf "${W}"/{results,logs,objects,reports}/asap7/"${DESIGN_TOP}/${v}"
        step "pitch ${p} µm at ${T} ps"
        (cd "${TREE}" && PDN_TCL="${tcl}" bash hdl/scripts/pnr.sh --design fir10ghz \
            --clock-ns "$(awk -v t="${T}" 'BEGIN{printf "%.3f", t/1000}')" --cores "${CORES}") \
            > "${OUT}/p${p}-${T}.log" 2>&1
        rc=$?
        g() { awk -F'\t' -v k="$1" '$1 == k { print $2 }' "${rec}"; }
        rep="${W}/logs/asap7/${DESIGN_TOP}/${v}/6_report.log"
        ir() { awk -v n="$1" '$1 == "Net" && $3 == n { f = 1 } f && /^Percentage drop/ { print $4; exit }' "${rep}"; }
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${p}" "${T}" "${rc}" "$(g setup_slack_ns)" \
            "$(g closure)" "$(g design_area_um2)" "$(ir VDD)" "$(ir VSS)" "$(g drc_violations)" >> "${TSV}"
        mkdir -p "${OUT}/p${p}-${T}"; cp "${rec}" "${rep}" "${OUT}/p${p}-${T}/" 2>/dev/null
    done
done
column -t "${TSV}"
