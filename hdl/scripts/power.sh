#!/usr/bin/env bash
#
# Post-layout power, from SIMULATED activity rather than from a default.
#
#   hdl/scripts/power.sh                      # the default design
#   hdl/scripts/power.sh --design fir         # a sibling design
#   hdl/scripts/power.sh --variant clk8000ps  # measure an exploration's layout
#   hdl/scripts/power.sh --period-ps 485      # measure it at the period it ACHIEVED
#   hdl/scripts/power.sh --streams 200        # longer trace (default 40)
#   hdl/scripts/power.sh --seed 7             # a different draw of the same vocabulary
#   hdl/scripts/power.sh --default-activity   # skip the VCD; report the tool's guess
#   hdl/scripts/power.sh --min-coverage 95    # warn below this % of pins annotated
#   hdl/scripts/power.sh --dry-run            # print what it would run
#   hdl/scripts/power.sh --design mempool --workload matmul   # a driver's workload
#   hdl/scripts/power.sh --design aes --variant orfs_clk660ps --driver <py>  # another netlist's driver
#   hdl/scripts/power.sh --design h264 --variant mit_clk2500ps --macros-from <pnr dir>  # its macros' liberty
#
# Outputs, under <build>/power/ for the design's own layout and under
# <build>/power/<variant>/ for an exploration's:
#   power.txt      the numbers, key<TAB>value, the shape pnr.txt and area.txt use,
#                  including the fraction of the netlist's pins the trace seeded
#   activity.vcd   the trace the numbers were annotated from
#   power.tcl      the exact OpenROAD script, so a figure is reproducible by hand
#   instances.json every instance's power, for a design's own driver only
#   openroad.log   its full output
#   sim/           the traced gate-level harness
# The decompressed liberty and the ASAP7 cell models stay shared at
# <build>/power/, being a function of the corner and the threshold flavour and
# of nothing this flag changes.
#
# ── A VARIANT IS A DIFFERENT DESIGN'S CLOCK, AND IT USED NOT TO BE ────────
# `--variant` names a layout `pnr.sh` built against a period that is NOT the
# committed SDC's, which is the whole reason it exists. Until TODO #106 this
# script read the period out of designs/<name>/pnr/constraint.sdc regardless,
# so `--variant clk300ps` annotated a 300 ps layout with a trace and an SDC that
# both said 500 ps -- and STA-1452 stayed silent, because the two agree with
# each other while disagreeing with the thing being measured. It also wrote
# every artifact into <build>/power/, so an exploration replaced the target
# run's power.txt, VCD and log: the clobber `pnr.sh` grew `pnr-<variant>.txt`
# to prevent.
#
# The period now comes from the first of these that answers, and power.txt
# records WHICH, the way area.txt records where its clock came from:
#   1. --period-ps
#   2. <build>/pnr/sdc/constraint-<variant>.sdc, the file `pnr.sh --clock-ns` derived
#   3. the clk<ps>ps tag in the variant's own name
#   4. designs/<name>/pnr/constraint.sdc -- the design's target, and the only
#      answer for `base`
# Whatever that period is, the SDC handed to read_sdc is made to state it: a
# period-swapped copy is derived beside the run when the file on disk says
# something else, exactly as pnr.sh derives one for ORFS.
#
# ── --period-ps IS FOR THE PERIOD A LAYOUT ACHIEVED ───────────────────────
# A layout asked for 500 ps and closing with 15 ps to spare runs at 485 ps, and
# 485 ps is the honest x-coordinate for its power: energy per cycle is what the
# netlist spends, and the frequency it is spent at is the one the layout can
# actually be clocked at. Neither SDC states that number -- it is target minus
# slack, and only the P&R report knows the slack -- so it is an argument.
# The caller owns that arithmetic; this script owns making the VCD, the SDC and
# the report agree about whatever it is told.
#
# ── WHY A SIMULATION AND NOT A `report_power` ─────────────────────────────
# OpenROAD already reports power at the end of P&R and that number is in
# 6_finish.rpt. It rests on the tool's DEFAULT switching assumption -- a flat
# toggle rate applied to every net, which is a guess about this design that
# nobody made and nobody checked. On fir it reads 5.29 mW where the annotated
# answer is 2.42 mW, so the default is not a conservative bound either: it is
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
# to the driver, and TREATS STA-1452 AS A FAILURE. The driver writes half a
# period per tick in whole VCD ticks, so the tick is a picosecond when the
# period is an even number of them and 100 fs otherwise -- fir10ghz's 181.8 ps
# (5.5 GHz, its D-0018) is 1818 ticks of 100 fs and 166.7 ps 16670 of 10 fs; a
# period that is not an even number of 10 fs ticks either is refused rather than
# rounded. A power figure whose time
# base disagrees with the clock is not a worse measurement, it is a different
# design's measurement.
#
# ── THE SECOND TRAP: A TRACE THE TOOL CAN ONLY PARTLY READ ────────────────
# `read_vcd` matches by PIN PATH NAME -- a VCD variable is annotated onto the
# pin `sdc_network_->findPin()` returns for its scoped name, and onto nothing if
# that lookup fails. Verilator does not trace a signal or a scope whose name
# begins with an underscore unless it is told to, and yosys names every cell and
# every internal net it creates `_1234_`. So the trace arrived carrying the 153
# flops, the ports and the ~325 cells P&R had inserted under its OWN names
# (place*, rebuffer*, clkbuf_*, input*, output*) -- and not one of the 2484
# yosys-named cells, every one of them combinational. 1162 of fir's 9556
# leaf pins, 12 %.
#
# It is not silent and it is not a crash: OpenSTA PROPAGATES activity forward
# from whatever it was given, so the unannotated pins get a computed number
# rather than a flat default, and `report_power` prints a plausible figure
# either way. What moves is the SEED SET, and the seed set was mostly the cells
# a particular layout happened to insert -- so the figure moved with the layout
# for a reason that has nothing to do with the design (TODO #108, found by #107).
# Measured across three of fir's nine sweep layouts with the old trace: 706,
# 1162 and 2038 pins seeded, 7.8 % / 12.2 % / 19.5 %, while the UNANNOTATED
# count was 8394 at all three -- identical to the pin, because the hole is the
# yosys-named cells and yosys emits the same 2484 at every period.
#
# `--trace-underscore` is the whole fix: 1477 variables become 19857, 480 scopes
# become 2964, and the annotation goes from 1162/9556 pins to 9556/9556. On
# fir's own layout that is 3.81 mW -> 2.42 mW, most of it combinational
# (2.79 -> 1.40 mW): the propagated estimate for the unseeded 88 % was high.
# `-fno-inline` and `--public-flat-rw` do nothing here, which is what made this
# look like an inlining problem for as long as it did.
#
# The coverage is measured rather than assumed, by `report_activity_annotation`,
# and power.txt carries `activity_pins`, `activity_pins_total` and
# `activity_coverage_pct` so that every figure the flow prints says what
# fraction of it was seeded from the trace. Below POWER_MIN_COVERAGE (default
# 95 %) the run warns and power.txt says so; it is not a failure, because a
# partly seeded number is a qualified measurement and not a wrong one -- unlike
# a wrong time base, which is the trap above.
#
# ── A DESIGN'S OWN DRIVER ─────────────────────────────────────────────────
# A design whose tests carry `power_driver.py` brings its own activity run
# (mempool, TODO #141q and its D-0041): the script is told the netlist, the
# VCD, the period in ticks and the tick, and its last line names the VCD scope
# the netlist sits under and the window it traced (`scope=... cycles=...`).
# `--workload` picks among its stimuli and puts the run under
# <build>/power/<workload>/. Such a run also reads the routed SPEF when ORFS
# wrote one: a tile's wires are a share of its switched capacitance that a
# netlist alone does not carry. fir's harness path is left as it was.
#
# `--driver <script>` hands that contract to a script other than the design's
# own, for a variant whose netlist is not the design's: an experiment that
# routes a REFERENCE implementation through this design's config.mk and SDC
# (designs/aes/experiments/orfs-baseline) has a different top and different
# ports, so the design's driver cannot drive it. Only with --variant: `base` is
# the design's own layout, and its activity is the design's own driver's.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not signoff power. No IR drop, no electromigration, one corner (the liberty
# the design built at), and the activity is of one stimulus rather than of a
# workload anybody promised. It is a measured number where there was an
# assumed one, which is the whole of the claim.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
cd "${REPO_DIR}"

