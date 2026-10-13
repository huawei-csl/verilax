#!/usr/bin/env bash
#
# Calibrate the ASAP7 DRC deck against the platform's OWN reference design
# (TODO #76).
#
#   hdl/scripts/drc-control.sh              # ORFS's asap7/gcd, RTL -> GDS -> DRC
#   hdl/scripts/drc-control.sh --ref ibex   # another ORFS asap7 reference
#   hdl/scripts/drc-control.sh --reuse      # skip P&R, just re-read the GDS
#   hdl/scripts/drc-control.sh --dry-run
#
# WHY THIS EXISTS. `signoff.sh --only drc` finds 51 violations on fir6_top's GDS
# under a `pnr` row that says `drc_violations 0` (TODO #28). Both numbers are
# honest -- pnr.txt's is TritonRoute grading its own routing against the
# abstract LEF, signoff's is ASAP7's own deck reading the drawn shapes -- and the
# first question is not how to fix the 51 but WHOSE they are.
#
# There is a cheap control, and it is the whole point of this script: run the
# same deck over a design nobody in this repository laid out. ORFS ships its own
# ASAP7 references and #15 already drove `gcd` to GDS through this submodule, so
# the comparison costs ~40 s of tool time. A rule family the platform's own
# reference violates too is the platform's, not this floorplan's -- and until
# that is measured, tuning `config.mk` is guessing.
#
# WHAT IT WRITES. `build/asap7-drc/<ref>/control.tsv`, in the shape
# `drc_breakdown.py --baseline` reads: the same per-rule and per-cell breakdown
# signoff.sh writes for a real design, plus `design-rule` rows naming the
# families the reference violates in its own top cell. signoff.sh picks that file
# up automatically and labels each of its own families `platform` or
# `design-only`.
#
# Both breakdowns come out of drc_breakdown.py, one parser, on purpose: an
# attribution is worth nothing if the two sides were counted differently.
#
# This is NOT a signoff leg and it grades nothing about this repository's
# designs. It measures the deck.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[drc-control] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[drc-control]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[drc-control] warn:\033[0m %s\n' "$*" >&2; }
good() { printf '\033[32m[drc-control]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's

ORFS="${ORFS_DIR}"
REF=gcd
DRY=0
REUSE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --ref)     REF=${2:?--ref needs an ORFS asap7 design name}; shift 2 ;;
        --reuse)   REUSE=1; shift ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *)         die "unknown argument $1 (try --help)" ;;
    esac
done

CONFIG="${ORFS}/designs/asap7/${REF}/config.mk"
# WORK_HOME outside the submodule, which is #15's rule and the reason its own gcd
# verification could report `git status` clean afterwards. The deck and the PDK
# are the only things read from toolchains/openroad; nothing is written there.
WORK="${REPO_DIR}/build/asap7-drc/${REF}/orfs"
OUT="${REPO_DIR}/build/asap7-drc/${REF}"
RPT="${WORK}/reports/asap7/${REF}/base"
RES="${WORK}/results/asap7/${REF}/base"
LYRDB="${RPT}/6_drc.lyrdb"
CONTROL="${OUT}/control.tsv"

[ -d "${ORFS}" ]   || die "no ORFS at ${ORFS#"${REPO_DIR}/"} — git submodule update --init toolchains/openroad"
[ -f "${CONFIG}" ] || die "ORFS ships no asap7/${REF} reference (looked for ${CONFIG#"${REPO_DIR}/"})"
# KLayout runs under a memory cap it cannot outgrow (hdl/scripts/klayout-capped.sh,
# TODO #123): the real binary travels as KLAYOUT_BIN, a KLAYOUT* name
# UNSET_AND_MAKE keeps, and KLAYOUT_CMD, the thing ORFS launches, is the wrapper.
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"
KLAYOUT_CMD="${HERE}/klayout-capped.sh"
"${KLAYOUT_CMD}" --resolve >/dev/null 2>&1 \
    || die "the deck needs KLayout and none is configured — set KLAYOUT_CMD in hdl/scripts/local.env (#15 pins 0.28.12)"

