#!/usr/bin/env bash
#
# fir6_top's period wall, attacked three ways: ORFS synthesis options on the
# emitted RTL, and two hand-restructured RTLs that move where carries propagate.
#
#   scripts/experiment.py run fir10ghz/arith-routes
#   scripts/experiment.py run fir10ghz/arith-routes -- --points fused@600,cs@400
#   scripts/experiment.py run fir10ghz/arith-routes -- --jobs 3 --reuse
#   scripts/experiment.py run fir10ghz/arith-routes -- --skip-sim       # trust the last check
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# `<name>@<target ps>`. The name picks the RTL and any ORFS variables:
#
#   base    <build>/fir6_top.v, as the `rtl` stage emitted it, ORFS defaults
#   wrap    base RTL, SYNTH_WRAPPED_OPERATORS=1  (Booth $macc, Han-Carlson $alu;
#           ORFS insists on OPENROAD_HIERARCHICAL=1 alongside, so it is set)
#   swap    base RTL, SWAP_ARITH_OPERATORS=1     (the same, plus repair_timing may
#           swap operator architectures during repair)
#   noadd   base RTL, ADDER_MAP_FILE=            (no extract_fa -> FAx1 mapping;
#           abc builds the adders instead)
#   fused   gen.py fused — one 3:2 tree and one adder per cell
#   cs      gen.py cs    — carry-save accumulators, one adder in the block
#
# Each RTL gets its own ORFS work tree, <out>/<rtl>/pnr, and each point its own
# FLOW_VARIANT inside it, so NOTHING here writes <build>/pnr: the design's own
# layout, its pnr.txt and the clock sweep's variants are never opened. The SDC is
# the design's constraint.sdc with `clk_period` swapped, which keeps the 20 % I/O
# delays proportional exactly as `pnr.sh --clock-ns` does. Same config.mk, same
# corner (TT setup, FF hold), same utilisation.
#
# The achieved period is `target - worst setup slack`, the clock sweep's
# arithmetic, so a point that misses is still on the table at the period it can
# actually be clocked.
#
# ── WHY THE PROBES ARE SIMULATED FIRST ────────────────────────────────────
# A faster wrong answer is not a result. Before any probe is placed, tb.v runs it
# against the emitted RTL cycle by cycle with iverilog and a mismatch stops the
# run. The first version of gen.py failed this — Verilog widened a 1-bit operand
# before inverting it — and the bench caught every cycle of it.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not an implementation. The probes are hand Verilog written beside the design,
# not a change to mac_cell.py, and both would move clauses (see README.md). No
# power: the question was the period, and these layouts are one run each.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh                  # own submodules, else the main checkout's (a worktree has none)

step() { printf '\033[36m[arith]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[arith]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[arith]\033[0m %s\n' "$*" >&2; exit 1; }

POINTS="base@450,wrap@450,swap@450,noadd@450,fused@600,fused@450,fused@400,cs@600,cs@450,cs@400,cs@350,cs@320"
JOBS=5
CORES=8
REUSE=0
SIM=1
CYCLES=60000

while [ $# -gt 0 ]; do
    case "$1" in
        --points)   POINTS="$2"; shift 2 ;;
        --jobs)     JOBS="$2"; shift 2 ;;
        --cores)    CORES="$2"; shift 2 ;;
        --reuse)    REUSE=1; shift ;;
        --skip-sim) SIM=0; shift ;;
        --cycles)   CYCLES="$2"; shift 2 ;;
        -h|--help)  awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)          die "unknown option: $1" ;;
    esac
done

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$(python3 scripts/design.py env fir10ghz)" || die "no manifest for fir10ghz"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/arith-routes"
    EXPERIMENT_DIR="${REPO_DIR}/designs/fir10ghz/experiments/arith-routes"
fi
: "${DESIGN_BUILD:?the design's build root — export it or let scripts/experiment.py do it}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

HERE="${REPO_DIR}/designs/fir10ghz/experiments/arith-routes"
OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
RTL="${BUILD}/${DESIGN_TOP}.v"
ORFS="${ORFS_DIR}"
CONFIG="${REPO_DIR}/designs/fir10ghz/pnr/config.mk"
SDC="${REPO_DIR}/designs/fir10ghz/pnr/constraint.sdc"
INC="${PYCIRCUIT_ROOT}/include/verilog"   # pyCircuit 6 primitives (pyc4's runtime/verilog is retired)
PY="${PYTHON:-python3}"
TSV="${OUT}/routes.tsv"
mkdir -p "${OUT}"

[ -f "${RTL}" ] || die "no ${RTL#"${REPO_DIR}/"} — this experiment compares against the emitted
  RTL and does not emit one. Run:
    scripts/flow.sh --design fir10ghz --to rtl"
[ -d "${ORFS}" ] || die "no ORFS at ${ORFS#"${REPO_DIR}/"}"

# ── the RTLs ──────────────────────────────────────────────────────────────
rtl_of() { case "$1" in base|wrap|swap|noadd) echo base ;; fused|cs) echo "$1" ;; *) return 1 ;; esac; }
knobs_of() {
    case "$1" in
        wrap)  echo "SYNTH_WRAPPED_OPERATORS=1 OPENROAD_HIERARCHICAL=1" ;;
        swap)  echo "SWAP_ARITH_OPERATORS=1 OPENROAD_HIERARCHICAL=1" ;;
        noadd) echo "ADDER_MAP_FILE=" ;;
        *)     echo "" ;;
    esac
}

