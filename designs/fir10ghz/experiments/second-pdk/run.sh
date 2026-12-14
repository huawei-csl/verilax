#!/usr/bin/env bash
#
# Does D-0025's gain, no full-adder cells, hold on a second PDK (TODO #181)?
#
#   scripts/experiment.py run fir10ghz/second-pdk                              # every platform (Firn if cloned), both arms, seeds 1-4
#   scripts/experiment.py run fir10ghz/second-pdk -- --platforms nangate45     # one platform
#   scripts/experiment.py run fir10ghz/second-pdk -- --ng45-ps 1100 --seeds 1  # a probe at another period
#   scripts/experiment.py run fir10ghz/second-pdk -- --jobs 4 --cores 8 --reuse
#   scripts/experiment.py run fir10ghz/second-pdk -- --platforms firn7p5t --firn-ps 130 --seeds 1   # Firn (TODO #184)
#
# ── THE PAIR ──────────────────────────────────────────────────────────────
# ITERATIONS.md I8g / D-0025: ORFS's synthesis runs yosys's extract_fa and maps
# every 3:2 compressor onto the platform's full-adder cell when ADDER_MAP_FILE is
# set, which every platform here does by default. On ASAP7 that cell, FAx1, is
# weak, and leaving ADDER_MAP_FILE empty moved the accumulator pair from -1.81 to
# +16.52 ps at 166.7 ps for ~45 um^2. The reason given is one ASAP7 cell, so the
# gain is a candidate not to transfer. Two arms, the same RTL:
#
#   fa     ADDER_MAP_FILE = the platform's own cells_adders map   (the "before")
#   nofa   ADDER_MAP_FILE empty                                     (the "after", D-0025)
#
# on three platforms:
#
#   asap7      the design's own config.mk and SDC, untouched but for the arm —
#              the gain re-measured on today's RTL, the reference for the sign
#   nangate45  nangate45.mk beside this file, and the SDC converted to ns with
#              every time in it scaled by one factor (--ng45-ps / 113): the
#              period, the I/O clock's source latencies, the ideal clock latency,
#              and D-0025's 10 ps repair margin. The 20 % I/O share is a ratio and
#              stays.
#   firn7p5t   Firn, our own PDK (TODO #184): firn7p5t.mk beside this file, the
#              SDC converted the same way with --firn-ps. Firn is not public, so
#              it is read from a host-local clone, $FIRN_ROOT (hdl/scripts/local.env);
#              without one the default run leaves the platform out and says so.
#
# ── THE NOISE FLOOR ───────────────────────────────────────────────────────
# Each (platform, arm) is routed once per seed on the same logic with every
# non-port name permuted — exactly pnr.sh --scramble-seed's yosys line (TODO
# #170) — so the spread within an arm is that platform's own noise, measured on
# the run that is compared, not borrowed from noise.yaml.
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# `<platform>-<arm>-s<seed>`, an ORFS FLOW_VARIANT inside <out>/<platform>/pnr,
# so NOTHING here writes <build>/pnr. collect.py reads each point's 6_report.json
# and final netlist into points.tsv and judges the pair per platform into
# summary.tsv.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a stage and never a headline figure: CON-TECH-001 pins ASAP7. No lec and no
# conform-pnr on the nangate45 or firn7p5t layouts (no Verilator models of their cells);
# both arms are ORFS's own synthesis of one RTL, which the design's lec already
# checks on ASAP7 in the `nofa` arm.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. hdl/scripts/toolchains.sh                  # own submodules, else the main checkout's (a worktree has none)