[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${REPO_DIR}/hdl/scripts/verdict.sh"      # 42 is MISSING: hdl/scripts/verdict.sh
. "${HERE}/tech-keys.sh"                    # the technology rows power.txt records

DESIGN="${DESIGN:-fir}"
VARIANT="base"
STREAMS="${POWER_STREAMS:-40}"
SEED="${POWER_SEED:-12345}"
DEFAULT_ACTIVITY=0
DRY=0
CORNER="${POWER_CORNER:-TT}"
PERIOD_OVERRIDE=""
WORKLOAD=""
DRIVER_SCRIPT=""
MACROS_FROM=""
# The fraction of the netlist's pins the trace has to seed before the figure is
# reported without a caveat. 95 and not 100 because a pin the tool declines to
# count (a tie cell, an unconnected spare) is not a hole in the trace.
MIN_COVERAGE="${POWER_MIN_COVERAGE:-95}"

step() { printf '\033[36m[power]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[power]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[power] warn:\033[0m %s\n' "$*" >&2; }
bad()  { printf '\033[31m[power]\033[0m %s\n' "$*" >&2; }
die()  { bad "$*"; exit 2; }

while [ $# -gt 0 ]; do
    case "$1" in
        --design)  DESIGN="$2"; shift 2 ;;
        --variant) VARIANT="$2"; shift 2 ;;
        --period-ps) PERIOD_OVERRIDE="$2"; shift 2 ;;
        --streams) STREAMS="$2"; shift 2 ;;
        --seed)    SEED="$2"; shift 2 ;;
        --corner)  CORNER="$2"; shift 2 ;;
        --workload) WORKLOAD="$2"; shift 2 ;;
        --driver)  DRIVER_SCRIPT="$2"; shift 2 ;;
        --macros-from) MACROS_FROM="$2"; shift 2 ;;
        --default-activity) DEFAULT_ACTIVITY=1; shift ;;
        --min-coverage) MIN_COVERAGE="$2"; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

