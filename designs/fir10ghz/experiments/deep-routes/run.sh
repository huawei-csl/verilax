#!/usr/bin/env bash
#
# fir6_top's deeper pipelines toward 100 ps, measured before one is kept (TODO #130d1).
#
#   scripts/experiment.py run fir10ghz/deep-routes                         # every route at 100 ps
#   scripts/experiment.py run fir10ghz/deep-routes -- --routes s2o,l4c2_a3 # some routes
#   scripts/experiment.py run fir10ghz/deep-routes -- --points l4c2_a3@150 # one layout
#   scripts/experiment.py run fir10ghz/deep-routes -- --jobs 3 --cores 8 --reuse
#   scripts/experiment.py run fir10ghz/deep-routes -- --skip-sim           # trust the last check
#
# pipeline-routes/run.sh (TODO #124a) with two changes: the bench compares at
# the emitted RTL's own latency (3, D-0015; gen.py --info says `reflat=`), and
# every routed point is followed by ends.tcl/ends.py, which class every
# endpoint's slack by the stage it ends into <route>/<point>.classes.tsv.
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# `<route>@<target ps>`. The route names an RTL gen.py writes (gen.py --routes
# lists them, and its docstring says what each is made of); the target is the
# period the design's own constraint.sdc is swapped to, I/O delays scaling with
# it at 20 % exactly as under `pnr.sh --clock-ns`. Same config.mk, same corner
# (TT setup, FF hold), same utilisation, ORFS defaults otherwise.
#
# Each route gets its own ORFS work tree, <out>/<route>/pnr, and each point its
# own FLOW_VARIANT inside it, so NOTHING here writes <build>/pnr: the design's
# own layout, its pnr.txt and the clock sweep's variants are never opened.
#
# The achieved period is `target - worst setup slack`, the clock sweep's
# arithmetic, so a point that misses is still on the table at the period it can
# actually be clocked. Per point the table also carries the latency in cycles
# (by construction, and checked by the bench), the flip-flop count read off the
# routed netlist, and the worst setup path's two ends read off 6_finish.rpt —
# the path that binds at that target, which is what the README has to name.
#
# ── WHY THE PROBES ARE SIMULATED FIRST ────────────────────────────────────
# A faster wrong answer is not a result. Before any probe is placed, tb.v runs
# it against the emitted RTL cycle by cycle with iverilog, at the probe's own
# latency, and a mismatch stops the run.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not an implementation: the probes are hand Verilog beside the design, and the
# route that is kept moves clauses and the generator in the step that keeps it. No power: hdl/scripts/power.sh drives the design's own harness at
# the design's own latency against a layout under <build>/pnr, none of which a
# probe at another latency in another tree satisfies; the energy column waits
# for the implementation's run (#124e).

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh                  # own submodules, else the main checkout's (a worktree has none)

step() { printf '\033[36m[deep]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[deep]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[deep]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/fir10ghz/experiments/deep-routes"
PY="${PYTHON:-python3}"
TARGETS="100"
ROUTES="$("${PY}" "${HERE}/gen.py" --routes | paste -sd, -)"
POINTS=""
JOBS=3
CORES=8
REUSE=0
SIM=1
CYCLES=60000

while [ $# -gt 0 ]; do
    case "$1" in
        --points)   POINTS="$2"; shift 2 ;;
        --targets)  TARGETS="$2"; shift 2 ;;
        --routes)   ROUTES="$2"; shift 2 ;;
        --jobs)     JOBS="$2"; shift 2 ;;
        --cores)    CORES="$2"; shift 2 ;;
        --reuse)    REUSE=1; shift ;;
        --skip-sim) SIM=0; shift ;;
        --cycles)   CYCLES="$2"; shift 2 ;;
        -h|--help)  awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)          die "unknown option: $1" ;;
    esac