step() { printf '\033[36m[2pdk]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[2pdk]\033[0m %s\n' "$*"; }
bad()  { printf '\033[31m[2pdk]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[2pdk]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="${REPO_DIR}/designs/fir10ghz/experiments/second-pdk"
PY="${PYTHON:-python3}"
PLATFORMS="asap7,nangate45,firn7p5t"
PLATFORMS_GIVEN=0
ARMS="fa,nofa"
SEEDS="1,2,3,4"
NG45_PS=""                                   # nangate45's target in ps; the default is below
FIRN_PS=""                                   # firn7p5t's, likewise
JOBS=4
CORES=8
REUSE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --platforms) PLATFORMS="$2"; PLATFORMS_GIVEN=1; shift 2 ;;
        --arms)      ARMS="$2"; shift 2 ;;
        --seeds)     SEEDS="$2"; shift 2 ;;
        --ng45-ps)   NG45_PS="$2"; shift 2 ;;
        --firn-ps)   FIRN_PS="$2"; shift 2 ;;
        --jobs)      JOBS="$2"; shift 2 ;;
        --cores)     CORES="$2"; shift 2 ;;
        --reuse)     REUSE=1; shift ;;
        -h|--help)   awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)           die "unknown option: $1" ;;
    esac
done

if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$("${PY}" scripts/design.py env fir10ghz)" || die "no manifest for fir10ghz"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/second-pdk"
fi
: "${DESIGN_BUILD:?the design's build root — export it or let scripts/experiment.py do it}"
: "${DESIGN_TOP:?the design's top module}"
: "${OPENROAD_EXE:?OPENROAD_EXE is unset — hdl/scripts/local.env}"
: "${YOSYS_EXE:?YOSYS_EXE is unset — hdl/scripts/local.env}"

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
RTL="${BUILD}/${DESIGN_TOP}.v"
ORFS="${ORFS_DIR}"
SDC="${REPO_DIR}/designs/fir10ghz/pnr/constraint.sdc"
mkdir -p "${OUT}/netlists"

[ -f "${RTL}" ] || die "no ${RTL#"${REPO_DIR}/"} — run: scripts/flow.sh --design fir10ghz --to rtl"
[ -d "${ORFS}/platforms" ] || die "no ORFS platforms under ${ORFS}"

# The design's own period, read from its SDC: the scale factor's denominator.
ASAP7_PS=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${SDC}")
[ -n "${ASAP7_PS}" ] || die "no clk_period in ${SDC#"${REPO_DIR}/"}"
# nangate45's default target: its own wall for the `nofa` arm, found by a probe
# (README, "The nangate45 period") — the platform-for-platform equivalent of
# the 113 ps the ASAP7 SDC sits at.
NG45_PS="${NG45_PS:-275}"
case "${NG45_PS}" in ''|*[!0-9]*) die "--ng45-ps takes whole picoseconds, got '${NG45_PS}'" ;; esac
# firn7p5t's default target: its own `nofa` wall, found the same way (README).
FIRN_PS="${FIRN_PS:-135}"
case "${FIRN_PS}" in ''|*[!0-9]*) die "--firn-ps takes whole picoseconds, got '${FIRN_PS}'" ;; esac

# ── Firn: a host-local clone, never part of this repository ──────────────
# The platform is read in place through ORFS's PLATFORM_HOME: a directory under
# <out> holding one link, firn7p5t -> $FIRN_ROOT/stage5/platform/firn7p5t. The
# clone's commit is recorded beside the results, since nothing here pins it.
FIRN_PLAT=""
FIRN_COMMIT=""
case ",${PLATFORMS}," in *,firn7p5t,*)
    if [ -n "${FIRN_ROOT:-}" ] && [ -d "${FIRN_ROOT}/stage5/platform/firn7p5t" ]; then
        FIRN_PLAT="${FIRN_ROOT}/stage5/platform/firn7p5t"
        FIRN_COMMIT=$(git -C "${FIRN_ROOT}" describe --always --dirty 2>/dev/null || echo '?')
    elif [ "${PLATFORMS_GIVEN}" = 1 ]; then
        die "firn7p5t: no Firn clone — set FIRN_ROOT in hdl/scripts/local.env (Firn is not public; see the README)"
    else
        bad "firn7p5t: unavailable (FIRN_ROOT is unset or holds no stage5/platform/firn7p5t) — left out"
        PLATFORMS=$(printf '%s' ",${PLATFORMS}," | sed 's/,firn7p5t,/,/; s/^,//; s/,$//')
    fi ;;
esac

