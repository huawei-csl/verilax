#!/usr/bin/env bash
#
# MIT's H.264 decoder (upstream/release with hw/baseline's patches and fixes)
# routed through h264's flow settings, beside the Spire h264_top (TODO #167e).
#
#   scripts/experiment.py run h264/mit-baseline                              # the default points
#   scripts/experiment.py run h264/mit-baseline -- --points mit@3600         # some points
#   scripts/experiment.py run h264/mit-baseline -- --reuse                   # keep finished layouts
#   scripts/experiment.py run h264/mit-baseline -- --to synth                # stop ORFS after a stage
#   scripts/experiment.py run h264/mit-baseline -- --skip-gate --skip-power  # a route-only job
#
# ── THE BLOCK ─────────────────────────────────────────────────────────────
# mkH264Mit (bsv/mkH264Mit.bsv): upstream's mkH264 with its five line buffers
# inside, each a FakeRAM macro (pnr/srams.cfg, bsv/MemFakeRam.bsv), and the
# frame buffer outside behind its three client ports — the line h264_top draws
# (ARCH-MEM-002: line buffers on chip, frames in an external memory). build.sh
# compiles it with the pinned bsc into <out>/rtl/.
#
# ── NOTHING IS MEASURED BEFORE IT DECODES ────────────────────────────────
# The gate is hw/baseline/sim.py on mkTHMit (upstream's harness around
# mkH264Mit, under Verilator with the macros' models): `matrix` (8 seeds a row)
# and `subset` (VER-STREAM-001's twelve corpus streams within the baseline's
# subset, 1920 x 1088 included), every frame equal to the golden model. One
# difference stops the run before anything is placed. Each routed netlist is
# held to the same gate at gate level (mit_driver.py) before its power is read.
#
# ── THE SAME SETTINGS ─────────────────────────────────────────────────────
# pnr/config.mk is designs/h264/pnr/config.mk with its paths pointed here (it
# says where they differ). The SDC is designs/h264/pnr/constraint.sdc with the
# period swapped, current_design mkH264Mit and the clock port CLK; I/O delays
# stay at 20 % of the period. A point is mit@<ps>; its layout is the ORFS
# variant mit_clk<ps>ps under designs/h264/build/pnr (nickname h264_top), and
# its SDC <build>/pnr/sdc/constraint-mit_clk<ps>ps.sdc, where power.sh looks.
#
# Power is power.sh's with mit_driver.py as --driver, VCD-annotated with the
# routed SPEF at TT/RVT over the power workload mit_driver.py names, at the
# target period when the layout closes and at the achieved one when not.
# Its macros' liberty is this experiment's pnr/lib (--macros-from), not h264's.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a change to the design: designs/h264/hw-spire/ and pnr/ are untouched and
# the flow reads nothing here.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh
. hdl/scripts/tech-keys.sh

step() { printf '\033[36m[mit-baseline]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[mit-baseline]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[mit-baseline] warn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[mit-baseline]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/h264/experiments/mit-baseline"
PY="${PYTHON:-python3}"
POINTS_ARG="mit@2500,mit@3600"
JOBS=1
CORES=8
REUSE=0
POWER=1
GATE=1
BUILD_RTL=1
TO=finish

while [ $# -gt 0 ]; do
    case "$1" in
        --points)     POINTS_ARG="$2"; shift 2 ;;
        --jobs)       JOBS="$2"; shift 2 ;;
        --cores)      CORES="$2"; shift 2 ;;
        --to)         TO="$2"; shift 2 ;;
        --reuse)      REUSE=1; shift ;;
        --skip-power) POWER=0; shift ;;
        --skip-gate)  GATE=0; shift ;;
        --skip-build) BUILD_RTL=0; shift ;;
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done
case "${TO}" in synth|floorplan|place|cts|route|finish) ;; *) die "--to is synth|floorplan|place|cts|route|finish" ;; esac
[ "${TO}" = finish ] || POWER=0

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env h264)" || die "no manifest for h264"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/mit-baseline"
fi
: "${DESIGN_BUILD:?the h264 build root}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

