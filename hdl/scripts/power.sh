#!/usr/bin/env bash
#
# Post-layout power, from SIMULATED activity rather than from a default.
#
#   hdl/scripts/power.sh                      # the default design
#   hdl/scripts/power.sh --design fir         # a sibling design
#   hdl/scripts/power.sh --variant clk8000ps  # measure an exploration's layout
#   hdl/scripts/power.sh --streams 200        # longer trace (default 40)
#   hdl/scripts/power.sh --seed 7             # a different draw of the same vocabulary
#   hdl/scripts/power.sh --default-activity   # skip the VCD; report the tool's guess
#   hdl/scripts/power.sh --dry-run            # print what it would run
#
# Outputs, under <build>/power/:
#   power.txt      the numbers, key<TAB>value, the shape pnr.txt and area.txt use
#   activity.vcd   the trace the numbers were annotated from
#   power.tcl      the exact OpenROAD script, so a figure is reproducible by hand
#   openroad.log   its full output
#   sim/           the traced gate-level harness
#
# ── WHY A SIMULATION AND NOT A `report_power` ─────────────────────────────
# OpenROAD already reports power at the end of P&R and that number is in
# 6_finish.rpt. It rests on the tool's DEFAULT switching assumption -- a flat
# toggle rate applied to every net, which is a guess about this design that
# nobody made and nobody checked. On fir it reads 5.29 mW where the annotated
# answer is 3.81 mW, so the default is not a conservative bound either: it is
# simply a different number, and which way it errs depends on the design.
#
# So this stage drives the ROUTED netlist through the design's own stimulus,
# records a VCD, and annotates it with `read_vcd` before `report_power`. The
# stimulus is not a new one invented for power: it is the same vocabulary, the
# same PRNG and the same per-stream trace the design's oracle checks the netlist
# against (fir: VER-STIM-001 and VER-BULK-001). The power figure and the
# conformance verdict therefore describe one run of one design.
#
# ── THE TIME BASE, WHICH IS THE TRAP ──────────────────────────────────────
# A VCD carries no notion of the SDC's clock: the power tool infers the period
# from the trace's own edges. A driver that dumps one tick per half cycle writes
# a 2-tick period, and every toggle RATE is then computed against that -- on fir
# at 10 ps/tick against a 500 ps clock, OpenSTA warned `vcd period 20.000
# differs from SDC clock period 500.000` and reported 60.6 mW, sixteen times the
# annotated answer. It is a warning and not an error, so the wrong number is
# perfectly presentable.
#
# This script therefore reads the period out of the design's own SDC, hands it
# to the driver, and TREATS STA-1452 AS A FAILURE. A power figure whose time
# base disagrees with the clock is not a worse measurement, it is a different
# design's measurement.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not signoff power. No IR drop, no electromigration, one corner (the liberty
# the design built at), and the activity is of one stimulus rather than of a
# workload anybody promised. It is a measured number where there was an
# assumed one, which is the whole of the claim.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
cd "${REPO_DIR}"

[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env

DESIGN="${DESIGN:-fir}"
VARIANT="base"
STREAMS="${POWER_STREAMS:-40}"
SEED="${POWER_SEED:-12345}"
DEFAULT_ACTIVITY=0
DRY=0
CORNER="${POWER_CORNER:-TT}"

step() { printf '\033[36m[power]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[power]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[power] warn:\033[0m %s\n' "$*" >&2; }
bad()  { printf '\033[31m[power]\033[0m %s\n' "$*" >&2; }
die()  { bad "$*"; exit 2; }

while [ $# -gt 0 ]; do
    case "$1" in
        --design)  DESIGN="$2"; shift 2 ;;
        --variant) VARIANT="$2"; shift 2 ;;
        --streams) STREAMS="$2"; shift 2 ;;
        --seed)    SEED="$2"; shift 2 ;;
        --corner)  CORNER="$2"; shift 2 ;;
        --default-activity) DEFAULT_ACTIVITY=1; shift ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

eval "$(python3 scripts/design.py env "${DESIGN}")" \
    || die "no manifest for ${DESIGN} — see scripts/design.py list"