# ── the netlists: one permutation per seed, shared by every platform and arm ──
for k in ${SEEDS//,/ }; do
    case "${k}" in ''|*[!0-9]*|0) die "a seed is a positive integer, got '${k}'" ;; esac
    nl="${OUT}/netlists/${DESIGN_TOP}-s${k}.v"
    if [ "${REUSE}" = 1 ] && [ -f "${nl}" ]; then continue; fi
    "${YOSYS_EXE}" -q -l "${OUT}/netlists/${DESIGN_TOP}-s${k}.log" -p \
        "read_verilog -sv ${RTL}; hierarchy -top ${DESIGN_TOP} -check; proc; \
rename -scramble-name -seed ${k} w:* c:* a:port_id %d; sort; \
write_verilog -noattr ${nl}" >/dev/null 2>&1 || die "seed ${k}: the permuted netlist could not be written"
done

# ── the per-platform constraints ──────────────────────────────────────────
# nangate45's and Firn's liberty are in ns: every time in the SDC is scaled by
# <target>/ASAP7 and divided by 1000. Only the lines that carry a time are touched.
ns_sdc() {
    local ps=$1 f
    f=$("${PY}" -c "print(${ps}/${ASAP7_PS})")
    awk -v f="${f}" -v p="${ps}" '
        function ns(x) { return sprintf("%.4f", x * f / 1000) }
        /^set[ \t]+clk_period[ \t]/    { print "set clk_period      " sprintf("%.4f", p / 1000); next }
        /^set[ \t]+io_lat_early[ \t]/  { print "set io_lat_early     " ns($3); next }
        /^set[ \t]+io_lat_late[ \t]/   { print "set io_lat_late      " ns($3); next }
        /^set_clock_latency[ \t]+[0-9.]+[ \t]/ { $2 = ns($2); print; next }
        { print }' "${SDC}"
}
SDC_ASAP7="${SDC}"
SDC_NG45="${OUT}/nangate45-${NG45_PS}ps.sdc"
ns_sdc "${NG45_PS}" > "${SDC_NG45}"
NG45_MARGIN=$("${PY}" -c "print(round(10 * ${NG45_PS} / ${ASAP7_PS} / 1000, 4))")
SDC_FIRN="${OUT}/firn7p5t-${FIRN_PS}ps.sdc"
FIRN_MARGIN=$("${PY}" -c "print(round(10 * ${FIRN_PS} / ${ASAP7_PS} / 1000, 4))")
if [ -n "${FIRN_PLAT}" ]; then
    ns_sdc "${FIRN_PS}" > "${SDC_FIRN}"
    mkdir -p "${OUT}/firn7p5t/platforms"
    ln -sfn "${FIRN_PLAT}" "${OUT}/firn7p5t/platforms/firn7p5t"
    printf '%s\n' "${FIRN_COMMIT}" > "${OUT}/firn7p5t/firn-commit"
fi