OUT="${EXPERIMENT_OUT}"
RTL="${OUT}/rtl"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
NICK=h264_top
WORK="${BUILD}/pnr"
ORFS="${ORFS_DIR}"
CONFIG="${HERE}/pnr/config.mk"
SDC="${REPO_DIR}/designs/h264/pnr/constraint.sdc"
mkdir -p "${OUT}" "${WORK}/sdc"

IFS=',' read -r -a POINTS <<< "${POINTS_ARG}"
for pt in "${POINTS[@]}"; do
    case "${pt}" in mit@[0-9]*) ;; *) die "a point is mit@<ps>, got '${pt}'" ;; esac
    case "${pt#*@}" in *[!0-9]*) die "a period is whole ps, got '${pt}'" ;; esac
done

# ── the block ─────────────────────────────────────────────────────────────
if [ "${BUILD_RTL}" = 1 ]; then
    step "build    mkH264Mit and mkTHMit (build.sh)"
    MIT_SKIP_VERILATOR=$((1 - GATE)) "${HERE}/build.sh" "${RTL}" > "${OUT}/build.log" 2>&1 \
        || die "build.sh failed — ${OUT#"${REPO_DIR}/"}/build.log"
fi
[ -s "${RTL}/mkH264Mit.f" ] || die "no ${RTL#"${REPO_DIR}/"}/mkH264Mit.f — run without --skip-build"
MIT_V=$(tr '\n' ' ' < "${RTL}/mkH264Mit.f")

# ── the gate ──────────────────────────────────────────────────────────────
if [ "${GATE}" = 0 ]; then
    warn "gate skipped (--skip-gate): these layouts are not measured here; the run that writes their numbers gates them"
    [ "${POWER}" = 0 ] || die "--skip-gate measures nothing, so it needs --skip-power"
else
    for what in matrix subset; do
        step "gate     mkTHMit RTL, sim.py ${what}, against the golden model"
        "${PY}" designs/h264/hw/baseline/sim.py --th "${RTL}/verilator/th" "${what}" > "${OUT}/gate-rtl-${what}.log" 2>&1 \
            || die "mkH264Mit's RTL disagrees with the model — ${OUT#"${REPO_DIR}/"}/gate-rtl-${what}.log"
        good "gate     ${what}: $(grep -cE ' (of|equal)' "${OUT}/gate-rtl-${what}.log") rows, all equal"
    done
fi

# ── the points ────────────────────────────────────────────────────────────
mapfile -t ORFS_TEMP_ARGS < <(orfs_temperature_args "${ORFS}/platforms/asap7")
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"

variant_of() { printf 'mit_clk%sps' "${1#*@}"; }

run_point() {
    local pt=$1 ps=${1#*@} v sdc log d
    v=$(variant_of "${pt}")
    sdc="${WORK}/sdc/constraint-${v}.sdc"; log="${OUT}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${WORK}/logs/asap7/${NICK}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    if [ "${REUSE}" = 0 ]; then
        for d in logs reports results objects; do
            rm -rf "${WORK:?}/${d}/asap7/${NICK:?}/${v:?}"
        done
    fi
    {
        printf '# GENERATED by designs/h264/experiments/mit-baseline/run.sh for %s. Do not edit.\n' "${pt}"
        sed -E -e "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" \
               -e "s/^current_design[[:space:]].*/current_design mkH264Mit/" \
               -e "s/^(set[[:space:]]+clk_port_name[[:space:]]+).*/\1CLK/" "${SDC}"
    } > "${sdc}"
    grep -qE "^set[[:space:]]+clk_period[[:space:]]+${ps}\$" "${sdc}" || { warn "${v}: the period swap did not take"; return 1; }
    grep -qE "^current_design mkH264Mit\$" "${sdc}" || { warn "${v}: the design swap did not take"; return 1; }
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${WORK}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" ISSUE_VARIABLES= \
        ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"} \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} \
        KLAYOUT_CMD="${REPO_DIR}/hdl/scripts/klayout-capped.sh" \
        "VERILOG_FILES=${MIT_V% }" SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        "${TO}" > "${log}" 2>&1
    local rc=$?
    [ "${rc}" = 0 ] && good "${v}: ${TO} done" || warn "${v}: ORFS exit ${rc}, ${log#"${REPO_DIR}/"}"
    return "${rc}"
}

