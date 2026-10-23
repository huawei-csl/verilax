#!/usr/bin/env bash
#
# fir6_top through P&R at a range of target clock periods, and the power each
# layout draws at the period it ACHIEVED.
#
#   scripts/experiment.py run fir10ghz/clock-sweep
#   scripts/experiment.py run fir10ghz/clock-sweep -- --periods 500,400,300
#   scripts/experiment.py run fir10ghz/clock-sweep -- --skip-power     # geometry only
#   scripts/experiment.py run fir10ghz/clock-sweep -- --reuse          # keep finished points
#   scripts/experiment.py run fir10ghz/clock-sweep -- --no-plots       # just the TSV
#
# ── WHAT IT STARTS FROM ───────────────────────────────────────────────────
# The emitted behavioural Verilog that is already in the build root --
# <build>/<top>.v, written by the `rtl` stage. This experiment does NOT
# regenerate it, and that is the point: one netlist measured at N periods is a
# sweep of the clock, while N netlists measured once each is a sweep of
# whatever else moved in between. If it is not there, the run says so and stops
# rather than quietly emitting one.
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# Per target period T:
#   1. hdl/scripts/pnr.sh --clock-ns T/1000 — ORFS synthesises, places, routes
#      and finishes into the variant directory clk<T>ps, never into base. The
#      design's own layout and its pnr.txt are not opened.
#   2. the ACHIEVED period: T - setup_slack. A layout asked for 500 ps and
#      closing with 15 ps to spare runs at 485 ps; one that misses by 40 ps runs
#      at 540 ps. Same arithmetic either way, and the sign of the slack is the
#      only thing that differs, which is why a point that did not close is
#      plotted rather than dropped -- at the period it can actually be clocked.
#      pnr.sh exits 2 for exactly that case and this reads the code rather than
#      running under set -e, which is what its header asks a sweep to do.
#   3. hdl/scripts/power.sh --variant clk<T>ps --period-ps <achieved> — the
#      routed netlist driven through the design's own stimulus, with the trace,
#      the constraints and the layout agreeing on that one period (TODO #106).
#
# Energy per sample follows from the pair and nothing else: this block consumes
# one sample per clock, so E = P x T_achieved, and at these units 1 W x 1 ps is
# exactly 1 pJ.
#
# ── TWO POWER NUMBERS PER POINT, AND WHY ──────────────────────────────────
# This sweep is what found TODO #108, and the finding is why the shape below
# exists. `read_vcd` seeds the pins whose scoped names it matches between the
# trace and the routed database, and OpenSTA PROPAGATES activity to the rest --
# so a point is never half-defaulted, it is seeded somewhere and modelled
# elsewhere. The first nine points of this sweep were seeded at 7.8 % to 19.5 %
# of the PINS (21 % to 51 % of the nets, which is the denominator that was being
# grepped and is not the one read_vcd annotates against), and the seed set was
# the flops, the ports and the buffers P&R had inserted -- a set that grows as
# the clock tightens while the 8394 unannotated pins stayed identical at every
# point. So the coverage correlated with the x-axis, and the curve was partly a
# picture of the instrument.
#
# #108 fixed the instrument: `--trace-underscore` on the verilator line takes
# the seeding to 100 % of the pins, because what was missing was every yosys
# `_1234_` name and verilator omits those unless asked. The two-number shape
# stays anyway, because it is what makes the claim checkable:
#   total_w          the annotated run -- the best estimate FOR THAT POINT, and
#                    the same number the `power` stage reports
#   total_default_w  --default-activity, no seeds at all -- a WORSE estimate
#                    that is uniformly worse, so its shape across the sweep is
#                    not contaminated by what matched
# plus `annotated_pins`, `pins_total` and `coverage_pct`, straight out of
# `report_activity_annotation` by way of power.txt, so a reader can see the
# seeding rather than infer it. Where the two curves agree in shape, the shape
# is the design's. TODO #106 owns the time base; #108 owned the seeding.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not a signoff sweep. Every point inherits pnr.txt's own caveats -- ORFS's
# numbers, unchecked, no LVS, no independent DRC, no gate-level simulation of
# the routed netlist -- and the power numbers inherit power.txt's: one corner,
# no IR drop, and the activity of this stimulus rather than of a workload
# anybody promised. What it measures honestly is the SHAPE of the trade, which
# is what a curve is for.

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"

