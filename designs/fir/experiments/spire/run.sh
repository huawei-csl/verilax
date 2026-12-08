#!/usr/bin/env bash
#
# fir6_top written in Spire HDL, proven the same FIR, and measured beside the
# pyCircuit one through the same ASAP7 flow (TODO #158).
#
#   scripts/experiment.py run fir/spire                                  # everything
#   scripts/experiment.py run fir/spire -- --periods 250                 # one period
#   scripts/experiment.py run fir/spire -- --variants ref,cs             # some RTLs
#   scripts/experiment.py run fir/spire -- --jobs 6 --cores 4 --reuse    # keep finished layouts
#   scripts/experiment.py run fir/spire -- --skip-power                  # geometry only
#
# ── THE RTLS ──────────────────────────────────────────────────────────────
#   ref     the pyCircuit fir6_top, emitted afresh by hdl/scripts/gen-rtl.sh
#           --out-dir <out>/ref — what main's designs/fir/hw/ says today
#   plain, arith, abc, cs
#           gen.py's Spire variants (its docstring says what each is), run
#           under Spire's own venv, $SPIRE_PYTHON with $SPIRE_ROOT/src on its path
#           (hdl/scripts/spire-toolchain.sh; toolchains/README.md § spire)
# Each RTL's generation time is wall clock, cold: the Spire optimisation cache
# is emptied first, so `abc` pays for its ABC run.
#
# ── NOTHING IS MEASURED BEFORE IT IS THE SAME FIR (#158b) ──────────────────
# Per Spire variant, two gates, and a variant that fails either is not placed:
#   sim   the design's own suite, designs/fir/tests -m needs_sim — every VER-*
#         clause that drives an artifact — pointed at the variant through
#         FIR6_VERILOG, as conform.sh points it at a netlist. The needs_rtl
#         tests read fir6_top.v's pyCircuit structure (pyc_reg counts, module
#         names) and say nothing about another front end, so they are not run.
#   lec   lec.py: sequential equivalence with ref from reset, ABC. Its
#         docstring says why the plain cells need a stated invariant.
#
# ── THE POINTS ────────────────────────────────────────────────────────────
# `<rtl>@<ps>`. Same config.mk, same SDC with the period swapped and I/O delays
# at 20 % of it (as pnr.sh --clock-ns), same corner (TT setup, FF hold), same
# SLVT, ORFS defaults otherwise; only VERILOG_FILES differs. Each layout is the
# ORFS variant spire_<rtl>_clk<ps>ps under the design's own work tree
# <build>/pnr — beside base and the clock sweep's clk<ps>ps, opening neither —
# because that is where hdl/scripts/power.sh finds a layout to measure.
#
# Power is power.sh's: the routed netlist driven through the design's own
# stimulus, VCD-annotated, at the period the layout ACHIEVED (target - slack),
# as the clock sweep measures it. That run is also a gate-level conformance
# check of every layout against the oracle.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a change to the design: designs/fir/hw/ is untouched, and nothing the
# flow reads moves. Not signoff: pnr.txt's caveats apply to every point.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh

step() { printf '\033[36m[spire]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[spire]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[spire] warn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[spire]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/fir/experiments/spire"
PY="${PYTHON:-python3}"
SPIRE_PY="${SPIRE_PYTHON}"         # toolchains.sh; Spire itself from ${SPIRE_ROOT}/src
VARIANTS="ref,plain,arith,abc,cs"
PERIODS="400,300,250,225,200"
JOBS=6
CORES=4
REUSE=0
POWER=1
GATES=1

while [ $# -gt 0 ]; do
    case "$1" in
        --variants)   VARIANTS="$2"; shift 2 ;;
        --periods)    PERIODS="$2"; shift 2 ;;
        --jobs)       JOBS="$2"; shift 2 ;;
        --cores)      CORES="$2"; shift 2 ;;
        --reuse)      REUSE=1; shift ;;
        --skip-power) POWER=0; shift ;;
        --skip-gates) GATES=0; shift ;;     # trust the last sim + lec; for re-measuring only
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env fir)" || die "no manifest for fir"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/spire"
fi
: "${DESIGN_BUILD:?the design's build root}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"
export YOSYS_EXE

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
WORK="${BUILD}/pnr"
ORFS="${ORFS_DIR}"
CONFIG="${REPO_DIR}/designs/fir/pnr/config.mk"
SDC="${REPO_DIR}/designs/fir/pnr/constraint.sdc"
INC="${PYCIRCUIT_ROOT}/include/verilog"   # pyCircuit 6 primitives (pyc4's runtime/verilog is retired)
mkdir -p "${OUT}"
[ -d "${ORFS}" ] || die "no ORFS at ${ORFS}"
hdl/scripts/spire-toolchain.sh check > "${OUT}/spire-toolchain.txt" 2>&1 \
    || die "the Spire toolchain does not check — ${OUT#"${REPO_DIR}/"}/spire-toolchain.txt; install it with
    git submodule update --init toolchains/spire
    hdl/scripts/spire-toolchain.sh install"