BUILD="${REPO_DIR}/${DESIGN_BUILD}"
TOP="${DESIGN_TOP}"
OUT="${BUILD}/power"
RES="${BUILD}/pnr/results/asap7/${TOP}/${VARIANT}"
GATE_V="${RES}/6_final.v"
ODB="${RES}/6_final.odb"
SDC="${REPO_DIR}/${DESIGN_DIR}/pnr/constraint.sdc"
VT="${DESIGN_VT:-RVT}"

OPENROAD="${OPENROAD_EXE:-openroad}"
command -v "${OPENROAD}" >/dev/null 2>&1 || [ -x "${OPENROAD}" ] \
    || die "no openroad — power is measured on the routed database, and nothing else reads it"

# ── 42 is "this repository owes this design the stage and has not written it" ──
# The driver is per design for the same reason signoff's glsim leg is: activity
# needs stimulus, and stimulus is the design's own. A design with no driver gets
# MISSING rather than a number from a default, which would be the guess this
# stage exists to replace.
case "${DESIGN}" in
    fir) ;;
    *)   bad "no activity driver for ${DESIGN} — power needs this design's own stimulus"
         bad "  fir drives VER-STIM-001's vocabulary through designs/fir/tests/sim/fir6_sim.cpp"
         bad "  write the equivalent for ${DESIGN}, or leave the row unserved in its design.yaml"
         exit 42 ;;
esac

[ -f "${GATE_V}" ] || die "no ${GATE_V#"${REPO_DIR}/"} — run hdl/scripts/pnr.sh --design ${DESIGN} first"
[ -f "${ODB}" ]    || die "no ${ODB#"${REPO_DIR}/"} — the routed database is what carries the parasitics"
[ -f "${SDC}" ]    || die "no ${SDC#"${REPO_DIR}/"} — the clock period is read from it"

PERIOD_PS=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9]+).*/\1/p' "${SDC}" | head -1)
[ -n "${PERIOD_PS}" ] || die "no \`set clk_period\` in ${SDC#"${REPO_DIR}/"} — the VCD has no time base without it"

mkdir -p "${OUT}"

step "design   ${DESIGN} · top ${TOP} · variant ${VARIANT}"
step "netlist  ${GATE_V#"${REPO_DIR}/"}"
step "clock    ${PERIOD_PS} ps, from ${SDC#"${REPO_DIR}/"}"
step "library  ASAP7 ${CORNER}/${VT}"

# ── The liberty, decompressed ─────────────────────────────────────────────
# OpenSTA does not read .lib.gz. synth.sh decompresses the same set into
# <build>/asap7-lib, and this deliberately does its own rather than depending on
# it: `power` needs `pnr`, not `synth`, and a stage that silently needs an
# earlier one's side effect is a stage that breaks when someone runs --from.
LIB_SRC="${REPO_DIR}/toolchains/openroad/flow/platforms/asap7/lib/NLDM"
LIB_DIR="${OUT}/lib"
mkdir -p "${LIB_DIR}"
lib_names=(
    "asap7sc7p5t_AO_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_INVBUF_${VT}_${CORNER}_nldm_220122"
    "asap7sc7p5t_OA_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_SIMPLE_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_SEQ_${VT}_${CORNER}_nldm_220123"
)
LIBS=()
for n in "${lib_names[@]}"; do
    dest="${LIB_DIR}/${n}.lib"
    if [ ! -f "${dest}" ]; then
        if   [ -f "${LIB_SRC}/${n}.lib" ];    then cp "${LIB_SRC}/${n}.lib" "${dest}"
        elif [ -f "${LIB_SRC}/${n}.lib.gz" ]; then gunzip -c "${LIB_SRC}/${n}.lib.gz" > "${dest}"
        else die "no liberty for ${n} under ${LIB_SRC#"${REPO_DIR}/"} — is ${CORNER}/${VT} a corner this platform ships?"
        fi
    fi
    LIBS+=("${dest}")
done

VCD="${OUT}/activity.vcd"
TCL="${OUT}/power.tcl"
LOG="${OUT}/openroad.log"