# The host's own tool and interpreter paths, sourced the way every stage script
# here sources them. It is what puts ${PYTHON} at the venv rather than at
# whatever `python3` the shell finds -- the stage scripts would find it for
# themselves, but the plotting leg below is this experiment's own.
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env

step() { printf '\033[36m[sweep]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[sweep]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[sweep] warn:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31m[sweep]\033[0m %s\n' "$*" >&2; exit 1; }

# The default ladder: the nine points of the 600 ps and 400 ps eras (500 ps until
# D-0013 moved it on 2026-09-28, which is why the ladder straddles all three), and
# since 2026-10-14 four more below 300 ps around the 250 ps target D-0015 brought
# (TODO #124e): 275, the target itself, and 225 and 200, the last of which is not
# expected to close. A curve needs both sides of the knee to have one.
# fir's ladder above, kept as history. Since 2026-10-20 fir10ghz's default
# brackets its own 181.8 ps target (D-0018, D-0019, TODO #130f): 220 -> 150 ps,
# with 182 standing for the target (the ladder is whole picoseconds) and the
# points below it where the structure is not expected to close. Since 2026-10-21
# it brackets 166.7 ps (TODO #133c, D-0025): 190 -> 145 ps, 167 standing for it.
# Since 2026-10-23 it brackets 153.8 ps (TODO #134c, D-0027): 175 -> 138 ps,
# 154 standing for it.
#PERIODS="1000,850,700,600,500,450,400,350,300,275,250,225,200"
#PERIODS="220,210,200,190,182,175,170,165,160,150"
#PERIODS="190,180,175,170,167,165,160,155,150,145"
PERIODS="175,165,160,157,154,150,147,145,142,138"
STREAMS=40
SKIP_POWER=0
KEEP_GOING=1
REUSE=0
PLOTS=1

while [ $# -gt 0 ]; do
    case "$1" in
        --periods)    PERIODS="$2"; shift 2 ;;
        --streams)    STREAMS="$2"; shift 2 ;;
        --skip-power) SKIP_POWER=1; shift ;;
        --stop-early) KEEP_GOING=0; shift ;;
        --reuse)      REUSE=1; shift ;;
        --no-plots)   PLOTS=0; shift ;;
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done

# Standalone or under the runner: `scripts/experiment.py run` exports all of
# this, and a bare `designs/fir10ghz/experiments/clock-sweep/run.sh` derives the same
# answers from the same reader rather than a second set from somewhere else.
if [ -z "${EXPERIMENT_OUT:-}" ]; then
    eval "$(python3 scripts/design.py env fir10ghz)" || die "no manifest for fir10ghz"
    EXPERIMENT_OUT="${REPO_DIR}/${DESIGN_BUILD}/experiments/clock-sweep"
    EXPERIMENT_DIR="${REPO_DIR}/designs/fir10ghz/experiments/clock-sweep"
fi
: "${DESIGN_BUILD:?the design's build root — export it or let scripts/experiment.py do it}"
: "${DESIGN_TOP:?the design's top module}"

OUT="${EXPERIMENT_OUT}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
RTL="${BUILD}/${DESIGN_TOP}.v"
TSV="${OUT}/sweep.tsv"
mkdir -p "${OUT}"

[ -f "${RTL}" ] || die "no ${RTL#"${REPO_DIR}/"} — this experiment measures the behavioural
  RTL that is already there and does not emit one. Run:
    scripts/flow.sh --design fir10ghz --to rtl"

value() { awk -F'\t' -v k="$2" '$1==k {print $2; exit}' "$1" 2>/dev/null; }