IFS=',' read -r -a RTLS <<< "${VARIANTS}"
IFS=',' read -r -a PS <<< "${PERIODS}"
for p in "${PS[@]}"; do case "${p}" in ''|*[!0-9]*) die "a period is whole ps, got '${p}'" ;; esac; done

GEN_TSV="${OUT}/gen.tsv"
printf 'rtl\tgen_s\tverilog_lines\tsim\tlec\tlec_method\tlec_s\n' > "${GEN_TSV}.new"
row() { printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$@" >> "${GEN_TSV}.new"; }

# ── generate, then the two gates ──────────────────────────────────────────
OK=()
REF_V="${OUT}/ref/${DESIGN_TOP}.v"
# ref is what every variant is proven against, so it is always generated first.
[[ " ${RTLS[*]} " == *" ref "* ]] || RTLS=(ref "${RTLS[@]}")
for r in "${RTLS[@]}"; do
    d="${OUT}/${r}"; v="${d}/${DESIGN_TOP}.v"
    mkdir -p "${d}"
    if [ "${REUSE}" = 1 ] && [ -f "${v}" ] && [ -f "${d}/gen.seconds" ]; then
        step "${r}: RTL reused"
    else
        t0=$(date +%s.%N)
        if [ "${r}" = ref ]; then
            bash hdl/scripts/gen-rtl.sh --design fir --out-dir "${d}" > "${d}/gen.log" 2>&1 \
                || die "ref: gen-rtl.sh failed — ${d#"${REPO_DIR}/"}/gen.log"
        else
            rm -rf "${d}/spire-cache"
            PYTHONPATH="${SPIRE_ROOT}/src" "${SPIRE_PY}" "${HERE}/gen.py" "${r}" -o "${v}" --cache-dir "${d}/spire-cache" > "${d}/gen.log" 2>&1 \
                || die "${r}: gen.py failed — ${d#"${REPO_DIR}/"}/gen.log"
        fi
        echo "$(date +%s.%N) - ${t0}" | bc > "${d}/gen.seconds"
    fi
    gen_s=$(cat "${d}/gen.seconds"); lines=$(wc -l < "${v}")
    if [ "${r}" = ref ]; then
        row ref "${gen_s}" "${lines}" "(the reference)" "(the reference)" "" ""; OK+=(ref); continue
    fi
    if [ "${GATES}" = 1 ]; then
        FIR6_VERILOG="${v}" FIR6_SIM_DIR="${d}/sim" "${PY}" -m pytest -q -p no:cacheprovider \
            designs/fir/tests -m needs_sim > "${d}/sim.log" 2>&1
        sim_rc=$?
        sim=$(tail -1 "${d}/sim.log" | sed -E 's/ in [0-9.]+s.*//; s/=//g; s/^ *//')
        lec_line=$("${PY}" "${HERE}/lec.py" "${r}" "${v}" "${REF_V}" "${INC}" "${d}/lec")
        printf '%s\n' "${lec_line}" > "${d}/lec.verdict"
    else
        sim_rc=0; sim="$(tail -1 "${d}/sim.log" 2>/dev/null) (reused)"; lec_line=$(cat "${d}/lec.verdict" 2>/dev/null)
    fi
    IFS=$'\t' read -r _ lec method lec_s <<< "${lec_line}"
    row "${r}" "${gen_s}" "${lines}" "${sim}" "${lec}" "${method}" "${lec_s}"
    if [ "${sim_rc}" = 0 ] && [ "${lec}" = PROVEN ]; then
        good "${r}: same FIR — sim ${sim}; lec ${lec} (${method}, ${lec_s} s)"; OK+=("${r}")
    else
        warn "${r}: NOT shown to be the same FIR (sim rc ${sim_rc}: ${sim}; lec ${lec:-?}) — not placed"
    fi
done
mv "${GEN_TSV}.new" "${GEN_TSV}"

# ── the points ────────────────────────────────────────────────────────────
run_point() {
    local r=$1 ps=$2 v sdc log
    v="spire_${r}_clk${ps}ps"
    sdc="${OUT}/${r}/c${ps}.sdc"; log="${OUT}/${r}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${WORK}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    rm -rf "${WORK}"/{logs,reports,results,objects}/asap7/"${DESIGN_TOP}"/"${v}"
    sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${SDC}" > "${sdc}"
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${WORK}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" ISSUE_VARIABLES= \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} ${KLAYOUT_CMD:+KLAYOUT_CMD="${KLAYOUT_CMD}"} \
        VERILOG_FILES="${OUT}/${r}/${DESIGN_TOP}.v" VERILOG_INCLUDE_DIRS="${INC}" \
        SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        finish > "${log}" 2>&1
    local rc=$?
    [ "${rc}" = 0 ] && good "${v}: routed" || warn "${v}: ORFS exit ${rc}, ${log#"${REPO_DIR}/"}"
}

POINTS=()
for r in "${OK[@]}"; do for p in "${PS[@]}"; do POINTS+=("${r}@${p}"); done; done
step "points   ${#POINTS[@]} layout(s), ${JOBS} at a time, ${CORES} threads each"
running=0
for pt in "${POINTS[@]}"; do
    run_point "${pt%@*}" "${pt#*@}" &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n; running=$((running - 1)); fi
done
wait

# ── power, one at a time (power.sh shares its liberty under <build>/power) ──
if [ "${POWER}" = 1 ]; then
    for pt in "${POINTS[@]}"; do
        r=${pt%@*}; ps=${pt#*@}; v="spire_${r}_clk${ps}ps"
        rep="${WORK}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json"
        [ -f "${rep}" ] || continue
        if [ "${REUSE}" = 1 ] && [ -f "${BUILD}/power/${v}/power.txt" ]; then continue; fi
        ws=$("${PY}" -c "import json,sys; r=json.load(open(sys.argv[1])); print(next(r[k] for k in r if k.endswith('timing__setup__ws')))" "${rep}")
        ach=$("${PY}" -c "import sys; print(round(int(sys.argv[1]) - float(sys.argv[2])))" "${ps}" "${ws}")
        bash hdl/scripts/power.sh --design fir --variant "${v}" --period-ps "${ach}" \
            > "${OUT}/${r}/power-${ps}.log" 2>&1 \
            && good "${v}: power at ${ach} ps" || warn "${v}: power.sh failed — ${OUT#"${REPO_DIR}/"}/${r}/power-${ps}.log"
    done
fi

# ── the tables ────────────────────────────────────────────────────────────
"${PY}" "${HERE}/table.py" "${OUT}" "${WORK}" "${BUILD}/power" "${DESIGN_TOP}" "$(IFS=,; echo "${POINTS[*]}")" \
    "$(git describe --always --dirty 2>/dev/null || echo '?')" > "${OUT}/points.tsv" || die "table.py failed"
column -t -s$'\t' < "${GEN_TSV}"
echo
column -t -s$'\t' < <(grep -v '^#' "${OUT}/points.tsv")
good "tables   ${GEN_TSV#"${REPO_DIR}/"}, ${OUT#"${REPO_DIR}/"}/points.tsv"