done
if [ -z "${POINTS}" ]; then
    for r in ${ROUTES//,/ }; do for t in ${TARGETS//,/ }; do POINTS="${POINTS:+${POINTS},}${r}@${t}"; done; done
fi

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env fir10ghz)" || die "no manifest for fir10ghz"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/deep-routes"
    EXPERIMENT_DIR="${HERE}"
fi
: "${DESIGN_BUILD:?the design's build root — export it or let scripts/experiment.py do it}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
RTL="${BUILD}/${DESIGN_TOP}.v"
ORFS="${ORFS_DIR}"
CONFIG="${REPO_DIR}/designs/fir10ghz/pnr/config.mk"
SDC="${REPO_DIR}/designs/fir10ghz/pnr/constraint.sdc"
INC="${PYCIRCUIT_ROOT}/include/verilog"   # pyCircuit 6 primitives (pyc4's runtime/verilog is retired)
TSV="${OUT}/routes.tsv"
mkdir -p "${OUT}"

[ -f "${RTL}" ] || die "no ${RTL#"${REPO_DIR}/"} — this experiment compares against the emitted
  RTL and does not emit one. Run:
    scripts/flow.sh --design fir10ghz --to rtl"
[ -d "${ORFS}" ] || die "no ORFS at ${ORFS#"${REPO_DIR}/"}"

# ── the RTLs ──────────────────────────────────────────────────────────────
IFS=',' read -r -a LIST <<< "${POINTS}"
declare -A NEED=()
for pt in "${LIST[@]}"; do
    name=${pt%@*}; ps=${pt#*@}
    case "${ps}" in ''|*[!0-9]*) die "a point is <route>@<whole ps>, got '${pt}'" ;; esac
    "${PY}" "${HERE}/gen.py" --info "${name}" >/dev/null 2>&1 || die "unknown route '${name}' (gen.py --routes)"
    NEED[$name]=1
done

for r in "${!NEED[@]}"; do
    mkdir -p "${OUT}/${r}/pnr"
    "${PY}" "${HERE}/gen.py" "${r}" > "${OUT}/${r}/${DESIGN_TOP}.v" || die "gen.py ${r} failed"
    "${PY}" "${HERE}/gen.py" --info "${r}" > "${OUT}/${r}/info.txt"
    lat=$(sed -n 's/^latency=\([0-9]*\) .*/\1/p' "${OUT}/${r}/info.txt")
    mask=$(sed -n 's/.* mask=\([0-9]*\) .*/\1/p' "${OUT}/${r}/info.txt")
    reflat=$(sed -n 's/.* reflat=\([0-9]*\).*/\1/p' "${OUT}/${r}/info.txt")
    if [ "${SIM}" = 1 ]; then
        command -v iverilog >/dev/null || die "iverilog is not on PATH (--skip-sim to go without)"
        sed 's/^module fir6_top (/module ref_top (/' "${RTL}" > "${OUT}/${r}/ref.v"
        iverilog -g2012 -DCYCLES="${CYCLES}" -DLAT="${lat}" -DREFLAT="${reflat}" -DMASK="${mask}" -I"${INC}" -o "${OUT}/${r}/sim" \
            "${HERE}/tb.v" "${OUT}/${r}/ref.v" "${OUT}/${r}/${DESIGN_TOP}.v" \
            || die "iverilog could not build the ${r} bench"
        verdict=$(vvp -n "${OUT}/${r}/sim" | tee "${OUT}/${r}/sim.log" | tail -1)
        case "${verdict}" in
            *", 0 mismatches"*) good "${r} (L=${lat}): ${verdict#done: }" ;;
            *) die "${r} disagrees with the emitted RTL at latency ${lat} — ${verdict}; see ${OUT#"${REPO_DIR}/"}/${r}/sim.log" ;;
        esac
        if [ "${mask}" != 0 ]; then                 # and once more with shifts rare, so most results count
            iverilog -g2012 -DCYCLES="${CYCLES}" -DLAT="${lat}" -DMASK="${mask}" -DRARE=1 -I"${INC}" \
                -o "${OUT}/${r}/sim-rare" "${HERE}/tb.v" "${OUT}/${r}/ref.v" "${OUT}/${r}/${DESIGN_TOP}.v" \
                || die "iverilog could not build the ${r} bench (rare shifts)"
            verdict=$(vvp -n "${OUT}/${r}/sim-rare" | tee "${OUT}/${r}/sim-rare.log" | tail -1)
            case "${verdict}" in
                *", 0 mismatches"*) good "${r} (L=${lat}, shifts 1/128): ${verdict#done: }" ;;
                *) die "${r} disagrees with the emitted RTL at latency ${lat} (rare shifts) — ${verdict}; see ${OUT#"${REPO_DIR}/"}/${r}/sim-rare.log" ;;
            esac
        fi
    fi