if [ "${DRY}" = 1 ]; then
    step "--dry-run:"
    printf '\033[35m  $\033[0m %s\n' "<traced harness> activity ${SEED} ${STREAMS} 1 12 ${VCD#"${REPO_DIR}/"} ${PERIOD_PS}"
    printf '\033[35m  $\033[0m %s\n' "${OPENROAD} -no_init -exit ${TCL#"${REPO_DIR}/"}"
    exit 0
fi

# ── 1. the trace ──────────────────────────────────────────────────────────
ACT_LINE=""
if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
    . "${HERE}/asap7-cells.sh"
    asap7_cell_models "${REPO_DIR}" "${OUT}/cells-${VT}" "${VT}" \
        || die "could not assemble the ASAP7 cell models for vt: ${VT}"

    step "1/2 building the traced gate-level harness"
    # --timescale 1ps/1ps so the driver's tick IS a picosecond and the period it
    # writes is the period the SDC states. See THE TIME BASE above.
    EXE=$(FIR6_VERILOG="${GATE_V}" \
          FIR6_EXTRA_V="${ASAP7_CELL_V[*]}" \
          FIR6_SIM_DIR="${OUT}/sim" \
          FIR6_VERILATOR_ARGS="--trace --timescale 1ps/1ps --x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING" \
          PYTHONPATH="${REPO_DIR}/${DESIGN_TESTS}" \
          "${PYTHON:-python3}" -c 'import fir6_sim; print(fir6_sim.build_harness())' 2>&1 | tail -1)
    [ -x "${EXE}" ] || die "could not build the traced harness: ${EXE}"

    step "    driving ${STREAMS} streams, seed ${SEED} — the same vocabulary the oracle checks"
    ACT_LINE=$("${EXE}" activity "${SEED}" "${STREAMS}" 1 12 "${VCD}" "${PERIOD_PS}") \
        || die "the activity run failed: ${ACT_LINE}"
    step "    ${ACT_LINE}"
    [ -s "${VCD}" ] || die "no VCD was written"
else
    warn "--default-activity: reporting the tool's own toggle assumption, not a measurement"
fi

# ── 2. the annotation and the report ──────────────────────────────────────
{
    printf '# GENERATED by hdl/scripts/power.sh. Do not edit; do not commit.\n'
    printf '# %s, variant %s, %s/%s, clock %s ps.\n' "${DESIGN}" "${VARIANT}" "${CORNER}" "${VT}" "${PERIOD_PS}"
    for l in "${LIBS[@]}"; do printf 'read_liberty %s\n' "${l}"; done
    printf 'read_db %s\n' "${ODB}"
    printf 'read_sdc %s\n' "${SDC}"
    if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
        # -scope names the VCD hierarchy the netlist's instances live under.
        # Verilator writes TOP/<top>, and an unmatched scope annotates nothing
        # while still exiting 0 — the count printed below is what catches that.
        printf 'read_vcd -scope TOP/%s %s\n' "${TOP}" "${VCD}"
    fi
    printf 'report_power\n'
} > "${TCL}"

step "2/2 ${OPENROAD} -no_init -exit $(basename "${TCL}")"
"${OPENROAD}" -no_init -exit "${TCL}" > "${LOG}" 2>&1
rc=$?
[ "${rc}" = 0 ] || { bad "openroad exited ${rc} — see ${LOG#"${REPO_DIR}/"}"; tail -15 "${LOG}" >&2; exit 1; }

# ── The gate: a time base that disagrees with the clock is a wrong number ──
if grep -q "STA-1452" "${LOG}"; then
    bad "the VCD's clock period disagrees with the SDC's:"
    grep -m 1 "STA-1452" "${LOG}" >&2
    bad "  every toggle rate is scaled by the ratio, so the power below is not this design's."
    bad "  the driver is told ${PERIOD_PS} ps — check --timescale and the driver's tick."
    exit 1
fi