# Tool paths travel as make COMMAND-LINE arguments, never as environment: ORFS's
# UNSET_AND_MAKE unsets ~250 exported variables and re-passes only
# COMMAND_LINE_ARGS, so an exported KLAYOUT_CMD is discarded and the stage falls
# back to `command -v klayout` -- /usr/bin's 0.30.7 here rather than the 0.28.12
# #15 qualified. signoff.sh and pnr.sh learned this the same way.
# ISSUE_VARIABLES: emptied for the reason hdl/scripts/pnr.sh gives (a 128 KiB exec limit).
make_args=(-C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${WORK}" ISSUE_VARIABLES= -j 1)
[ -n "${OPENROAD_EXE:-}" ] && make_args+=(OPENROAD_EXE="${OPENROAD_EXE}")
[ -n "${YOSYS_EXE:-}" ]    && make_args+=(YOSYS_EXE="${YOSYS_EXE}")
[ -n "${OPENSTA_EXE:-}" ]  && make_args+=(OPENSTA_EXE="${OPENSTA_EXE}")
make_args+=(KLAYOUT_CMD="${KLAYOUT_CMD}")

step "reference  asap7/${REF} — ORFS's own, laid out by nobody here"
step "deck       platforms/asap7/drc/asap7.lydrc, the same one signoff.sh uses"
step "work       ${WORK#"${REPO_DIR}/"} (outside the submodule — #15)"

if [ "${DRY}" = 1 ]; then
    printf '\033[35m  $\033[0m %s\n' "make ${make_args[*]}"
    printf '\033[35m  $\033[0m %s\n' "make ${make_args[*]} drc"
    printf '\033[35m  $\033[0m %s\n' "drc_breakdown.py ${LYRDB#"${REPO_DIR}/"} ${REF} ${CONTROL#"${REPO_DIR}/"} --reference"
    exit 0
fi

mkdir -p "${OUT}"

if [ "${REUSE}" = 1 ] && [ -f "${RES}/6_final.gds" ]; then
    step "reuse      ${RES#"${REPO_DIR}/"}/6_final.gds — skipping P&R"
else
    step "route      make — RTL to GDS, ~30 s and ~4.2 GiB peak (#15 measured both)"
    make "${make_args[@]}" > "${OUT}/flow.log" 2>&1 \
        || die "the reference design did not reach GDS — see ${OUT#"${REPO_DIR}/"}/flow.log"
fi
[ -f "${RES}/6_final.gds" ] || die "no 6_final.gds for asap7/${REF} — see ${OUT#"${REPO_DIR}/"}/flow.log"

step "drc        make drc"
make "${make_args[@]}" drc > "${OUT}/drc.log" 2>&1 \
    || die "make drc failed — see ${OUT#"${REPO_DIR}/"}/drc.log"
[ -f "${LYRDB}" ] || die "make drc produced no report database — see ${OUT#"${REPO_DIR}/"}/drc.log"

counts=$("${PYTHON:-python3}" "${HERE}/drc_breakdown.py" \
             "${LYRDB}" "${REF}" "${CONTROL}" --reference)
read -r total design library <<< "${counts}"

# The router's own verdict on the same routing, for the same reason signoff.sh
# quotes it rather than hard-coding 0: the finding IS that the two disagree, and
# a literal would keep saying so on the day they stop.
router=$(sed -nE 's/.*Number of violations = ([0-9]+).*/\1/p' \
             "${WORK}/logs/asap7/${REF}/base/5_2_route.log" 2>/dev/null | tail -1 || true)

{
    printf '# ASAP7 DRC deck calibrated against the ORFS asap7/%s reference (TODO #76).\n' "${REF}"
    printf '# Nobody in this repository laid this design out, so a rule family listed\n'
    printf '# below is the deck disagreeing with the LEF the router routes against —\n'
    printf '# not a floorplan or config.mk choice of ours.\n'
    printf '# provenance: ORFS %s + KLayout %s\n' \
        "$(git -C "${OPENROAD_ROOT}" describe --tags --always 2>/dev/null || echo '?')" \
        "$("${KLAYOUT_CMD}" -v 2>&1 | head -1 || echo '?')"
    printf 'reference\t%s\n' "asap7/${REF}"
    printf 'deck_violations_total\t%s\n' "${total}"
    printf 'deck_violations_design\t%s\n' "${design}"
    printf 'deck_violations_library\t%s\n' "${library}"
    printf 'router_violations\t%s\n' "${router:-?}"
    printf 'gds\t%s\n' "${RES#"${REPO_DIR}/"}/6_final.gds"
    printf 'lyrdb\t%s\n' "${LYRDB#"${REPO_DIR}/"}"
    printf 'breakdown\t%s\n' "${CONTROL#"${REPO_DIR}/"}"
} > "${OUT}/control.txt"

step "numbers    ${OUT#"${REPO_DIR}/"}/control.txt"
step "baseline   ${CONTROL#"${REPO_DIR}/"}"

if [ "${total}" = 0 ]; then
    good "asap7/${REF} is CLEAN under this deck — ${design} in its own top cell."
    warn "So the deck and the LEF agree on this reference, and a design's own"
    warn "violations are its own. Attribute them to the floorplan, not the platform."
else
    warn "asap7/${REF}: ${total} violations under the same deck — ${design} in its OWN"
    warn "         routing, ${library} inside vendored ASAP7 cells."
    warn "         the router's verdict on the same routing: ${router:-?} violations"
    warn "         ORFS's own reference design does not pass ASAP7's own deck. Any rule"
    warn "         family listed here is the platform's, and tuning config.mk cannot fix it."
    printf '\n'
    awk -F'\t' '$1=="design-rule" { printf "    %-18s %3d  %s\n", $2, $3, substr($4,1,72) }' "${CONTROL}"
fi
}; exit