done

# ── the points ────────────────────────────────────────────────────────────
run_point() {
    local name=$1 ps=$2 v work sdc log
    v="${name}${ps}"
    work="${OUT}/${name}/pnr"; sdc="${OUT}/${name}/c${ps}.sdc"; log="${OUT}/${name}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${work}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    rm -rf "${work}"/{logs,reports,results,objects}/asap7/"${DESIGN_TOP}"/"${v}"
    sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${SDC}" > "${sdc}"
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${work}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} ${KLAYOUT_CMD:+KLAYOUT_CMD="${KLAYOUT_CMD}"} \
        VERILOG_FILES="${OUT}/${name}/${DESIGN_TOP}.v" \
        VERILOG_INCLUDE_DIRS="${INC}" SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        finish > "${log}" 2>&1
    local rc=$?
    [ "${rc}" = 0 ] && good "${v}: routed" || { printf '\033[31m[deep]\033[0m %s: ORFS exit %s, %s\n' "${v}" "${rc}" "${log#"${REPO_DIR}/"}"; return 0; }
    ends_point "${name}" "${ps}"
}

# Every endpoint's slack, classed by the stage it ends (ends.tcl, ends.py):
# 6_finish.rpt names one path, and the next step needs every class's margin.
ends_point() {
    local name=$1 ps=$2 v work sdc
    v="${name}${ps}"; work="${OUT}/${name}/pnr"; sdc="${OUT}/${name}/c${ps}.sdc"
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${work}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" \
        VERILOG_FILES="${OUT}/${name}/${DESIGN_TOP}.v" \
        VERILOG_INCLUDE_DIRS="${INC}" SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        RUN_SCRIPT="${HERE}/ends.tcl" RUN_LOG_NAME_STEM=ends run > "${OUT}/${name}/${v}.ends.make.log" 2>&1
    local elog="${work}/logs/asap7/${DESIGN_TOP}/${v}/ends.log"
    if [ -f "${elog}" ]; then
        "${PY}" "${HERE}/ends.py" "${elog}" > "${OUT}/${name}/${v}.classes.tsv" && good "${v}: classes"
    else
        printf '\033[31m[deep]\033[0m %s: no ends.log, see %s\n' "${v}" "${OUT#"${REPO_DIR}/"}/${name}/${v}.ends.make.log"
    fi
}

step "rtl      ${RTL#"${REPO_DIR}/"} (not regenerated)"
step "points   ${#LIST[@]} layout(s), ${JOBS} at a time, ${CORES} threads each"
step "out      ${OUT#"${REPO_DIR}/"}"
running=0
for pt in "${LIST[@]}"; do
    run_point "${pt%@*}" "${pt#*@}" &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n; running=$((running - 1)); fi
done
wait

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" "${HERE}/table.py" "${OUT}" "${DESIGN_TOP}" "${POINTS}" \
    "$(git describe --always --dirty 2>/dev/null || echo '?')" > "${TSV}" || die "table.py failed"
column -t -s$'\t' < <(grep -v '^#' "${TSV}" | cut -f1-11)
good "table    ${TSV#"${REPO_DIR}/"}"