# ── the header, which is also the provenance ──────────────────────────────
{
    printf '# fir6_top clock-period sweep by designs/fir10ghz/experiments/clock-sweep/run.sh\n'
    printf '# %s · %s · ASAP7 %s\n' \
        "$(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')" \
        "$(date '+%Y-%m-%dT%H:%M:%S')" "${DESIGN_VT:-RVT}"
    printf '# RTL: %s, %s\n' "${RTL#"${REPO_DIR}/"}" \
        "$(date -r "${RTL}" '+%Y-%m-%dT%H:%M:%S')"
    printf '# target_ps  what P&R was ASKED for · achieved_ps  target minus setup slack\n'
    printf '# area_um2   ORFS die area · cells/cell_area_um2  its own synthesis statistics\n'
    printf '# *_w        at achieved_ps · energy_pj  total_w x achieved_ps, = per sample\n'
    printf '#\n'
    printf '# total_w    annotated · total_default_w  the tool assumption everywhere,\n'
    printf '#            uniformly wrong and therefore comparable across points\n'
    printf '# coverage_pct  annotated_pins over pins_total, both out of power.txt and\n'
    printf '#            therefore out of report_activity_annotation: how much of this\n'
    printf '#            point was seeded from the trace rather than propagated to\n'
    printf '#\n'
    printf 'target_ps\tvariant\tclosed\tslack_ps\tachieved_ps\tfmax_mhz\tarea_um2\tutil_pct\t'
    printf 'cells\tcell_area_um2\tdrc\tpnr_s\tpower_ps\tinternal_w\tswitching_w\tleakage_w\t'
    printf 'total_w\tenergy_pj\tannotated_pins\tpins_total\tcoverage_pct\ttotal_default_w\t'
    printf 'energy_default_pj\tpower_ok\n'
} > "${TSV}"

# The design's own period, read from the SDC the way pnr.sh reads it. A sweep
# target equal to it is NOT an exploration: hdl/scripts/pnr.sh says so in as many
# words -- "no swap, no variant" -- and runs into `base`, which is the design's
# own layout and its own pnr.txt. This experiment must not write there; its whole
# contract is that the design's evidence is exactly as the run found it.
#
# So that point is READ rather than re-measured, from the base run that owns it
# (TODO #115). One measurement, one place. Learned the hard way on 2026-09-28:
# before this, the 500 ps point silently reported the stale FF record left by an
# earlier sweep while its P&R quietly overwrote the design's base pnr.txt.
DESIGN_SDC="${REPO_DIR}/${DESIGN_DIR}/pnr/constraint.sdc"
TARGET_PS=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${DESIGN_SDC}" 2>/dev/null | head -1)
[ -n "${TARGET_PS}" ] && step "target   ${TARGET_PS} ps is this design's own period — that point is read, not re-run"

IFS=',' read -r -a LADDER <<< "${PERIODS}"
step "design   fir10ghz · ${DESIGN_TOP} · ASAP7 ${DESIGN_VT:-RVT}"
step "rtl      ${RTL#"${REPO_DIR}/"} (not regenerated)"
step "periods  ${PERIODS} ps — ${#LADDER[@]} point(s)"
step "out      ${OUT#"${REPO_DIR}/"}"

