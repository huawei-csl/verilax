#!/usr/bin/env bash
#
# ultraembedded's core_jpeg (`jpeg_core`) routed through THIS design's flow
# settings, beside the pyCircuit `jpegdec_top`, at the same clock (TODO #166e).
#
#   scripts/experiment.py run jpegdec/core-jpeg                              # the default points
#   scripts/experiment.py run jpegdec/core-jpeg -- --points cj@2000,cj@1500  # some points
#   scripts/experiment.py run jpegdec/core-jpeg -- --reuse                   # keep finished layouts
#   scripts/experiment.py run jpegdec/core-jpeg -- --skip-power              # geometry only
#   scripts/experiment.py run jpegdec/core-jpeg -- --skip-gate --skip-power --points cj@2500
#                                       # a route-only job, e.g. on the cluster (see below)
#
# ── THE RTLS ──────────────────────────────────────────────────────────────
#   ref     the pyCircuit jpegdec_top as gen-rtl.sh emitted it into the design's
#           build root, <build>/jpegdec_top.v — what designs/jpegdec/pnr/config.mk reads
#   cj      core_jpeg's jpeg_core, read IN PLACE from the submodule core_jpeg/
#           (every src_v/*.v, sorted), SUPPORT_WRITABLE_DHT=1: Huffman tables
#           loaded from the stream, as jpegdec loads them
#   cjstd   the same RTL at the core's own default, SUPPORT_WRITABLE_DHT=0: the
#           standard example tables built in, DHT ignored
# A point is `<rtl>@<ps>`.
#
# ── NOTHING IS MEASURED BEFORE IT DECODES ────────────────────────────────
# cj_driver.py drives the core's RTL, at both parameter settings, through the
# gate set (VER-XDEC-001's pictures, libjpeg-coded, 4:4:4 and 4:2:0, quality
# 10/75/100) and holds every picture to jpegdec's golden model within the
# tolerance it states; ref_driver.py decodes the same streams on jpegdec's RTL,
# sample for sample. One failure stops the run before anything is placed.
# Power re-runs the judgement on each routed netlist (the same scripts, as
# power.sh's --driver).
#
# --skip-gate is for a route-only job on a host that cannot run the gate — the
# cluster's python has no Pillow, which makes the streams. A core layout's
# detailed route needs 60 GiB and more (2026-12-10: both were OOM-killed on the
# 91 GB workstation), so the routes run there with --skip-gate --skip-power,
# the layouts come back, and `--reuse` here runs the gate, the power and the
# table over them. The gate still stands in front of every number this
# experiment reports: the run that writes the table is the one that gates.
#
# ── THE SAME SETTINGS ─────────────────────────────────────────────────────
# Every point uses designs/jpegdec/pnr/config.mk unchanged — TT setup, BC hold,
# RVT, 45 % utilisation, density 0.60, slew and capacitance repaired 20 %
# inside their limits — and its SDC with the period swapped (I/O delays stay at
# 20 % of it). cj and cjstd change, on the make command line, DESIGN_NAME,
# VERILOG_FILES, VERILOG_TOP_PARAMS, SYNTH_MEMORY_MAX_BITS (the core's output
# buffers, 16 384 bits the largest, become flip-flops as every store of
# jpegdec does, D-0010; ORFS refuses a memory over 4 096 bits otherwise) and
# SYNTH_HDL_FRONTEND=slang (jpeg_dht.v uses two registers before it declares
# them, which yosys's own read_verilog refuses at the core's
# SUPPORT_WRITABLE_DHT=1; both core points read through slang, as mempool's RTL
# is); their SDC names jpeg_core and its clock port clk_i. The make invocation is
# hdl/scripts/pnr.sh's. Each layout is the ORFS variant cj_<rtl>_clk<ps>ps under
# <build>/pnr, nickname jpegdec_top, beside base, because that is where
# hdl/scripts/power.sh finds a layout; the derived SDC is written to
# <build>/pnr/sdc/constraint-<variant>.sdc, where power.sh reads its clock.
#
# Power is power.sh's, VCD-annotated with the routed SPEF, at the TARGET period
# when the layout closes it and at the achieved one (target - setup slack)
# when it does not. Energy per frame = power x period x the traced cycles / the
# frames traced (table.py).
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a change to the design: designs/jpegdec/hw/ and pnr/ are untouched, and
# the flow reads nothing here. Not signoff: pnr.txt's caveats apply to every point.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh
. hdl/scripts/tech-keys.sh