eval "$(python3 scripts/design.py env "${DESIGN}")" \
    || die "no manifest for ${DESIGN} — see scripts/design.py list"

BUILD="${REPO_DIR}/${DESIGN_BUILD}"
TOP="${DESIGN_TOP}"
# An exploration writes beside the target run and never over it. SHARED holds
# what is a function of the corner and the VT alone -- the decompressed liberty
# and the cell models -- so a sweep of ten periods decompresses one set.
SHARED="${BUILD}/power"
OUT="${SHARED}"
[ "${VARIANT}" = base ] || OUT="${SHARED}/${VARIANT}"
[ -z "${WORKLOAD}" ] || OUT="${OUT}/${WORKLOAD}"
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
#
# The driver is the `fir6_sim` harness, so a design has one when its tests carry
# that harness: `fir` and the designs forked from it (`fir10ghz`, TODO #130),
# found by the file rather than by a list of names that a fork would have to
# join.
# Or, before that, the design's own `power_driver.py` (A DESIGN'S OWN DRIVER).
TESTS_DIR="${REPO_DIR}/${DESIGN_TESTS:-designs/${DESIGN}/tests}"
DRIVER=fir6
if [ -n "${DRIVER_SCRIPT}" ]; then
    [ "${VARIANT}" != base ] || die "--driver is for a variant's netlist; base is measured by ${DESIGN}'s own driver"
    [ -f "${DRIVER_SCRIPT}" ] || die "--driver ${DRIVER_SCRIPT}: no such file"
    DRIVER=py
elif [ -f "${TESTS_DIR}/power_driver.py" ]; then
    DRIVER_SCRIPT="${TESTS_DIR}/power_driver.py"
    DRIVER=py
elif [ -n "${WORKLOAD}" ]; then
    die "--workload is a power_driver.py's, and ${DESIGN} has none"
elif [ ! -f "${TESTS_DIR}/fir6_sim.py" ] \
   || [ ! -f "${TESTS_DIR}/sim/fir6_sim.cpp" ]; then
    bad "no activity driver for ${DESIGN} — power needs this design's own stimulus"
    bad "  fir drives VER-STIM-001's vocabulary through designs/fir/tests/sim/fir6_sim.cpp"
    bad "  write the equivalent for ${DESIGN}, or leave the row unserved in its design.yaml"
    verdict_exit MISSING