failed=0
point=0
for ps in "${LADDER[@]}"; do
    point=$((point + 1))
    case "${ps}" in ''|*[!0-9]*) die "--periods wants whole picoseconds, got '${ps}'" ;; esac
    ns=$(awk -v ps="${ps}" 'BEGIN{printf "%g", ps/1000}')
    variant="clk${ps}ps"
    pnr_txt="${BUILD}/pnr/pnr-${variant}.txt"
    own_period=0
    if [ -n "${TARGET_PS}" ] \
       && [ "$(awk -v a="${ps}" -v b="${TARGET_PS}" 'BEGIN{print (a==b)?1:0}')" = 1 ]; then
        own_period=1
        variant="base"
        pnr_txt="${BUILD}/pnr/pnr.txt"
    fi
    printf '\033[1;36m[sweep] ── %s ps (%s/%s) ──\033[0m\n' "${ps}" "${point}" "${#LADDER[@]}"

    # ---- 1. place and route at this period --------------------------------
    if [ "${own_period}" = 1 ]; then
        if [ ! -f "${pnr_txt}" ] || [ -z "$(value "${pnr_txt}" corner)" ]; then
            warn "${ps} ps is this design's own period and ${pnr_txt#"${REPO_DIR}/"} is"
            warn "  missing or carries no \`corner\` row — that point belongs to the base"
            warn "  run (TODO #115), not to this sweep. Skipping it rather than overwriting"
            warn "  the design's own evidence with an exploration."
            failed=$((failed + 1))
            continue
        fi
        step "base     ${ps} ps IS the design's period — reading ${pnr_txt#"${REPO_DIR}/"}, not re-running it"
    elif [ "${REUSE}" = 1 ] && [ -f "${pnr_txt}" ] && [ "${pnr_txt}" -nt "${RTL}" ]; then
        step "reuse    ${pnr_txt#"${REPO_DIR}/"} is newer than the RTL"
    else
        bash hdl/scripts/pnr.sh --design fir10ghz --clock-ns "${ns}" \
            > "${OUT}/pnr-${variant}.log" 2>&1
        rc=$?
        # EXIT 2 IS THE ANSWER TO THE QUESTION, NOT A FAILURE TO ANSWER IT.
        # hdl/scripts/pnr.sh says so in as many words -- it means ROUTED but did
        # not CLOSE, the GDS and every number in pnr-<variant>.txt are real, and
        # "a sweep that walks several clocks should read the code rather than run
        # under set -e". For this sweep those points ARE the curve's fast half:
        # dropping them would leave a plot that stops exactly where the design
        # gets interesting and never says why. Anything else is the accident.
        if [ "${rc}" != 0 ] && [ "${rc}" != 2 ]; then
            warn "P&R failed at ${ps} ps (exit ${rc}) — see ${OUT#"${REPO_DIR}/"}/pnr-${variant}.log"
            tail -5 "${OUT}/pnr-${variant}.log" >&2
            failed=$((failed + 1))
            [ "${KEEP_GOING}" = 1 ] || break
            continue
        fi
        [ "${rc}" = 0 ] || step "did not close — the layout is real and stays on the curve"
    fi
    [ -f "${pnr_txt}" ] || { warn "no ${pnr_txt#"${REPO_DIR}/"} after P&R at ${ps} ps"
                             failed=$((failed + 1)); continue; }

    slack_ns=$(value "${pnr_txt}" setup_slack_ns)
    area=$(value "${pnr_txt}" design_area_um2)
    util=$(value "${pnr_txt}" utilization_pct)
    fmax=$(value "${pnr_txt}" fmax_mhz)
    drc=$(value "${pnr_txt}" drc_violations)
    pnr_s=$(value "${pnr_txt}" seconds)

    # The achieved period, and the whole reason power is measured at another
    # number than the one P&R was asked for. Rounded to whole ps because that
    # is what the SDC and the VCD both speak.
    achieved=$(awk -v t="${ps}" -v s="${slack_ns:-0}" 'BEGIN{printf "%d", t - s*1000 + 0.5}')
    closed=$(awk -v s="${slack_ns:-0}" 'BEGIN{print (s < 0) ? "no" : "yes"}')
    [ "${achieved}" -gt 0 ] 2>/dev/null || { warn "${ps} ps: achieved period ${achieved} — skipping"
                                             failed=$((failed + 1)); continue; }

    stat="${BUILD}/pnr/reports/asap7/${DESIGN_TOP}/${variant}/synth_stat.txt"
    cells=$(awk '$3=="cells" && NF==3 {print $1; exit}' "${stat}" 2>/dev/null)
    cell_area=$(awk '$3=="cells" && NF==3 {print $2; exit}' "${stat}" 2>/dev/null)

    step "routed   slack ${slack_ns} ns → runs at ${achieved} ps · ${area} µm² · ${drc} DRC"

    # ---- 2. power at the period it actually runs at -----------------------
    p_int="" p_sw="" p_leak="" p_tot="" energy="" power_ok="skipped" power_ps=""
    pins="" pins_total="" coverage="" p_def="" energy_def=""
    if [ "${SKIP_POWER}" = 0 ]; then
        ptxt="${BUILD}/power/${variant}/power.txt"
        [ "${own_period}" = 1 ] && ptxt="${BUILD}/power/power.txt"
        # The uniform model first, because the annotated run overwrites it in
        # place: its answer is copied out to the experiment's own directory.
        if bash hdl/scripts/power.sh --design fir10ghz --variant "${variant}" \
                --period-ps "${achieved}" --default-activity \
                > "${OUT}/power-default-${variant}.log" 2>&1; then
            p_def=$(value "${ptxt}" total_w)
            cp "${ptxt}" "${OUT}/power-default-${variant}.txt"
            energy_def=$(awk -v p="${p_def:-0}" -v t="${achieved}" 'BEGIN{printf "%.4f", p*t}')
        else
            warn "the default-activity leg failed at ${ps} ps — the annotated one still runs"
        fi
        if bash hdl/scripts/power.sh --design fir10ghz --variant "${variant}" \
                --period-ps "${achieved}" --streams "${STREAMS}" \
                > "${OUT}/power-${variant}.log" 2>&1; then
            p_int=$(value "${ptxt}" internal_w)
            p_sw=$(value "${ptxt}" switching_w)
            p_leak=$(value "${ptxt}" leakage_w)
            p_tot=$(value "${ptxt}" total_w)
            power_ps=$(value "${ptxt}" clock_period_ps)
            # Both out of power.txt, which took them from the tool. This used
            # to grep `wire ` out of 6_final.v for the denominator and report
            # the ratio as coverage, which overstated it by 2.7x -- fir has
            # 3540 wires and 9556 leaf pins, and read_vcd annotates pins.
            pins=$(value "${ptxt}" activity_pins)
            pins_total=$(value "${ptxt}" activity_pins_total)
            coverage=$(value "${ptxt}" activity_coverage_pct)
            # 1 W x 1 ps = 1 pJ, and this block retires one sample per clock.
            energy=$(awk -v p="${p_tot:-0}" -v t="${achieved}" 'BEGIN{printf "%.4f", p*t}')
            power_ok="yes"
            step "power    ${p_tot} W at ${power_ps} ps → ${energy} pJ/sample"
            step "         ${pins} of ${pins_total} pins seeded (${coverage} %) · "\