IFS=',' read -r -a LIST <<< "${POINTS}"
declare -A NEED=()
for pt in "${LIST[@]}"; do
    name=${pt%@*}; ps=${pt#*@}
    case "${ps}" in ''|*[!0-9]*) die "a point is <name>@<whole ps>, got '${pt}'" ;; esac
    r=$(rtl_of "${name}") || die "unknown point name '${name}' (base wrap swap noadd fused cs)"
    NEED[$r]=1
done

for r in "${!NEED[@]}"; do
    mkdir -p "${OUT}/${r}/pnr"
    if [ "${r}" = base ]; then
        cp "${RTL}" "${OUT}/${r}/${DESIGN_TOP}.v"
    else
        "${PY}" "${HERE}/gen.py" "${r}" > "${OUT}/${r}/${DESIGN_TOP}.v" || die "gen.py ${r} failed"
        if [ "${SIM}" = 1 ]; then
            command -v iverilog >/dev/null || die "iverilog is not on PATH (--skip-sim to go without)"
            sed 's/^module fir6_top (/module ref_top (/' "${RTL}" > "${OUT}/${r}/ref.v"
            iverilog -g2012 -DCYCLES="${CYCLES}" -I"${INC}" -o "${OUT}/${r}/sim" \
                "${HERE}/tb.v" "${OUT}/${r}/ref.v" "${OUT}/${r}/${DESIGN_TOP}.v" \
                || die "iverilog could not build the ${r} bench"
            verdict=$(vvp -n "${OUT}/${r}/sim" | tee "${OUT}/${r}/sim.log" | tail -1)
            case "${verdict}" in
                *", 0 mismatches") good "${r}: ${verdict#done: }" ;;
                *) die "${r} disagrees with the emitted RTL — ${verdict}; see ${OUT#"${REPO_DIR}/"}/${r}/sim.log" ;;
            esac
        fi
    fi
done

# ── the points ────────────────────────────────────────────────────────────
run_point() {
    local name=$1 ps=$2 r v work sdc log
    r=$(rtl_of "${name}"); v="${name}${ps}"
    work="${OUT}/${r}/pnr"; sdc="${OUT}/${r}/c${ps}.sdc"; log="${OUT}/${r}/${v}.log"
    if [ "${REUSE}" = 1 ] && [ -f "${work}/logs/asap7/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    rm -rf "${work}"/{logs,reports,results,objects}/asap7/"${DESIGN_TOP}"/"${v}"
    sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\1${ps}/" "${SDC}" > "${sdc}"
    # shellcheck disable=SC2046 # the knobs are NAME=VALUE words on purpose
    make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${work}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} ${KLAYOUT_CMD:+KLAYOUT_CMD="${KLAYOUT_CMD}"} \
        VERILOG_INCLUDE_DIRS="${INC}" SDC_FILE="${sdc}" FLOW_VARIANT="${v}" \
        $(knobs_of "${name}") finish > "${log}" 2>&1
    local rc=$?
    [ "${rc}" = 0 ] && good "${v}: routed" || printf '\033[31m[arith]\033[0m %s: ORFS exit %s, %s\n' "${v}" "${rc}" "${log#"${REPO_DIR}/"}"
}

step "rtl      ${RTL#"${REPO_DIR}/"} (not regenerated)"
step "points   ${POINTS} — ${#LIST[@]} layout(s), ${JOBS} at a time"
step "out      ${OUT#"${REPO_DIR}/"}"
running=0
for pt in "${LIST[@]}"; do
    run_point "${pt%@*}" "${pt#*@}" &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n; running=$((running - 1)); fi
done
wait

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" - "${OUT}" "${DESIGN_TOP}" "${POINTS}" "$(git describe --always --dirty 2>/dev/null || echo '?')" > "${TSV}" <<'PY'
import json, sys
from pathlib import Path
out, top, points, rev = Path(sys.argv[1]), sys.argv[2], sys.argv[3].split(","), sys.argv[4]
rtl = {"base": "base", "wrap": "base", "swap": "base", "noadd": "base", "fused": "fused", "cs": "cs"}
print(f"# fir6_top arithmetic routes by designs/fir10ghz/experiments/arith-routes/run.sh at {rev}")
print("# achieved_ps = target_ps - setup_ws; setup at TT, hold at FF; area is ORFS's instance area")
print("point\trtl\ttarget_ps\tsetup_ws_ps\tachieved_ps\tclosed\tarea_um2\tinstances\thold_ws_ps")
for pt in points:
    name, ps = pt.split("@")
    f = out / rtl[name] / "pnr" / "logs" / "asap7" / top / f"{name}{ps}" / "6_report.json"
    if not f.exists():
        print(f"{pt}\t{rtl[name]}\t{ps}\t\t\t\t\t\t"); continue
    r = json.loads(f.read_text())
    g = lambda k: next((r[x] for x in r if x.endswith(k)), float("nan"))
    ws = g("timing__setup__ws")
    print(f"{pt}\t{rtl[name]}\t{ps}\t{ws:.1f}\t{int(ps) - ws:.0f}\t{'yes' if ws >= 0 else 'no'}\t"
          f"{g('design__instance__area'):.1f}\t{g('design__instance__count'):.0f}\t{g('timing__hold__ws'):.1f}")
PY
column -t -s$'\t' < <(grep -v '^#' "${TSV}")
good "table    ${TSV#"${REPO_DIR}/"}"