fi

[ -f "${GATE_V}" ] || die "no ${GATE_V#"${REPO_DIR}/"} — run hdl/scripts/pnr.sh --design ${DESIGN} first"
[ -f "${ODB}" ]    || die "no ${ODB#"${REPO_DIR}/"} — the routed database is what carries the parasitics"
[ -f "${SDC}" ]    || die "no ${SDC#"${REPO_DIR}/"} — the clock period is read from it"

sdc_period() { sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "$1" | head -1; }

PERIOD_PS=$(sdc_period "${SDC}")
[ -n "${PERIOD_PS}" ] || die "no \`set clk_period\` in ${SDC#"${REPO_DIR}/"} — the VCD has no time base without it"
PERIOD_FROM="${SDC#"${REPO_DIR}/"}"

# ── The clock this measurement is AT — see the header ─────────────────────
# Four answers in falling order of authority, and the one that answers is
# recorded in power.txt beside the number it produced.
if [ "${VARIANT}" != base ]; then
    var_sdc="${BUILD}/pnr/sdc/constraint-${VARIANT}.sdc"
    # pnr.sh names the derived file after the CLOCK tag alone, so a combined
    # variant (clk300ps_u65) still finds it.
    clk_tag=$(printf '%s' "${VARIANT}" | tr '_' '\n' | grep -E '^clk[0-9]+ps$' | head -1)
    [ -f "${var_sdc}" ] || [ -z "${clk_tag}" ] || var_sdc="${BUILD}/pnr/sdc/constraint-${clk_tag}.sdc"
    if [ -f "${var_sdc}" ] && [ -n "$(sdc_period "${var_sdc}")" ]; then
        SDC="${var_sdc}"
        PERIOD_PS=$(sdc_period "${SDC}")
        PERIOD_FROM="${SDC#"${REPO_DIR}/"}"
    elif [ -n "${clk_tag}" ]; then
        PERIOD_PS="${clk_tag#clk}"; PERIOD_PS="${PERIOD_PS%ps}"
        PERIOD_FROM="the variant name ${VARIANT}"
    else
        warn "variant ${VARIANT} names no clock and pnr.sh derived no SDC for it —"
        warn "  measuring at the design's own ${PERIOD_PS} ps, which this layout may not be"
    fi
fi
if [ -n "${PERIOD_OVERRIDE}" ]; then
    case "${PERIOD_OVERRIDE}" in
        ''|*[!0-9]*) die "--period-ps wants whole picoseconds, got '${PERIOD_OVERRIDE}'" ;;
    esac
    [ "${PERIOD_OVERRIDE}" -gt 0 ] || die "--period-ps ${PERIOD_OVERRIDE} is not a period"
    PERIOD_PS="${PERIOD_OVERRIDE}"
    PERIOD_FROM="--period-ps"
fi

# The VCD's tick: see THE TIME BASE above. 1 ps when the period is an even
# number of picoseconds -- every period before fir10ghz's 181.8 ps, whose runs
# this leaves byte for byte as they were -- else the coarsest of 100 fs and
# 10 fs that makes it an even number of ticks: 181.8 ps is 1818 ticks of 100 fs,
# 166.7 ps (fir10ghz's 6 GHz, TODO #133c) 16670 of 10 fs.
VCD_TS=1ps
VCD_TICKS=$(awk -v p="${PERIOD_PS}" 'BEGIN{t=p+0; if (t==int(t) && int(t)%2==0) printf "%d", t; else print ""}')
for ts in 100fs:10 10fs:100; do
    [ -z "${VCD_TICKS}" ] || break
    VCD_TS=${ts%%:*}
    VCD_TICKS=$(awk -v p="${PERIOD_PS}" -v k="${ts##*:}" 'BEGIN{t=p*k; r=int(t+0.5); if (r>0 && (t-r)<1e-6 && (r-t)<1e-6 && r%2==0) printf "%d", r; else print ""}')
done
[ -n "${VCD_TICKS}" ] || die "a ${PERIOD_PS} ps clock is not an even number of 1 ps, 100 fs or 10 fs VCD ticks — the driver cannot write it exactly"