step() { printf '\033[36m[core-jpeg]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[core-jpeg]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[core-jpeg] warn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[core-jpeg]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/jpegdec/experiments/core-jpeg"
PY="${PYTHON:-python3}"
POINTS_ARG="ref@2500,cj@2500,cjstd@2500"
JOBS=3
CORES=8
REUSE=0
POWER=1
GATE=1
MEM_BITS=16384

while [ $# -gt 0 ]; do
    case "$1" in
        --points)     POINTS_ARG="$2"; shift 2 ;;
        --jobs)       JOBS="$2"; shift 2 ;;
        --cores)      CORES="$2"; shift 2 ;;
        --reuse)      REUSE=1; shift ;;
        --skip-power) POWER=0; shift ;;
        --skip-gate)  GATE=0; shift ;;
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env jpegdec)" || die "no manifest for jpegdec"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/core-jpeg"
fi
: "${DESIGN_BUILD:?the design's build root}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
WORK="${BUILD}/pnr"
ORFS="${ORFS_DIR}"
CONFIG="${REPO_DIR}/designs/jpegdec/pnr/config.mk"
SDC="${REPO_DIR}/designs/jpegdec/pnr/constraint.sdc"
SRC="${HERE}/core_jpeg/src_v"
mkdir -p "${OUT}" "${WORK}/sdc"
[ -d "${SRC}" ] || die "no core_jpeg sources at ${SRC#"${REPO_DIR}/"} — git submodule update --init designs/jpegdec/experiments/core-jpeg/core_jpeg"
if [ "${GATE}" = 1 ] || [[ ",${POINTS_ARG}," == *,ref@* ]]; then
    [ -f "${BUILD}/${DESIGN_TOP}.v" ] || die "no ${DESIGN_BUILD}/${DESIGN_TOP}.v — run hdl/scripts/gen-rtl.sh --design jpegdec"
