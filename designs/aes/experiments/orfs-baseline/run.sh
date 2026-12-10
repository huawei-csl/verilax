#!/usr/bin/env bash
#
# ORFS's own asap7 `aes` (`aes_cipher_top`) routed through THIS design's flow
# settings, beside the pyCircuit `aes128_top`, at the same clock.
#
#   scripts/experiment.py run aes/orfs-baseline                                # the default points
#   scripts/experiment.py run aes/orfs-baseline -- --points orfs@500,orfs@520  # some points
#   scripts/experiment.py run aes/orfs-baseline -- --reuse                     # keep finished layouts
#   scripts/experiment.py run aes/orfs-baseline -- --skip-power                # geometry only
#
# ── THE RTLS ──────────────────────────────────────────────────────────────
#   ref     the pyCircuit aes128_top as gen-rtl.sh emitted it into the design's
#           build root, <build>/aes128_top.v — what designs/aes/pnr/config.mk reads
#   orfs    ORFS's aes_cipher_top, read IN PLACE from $ORFS_DIR/designs/src/aes
#           (every *.v there, sorted, as ORFS's own config.mk lists them); not
#           copied into this tree
# A point is `<rtl>@<ps>`, plus `native@<ps>`: the same orfs RTL under ORFS's OWN
# designs/asap7/aes/config.mk and constraint.sdc (70 % utilisation, ABC_AREA,
# density 0.65, the platform's default corners), so the run reproduces what
# ORFS's rules-base.json was set from and the two setups can be told apart.
#
# ── NOTHING IS MEASURED BEFORE IT IS AES-128 ─────────────────────────────
# orfs_driver.py drives the orfs RTL through every one of VER-GOLD-001's
# requests (10 546: FIPS 197, AESAVS, corners, one-hot, 10 000 random) and
# compares each `done` ciphertext with designs/aes/tests' oracle. It fails, and
# nothing is placed, on one disagreement. Power then re-runs the oracle on each
# routed netlist (orfs_driver.py as power.sh's --driver; the design's own
# power_driver.py for ref).
#
# ── THE SAME SETTINGS ─────────────────────────────────────────────────────
# ref and orfs points use designs/aes/pnr/config.mk unchanged — TT setup, FF
# hold, RVT, 45 % utilisation, density 0.60, repair 100 ps past zero — and its
# SDC with the period swapped (I/O delays at 20 % of it, as pnr.sh --clock-ns).
# orfs changes DESIGN_NAME, VERILOG_FILES and VERILOG_INCLUDE_DIRS on the make
# command line and nothing else; its SDC also names its own current_design. The
# make invocation is hdl/scripts/pnr.sh's (tool paths, corner temperatures,
# KLayout under its cap, ISSUE_VARIABLES emptied). Each layout is the ORFS
# variant ob_<rtl>_clk<ps>ps under the design's work tree <build>/pnr, nickname
# aes128_top, beside base — opening nothing of it — because that is where
# hdl/scripts/power.sh finds a layout, and the derived SDC is written to
# <build>/pnr/sdc/constraint-<variant>.sdc, where power.sh reads its clock.
#
# Power is power.sh's, VCD-annotated with the routed SPEF, at the TARGET period
# when the layout closes it and at the achieved one (target - setup slack)
# when it does not. Energy per block = power x period x cycles per block
# (11 for aes128_top, CON-RATE-001; 12 for aes_cipher_top read off `done`).
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a change to the design: designs/aes/hw/ and pnr/ are untouched, and the
# flow reads nothing here. Not signoff: pnr.txt's caveats apply to every point.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh
. hdl/scripts/tech-keys.sh