mkdir -p "${OUT}"

# read_sdc must state the period the VCD is written at, or every toggle rate is
# scaled by the ratio of the two. A swap and not a rewrite, exactly as pnr.sh
# derives one for ORFS: the I/O budget follows $clk_period and everything else
# is reused verbatim.
if [ "$(sdc_period "${SDC}")" != "${PERIOD_PS}" ]; then
    swapped="${OUT}/constraint-${PERIOD_PS}ps.sdc"
    {
        printf '# GENERATED by hdl/scripts/power.sh. Do not edit; do not commit.\n'
        printf '# %s with clk_period %s ps -> %s ps, because the measurement is at\n' \
            "${SDC#"${REPO_DIR}/"}" "$(sdc_period "${SDC}")" "${PERIOD_PS}"
        printf '# %s ps and the VCD, the SDC and the layout must agree on one clock.\n' "${PERIOD_PS}"
        sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\\1${PERIOD_PS}/" "${SDC}"
    } > "${swapped}"
    [ "$(sdc_period "${swapped}")" = "${PERIOD_PS}" ] \
        || die "the derived SDC has no 'set clk_period ${PERIOD_PS}' — the swap did not take"
    SDC="${swapped}"
fi

step "design   ${DESIGN} · top ${TOP} · variant ${VARIANT}"
step "netlist  ${GATE_V#"${REPO_DIR}/"}"
step "clock    ${PERIOD_PS} ps, from ${PERIOD_FROM}"
step "library  ASAP7 ${CORNER}/${VT}"
step "out      ${OUT#"${REPO_DIR}/"}"