fi
CJ_V=$(ls "${SRC}"/*.v | sort | tr '\n' ' ')

IFS=',' read -r -a POINTS <<< "${POINTS_ARG}"
for pt in "${POINTS[@]}"; do
    case "${pt}" in
        ref@[0-9]*|cj@[0-9]*|cjstd@[0-9]*) ;;
        *) die "a point is ref@<ps>, cj@<ps> or cjstd@<ps>, got '${pt}'" ;;
    esac
    case "${pt#*@}" in *[!0-9]*) die "a period is whole ps, got '${pt}'" ;; esac
done

# ── the gate ──────────────────────────────────────────────────────────────
if [ "${GATE}" = 0 ]; then
    warn "gate skipped (--skip-gate): these layouts are not measured here; the run that writes their numbers gates them"
    [ "${POWER}" = 0 ] || die "--skip-gate measures nothing, so it needs --skip-power"
else
for dht in 1 0; do
    step "gate     core_jpeg RTL, SUPPORT_WRITABLE_DHT=${dht}, against jpegdec's golden model"
    "${PY}" "${HERE}/cj_driver.py" --dht "${dht}" --out "${OUT}/rtl-sim-dht${dht}" > "${OUT}/gate-dht${dht}.log" 2>&1 \
        || die "core_jpeg's RTL disagrees with the model, or did not build — ${OUT#"${REPO_DIR}/"}/gate-dht${dht}.log"
    good "gate     $(tail -1 "${OUT}/gate-dht${dht}.log")"
done
step "gate     jpegdec RTL on the same streams"
FIR6_VERILOG="${BUILD}/${DESIGN_TOP}.v" "${PY}" "${HERE}/ref_driver.py" --out "${OUT}/rtl-sim-ref" \
    > "${OUT}/gate-ref.log" 2>&1 || die "jpegdec's RTL disagrees with its model — ${OUT#"${REPO_DIR}/"}/gate-ref.log"
good "gate     $(tail -1 "${OUT}/gate-ref.log")"
fi

# ── the points ────────────────────────────────────────────────────────────
mapfile -t ORFS_TEMP_ARGS < <(orfs_temperature_args "${ORFS}/platforms/asap7")
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"

variant_of() { printf 'cj_%s_clk%sps' "${1%@*}" "${1#*@}"; }

run_point() {
    local pt=$1 rtl=${1%@*} ps=${1#*@} v sdc log d
    v=$(variant_of "${pt}")
    sdc="${WORK}/sdc/constraint-${v}.sdc"; log="${OUT}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${WORK}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    for d in logs reports results objects; do
        rm -rf "${WORK:?}/${d}/asap7/${DESIGN_TOP:?}/${v:?}"
    done
    local extra=()
    {
        printf '# GENERATED by designs/jpegdec/experiments/core-jpeg/run.sh for %s. Do not edit.\n' "${pt}"
        case "${rtl}" in
            ref) sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${SDC}" ;;
            *)   sed -E -e "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" \
                        -e "s/^current_design[[:space:]].*/current_design jpeg_core/" \
                        -e "s/^(set[[:space:]]+clk_port_name[[:space:]]+).*/\1clk_i/" "${SDC}" ;;
        esac
    } > "${sdc}"
    grep -qE "^set[[:space:]]+clk_period[[:space:]]+${ps}\$" "${sdc}" || { warn "${v}: the period swap did not take"; return 1; }
    case "${rtl}" in
        cj)    extra=(DESIGN_NAME=jpeg_core "VERILOG_FILES=${CJ_V% }" "VERILOG_TOP_PARAMS=SUPPORT_WRITABLE_DHT 1" SYNTH_MEMORY_MAX_BITS="${MEM_BITS}" SYNTH_HDL_FRONTEND=slang) ;;
        cjstd) extra=(DESIGN_NAME=jpeg_core "VERILOG_FILES=${CJ_V% }" "VERILOG_TOP_PARAMS=SUPPORT_WRITABLE_DHT 0" SYNTH_MEMORY_MAX_BITS="${MEM_BITS}" SYNTH_HDL_FRONTEND=slang) ;;
    esac
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${WORK}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" ISSUE_VARIABLES= \
        ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"} \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} \
        KLAYOUT_CMD="${REPO_DIR}/hdl/scripts/klayout-capped.sh" \
        ${extra[@]+"${extra[@]}"} SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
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
        drv="${HERE}/cj_driver.py"
        [ "${rtl}" = ref ] && drv="${HERE}/ref_driver.py"
        bash hdl/scripts/power.sh --design jpegdec --variant "${v}" --period-ps "${at}" --driver "${drv}" \
            > "${OUT}/power-${v}.log" 2>&1 \
            && good "${v}: power at ${at} ps" || warn "${v}: power.sh failed — ${OUT#"${REPO_DIR}/"}/power-${v}.log"
    done
fi

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" "${HERE}/table.py" "${WORK}" "${BUILD}/power" "${DESIGN_TOP}" "$(IFS=,; echo "${POINTS[*]}")" \
    "$(git describe --always --dirty 2>/dev/null || echo '?')" > "${OUT}/points.tsv" || die "table.py failed"
column -t -s$'\t' < <(grep -v '^#' "${OUT}/points.tsv")
good "table    ${OUT#"${REPO_DIR}/"}/points.tsv"