# ── one point ─────────────────────────────────────────────────────────────
run_point() {
    local plat=$1 arm=$2 k=$3 v work log cfg sdc adders tag
    v="${plat}-${arm}-s${k}"
    [ "${plat}" = nangate45 ] && v="${v}-${NG45_PS}ps"
    [ "${plat}" = firn7p5t ] && v="${v}-${FIRN_PS}ps"
    work="${OUT}/${plat}/pnr"; log="${OUT}/${plat}/${v}.log"
    mkdir -p "${work}"
    if [ "${REUSE}" = 1 ] && [ -f "${work}/logs/${plat}/${DESIGN_TOP}/${v}/6_report.json" ]; then
        step "${v}: reused"; return 0
    fi
    rm -rf "${work}"/{logs,reports,results,objects}/"${plat}"/"${DESIGN_TOP}"/"${v}"
    local extra=()
    case "${plat}" in
        asap7)
            cfg="${REPO_DIR}/designs/fir10ghz/pnr/config.mk"; sdc="${SDC_ASAP7}"
            tag=$(sed -nE 's/^export[[:space:]]+ASAP7_USE_VT[[:space:]]*=[[:space:]]*([A-Z]+)VT.*/\1/p' "${cfg}")
            adders="${ORFS}/platforms/asap7/yoSys/cells_adders_${tag}.v" ;;
        nangate45)
            cfg="${HERE}/nangate45.mk"; sdc="${SDC_NG45}"
            adders="${ORFS}/platforms/nangate45/cells_adders.v"
            extra+=(SETUP_SLACK_MARGIN="${NG45_MARGIN}") ;;
        firn7p5t)
            cfg="${HERE}/firn7p5t.mk"; sdc="${SDC_FIRN}"
            tag=$(sed -nE 's/^export[[:space:]]+VT_LIST[[:space:]]*=[[:space:]]*([A-Z]+)VT.*/\1/p' "${cfg}")
            adders="${FIRN_PLAT}/yoSys/cells_adders_${tag}.v"
            extra+=(SETUP_SLACK_MARGIN="${FIRN_MARGIN}" PLATFORM_HOME="${OUT}/firn7p5t/platforms") ;;
        *) bad "${v}: unknown platform"; return 0 ;;
    esac
    [ -f "${adders}" ] || { bad "${v}: no adder map ${adders}"; return 0; }
    [ "${arm}" = nofa ] && adders=""
    make -C "${ORFS}" DESIGN_CONFIG="${cfg}" WORK_HOME="${work}" NUM_CORES="${CORES}" -j 1 \
        OPENROAD_EXE="${OPENROAD_EXE}" YOSYS_EXE="${YOSYS_EXE}" \
        ${OPENSTA_EXE:+OPENSTA_EXE="${OPENSTA_EXE}"} ${KLAYOUT_CMD:+KLAYOUT_CMD="${KLAYOUT_CMD}"} \
        VERILOG_FILES="${OUT}/netlists/${DESIGN_TOP}-s${k}.v" SDC_FILE="${sdc}" \
        ADDER_MAP_FILE="${adders}" "${extra[@]}" FLOW_VARIANT="${v}" \
        finish > "${log}" 2>&1
    local rc=$?
    if [ "${rc}" = 0 ]; then good "${v}: routed"
    else bad "${v}: ORFS exit ${rc}, ${log#"${REPO_DIR}/"}"; fi
}

POINTS=()
for p in ${PLATFORMS//,/ }; do for a in ${ARMS//,/ }; do for k in ${SEEDS//,/ }; do
    case "${a}" in fa|nofa) ;; *) die "an arm is fa or nofa, got '${a}'" ;; esac
    POINTS+=("${p} ${a} ${k}")
done; done; done

step "rtl      ${RTL#"${REPO_DIR}/"} (not regenerated)"
case ",${PLATFORMS}," in *,asap7,*) step "asap7    ${ASAP7_PS} ps, the design's own SDC and config.mk" ;; esac
case ",${PLATFORMS}," in *,nangate45,*) step "ng45     ${NG45_PS} ps (x$("${PY}" -c "print(round(${NG45_PS}/${ASAP7_PS},3))")), margin ${NG45_MARGIN} ns, ${SDC_NG45#"${REPO_DIR}/"}" ;; esac
[ -n "${FIRN_PLAT}" ] && step "firn     ${FIRN_PS} ps (x$("${PY}" -c "print(round(${FIRN_PS}/${ASAP7_PS},3))")), margin ${FIRN_MARGIN} ns, Firn ${FIRN_COMMIT} at \$FIRN_ROOT"
step "points   ${#POINTS[@]} layout(s), ${JOBS} at a time, ${CORES} threads each"
step "out      ${OUT#"${REPO_DIR}/"}"
running=0
for pt in "${POINTS[@]}"; do
    # shellcheck disable=SC2086
    run_point ${pt} &
    running=$((running + 1))
    if [ "${running}" -ge "${JOBS}" ]; then wait -n; running=$((running - 1)); fi
done
wait

# ── the table ─────────────────────────────────────────────────────────────
"${PY}" "${HERE}/collect.py" "${OUT}" "${DESIGN_TOP}" \
    --asap7-ps "${ASAP7_PS}" --ng45-ps "${NG45_PS}" --firn-ps "${FIRN_PS}" \
    ${FIRN_COMMIT:+--firn-commit "${FIRN_COMMIT}"} \
    --commit "$(git describe --always --dirty 2>/dev/null || echo '?')" || die "collect.py failed"
good "tables   ${OUT#"${REPO_DIR}/"}/points.tsv, summary.tsv"