# ── The liberty, decompressed ─────────────────────────────────────────────
# OpenSTA does not read .lib.gz. synth.sh decompresses the same set into
# <build>/asap7-lib, and this deliberately does its own rather than depending on
# it: `power` needs `pnr`, not `synth`, and a stage that silently needs an
# earlier one's side effect is a stage that breaks when someone runs --from.
LIB_SRC="${ORFS_DIR}/platforms/asap7/lib/NLDM"
LIB_DIR="${SHARED}/lib"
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
# The design's own macros (SRAMs), the set its config.mk hands ORFS as
# ADDITIONAL_LIBS. Without them a macro has no power model and its row of
# report_power reads 0 -- mempool's 16 banks per tile did until TODO #141q.
# A design may give a power-only view of a macro, pnr/lib-power/<same name>.lib
# (D-0026): this reads it in place of pnr/lib/'s, and synthesis and P&R never
# see it, so a better energy model does not make a layout stale. mempool's
# replace FakeRAM's flat per-edge energy with CACTI's per access (its D-0043).
#
# --macros-from names the pnr directory whose lib/ (and lib-power/) to read
# instead, for a layout that another config routed: h264's MIT baseline
# (experiments/mit-baseline/pnr) has five macros of its own and none of
# h264's two. Read from designs/h264/pnr, its macros had no liberty, and its
# first power figures left them out at 0 W. The gate after the report refuses
# that now, whichever directory was read.
MACRO_DIR="${REPO_DIR}/${DESIGN_DIR}/pnr"
if [ -n "${MACROS_FROM}" ]; then
    case "${MACROS_FROM}" in /*) MACRO_DIR="${MACROS_FROM}" ;; *) MACRO_DIR="${REPO_DIR}/${MACROS_FROM}" ;; esac
    [ -d "${MACRO_DIR}/lib" ] || die "--macros-from ${MACROS_FROM}: no lib/ there"
fi
MACRO_LIBS=()
for l in "${MACRO_DIR}"/lib/*.lib; do
    [ -f "${l}" ] || continue
    p="${MACRO_DIR}/lib-power/$(basename "${l}")"
    [ -f "${p}" ] && l="${p}"
    LIBS+=("${l}"); MACRO_LIBS+=("${l#"${REPO_DIR}/"}")
done

VCD="${OUT}/activity.vcd"
VCD_SCOPE="TOP/${TOP}"
SPEF="${RES}/6_final.spef"
[ "${DRIVER}" = py ] && [ -f "${SPEF}" ] || SPEF=""
TCL="${OUT}/power.tcl"
LOG="${OUT}/openroad.log"
INST_JSON="${OUT}/instances.json"

if [ "${DRY}" = 1 ]; then
    step "--dry-run:"
    printf '\033[35m  $\033[0m %s\n' "<traced harness> activity ${SEED} ${STREAMS} 1 12 ${VCD#"${REPO_DIR}/"} ${VCD_TICKS}  (ticks of ${VCD_TS})"
    printf '\033[35m  $\033[0m %s\n' "${OPENROAD} -no_init -exit ${TCL#"${REPO_DIR}/"}"
    exit 0
fi

# ── 1. the trace ──────────────────────────────────────────────────────────
ACT_LINE=""
if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
    . "${HERE}/asap7-cells.sh"
    asap7_cell_models "${REPO_DIR}" "${SHARED}/cells-${VT}" "${VT}" \
        || die "could not assemble the ASAP7 cell models for vt: ${VT}"

  if [ "${DRIVER}" = py ]; then
    step "1/2 ${DRIVER_SCRIPT#"${REPO_DIR}/"}${WORKLOAD:+ --workload ${WORKLOAD}}: the traced run"
    ACT_LINE=$("${PYTHON:-python3}" "${DRIVER_SCRIPT}" --netlist "${GATE_V}" \
                 --out "${OUT}/sim" --vcd "${VCD}" --period-ticks "${VCD_TICKS}" \
                 --timescale "${VCD_TS}" ${WORKLOAD:+--workload "${WORKLOAD}"} | tail -1)
    VCD_SCOPE=$(printf '%s\n' "${ACT_LINE}" | sed -nE 's/(^| )scope=([^ ]+).*/\2/p')
    [ -n "${VCD_SCOPE}" ] || die "the driver named no scope: ${ACT_LINE}"
    step "    ${ACT_LINE}"
    [ -s "${VCD}" ] || die "no VCD was written"
  else
    step "1/2 building the traced gate-level harness"
    # --timescale ${VCD_TS} so the driver's tick IS that unit (1 ps, or 100 fs or 10 fs
    # for a period that is not an even number of picoseconds) and the period it
    # writes is the period the SDC states. See THE TIME BASE above.
    # --trace-underscore because yosys names every cell and every internal net
    # it creates `_1234_`, and verilator traces no such name unless told to:
    # without it the trace carries 12 % of the pins and read_vcd can seed no
    # more than that. See THE SECOND TRAP above.
    EXE=$(FIR6_VERILOG="${GATE_V}" \
          FIR6_EXTRA_V="${ASAP7_CELL_V[*]}" \
          FIR6_SIM_DIR="${OUT}/sim" \
          FIR6_VERILATOR_ARGS="--trace --trace-underscore --timescale ${VCD_TS}/${VCD_TS} --x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING" \
          PYTHONPATH="${REPO_DIR}/${DESIGN_TESTS}" \
          "${PYTHON:-python3}" -c 'import fir6_sim; print(fir6_sim.build_harness())' 2>&1 | tail -1)
    [ -x "${EXE}" ] || die "could not build the traced harness: ${EXE}"

    step "    driving ${STREAMS} streams, seed ${SEED} — the same vocabulary the oracle checks"
    ACT_LINE=$("${EXE}" activity "${SEED}" "${STREAMS}" 1 12 "${VCD}" "${VCD_TICKS}") \
        || die "the activity run failed: ${ACT_LINE}"
    step "    ${ACT_LINE}"
    [ -s "${VCD}" ] || die "no VCD was written"
  fi
else
    warn "--default-activity: reporting the tool's own toggle assumption, not a measurement"
fi