step() { printf '\033[36m[orfs-baseline]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[orfs-baseline]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[orfs-baseline] warn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[orfs-baseline]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/aes/experiments/orfs-baseline"
PY="${PYTHON:-python3}"
POINTS_ARG="ref@660,orfs@660,ref@380,orfs@380,native@380"
JOBS=3
CORES=8
REUSE=0
POWER=1

while [ $# -gt 0 ]; do
    case "$1" in
        --points)     POINTS_ARG="$2"; shift 2 ;;
        --jobs)       JOBS="$2"; shift 2 ;;
        --cores)      CORES="$2"; shift 2 ;;
        --reuse)      REUSE=1; shift ;;
        --skip-power) POWER=0; shift ;;
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env aes)" || die "no manifest for aes"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/orfs-baseline"
fi
: "${DESIGN_BUILD:?the design's build root}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
WORK="${BUILD}/pnr"
ORFS="${ORFS_DIR}"
CONFIG="${REPO_DIR}/designs/aes/pnr/config.mk"
SDC="${REPO_DIR}/designs/aes/pnr/constraint.sdc"
SRC="${ORFS}/designs/src/aes"
NATIVE_CONFIG="${ORFS}/designs/asap7/aes/config.mk"
NATIVE_SDC="${ORFS}/designs/asap7/aes/constraint.sdc"
mkdir -p "${OUT}" "${WORK}/sdc"
[ -d "${SRC}" ] || die "no ORFS aes sources at ${SRC}"
[ -f "${BUILD}/${DESIGN_TOP}.v" ] || die "no ${DESIGN_BUILD}/${DESIGN_TOP}.v — run hdl/scripts/gen-rtl.sh --design aes"
ORFS_V=$(ls "${SRC}"/*.v | sort | tr '\n' ' ')

IFS=',' read -r -a POINTS <<< "${POINTS_ARG}"
for pt in "${POINTS[@]}"; do
    case "${pt}" in
        ref@[0-9]*|orfs@[0-9]*|native@[0-9]*) ;;
        *) die "a point is ref@<ps>, orfs@<ps> or native@<ps>, got '${pt}'" ;;
    esac
    case "${pt#*@}" in *[!0-9]*) die "a period is whole ps, got '${pt}'" ;; esac
done

# ── the gate ──────────────────────────────────────────────────────────────
step "gate     ORFS's aes_cipher_top RTL against the oracle, every VER-GOLD-001 request"
"${PY}" "${HERE}/orfs_driver.py" --out "${OUT}/rtl-sim" > "${OUT}/gate.log" 2>&1 \
    || die "the ORFS RTL disagrees with the oracle, or did not build — ${OUT#"${REPO_DIR}/"}/gate.log"
good "gate     $(tail -1 "${OUT}/gate.log")"

# ── the points ────────────────────────────────────────────────────────────
mapfile -t ORFS_TEMP_ARGS < <(orfs_temperature_args "${ORFS}/platforms/asap7")
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"

variant_of() { printf 'ob_%s_clk%sps' "${1%@*}" "${1#*@}"; }

run_point() {
    local pt=$1 rtl=${1%@*} ps=${1#*@} v sdc log cfg
    v=$(variant_of "${pt}")
    sdc="${WORK}/sdc/constraint-${v}.sdc"; log="${OUT}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${WORK}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    rm -rf "${WORK}"/{logs,reports,results,objects}/asap7/"${DESIGN_TOP}"/"${v}"
    local extra=()
    cfg="${CONFIG}"
    {
        printf '# GENERATED by designs/aes/experiments/orfs-baseline/run.sh for %s. Do not edit.\n' "${pt}"
        case "${rtl}" in
            native) sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${NATIVE_SDC}" ;;
            orfs)   sed -E -e "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" \
                           -e "s/^current_design[[:space:]].*/current_design aes_cipher_top/" "${SDC}" ;;
            ref)    sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${SDC}" ;;
        esac
    } > "${sdc}"
    grep -qE "^set[[:space:]]+clk_period[[:space:]]+${ps}\$" "${sdc}" || { warn "${v}: the period swap did not take"; return 1; }
    case "${rtl}" in
        orfs|native)
            extra=(DESIGN_NAME=aes_cipher_top "VERILOG_FILES=${ORFS_V% }" "VERILOG_INCLUDE_DIRS=${SRC}")
            ;;
    esac
    if [ "${rtl}" = native ]; then
        # ORFS's own config, its nickname moved to this design's so power.sh
        # finds the layout; eqy is a check, not a step any number comes from.
        cfg="${NATIVE_CONFIG}"
        extra+=(DESIGN_NICKNAME="${DESIGN_TOP}" EQUIVALENCE_CHECK=0)
    fi
    make -C "${ORFS}" DESIGN_CONFIG="${cfg}" WORK_HOME="${WORK}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" ISSUE_VARIABLES= \
        ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"} \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} \
        KLAYOUT_CMD="${REPO_DIR}/hdl/scripts/klayout-capped.sh" \
        "${extra[@]}" SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        finish > "${log}" 2>&1
    local rc=$?
    [ "${rc}" = 0 ] && good "${v}: routed" || warn "${v}: ORFS exit ${rc}, ${log#"${REPO_DIR}/"}"
}

step "points   ${#POINTS[@]} layout(s), ${JOBS} at a time, ${CORES} threads each"
running=0
for pt in "${POINTS[@]}"; do
    run_point "${pt}" &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n; running=$((running - 1)); fi
done
wait

# ── power, one at a time (power.sh shares its liberty under <build>/power) ──
if [ "${POWER}" = 1 ]; then
    for pt in "${POINTS[@]}"; do
        rtl=${pt%@*}; ps=${pt#*@}; v=$(variant_of "${pt}")
        rep="${WORK}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json"
        [ -f "${rep}" ] || continue
        if [ "${REUSE}" = 1 ] && [ -f "${BUILD}/power/${v}/power.txt" ]; then continue; fi
        ws=$("${PY}" -c "import json,sys; r=json.load(open(sys.argv[1])); print(next(r[k] for k in r if k.endswith('timing__setup__ws')))" "${rep}")
        at=$("${PY}" -c "import sys; p=int(sys.argv[1]); w=float(sys.argv[2]); print(p if w >= 0 else round(p - w))" "${ps}" "${ws}")
        drv=()
        [ "${rtl}" = ref ] || drv=(--driver "${HERE}/orfs_driver.py")
        bash hdl/scripts/power.sh --design aes --variant "${v}" --period-ps "${at}" "${drv[@]}" \
            > "${OUT}/power-${v}.log" 2>&1 \
            && good "${v}: power at ${at} ps" || warn "${v}: power.sh failed — ${OUT#"${REPO_DIR}/"}/power-${v}.log"
    done
fi

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" "${HERE}/table.py" "${WORK}" "${BUILD}/power" "${DESIGN_TOP}" "$(IFS=,; echo "${POINTS[*]}")" \
    "$(git describe --always --dirty 2>/dev/null || echo '?')" > "${OUT}/points.tsv" || die "table.py failed"
column -t -s$'\t' < <(grep -v '^#' "${OUT}/points.tsv")
good "table    ${OUT#"${REPO_DIR}/"}/points.tsv"