"default-activity ${p_def:-n/a} W"
        else
            warn "power failed at ${ps} ps — see ${OUT#"${REPO_DIR}/"}/power-${variant}.log"
            tail -5 "${OUT}/power-${variant}.log" >&2
            power_ok="no"
            failed=$((failed + 1))
            [ "${KEEP_GOING}" = 1 ] || break
        fi
    fi

    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "${ps}" "${variant}" "${closed}" \
        "$(awk -v s="${slack_ns:-0}" 'BEGIN{printf "%.1f", s*1000}')" \
        "${achieved}" "${fmax:-}" "${area:-}" "${util:-}" "${cells:-}" "${cell_area:-}" \
        "${drc:-}" "${pnr_s:-}" "${power_ps:-}" "${p_int:-}" "${p_sw:-}" "${p_leak:-}" \
        "${p_tot:-}" "${energy:-}" "${pins:-}" "${pins_total:-}" "${coverage:-}" "${p_def:-}" \
        "${energy_def:-}" "${power_ok}" >> "${TSV}"
done

rows=$(grep -vc '^#' "${TSV}")
rows=$((rows - 1))                       # the column header is not a point
good "measured  ${rows} point(s) → ${TSV#"${REPO_DIR}/"}"

# ---- 3. the curves -------------------------------------------------------
if [ "${PLOTS}" = 1 ] && [ "${rows}" -gt 1 ]; then
    step "plotting ${EXPERIMENT_DIR#"${REPO_DIR}/"}/plot.py"
    if ! "${PYTHON:-python3}" "${EXPERIMENT_DIR}/plot.py" \
            --tsv "${TSV}" --out "${OUT}/figures"; then
        warn "the figures were not drawn — the measurements above are unaffected"
        failed=$((failed + 1))
    fi
elif [ "${PLOTS}" = 1 ]; then
    warn "only ${rows} point(s) — nothing to draw a curve through"
fi

[ "${failed}" = 0 ] || { warn "${failed} step(s) failed; the points above are the ones that hold"; exit 3; }
good "done     every point measured"