# ── 2. the annotation and the report ──────────────────────────────────────
{
    printf '# GENERATED by hdl/scripts/power.sh. Do not edit; do not commit.\n'
    printf '# %s, variant %s, %s/%s, clock %s ps.\n' "${DESIGN}" "${VARIANT}" "${CORNER}" "${VT}" "${PERIOD_PS}"
    for l in "${LIBS[@]}"; do printf 'read_liberty %s\n' "${l}"; done
    printf 'read_db %s\n' "${ODB}"
    # Every block (macro) the layout instantiates must have a liberty cell, or
    # report_power leaves it out and its group reads 0 with no warning. One
    # line per master missing; the shell refuses the run below.
    printf '%s\n' 'set nolib {}' \
        'foreach inst [[ord::get_db_block] getInsts] {' \
        '    set m [$inst getMaster]' \
        '    if {[string match BLOCK* [$m getType]] && [llength [get_lib_cells -quiet */[$m getName]]] == 0} {' \
        '        dict incr nolib [$m getName]' \
        '    }' \
        '}' \
        'dict for {n c} $nolib { puts "POWER-NOLIB $n $c" }'
    printf 'read_sdc %s\n' "${SDC}"
    [ -z "${SPEF}" ] || printf 'read_spef %s\n' "${SPEF}"
    if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
        # -scope names the VCD hierarchy the netlist's instances live under.
        # Verilator writes TOP/<top>, and an unmatched scope annotates nothing
        # while still exiting 0 — the count printed below is what catches that.
        # Braced: a driver's scope carries generate indices, [ ] to Tcl.
        printf 'read_vcd -scope {%s} %s\n' "${VCD_SCOPE}" "${VCD}"
    fi
    # The denominator, from the tool rather than from a grep over the netlist:
    # `vcd`/`saif`/`input`/`unannotated` counts over every leaf pin OpenSTA will
    # ask for an activity. A wire count is not this number -- fir has 3540 wires
    # and 9556 pins, so grepping one and reporting the other overstated the
    # coverage by 2.7x for as long as anyone was grepping.
    printf 'report_activity_annotation\n'
    printf 'report_power\n'
    # A driver's run also keeps every instance's power, for the breakdown by
    # component its design computes from it (mempool: TODO #141q, D-0042):
    # report_power's groups say what KIND of cell spends it, not WHERE.
    [ "${DRIVER}" != py ] || printf 'report_power -instances [get_cells *] -format json > %s\n' "${INST_JSON}"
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

# ── The gate: a macro with no liberty is power left out, silently ────────
if grep -q "^POWER-NOLIB " "${LOG}"; then
    bad "macros with no liberty — report_power counts them as 0 W:"
    grep "^POWER-NOLIB " "${LOG}" | sed 's/^POWER-NOLIB /  /; s/ \([0-9]*\)$/ (\1 instances)/' >&2
    bad "  read: ${MACRO_DIR#"${REPO_DIR}/"}/lib — pass --macros-from <the pnr dir that routed it>"
    exit 1
fi

ANNOTATED=$(sed -nE 's/^Annotated ([0-9]+) pin activities.*/\1/p' "${LOG}" | tail -1)
if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
    [ -n "${ANNOTATED}" ] && [ "${ANNOTATED}" -gt 0 ] 2>/dev/null || {
        bad "no pin activity was annotated — the VCD scope did not match the netlist"
        bad "  read_vcd -scope ${VCD_SCOPE} found nothing; the report would be the default guess"
        exit 1
    }
fi

# ── How much of the netlist the trace actually seeded ─────────────────────
# report_activity_annotation prints one row per activity ORIGIN and a final
# `unannotated`, and prints a row only where the count is non-zero -- so the
# total is the sum of whatever rows appeared, and the coverage is every row but
# the last over that total. Reading it this way rather than off the `vcd` row
# alone keeps a future `read_saif` or `set_power_activity -input` counted.
ann_row() { awk -v k="$1" '$1==k && NF==2 {print $2; exit}' "${LOG}"; }
PIN_VCD=$(ann_row vcd);   PIN_SAIF=$(ann_row saif)
PIN_INPUT=$(ann_row input); PIN_UNANN=$(ann_row unannotated)
PIN_TOTAL=$(awk -v a="${PIN_VCD:-0}" -v b="${PIN_SAIF:-0}" -v c="${PIN_INPUT:-0}" \
                -v d="${PIN_UNANN:-0}" 'BEGIN{print a+b+c+d}')
PIN_SEEDED=$(awk -v a="${PIN_VCD:-0}" -v b="${PIN_SAIF:-0}" -v c="${PIN_INPUT:-0}" \
                 'BEGIN{print a+b+c}')
COVERAGE=$(awk -v a="${PIN_SEEDED}" -v b="${PIN_TOTAL}" \
               'BEGIN{ if (b+0 > 0) printf "%.1f", 100*a/b }')
# `activity_pins` is the coverage's NUMERATOR, so it has to be counted the same
# way the denominator was. Identical to read_vcd's own `Annotated N` today,
# because the VCD is the only origin; the fallback is for a log that carries the
# one line and not the report.
[ -n "${COVERAGE}" ] && ANNOTATED="${PIN_SEEDED}"
COVERAGE_NOTE=""
if [ "${DEFAULT_ACTIVITY}" = 0 ] && [ -n "${COVERAGE}" ]; then
    if awk -v c="${COVERAGE}" -v m="${MIN_COVERAGE}" 'BEGIN{exit !(c < m)}'; then
        COVERAGE_NOTE="only ${COVERAGE} % of ${PIN_TOTAL} pins were seeded from the trace"
        warn "${COVERAGE_NOTE} (floor ${MIN_COVERAGE} %)"
        warn "  OpenSTA propagates activity to the rest, so the figure below is a"
        warn "  measurement of ${COVERAGE} % of the netlist and the tool's model of the rest."
        warn "  check --trace-underscore is still on the verilator line — see THE SECOND TRAP."
    fi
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
    # corner, vt and the library's conditions, in the rows synth/area.txt and
    # pnr.txt use too (hdl/scripts/tech-keys.sh).
    tech_keys "${VT}" "${CORNER}" "$(orfs_corner_of "${CORNER}")" "${LIBS[@]:0:${#lib_names[@]}}"
    printf 'clock_period_ps\t%s\n' "${PERIOD_PS}"
    printf 'clock_period_from\t%s\n' "${PERIOD_FROM}"
    # none: pin capacitance only, no wires (fir's path; see A DESIGN'S OWN DRIVER)
    if [ -n "${SPEF}" ]; then printf 'parasitics\t%s\n' "${SPEF#"${REPO_DIR}/"}"
    else printf 'parasitics\tnone\n'; fi
    # each macro liberty read, so a figure says which energy model it rests on
    for l in "${MACRO_LIBS[@]}"; do printf 'macro_liberty\t%s\n' "${l}"; done
    if [ "${DEFAULT_ACTIVITY}" = 0 ]; then
        printf 'activity\tsimulated\n'
        printf 'activity_vcd\t%s\n' "${VCD#"${REPO_DIR}/"}"
        printf 'activity_pins\t%s\n' "${ANNOTATED}"
        printf 'activity_pins_total\t%s\n' "${PIN_TOTAL}"
        [ -n "${COVERAGE}" ] && printf 'activity_coverage_pct\t%s\n' "${COVERAGE}"
        printf 'activity_coverage_floor_pct\t%s\n' "${MIN_COVERAGE}"
        [ -n "${COVERAGE_NOTE}" ] && printf '# QUALIFIED: %s.\n' "${COVERAGE_NOTE}"
        [ "${DRIVER}" = py ] || printf 'activity_seed\t%s\n' "${SEED}"
        [ "${DRIVER}" != py ] || printf 'activity_driver\t%s\n' "${DRIVER_SCRIPT#"${REPO_DIR}/"}"
        for kv in ${ACT_LINE}; do
            case "${kv}" in
                streams=*) printf 'activity_streams\t%s\n' "${kv#*=}" ;;
                cycles=*)  printf 'activity_cycles\t%s\n'  "${kv#*=}" ;;
                samples=*) printf 'activity_samples\t%s\n' "${kv#*=}" ;;
                window=*)  printf 'activity_window\t%s\n'  "${kv#*=}" ;;
                workload=*) printf 'activity_workload\t%s\n' "${kv#*=}" ;;
                scope=*)   printf 'activity_scope\t%s\n'   "${kv#*=}" ;;
            esac
        done
    else
        printf 'activity\tdefault\n'
        printf 'activity_pins\t0\n'
        printf 'activity_pins_total\t%s\n' "${PIN_TOTAL}"
        printf 'activity_coverage_pct\t0.0\n'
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
    step "         seeded from ${ANNOTATED} of ${PIN_TOTAL} pins (${COVERAGE:-?} %)"\
" over ${VCD#"${REPO_DIR}/"}"
fi
step "numbers  ${OUT#"${REPO_DIR}/"}/power.txt"
exit 0
}; exit