step "points   ${#POINTS[@]} layout(s) to ${TO}, ${JOBS} at a time, ${CORES} threads each"
running=0; fails=0
for pt in "${POINTS[@]}"; do
    run_point "${pt}" &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n || fails=$((fails + 1)); running=$((running - 1)); fi
done
while [ "${running}" -gt 0 ]; do wait -n || fails=$((fails + 1)); running=$((running - 1)); done
[ "${TO}" = finish ] || { [ "${fails}" = 0 ] && good "stopped after ${TO}" && exit 0; die "${fails} point(s) failed"; }

# ── the gate at gate level, one netlist at a time ─────────────────────────
# mit_driver.py without --vcd: the routed netlist under the same judgement as
# the RTL gate (matrix at one seed a row, the subset without 1920 x 1088). Its
# log ends "mit_driver: gate passed"; a netlist that does not pass gets no power.
glsim_passed() { grep -qx 'mit_driver: gate passed' "${OUT}/gate-$1.log" 2>/dev/null; }
if [ "${GATE}" = 1 ]; then
    for pt in "${POINTS[@]}"; do
        v=$(variant_of "${pt}")
        net="${WORK}/results/asap7/${NICK}/${v}/6_final.v"
        [ -f "${net}" ] || continue
        if [ "${REUSE}" = 1 ] && glsim_passed "${v}" && [ "${OUT}/gate-${v}.log" -nt "${net}" ]; then
            step "${v}: gate-level gate reused"; continue
        fi
        step "gate     ${v}: the routed netlist, mit_driver.py, against the golden model"
        MIT_RTL="${RTL}" "${PY}" "${HERE}/mit_driver.py" --netlist "${net}" --out "${OUT}/glsim-${v}" \
            > "${OUT}/gate-${v}.log" 2>&1
        glsim_passed "${v}" && good "gate     ${v}: $(grep -cE '^(matrix|subset) .* equal ' "${OUT}/gate-${v}.log") streams equal at gate level" \
            || warn "${v}: the routed netlist disagrees with the model — ${OUT#"${REPO_DIR}/"}/gate-${v}.log"
    done
fi

# ── power, one at a time (power.sh shares its liberty under <build>/power) ──
if [ "${POWER}" = 1 ]; then
    for pt in "${POINTS[@]}"; do
        ps=${pt#*@}; v=$(variant_of "${pt}")
        rep="${WORK}/logs/asap7/${NICK}/${v}/6_report.json"
        [ -f "${rep}" ] || continue
        glsim_passed "${v}" || { warn "${v}: no power — the gate-level gate did not pass"; continue; }
        if [ "${REUSE}" = 1 ] && [ -f "${BUILD}/power/${v}/power.txt" ]; then continue; fi
        ws=$("${PY}" -c "import json,sys; r=json.load(open(sys.argv[1])); print(next(r[k] for k in r if k.endswith('timing__setup__ws')))" "${rep}")
        at=$("${PY}" -c "import sys; p=int(sys.argv[1]); w=float(sys.argv[2]); print(p if w >= 0 else round(p - w))" "${ps}" "${ws}")
        MIT_RTL="${RTL}" bash hdl/scripts/power.sh --design h264 --variant "${v}" --period-ps "${at}" \
            --driver "${HERE}/mit_driver.py" --macros-from "${HERE}/pnr" > "${OUT}/power-${v}.log" 2>&1 \
            && good "${v}: power at ${at} ps" || warn "${v}: power.sh failed — ${OUT#"${REPO_DIR}/"}/power-${v}.log"
    done
fi

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" "${HERE}/table.py" "${WORK}" "${BUILD}/power" "${NICK}" "$(IFS=,; echo "${POINTS[*]}")" \
    "$(git describe --always --dirty 2>/dev/null || echo '?')" "${OUT}" > "${OUT}/points.tsv" || die "table.py failed"
column -t -s$'\t' < <(grep -v '^#' "${OUT}/points.tsv")
good "table    ${OUT#"${REPO_DIR}/"}/points.tsv"