ANNOTATED=$(sed -nE 's/^Annotated ([0-9]+) pin activities.*/\1/p' "${LOG}" | tail -1)
if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
    [ -n "${ANNOTATED}" ] && [ "${ANNOTATED}" -gt 0 ] 2>/dev/null || {
        bad "no pin activity was annotated — the VCD scope did not match the netlist"
        bad "  read_vcd -scope TOP/${TOP} found nothing; the report would be the default guess"
        exit 1
    }
fi

# ── power.txt ─────────────────────────────────────────────────────────────
# The `Total` row of report_power, plus the three groups, in the key<TAB>value
# shape pnr.txt and synth/area.txt already use so one reader serves all three.
read -r t_int t_sw t_leak t_total <<<"$(awk '/^Total /{print $2, $3, $4, $5}' "${LOG}" | tail -1)"
[ -n "${t_total:-}" ] || { bad "report_power printed no Total row — see ${LOG#"${REPO_DIR}/"}"; exit 1; }

group_row() { awk -v g="$1" '$1==g {print $2"\t"$3"\t"$4"\t"$5}' "${LOG}" | tail -1; }

{
    printf '# %s post-layout power by hdl/scripts/power.sh, through OpenROAD.\n' "${TOP}"
    printf '# ANNOTATED FROM A SIMULATION, not from the tool default: the routed netlist\n'
    printf '# was driven through this design own stimulus vocabulary, and the VCD read\n'
    printf '# back with read_vcd before report_power. The default-activity number is a\n'
    printf '# different figure of the same name, not a bound on this one.\n'
    printf '# NOT signoff power -- one corner, no IR drop, no electromigration, and the\n'
    printf '# activity is of this stimulus rather than of a workload anybody promised.\n'
    printf '# provenance: %s + the routed database at %s\n' \
        "$(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')" \
        "$(date -r "${ODB}" '+%Y-%m-%dT%H:%M:%S' 2>/dev/null || echo '?')"
    printf '#\n'
    printf 'design\t%s\n' "${DESIGN}"
    printf 'top\t%s\n' "${TOP}"
    printf 'variant\t%s\n' "${VARIANT}"
    printf 'corner\t%s\n' "${CORNER}"
    printf 'vt\t%s\n' "${VT}"
    printf 'clock_period_ps\t%s\n' "${PERIOD_PS}"
    if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
        printf 'activity\tsimulated\n'
        printf 'activity_vcd\t%s\n' "${VCD#"${REPO_DIR}/"}"
        printf 'activity_pins\t%s\n' "${ANNOTATED}"
        printf 'activity_seed\t%s\n' "${SEED}"
        for kv in ${ACT_LINE}; do
            case "${kv}" in
                streams=*) printf 'activity_streams\t%s\n' "${kv#*=}" ;;
                cycles=*)  printf 'activity_cycles\t%s\n'  "${kv#*=}" ;;
                samples=*) printf 'activity_samples\t%s\n' "${kv#*=}" ;;
            esac
        done
    else
        printf 'activity\tdefault\n'
    fi
    printf '#\n'
    printf 'internal_w\t%s\n'  "${t_int}"
    printf 'switching_w\t%s\n' "${t_sw}"
    printf 'leakage_w\t%s\n'   "${t_leak}"
    printf 'total_w\t%s\n'     "${t_total}"
    printf '#\n'
    for g in Sequential Combinational Clock Macro Pad; do
        row=$(group_row "${g}")
        [ -n "${row}" ] && printf 'group_%s\t%s\n' "$(printf '%s' "${g}" | tr 'A-Z' 'a-z')" "${row}"
    done
    printf '#\n'
    printf 'report\t%s\n' "${LOG#"${REPO_DIR}/"}"
    printf 'script\t%s\n' "${TCL#"${REPO_DIR}/"}"
} > "${OUT}/power.txt"

good "power    ${t_total} W total — ${t_int} internal, ${t_sw} switching, ${t_leak} leakage"
if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
    step "         annotated from ${ANNOTATED} pin activities over ${VCD#"${REPO_DIR}/"}"
fi
step "numbers  ${OUT#"${REPO_DIR}/"}/power.txt"
exit 0
