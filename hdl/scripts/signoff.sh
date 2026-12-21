#!/usr/bin/env bash
#
# Signoff: three checks a routed GDS has to survive before "it hardens" means
# more than "yosys mapped it" (TODO #28).
#
#   hdl/scripts/signoff.sh                    # the default design, all three legs
#   hdl/scripts/signoff.sh --design fir       # a sibling design
#   hdl/scripts/signoff.sh --only drc         # one leg (repeatable)
#   hdl/scripts/signoff.sh --skip glsim       # all but one (repeatable)
#   hdl/scripts/signoff.sh --variant clk8000ps  # sign off an exploration, not base
#   hdl/scripts/signoff.sh --drc-deck metal   # only the router-violable DRC rules (#77)
#   hdl/scripts/signoff.sh --drc-deck metal --drc-engine tiled
#                                         # ...on every core, at the cost of the
#                                         # per-cell split and of comparability
#   hdl/scripts/signoff.sh --drc-deck front   # every other section minus ACTIVE.LUP.1, deep (#122)
#   hdl/scripts/signoff.sh --drc-deck near --drc-engine tiled
#                                         # front minus its two 1 mm rules, on every core (P-0007)
#   hdl/scripts/signoff.sh --drc-deck far     # GATE.AUX.2 and ACTIVE.AUX.3 alone, deep (P-0007)
#   hdl/scripts/signoff.sh --drc-deck lup     # ACTIVE.LUP.1 alone, its 30 um sizing grown
#                                         # stepwise: the deck's answer, in minutes (#122)
#   SIGNOFF_DRC_REUSE=1 hdl/scripts/signoff.sh  # a split-deck design: keep a deck's record
#                                         # whose generated deck and GDS have not changed
#   hdl/scripts/signoff.sh --dry-run          # print what each leg would run
#
# THE THREE LEGS, and what each one is worth:
#
#   drc    KLayout over 6_final.gds with ASAP7's OWN rule deck
#          (platforms/asap7/drc/asap7.lydrc), through ORFS's `make drc`.
#          INDEPENDENT of the `drc_violations` line in pnr.txt: that one is
#          TritonRoute grading its own routing off the abstract LEF, this one
#          reads the shapes that would go to a mask. They disagree.
#   lvs    KLayout LVS, `make lvs`. ASAP7 as vendored in ORFS 26Q2 ships NO
#          LVS deck -- KLAYOUT_LVS_FILE is unset and the Makefile writes
#          "LVS not supported on this platform" into 6_lvs.lvsdb -- so this
#          leg reports UNSUPPORTED, with ORFS's own answer as the evidence.
#          It is never reported as a pass. The gap is ACCEPTED rather than open
#          (TODO #75): hdl/README.md argues it once, this leg warns and points
#          there instead of re-arguing it every run. It still ASKS make for a
#          deck each time, so it starts running by itself if a tag ships one.
#   glsim  the routed netlist, simulated, against the design's own functional
#          gate -- the same golden model or C++ backend the RTL is checked
#          against, driven through 6_final.v plus ASAP7's behavioural cell
#          models. This is the link nothing in the repository had: every other
#          check compares one description of the design to another one made
#          BEFORE placement.
#
# THE DRC LEG IS CAPPED (TODO #123). KLayout runs through
# hdl/scripts/klayout-capped.sh: a transient systemd scope of its own,
# KLAYOUT_MEM_MAX (80G) of RAM and no swap, and the cap read back from inside the
# scope before KLayout starts -- a cap that is not in force is a `blocked` row,
# never an uncapped run. signoff.txt carries drc_mem_cap and drc_mem_peak, and a
# run the kernel ended at the cap is an `error` row that says so, with the peak.
# That is the answer to a full-deck run that paged 260 GB through this host over
# a day (2026-10-13): the deck that does not fit is the finding, and the levers
# are the deck's -- --drc-deck metal/front/near/far/lup, declared per design as
# `signoff-drc:` in design.yaml (#122) -- not a bigger cap.
#
# WHAT `glsim` COSTS AND WHY IT IS PER DESIGN. There is no general "simulate the
# netlist" -- a functional verdict needs stimulus and an oracle, and each design
# has its own. `fir` has VER-GOLD-001, an equality against a six-line integer
# convolution, so its whole VER-* suite is re-pointed at the routed netlist and
# re-run. A compute design's is a program replayed against its architecture
# model, and the design brings the harness that does it. A design with no oracle
# reports `n/a`, not a pass.
#
# WHICH IT IS IS NOT DECIDED HERE. `hdl/scripts/conform.sh --against pnr` is the
# one place that knows what a design's oracle is, and this leg calls it and
# reads the answer: exit 42 means there is none, and that is the `n/a`. A list
# of design names in this file would be a second address for the same fact, and
# the one that goes stale, because a design grows an oracle without editing
# signoff.
#
# THE STALENESS GATE, and why it is the first thing glsim does. A GDS is a
# snapshot of the RTL that was on disk when P&R started, and the RTL moves. On
# 2026-09-01 a routed netlist had 142 ports against the current
# RTL's 96 -- FETCH_WIDTH had gone 4 -> 2 underneath it (CON-WIDTH-001) -- so
# every number in pnr.txt described a design that no longer existed. Nothing
# said so, because make had been re-run before the RTL changed and had reported
# "up to date". Signing off a netlist that does not implement the current RTL is
# worse than not signing off at all, so glsim compares the two port lists first
# and refuses rather than guessing.
#
# EXIT CODES, and the split is lec.sh's:
#   0  every leg that could run, ran, and passed -- or the design meets THE
#      USER'S BAR (below), which is what "signed off" means on ASAP7
#   2  PARTIAL -- ran and could not sign the design off: DRC violations in its
#      own cells, glsim blocked by a stale netlist, a --skip, a layout that does
#      not close outside its noise floor. The stage produced real measurements;
#      it cannot conclude "signed off" from them. The last line of the console
#      and the `verdict` row in signoff.txt say which it was.
#
# THE USER'S BAR (user, 2026-12-14; hdl/README.md, "The signoff bar"). ASAP7 as vendored
# has no LVS deck, so three passing legs cannot happen here, and until that
# date a run in which everything checkable passed still exited 2. The bar is
# what "signed off" means on this platform instead, and the gate applies it to
# the record it just wrote:
#   - zero KLayout DRC violations in the design's OWN cells, over the full deck
#     in one deep run (the only record that attributes a violation to a cell);
#     the ones inside vendored ASAP7 cells are listed beside it, not excused
#     silently: they are in the console line, the `verdict_said` row and drc.tsv;
#   - LVS stated n/a with its reason -- the accepted `unsupported` (TODO #75);
#   - the routed netlist passes gate-level simulation;
#   - the layout closes OUTSIDE its noise floor: pnr's own `closure` row reads
#     `closes` (scripts/noise.py closure). `inside-noise` and `floor-unmeasured`
#     do not meet it -- a slack nobody can tell from the tool's noise is not a
#     closure to sign off.
# A run that meets it exits 0 and writes `verdict  SIGNED OFF (own cells; bar
# 2026-12-14)`. It is not the three-leg signoff: nothing checks that the GDS's
# connectivity is the netlist's, and the console says so every time.
#   1  FAIL -- the gate-level simulation DISAGREES with the model. That is a
#      disproof, not an unanswered question: the thing on the mask computes
#      something else, and every number after it is meaningless.
#
# Outputs land under <build>/signoff/, which is the design's own build root:
#   signoff.txt          the verdicts and their numbers, one TSV per line
#   drc.tsv              per-rule and per-cell breakdown of the lyrdb
#   drc-metal.{lyrdb,tsv}, asap7-metal.lydrc
#                        a --drc-deck metal run's own names (#77) — a subset
#                        answer never sits where the full deck's would be read
#   drc-metal-tiled.{lyrdb,tsv,log}, asap7-metal-tiled.lydrc
#                        and a --drc-engine tiled run's, for the same reason
#                        one step further in: its counts are per INSTANCE.
#                        The log is separate too — KLayout writes the lyrdb
#                        only on a complete deck, so a stopped run's log is
#                        the only record it leaves
#   drc-front.{lyrdb,tsv,log}, asap7-front.lydrc
#   drc-lup.{lyrdb,tsv,log}, asap7-lup.lydrc
#                        the two halves the rest of the deck splits into on a
#                        layout the full deck does not finish on (#122): every
#                        section but the metal stack minus the latch-up rule,
#                        deep; and the latch-up rule alone, grown stepwise.
#                        With drc-metal-tiled they cover all 266 rules
#   drc-near[-tiled].{lyrdb,tsv,log}, asap7-near[-tiled].lydrc
#   drc-far.{lyrdb,tsv,log}, asap7-far.lydrc
#                        front again, in two (P-0007): far is the two rules
#                        that reach 1 mm (GATE.AUX.2, ACTIVE.AUX.3), deep;
#                        near is the other 97, which reach under 1 um and so
#                        can tile. near + far is front, rule for rule
#   signoff-<deck>[-tiled].txt
#                        a subset run's record. Only the full deck writes
#                        signoff.txt, for the reason the lyrdb names follow
#   glsim/               the gate-level harness and its log
#
# -- and under <build>/signoff/<variant>/ for a --variant run, because those three
# names are the LEG's and not the variant's. `base` keeps the flat directory it has
# always had; anything else gets one of its own, so signing off an exploration can
# never publish a 10 ns design's DRC under the 1 ns design's name. Same rule
# pnr.sh keeps for pnr.txt, and for the same reason.
#
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[signoff] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[signoff]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[signoff] warn:\033[0m %s\n' "$*" >&2; }
good() { printf '\033[32m[signoff]\033[0m %s\n' "$*"; }
bad()  { printf '\033[31m[signoff]\033[0m %s\n' "$*"; }
# among <word> <list...>: is <word> one of <list>? Not `printf | grep -q`: under
# pipefail a grep that exits on its first match can leave printf writing into a
# closed pipe, and the SIGPIPE fails the test -- a leg the record has read as
# absent, about once in a thousand on a loaded host (P-0036).
among() { local w=$1 e; shift; for e in "$@"; do [ "${e}" = "${w}" ] && return 0; done; return 1; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${REPO_DIR}/hdl/scripts/verdict.sh"      # the 0 / 2 / 42 convention, and the record check

DESIGN="${DESIGN:-fir}"
ORFS="${ORFS_DIR}"
VARIANT=base
DRY=0
DRC_DECK=full
DRC_DECK_GIVEN=0
DRC_ENGINE=deep
ALL_LEGS=(drc lvs glsim)
ONLY=()
SKIP=()
# A trace harness caps cycles; a gate-level run and an RTL run have to use the
# same cap, or they are not the same experiment.
GLSIM_CYCLES="${GLSIM_CYCLES:-${CYCLES:-20000}}"

while [ $# -gt 0 ]; do
    case "$1" in
        --design)  DESIGN=${2:?--design needs a name}; shift 2 ;;
        --variant) VARIANT=${2:?--variant needs a name}; shift 2 ;;
        --only)    ONLY+=("${2:?--only needs a leg}"); shift 2 ;;
        --skip)    SKIP+=("${2:?--skip needs a leg}"); shift 2 ;;
        --drc-deck) DRC_DECK=${2:?--drc-deck needs full, metal, front, near, far or lup}; DRC_DECK_GIVEN=1; shift 2 ;;
        --drc-engine) DRC_ENGINE=${2:?--drc-engine needs deep or tiled}; shift 2 ;;
        --cycles)  GLSIM_CYCLES=${2:?--cycles needs a number}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *)         die "unknown argument $1 (try --help)" ;;
    esac
done

for l in "${ONLY[@]:-}" "${SKIP[@]:-}"; do
    [ -z "${l}" ] && continue
    among "${l}" "${ALL_LEGS[@]}" \
        || die "no such leg: ${l} (legs: ${ALL_LEGS[*]})"
done
case "${DRC_DECK}" in full|metal|front|near|far|lup) ;; *) die "no such DRC deck: ${DRC_DECK} (full, metal, front, near, far or lup)" ;; esac
case "${DRC_ENGINE}" in deep|tiled) ;; *) die "no such DRC engine: ${DRC_ENGINE} (deep or tiled)" ;; esac
# The tiled engine is a property of a GENERATED deck, and only a subset deck is
# one. Asking for it over the vendored deck would be asking this script to edit
# the platform's file, which drc_subset.py exists not to do -- and the full deck
# could not be tiled correctly anyway: its longest reach is 1 mm. Which engine a
# subset takes is not a free choice either, and each refusal names why:
#   metal  deep or tiled -- the metal stack reaches 1 um, the deck's own border
#   front  deep only -- GATE.AUX.2 reaches 1 mm, and no tile border covers that
#   near   deep or tiled -- front without the two 1 mm rules reaches 1 um
#   far    deep only -- it IS the two 1 mm rules (GATE.AUX.2, ACTIVE.AUX.3)
#   lup    deep only, grown stepwise -- the deck's own expression ran 24 h past
#          260 GB deep, and tiled with its 30 um border it died at a 70G cap in
#          146 s holding 11 M clipped pieces (#122, #123)
case "${DRC_DECK}:${DRC_ENGINE}" in
    full:tiled)  die "--drc-engine tiled needs a generated deck (--drc-deck metal): the engine is written into the subset deck, not into the platform's own" ;;
    front:tiled) die "--drc-deck front runs deep only: GATE.AUX.2 reaches 1 mm (gate.sized(1.dbu,1.mm)), and no tile border covers that — --drc-deck near tiles the rest" ;;
    far:tiled)   die "--drc-deck far runs deep only: GATE.AUX.2 and ACTIVE.AUX.3 reach 1 mm, and no tile border covers that" ;;
    lup:tiled)   die "--drc-deck lup runs deep, grown stepwise: tiled with its 30 um border it died at a 70G cap in 146 s on cva6-ara (#122)" ;;
esac
# One tag names everything a subset run writes -- its deck, its report, its log
# and its record -- so none of it can sit where the full deck's would be read.
DRC_TAG=""
if [ "${DRC_DECK}" != full ]; then
    DRC_TAG="${DRC_DECK}"
    [ "${DRC_ENGINE}" = tiled ] && DRC_TAG="${DRC_TAG}-tiled"
fi

wanted() {
    local leg="$1"
    if [ "${#ONLY[@]}" -gt 0 ]; then
        among "${leg}" "${ONLY[@]}" || return 1
    fi
    if [ "${#SKIP[@]}" -gt 0 ]; then
        among "${leg}" "${SKIP[@]}" && return 1
    fi
    return 0
}

eval "$("${PYTHON:-python3}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no such design: ${DESIGN} (try scripts/flow.sh --designs)"
[ "${DESIGN_HAS_RTL:-0}" = 1 ] || die "${DESIGN} has no RTL, so nothing was routed"

TOP="${DESIGN_TOP}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
CONFIG="${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk"
WORK="${BUILD}/pnr"
OUT="${BUILD}/signoff"
[ "${VARIANT}" = base ] || OUT="${BUILD}/signoff/${VARIANT}"
RES="${WORK}/results/asap7/${TOP}/${VARIANT}"
RPT="${WORK}/reports/asap7/${TOP}/${VARIANT}"
GDS="${RES}/6_final.gds"
GATE_V="${RES}/6_final.v"
RTL_V="${BUILD}/${TOP}.v"
# A design that vendors its RTL has no emitted <top>.v; the staleness gate reads
# the vendored file that declares the top module instead. Looked for rather than
# named, because the design already says which sources it has (pnr/config.mk) and
# a second path here would be the one that goes stale (#121).
if [ "${DESIGN_HAS_IMPL:-0}" != 1 ]; then
    RTL_V=$(grep -rlE --include='*.sv' --include='*.v' --exclude-dir=build \
                "^[[:space:]]*module[[:space:]]+${DESIGN_TOP}([^A-Za-z0-9_$]|$)" \
                "${REPO_DIR}/${DESIGN_DIR}" 2>/dev/null | head -1 || true)
    # `|| true`: under pipefail a grep that finds nothing ended the whole script
    # here, silently and with exit 1, before any leg ran -- h264's DRC of a
    # routed variant with no pyCircuit source written. The line below is the
    # answer for that case, and only glsim reads it.
    RTL_V="${RTL_V:-${REPO_DIR}/${DESIGN_DIR}/<no file declares module ${DESIGN_TOP}>}"
fi
CELLS="${ORFS_DIR}/platforms/asap7/verilog/stdcell"

[ -d "${ORFS}" ]   || die "no ORFS at ${ORFS#"${REPO_DIR}/"} — git submodule update --init toolchains/openroad"
[ -f "${CONFIG}" ] || die "no ${CONFIG#"${REPO_DIR}/"} — this design has no P&R config, so it has never been routed"
[ -f "${GDS}" ]    || die "no ${GDS#"${REPO_DIR}/"} — run hdl/scripts/pnr.sh --design ${DESIGN} first"
[ -f "${GATE_V}" ] || die "no ${GATE_V#"${REPO_DIR}/"} — the routed netlist is what glsim simulates"

mkdir -p "${OUT}"
# A subset run's record carries the subset's tag, so signoff.txt stays the full
# deck's and one half of a split deck can never be read as the whole (#122).
SIGNOFF_TXT="${OUT}/signoff${DRC_TAG:+-${DRC_TAG}}.txt"

step "design   ${DESIGN} · top ${TOP} · variant ${VARIANT}"
step "gds      ${GDS#"${REPO_DIR}/"} ($(du -h "${GDS}" | cut -f1))"
step "netlist  ${GATE_V#"${REPO_DIR}/"} ($(grep -cE '^[[:space:]]*[A-Za-z_][A-Za-z0-9_]*[[:space:]]+\S+[[:space:]]*\(' "${GATE_V}" || true) cell instances)"
step "out      ${OUT#"${REPO_DIR}/"}"

# Every leg records (verdict, seconds, note) here and signoff.txt is written from
# it at the end. One place decides the exit code, and it reads the same rows the
# file publishes -- pnr.sh's rule, for the same reason: a gate and a report that
# derive their answers separately can drift into disagreeing.
declare -A VERDICT NOTE SECS
declare -a EXTRA_ROWS=()
record() { VERDICT["$1"]="$2"; SECS["$1"]="${3:-0}"; NOTE["$1"]="${4:-}"; }

# Tool paths travel as make COMMAND-LINE arguments, never as environment: ORFS's
# UNSET_AND_MAKE unsets ~250 exported variables and re-passes only
# COMMAND_LINE_ARGS, so an exported KLAYOUT_CMD is discarded and the stage falls
# back to `command -v klayout` -- which on this host is /usr/bin's 0.30.7 rather
# than the 0.28.12 TODO #15 qualified. pnr.sh learned this the same way.
# ISSUE_VARIABLES: emptied for the reason hdl/scripts/pnr.sh gives (a 128 KiB exec limit).
make_args=(
    -C "${ORFS}"
    DESIGN_CONFIG="${CONFIG}"
    WORK_HOME="${WORK}"
    -j 1
    ISSUE_VARIABLES=
    # Signoff checks the layout on disk and never makes a new one. `drc` and
    # `lvs` hang off 6_final.gds and 6_final.v, and those off the whole pnr
    # chain, so one P&R input with a newer mtime -- a later commit to a
    # floorplan script, or just a checkout -- had `make drc` re-route the design
    # first: on cva6-ara that was floorplan through finish, a day of tool time,
    # over the layout this stage was asked to sign off (#121). `-o` holds both
    # files old, so make remakes neither them nor anything they depend on.
    -o "${GDS}"
    -o "${GATE_V}"
)
# ...and that same hold is why make can no longer judge a signoff product
# stale. Under `-o` the GDS is never newer than anything, so a 6_drc.lyrdb
# from an earlier layout read as up to date and `make drc` kept it: the
# record answered for a GDS it was not made from (#144b). Each product is
# compared here against the files actually named instead, and one older than
# any of them is removed so make has to remake it. Equal times are current,
# as they are to make.
drop_stale() {  # <product> <source>... — rm the product if a source is newer
    local product="$1" src
    shift
    [ -e "${product}" ] || return 0
    for src in "$@"; do
        if [ "${src}" -nt "${product}" ]; then
            step "stale    ${product#"${REPO_DIR}/"} is older than ${src#"${REPO_DIR}/"} — removed, so it is remade"
            rm -f "${product}"
            return 0
        fi
    done
}
# Signoff's ORFS targets run OpenROAD too, and ORFS defaults NUM_CORES to every
# core; PNR_CORES (scripts/flow.sh --cores) caps it here as it does in pnr.sh.
[ -n "${PNR_CORES:-}" ]    && make_args+=(NUM_CORES="${PNR_CORES}")
[ -n "${OPENROAD_EXE:-}" ] && make_args+=(OPENROAD_EXE="${OPENROAD_EXE}")
[ -n "${YOSYS_EXE:-}" ]    && make_args+=(YOSYS_EXE="${YOSYS_EXE}")
[ -n "${OPENSTA_EXE:-}" ]  && make_args+=(OPENSTA_EXE="${OPENSTA_EXE}")
# KLayout runs under a memory cap it cannot outgrow (hdl/scripts/klayout-capped.sh,
# TODO #123): the real binary travels as KLAYOUT_BIN -- a KLAYOUT* name, which
# UNSET_AND_MAKE keeps -- and KLAYOUT_CMD, the thing ORFS and this script launch,
# is the wrapper. Always passed: a host with no KLayout is the leg's `blocked`
# row below, asked of the wrapper, not ORFS's fallback to whatever PATH has.
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"
KLAYOUT_CMD="${HERE}/klayout-capped.sh"
make_args+=(KLAYOUT_CMD="${KLAYOUT_CMD}")
[ "${VARIANT}" = base ]    || make_args+=(FLOW_VARIANT="${VARIANT}")
# ASAP7's corner temperatures as its liberties state them, as pnr.sh passes them:
# ORFS's platforms/asap7/config.mk swaps TC and BC (hdl/scripts/tech-keys.sh
# orfs_temperature_args says why, and that nothing in ORFS reads them yet).
. "${HERE}/tech-keys.sh"
while IFS= read -r _t; do make_args+=("${_t}"); done \
    < <(orfs_temperature_args "${ORFS}/platforms/asap7")

# A tile size for THIS die, in um: the die's own width over sqrt(4 x threads),
# so the layout is about four tiles per thread. Reads the DEF the same run
# routed rather than the GDS, because DIEAREA and UNITS are two lines of text
# there and a GDS would have to be parsed. Falls back to 20 um if either line is
# missing -- a wrong tile costs time, never correctness; the border does that.
drc_tile_um() {
    local threads=${1:-8} def="${RES}/6_final.def"
    awk -v threads="${threads}" '
        /^UNITS DISTANCE MICRONS/ { units = $4 }
        /^DIEAREA/ { for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+$/) { x = $i }
                     found = 1; exit }
        END {
            if (!found || !units || !x) { print 20; exit }
            um = x / units
            t = um / sqrt(4 * threads)
            if (t < 2)   t = 2
            if (t > 100) t = 100
            printf "%.0f\n", t
        }' "${def}" 2>/dev/null || echo 20
}

# What the capped launch reported, read back out of the leg's own log
# (hdl/scripts/klayout-capped.sh, #123): the `done` line carries the scope's
# memory.peak against the cap and whether the kernel killed at it, and a
# `refused` line means KLayout never started because no cap could be put in
# force. Sets DRC_PEAK_GIB, DRC_CAP_HIT and DRC_REFUSED, and records the peak
# as a row of signoff.txt beside the cap, so the cost of a DRC run is on the
# record whether or not the run finished.
drc_cost_from() {
    local log="$1" done_line peak oom
    DRC_PEAK_GIB=""; DRC_CAP_HIT=0; DRC_REFUSED=""
    done_line=$(grep -F '[klayout-capped] done ' "${log}" 2>/dev/null | tail -1 || true)
    if [ -n "${done_line}" ]; then
        peak=$(sed -nE 's/.* peak_bytes=([0-9]+).*/\1/p' <<< "${done_line}")
        oom=$(sed -nE 's/.* oom_kill=([0-9]+).*/\1/p' <<< "${done_line}")
        DRC_PEAK_GIB=$(awk -v b="${peak:-0}" 'BEGIN { printf "%.1f", b / 1073741824 }')
        [ "${oom:-0}" -gt 0 ] && DRC_CAP_HIT=1
        EXTRA_ROWS+=("drc_mem_peak	${DRC_PEAK_GIB} GiB — the scope's memory.peak, under a ${mem_cap:-?} cap")
    fi
    DRC_REFUSED=$(grep -F '[klayout-capped] refused: ' "${log}" 2>/dev/null | tail -1 \
                      | sed 's/^\[klayout-capped\] refused: //' || true)
}

# ---------------------------------------------------------------- leg: drc ---
#
# EVERY RUN BELOW IS CAPPED. KLayout is launched through klayout-capped.sh: a
# transient systemd scope of its own with MemoryMax=${KLAYOUT_MEM_MAX:-80G} and
# no swap, the cap read back from inside the scope before KLayout starts, and
# the scope's peak read after. On 2026-10-12/13 the full deck over cva6-ara's
# 1.3 GB GDS ran 24 h and had to be killed by hand at more than 260 GB -- this
# host's user slice caps RAM at 80 GiB and swap at nothing, so an uncapped
# KLayout is paged, together with every neighbour, rather than stopped (#123).
# A kill at the cap is recorded as such, with the peak; it means the deck does
# not fit, and the levers are the two flags below, not the cap.
#
# ORFS's `make drc` runs KLayout over the merged GDS with the platform's own
# .lydrc. That deck is the PDK's, not ours, and it reads the drawn shapes --
# which is the whole point. pnr.txt's `drc_violations` counts what TritonRoute
# found while routing against an abstract LEF; a cell's interior is a black box
# there and the mask shapes are not consulted at all. The two numbers answer
# different questions and this repository had only the easier one.
#
# The lyrdb names the CELL each violation sits in, and that split is the first
# thing a reader needs: a violation inside DFFHQNx1_ASAP7_75t_R is in the
# vendor's cell GDS and is present in every design that instantiates it, while
# one in the top cell is ours. Both are counted, neither is hidden, and
# signoff.txt carries the split so a number can never be quoted without it.
#
# `--drc-deck metal` runs a SUBSET: only the metal-stack sections (M1..M9,
# V0..V9) — the rules a router can actually violate. It exists because the full
# deck does not converge on a 181 MB GDS on a workstation (#77): the
# run dies inside ACTIVE.LUP.1, the latch-up rule, which sizes every ACTIVE
# polygon by 30 um and asks for non-interaction — on a die a few hundred um
# across that is quadratic, and memory grows past 29 GiB with no end in sight
# (and on cva6-ara's 1.3 GB GDS, 2026-10-13: 24 h and more than 260 GB through
# swap inside that one rule's `not_interacting`, before a hand killed it -- #123).
# The dropped front-end rules read layers only the vendored cells draw, so their
# verdict is the cell library's, identical in every design, and already measured
# where the full deck runs (fir, and ORFS's own gcd — #76). The subset is
# GENERATED from the platform's own deck by drc_subset.py, never hand-copied,
# and its lyrdb + this record both name the scope: a subset verdict is recorded
# as clean-subset, never as the leg's pass. Validated on fir6_top: every kept
# rule reports the same violations as the full deck (one vendored-cell item
# moves between deep-mode cell variants, which is accounting, not geometry).
#
# `--drc-engine tiled` asks drc_subset.py for the same subset with the deck's
# dead engine block rewritten: KLayout's `deep` neither tiles nor threads, so the
# `tiles(1000.um)` and `threads(8)` beside it never received any work, and a
# workstation ran the deck on one of its cores. Flat with a tile small enough to
# cut the die does thread: this leg end to end over fir6_top's clk500ps GDS takes
# 22 s tiled against 92 s deep, at about 1870 % CPU.
#
# It holds at scale: on a 337 090-instance ASAP7 layout it reached the V1/M1
# enclosure rule in 260 s of wall where the deep engine took 1 038 s over the
# same ten deck lines -- 4x, on a layer that is 15 758 475 drawn polygons and
# 3 825 hierarchical ones, so the cores win even where the hierarchy is worth
# four thousand to one.
#
# It is NOT the default, because it is a DIFFERENT ANSWER. A violation inside a
# cell instantiated N times is one item to the deep engine and N to the flat one,
# and the flat one names the top cell for every item -- 26 against 1743 on
# fir6_top, agreeing exactly on the rules whose violations really are in the top
# cell and multiplying by the placement count on the rest. So the
# design-versus-library split below CANNOT be made from a tiled run, and a tiled
# total is not comparable with any deep total in this repository. That is in the
# generated deck's report title and in signoff.txt's drc_engine row, so no lyrdb
# here can be read as the other engine's answer.
#
# READING THE TWO LOGS: KLayout's verbose `Elapsed:` is wall time under deep (one
# thread) and aggregated THREAD time under tiled, so the two are not comparable
# line for line -- 2 311 s of it fitted inside those 260 s of wall. Time a tiled
# run from outside, never by summing its log.
leg_drc() {
    local t0=${SECONDS}
    local lyrdb="${RPT}/6_drc.lyrdb"
    local deck="${ORFS}/platforms/asap7/drc/asap7.lydrc"
    local scope=""
    local tsv="${OUT}/drc.tsv"

    # V0 is IN. `^[MV][1-9]$` was the first cut and it excluded V0 — 13 rules,
    # among them V0.M1.EN.1, the exact analogue of the V1 enclosure rule that
    # this subset's longest run died inside, over a via layer the router
    # contributes to on every design. "The rules a router can violate" has to
    # include them. Measured cost on fir6_top: 165 rules against 152, 72.9 s
    # against 60.1 s deep, and no violation either engine had not already found.
    local keep_sections='^(M[1-9]|V[0-9])$'
    # The deck split (#122). On a layout the full deck does not finish on, its
    # 266 rules are covered by three generated decks, each on the engine it
    # needs, and the three records together are the DRC answer -- no single
    # lyrdb is:
    #   metal  M1..M9/V0..V9, tiled: the rules a router can violate (#77)
    #   front  every other section minus ACTIVE.LUP.1, deep: the cell library's
    #          rules, which converge hierarchically (52 GB and 5.5 h to the end
    #          of ACTIVE on 947 453 instances) and whose counts split design
    #          from library
    #   lup    ACTIVE.LUP.1 alone, its 30 um sizing grown stepwise
    #          (drc_subset.py --grow-stepwise): the deck's expression sizes 3.3 M
    #          MOS rectangles by 30 um at once, and the overlap of those squares
    #          is what no engine finished -- 24 h past 260 GB deep, 70G in 146 s
    #          tiled. Grown in doubling steps with a merge after each it is the
    #          same union (scripts/tests/test_drc_subset.py proves the answer
    #          against the vendored rule), in 541 s at 8.6 GiB on cva6-ara.
    #   near   front minus GATE.AUX.2 and ACTIVE.AUX.3, deep or tiled
    #   far    GATE.AUX.2 and ACTIVE.AUX.3 alone, deep
    #          front in two (P-0007). On cva6-ara the deep engine flattened
    #          front's derived layers and ran single-threaded for 3 d 9 h without
    #          finishing; only these two rules reach further than a 1 um tile
    #          border, so near tiles on every core and far stays deep, where it
    #          finished (GATE.AUX.2 in 71 min, both 0 violations, 2026-10-24/25).
    local -a subset_args=() border_args=()
    local label="" what=""
    case "${DRC_DECK}" in
        metal) subset_args=(--keep-sections "${keep_sections}")
               label="metal-stack subset"; what="sections M1..M9/V0..V9" ;;
        front) subset_args=(--keep-sections '^(?!(M[1-9]|V[0-9])$)' --drop-rule ACTIVE.LUP.1)
               label="front-end subset"; what="every section but M1..M9/V0..V9, minus ACTIVE.LUP.1" ;;
        near)  subset_args=(--keep-sections '^(?!(M[1-9]|V[0-9])$)' --drop-rule ACTIVE.LUP.1
                            --drop-rule GATE.AUX.2 --drop-rule ACTIVE.AUX.3)
               label="front-end subset, short reach"; what="front minus GATE.AUX.2 and ACTIVE.AUX.3" ;;
        far)   subset_args=(--keep-rule GATE.AUX.2 --keep-rule ACTIVE.AUX.3)
               label="front-end 1 mm rules"; what="GATE.AUX.2 and ACTIVE.AUX.3 alone" ;;
        lup)   subset_args=(--keep-rule ACTIVE.LUP.1 --grow-stepwise)
               label="latch-up rule alone"; what="ACTIVE.LUP.1 alone, grown stepwise" ;;
    esac
    local subset_name="asap7-${DRC_TAG}" report_name="drc-${DRC_TAG}" log_name="drc-${DRC_TAG}.log"
    local -a engine_args=()
    local tile_um=""
    if [ "${DRC_ENGINE}" = tiled ]; then
        # The tile has to be sized to THIS die, which is the mistake the vendored
        # deck makes: it asks for 1 mm tiles, and every die in this repository is
        # smaller than one, so tiling cut it into a single tile and nothing was
        # ever shared out. Aim for ~4 tiles per thread so no thread runs dry near
        # the end, from the DEF's own DIEAREA, and clamp: under ~2 um the border
        # is most of the tile, over 100 um there is nothing left to divide.
        tile_um=$(drc_tile_um "${DRC_THREADS:-$(nproc 2>/dev/null || echo 8)}")
        engine_args=(--engine tiled --tile-um "${DRC_TILE_UM:-${tile_um}}" ${border_args[@]+"${border_args[@]}"})
        [ -n "${DRC_THREADS:-}" ] && engine_args+=(--threads "${DRC_THREADS}")
    fi

    if [ "${DRY}" = 1 ]; then
        if [ "${DRC_DECK}" != full ]; then
            printf '\033[35m  $\033[0m %s\n' "drc_subset.py ${deck#"${REPO_DIR}/"} ${OUT#"${REPO_DIR}/"}/${subset_name}.lydrc ${subset_args[*]} ${engine_args[*]-}"
            printf '\033[35m  $\033[0m %s\n' "KLAYOUT_MEM_MAX=$("${KLAYOUT_CMD}" --cap) hdl/scripts/klayout-capped.sh -zz -rd in_gds=${GDS#"${REPO_DIR}/"} -rd report_file=${OUT#"${REPO_DIR}/"}/${report_name}.lyrdb -r ${OUT#"${REPO_DIR}/"}/${subset_name}.lydrc"
        else
            printf '\033[35m  $\033[0m %s\n' "make ${make_args[*]} drc"
        fi
        record drc dry 0 "--dry-run"
        return 0
    fi
    if ! "${KLAYOUT_CMD}" --resolve >/dev/null 2>&1; then
        record drc blocked 0 "no klayout — set KLAYOUT_CMD in hdl/scripts/local.env (TODO #15 pins 0.28.12)"
        warn "DRC needs KLayout and none is configured"
        return 0
    fi
    local mem_cap
    mem_cap=$("${KLAYOUT_CMD}" --cap)
    EXTRA_ROWS+=("drc_mem_cap	${mem_cap} of RAM and no swap — hdl/scripts/klayout-capped.sh, KLAYOUT_MEM_MAX (#123)")

    local rc=0
    if [ "${DRC_DECK}" != full ]; then
        # Not through `make drc`: ORFS writes every deck's report to the one
        # name 6_drc.lyrdb, and a subset answer must never sit where the full
        # deck's would be read. The subset runs out of the signoff directory
        # under its own names, and the ORFS tree keeps only full-deck evidence.
        local subset="${OUT}/${subset_name}.lydrc" kept dropped
        lyrdb="${OUT}/${report_name}.lyrdb"
        tsv="${OUT}/${report_name}.tsv"
        local counts
        counts=$("${PYTHON:-python3}" "${HERE}/drc_subset.py" "${deck}" "${subset}.new" \
                     "${subset_args[@]}" ${engine_args[@]+"${engine_args[@]}"}) || {
            record drc error $((SECONDS - t0)) "drc_subset.py could not derive the ${label} (${what}) from ${deck#"${REPO_DIR}/"}"
            return 0
        }
        # SIGNOFF_DRC_REUSE=1 (#122): a deck run takes hours on a large layout, so a
        # split-deck signoff may keep a deck's record instead of re-running it --
        # but only when the deck generated NOW is byte-identical to the one that
        # ran, the report is newer than the GDS it checked, and the record's
        # verdict is an answer (violations or clean-subset, never an error).
        # Anything else re-runs. The parent says which decks it kept, and when.
        if [ "${SIGNOFF_DRC_REUSE:-0}" = 1 ] && [ -f "${subset}" ] && cmp -s "${subset}" "${subset}.new" \
           && [ -f "${lyrdb}" ] && [ "${lyrdb}" -nt "${GDS}" ] && [ -f "${SIGNOFF_TXT}" ] \
           && awk -F'\t' '$1 == "drc" { ok = ($2 == "violations" || $2 == "clean-subset") } END { exit !ok }' "${SIGNOFF_TXT}"; then
            rm -f "${subset}.new"
            step "drc      REUSED — ${SIGNOFF_TXT#"${REPO_DIR}/"} (report of $(date -r "${lyrdb}" '+%F %H:%M')), its deck unchanged"
            exit 0
        fi
        mv -f "${subset}.new" "${subset}"
        read -r kept dropped <<< "${counts}"
        scope="${label}, ${kept} of $((kept + dropped)) rules: "
        EXTRA_ROWS+=("drc_deck	${subset#"${REPO_DIR}/"} — ${kept} of $((kept + dropped)) rules (${what}), generated from ${deck#"${REPO_DIR}/"} (#77, #122)")
        if [ "${DRC_ENGINE}" = tiled ]; then
            scope="${label}, TILED, ${kept} of $((kept + dropped)) rules: "
            EXTRA_ROWS+=("drc_engine	tiled — flat, ${DRC_TILE_UM:-${tile_um}} um tiles, ${border_args[1]:-1} um border, ${DRC_THREADS:-$(nproc 2>/dev/null || echo 8)} threads; counts are PER INSTANCE and no cell attribution is possible. Not comparable with a deep run.")
            step "drc      KLayout over the GDS with the ${label}, TILED (${kept} of $((kept + dropped)) rules — #77), capped at ${mem_cap}"
        else
            EXTRA_ROWS+=("drc_engine	deep — the deck's own, hierarchical, one core; counts are per cell variant")
            step "drc      KLayout over the GDS with the ${label} (${kept} of $((kept + dropped)) rules — #77), capped at ${mem_cap}"
        fi
        # The tiled run keeps its own log. KLayout writes the .lyrdb only when the
        # whole deck completes, so for a run that is stopped the verbose log is
        # the ONLY evidence of what it had already measured -- and a second run
        # landing on the first one's drc.log would destroy exactly that.
        { "${KLAYOUT_CMD}" -v && \
          "${KLAYOUT_CMD}" -zz -rd in_gds="${GDS}" \
              -rd report_file="${lyrdb}" -r "${subset}"; } \
              > "${OUT}/${log_name}" 2>&1 || rc=$?
    else
        EXTRA_ROWS+=("drc_deck	${deck#"${REPO_DIR}/"} — the platform's full deck")
        step "drc      make drc — KLayout over the GDS with platforms/asap7/drc/asap7.lydrc, capped at ${mem_cap}"
        drop_stale "${lyrdb}" "${GDS}"
        make "${make_args[@]}" drc > "${OUT}/drc.log" 2>&1 || rc=$?
    fi
    local secs=$((SECONDS - t0))
    drc_cost_from "${OUT}/${log_name}"
    if [ "${rc}" != 0 ] || [ ! -f "${lyrdb}" ]; then
        if [ -n "${DRC_REFUSED}" ]; then
            record drc blocked "${secs}" "KLayout was not started — ${DRC_REFUSED}"
            bad "DRC did not run: no memory cap could be put in force, and KLayout is never run without one (#123)"
            bad "         ${DRC_REFUSED}"
        elif [ "${DRC_CAP_HIT}" = 1 ]; then
            record drc error "${secs}" "KLayout was KILLED at its ${mem_cap} memory cap after ${secs} s (peak ${DRC_PEAK_GIB} GiB) — the deck does not fit this host; see ${OUT#"${REPO_DIR}/"}/${log_name}"
            bad "DRC was killed at the ${mem_cap} memory cap after ${secs} s, peak ${DRC_PEAK_GIB} GiB — the deck does not fit this host (#123)"
            if [ "${DRC_DECK}" = full ]; then
                bad "         the levers are the deck's: --drc-deck metal/front/lup, --drc-engine tiled (#77, #122 — three decks that cover every rule); raise KLAYOUT_MEM_MAX only if the host can give it"
            else
                bad "         that was already the subset${DRC_ENGINE:+, ${DRC_ENGINE}}: the deck has to shrink further, or the host has to give more (KLAYOUT_MEM_MAX)"
            fi
        else
            record drc error "${secs}" "the DRC run exited ${rc}; see ${OUT#"${REPO_DIR}/"}/${log_name}"
            bad "DRC did not produce a report database (exited ${rc})"
        fi
        return 0
    fi

    # The report is XML and the counts have to come out of <item> elements, not
    # out of a grep for <value>: ORFS's own count does the latter and would drift
    # the moment a rule reports two shapes for one violation. drc_breakdown.py
    # does the parsing, and drc-control.sh calls the SAME parser on the
    # platform's own reference design -- an attribution is worth nothing if the
    # two sides were counted differently (TODO #76).
    #
    # The baseline is optional and its absence is not an error: it names the rule
    # families ORFS's own asap7/gcd violates under this same deck, so each of
    # this design's families can be labelled `platform` or `design-only`. Without
    # it the split is still reported, just unattributed -- run
    # hdl/scripts/drc-control.sh (~90 s) to earn the attribution.
    local baseline="${REPO_DIR}/build/asap7-drc/gcd/control.tsv"
    local counts
    local -a breakdown_args=("${lyrdb}" "${TOP}" "${tsv}" --baseline "${baseline}")
    [ "${DRC_ENGINE}" = tiled ] && breakdown_args+=(--flat-engine)
    counts=$("${PYTHON:-python3}" "${HERE}/drc_breakdown.py" "${breakdown_args[@]}") || {
        record drc error $((SECONDS - t0)) \
            "drc_breakdown.py could not read ${lyrdb#"${REPO_DIR}/"}"
        bad "DRC ran but its report could not be parsed"
        return 0
    }
    # FIVE reads over a stream that is ONE line when no baseline was found --
    # the four attribution lines are printed only when drc-control.sh has been
    # run. `read` returns 1 at EOF, and under `set -e` that ended the whole
    # script here, silently: the lyrdb and drc.tsv were on disk, the console
    # stopped mid-leg, and signoff.txt -- written after every leg -- was never
    # written at all, so the run had no record and no verdict while the work
    # behind both had actually been done. `|| true` is the statement that a
    # short stream is the DOCUMENTED case: the unread variables stay empty and
    # `[ -n "${ref:-}" ]` below takes the unattributed branch by itself.
    local total design library shared only ref platform_families unmatched_families
    { read -r total design library
      read -r shared only
      IFS=$'\t' read -r _ ref
      IFS=$'\t' read -r _ platform_families
      IFS=$'\t' read -r _ unmatched_families
    } <<< "${counts}" || true
    # ...but the FIRST line is not optional, and `|| true` would swallow its
    # absence too. A non-numeric total means the parser printed something this
    # reader does not understand, which is an error to record, not to guess at.
    case "${total:-}" in
        ''|*[!0-9]*)
            record drc error $((SECONDS - t0)) \
                "drc_breakdown.py printed no violation count for ${lyrdb#"${REPO_DIR}/"}"
            bad "DRC ran but its report could not be parsed"
            return 0 ;;
    esac
    EXTRA_ROWS+=("drc_violations_total	${total}")
    # `-` under the tiled engine, and that is drc_breakdown.py's answer, not a
    # missing value: a flat report names the top cell for every item, so the
    # split is UNKNOWN rather than "none of them are the library's".
    EXTRA_ROWS+=("drc_violations_design	${design}")
    EXTRA_ROWS+=("drc_violations_library	${library}")
    EXTRA_ROWS+=("drc_report	${lyrdb#"${REPO_DIR}/"}")
    if [ -n "${ref:-}" ]; then
        EXTRA_ROWS+=("drc_control_reference	${ref}")
        EXTRA_ROWS+=("drc_families_platform	${platform_families:--}")
        EXTRA_ROWS+=("drc_families_unmatched	${unmatched_families:--}")
    fi
    if [ "${total}" = 0 ] && [ "${DRC_DECK}" != full ]; then
        # A clean subset is NOT the leg's pass: the dropped rules did not run
        # (101 of the deck's 266 at the sections the metal deck keeps). The
        # verdict lands in the gate's catch-all, so the exit code stays 2 and
        # nothing downstream can read this record as the full deck's answer.
        record drc clean-subset "${secs}" \
            "0 violations from the ${label} — the other ${dropped} rules did not run on this design (#77)"
        good "drc      0 violations from the ${label} — not the full deck's answer (#77)"
    elif [ "${total}" = 0 ]; then
        record drc pass "${secs}" "0 violations from asap7.lydrc over the drawn shapes"
        good "drc      0 violations — ASAP7's own deck, over the GDS"
    else
        local split="${design} in ${TOP}, ${library} inside vendored cells"
        [ "${DRC_ENGINE}" = tiled ] \
            && split="counted PER INSTANCE; the flat engine cannot say which are the library's"
        record drc violations "${secs}" "${scope}${total} violations (${split})"
        if [ "${DRC_DECK}" != full ]; then
            warn "drc      ${total} violations from the ${label^^} of asap7.lydrc — ${split}"
            warn "         the other ${dropped} rules did not run on this design (#77)"
            [ "${DRC_ENGINE}" = tiled ] \
                && warn "         tiled engine: not comparable with a deep run's total (#77)"
        else
            warn "drc      ${total} violations from asap7.lydrc — ${design} in ${TOP}, ${library} inside ASAP7 cells"
        fi
        # Quote pnr.txt's own number rather than assuming it is 0: the point is that
        # the two disagree, and a hard-coded 0 would keep saying so on the day they
        # stop disagreeing.
        local orfs_drc
        orfs_drc=$(sed -nE 's/^drc_violations\t([0-9]+).*/\1/p' "${WORK}/pnr.txt" 2>/dev/null | head -1 || true)
        warn "         pnr.txt says drc_violations ${orfs_drc:-?} — that is TritonRoute over the abstract LEF, a different check"
        # Whose they are, when the control has been run. A family ORFS's own
        # reference design violates under this same deck is the platform's:
        # the deck asks for more than the LEF the router routes against, and no
        # config.mk in this repository can close that gap (TODO #76).
        if [ -n "${ref:-}" ]; then
            warn "         against ${ref}, the platform's own reference, under this same deck:"
            warn "           platform  ${platform_families:--}"
            warn "           unmatched ${unmatched_families:--}"
            if [ "${only:-0}" = 0 ]; then
                warn "         every family here is one ${ref} violates too — this is the deck"
                warn "         disagreeing with the LEF, not this floorplan. Do not tune config.mk for it."
            else
                warn "         unmatched means ${ref} did not show it, NOT that it is ours: the"
                warn "         reference is far smaller. Bracket it with hdl/scripts/drc-bracket.drc."
            fi
        else
            warn "         whose these are is unattributed — run hdl/scripts/drc-control.sh (~90 s)"
            warn "         to compare them against ORFS's own reference design"
        fi
        warn "         breakdown: ${tsv#"${REPO_DIR}/"}"
    fi
}

# ---------------------------------------------------------------- leg: lvs ---
#
# Asked of ORFS rather than asserted here: `make -pn` prints the flow's whole
# variable database for THIS design config, and KLAYOUT_LVS_FILE either has a
# value or the platform has no LVS. ASAP7 as vendored at tag 26Q2 has none --
# no deck, and no CDL for the cells to compare against either -- and the
# Makefile's own else-branch writes "LVS not supported on this platform".
#
# So this leg can never pass, and saying so is the point. A signoff report that
# omitted LVS would read as though the check had been made.
#
# ACCEPTED, NOT OPEN (TODO #75). The decision -- write no deck, and live with an
# unchecked connectivity until a mask is the next step -- is argued once, in
# hdl/README.md, with what it costs. What belongs here is one line of warning and
# the address of that argument; a leg that restated the whole case every run
# would be the repetition the decision exists to end.
leg_lvs() {
    local t0=${SECONDS}
    if [ "${DRY}" = 1 ]; then
        printf '\033[35m  $\033[0m %s\n' "make ${make_args[*]} -pn | grep '^KLAYOUT_LVS_FILE'"
        record lvs dry 0 "--dry-run"
        return 0
    fi
    local deck
    deck=$(make "${make_args[@]}" -pn 2>/dev/null \
           | sed -nE 's/^KLAYOUT_LVS_FILE[[:space:]]*[:?+]?=[[:space:]]*(.*)$/\1/p' | head -1 || true)
    local secs=$((SECONDS - t0))
    if [ -z "${deck}" ]; then
        record lvs unsupported "${secs}" \
            "ORFS defines no KLAYOUT_LVS_FILE for asap7 — no LVS deck and no cell CDL; accepted gap, hdl/README.md"
        warn "lvs      UNSUPPORTED — asap7 has no LVS deck in ORFS $(git -C "${OPENROAD_ROOT}" describe --tags --always 2>/dev/null || echo '?')"
        warn "         an ACCEPTED gap, not an open one — hdl/README.md says what it costs"
        EXTRA_ROWS+=("lvs_deck	(none — asap7 defines no KLAYOUT_LVS_FILE; accepted, hdl/README.md)")
        return 0
    fi
    step "lvs      make lvs — ${deck}"
    local rc=0
    local db="${RES}/6_lvs.lvsdb"
    # The CDL hangs off the held-old netlist as the lvsdb does off the GDS; a
    # removed CDL makes its concat, and so the lvsdb, newer than both.
    drop_stale "${RES}/6_final.cdl" "${GATE_V}"
    drop_stale "${db}" "${GDS}" "${GATE_V}"
    make "${make_args[@]}" lvs > "${OUT}/lvs.log" 2>&1 || rc=$?
    secs=$((SECONDS - t0))
    EXTRA_ROWS+=("lvs_deck	${deck}")
    if [ "${rc}" != 0 ] || [ ! -f "${db}" ]; then
        record lvs error "${secs}" "make lvs exited ${rc}; see ${OUT#"${REPO_DIR}/"}/lvs.log"
        return 0
    fi
    record lvs ran "${secs}" "${db#"${REPO_DIR}/"} written — read it before quoting a verdict"
}

# -------------------------------------------------------------- leg: glsim ---
#
# The staleness gate first, then the design's own functional gate re-pointed at
# the routed netlist. See the header for why the first half exists.
#
# The port lists are compared, not the file times, because a time comparison
# says the wrong thing in both directions: touching the RTL does not invalidate
# a GDS, and regenerating identical RTL does. A differing port list is proof.
# The times are still reported, because they are how a reader finds out WHEN it
# happened.
gate_ports() {  # <file> — every port name in the top module's header
    "${PYTHON:-python3}" - "$1" "${TOP}" <<'PY'
import re, sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
text = re.sub(r"//[^\n]*|/\*.*?\*/", " ", text, flags=re.S)
m = re.search(r"^\s*module\s+%s\b" % re.escape(sys.argv[2]), text, re.M)
if not m:
    sys.exit("no module %s header in %s" % (sys.argv[2], sys.argv[1]))

def group(i):  # the balanced (...) starting at text[i], and the index after it
    depth = 0
    for j in range(i, len(text)):
        depth += {"(": 1, ")": -1}.get(text[j], 0)
        if depth == 0:
            return text[i + 1:j], j + 1
    sys.exit("unbalanced module %s header in %s" % (sys.argv[2], sys.argv[1]))

# A SystemVerilog header may carry `import p::*;` and a `#(...)` parameter list
# before its ports; an emitted or routed netlist carries neither.
i = m.end()
while True:
    rest = re.match(r"\s*(import\s[^;]*;|#\s*(?=\())", text[i:])
    if not rest:
        break
    i += rest.end()
    if rest.group(1).startswith("#"):
        _, i = group(i)
i += len(text[i:]) - len(text[i:].lstrip())
if text[i:i + 1] != "(":
    sys.exit("no port list for module %s in %s" % (sys.argv[2], sys.argv[1]))
ports, _ = group(i)
names = []
for tok in ports.split(","):
    tok = re.sub(r"\[[^\]]*\]", " ", tok)          # widths, ANSI style
    tok = re.sub(r"\b(input|output|inout|wire|reg|logic|signed)\b", " ", tok)
    tok = tok.strip()
    if tok:
        names.append(tok.split()[-1])
print("\n".join(sorted(set(names))))
PY
}

leg_glsim() {
    local t0=${SECONDS}
    mkdir -p "${OUT}/glsim"

    [ -f "${RTL_V}" ] || {
        record glsim blocked 0 "no ${RTL_V#"${REPO_DIR}/"} — nothing to compare the routed netlist against"
        return 0
    }
    gate_ports "${GATE_V}" > "${OUT}/glsim/ports.gate" || {
        record glsim error 0 "could not read the routed netlist's port list"; return 0; }
    gate_ports "${RTL_V}"  > "${OUT}/glsim/ports.rtl"  || {
        record glsim error 0 "could not read the RTL's port list"; return 0; }
    local only_rtl only_gate
    only_rtl=$(comm -23 "${OUT}/glsim/ports.rtl" "${OUT}/glsim/ports.gate" | tr '\n' ' ')
    only_gate=$(comm -13 "${OUT}/glsim/ports.rtl" "${OUT}/glsim/ports.gate" | tr '\n' ' ')
    EXTRA_ROWS+=("netlist_ports	$(wc -l < "${OUT}/glsim/ports.gate")")
    EXTRA_ROWS+=("rtl_ports	$(wc -l < "${OUT}/glsim/ports.rtl")")
    EXTRA_ROWS+=("netlist_mtime	$(date -r "${GATE_V}" '+%Y-%m-%dT%H:%M:%S')")
    EXTRA_ROWS+=("rtl_mtime	$(date -r "${RTL_V}" '+%Y-%m-%dT%H:%M:%S')")
    if [ -n "${only_rtl}${only_gate}" ]; then
        record glsim stale 0 \
            "the routed netlist does not implement the current RTL — $(printf '%s %s' "${only_rtl}" "${only_gate}" | wc -w) ports differ"
        bad "glsim    STALE — ${GATE_V#"${REPO_DIR}/"} and ${RTL_V#"${REPO_DIR}/"} are different designs"
        [ -n "${only_rtl}"  ] && bad "         in the RTL only : ${only_rtl}"
        [ -n "${only_gate}" ] && bad "         in the GDS only : ${only_gate}"
        bad "         re-run hdl/scripts/pnr.sh --design ${DESIGN} before signing anything off"
        return 0
    fi
    step "glsim    port lists agree ($(wc -l < "${OUT}/glsim/ports.rtl")) — the routed netlist is of this RTL"

    # The functional gate. Per design, because the oracle is per design; see the
    # header. A design whose oracle this flow cannot point at a netlist reports
    # n/a rather than a pass, which is the same rule design.yaml's
    # not-applicable list follows -- and conform.sh, not this file, is what says
    # which designs those are.
    glsim_conform "${t0}"
}

# The design's own acceptance oracle, driven through the routed netlist instead
# of the generated Verilog -- which is the `pnr` leg of hdl/scripts/conform.sh,
# and this calls it rather than repeating it. That script owns which netlist,
# which ASAP7 cell models and which verilator flags each leg needs, because a
# gate-level run whose setup is written down twice drifts from the RTL run it is
# supposed to be identical to. It also owns WHICH ORACLE a design has, which is
# why this function needs no design name: 42 back means there is none.
#
# It is also why this leg is nearly free in a full flow: `conform-pnr` ran three
# stages earlier over this same netlist and this same oracle, and conform.sh
# reuses that verdict unless one of them has changed since.
glsim_conform() {
    local t0="$1"
    if [ "${DRY}" = 1 ]; then
        printf '\033[35m  $\033[0m %s\n' \
            "hdl/scripts/conform.sh --design ${DESIGN} --against pnr --variant ${VARIANT}"
        record glsim dry 0 "--dry-run"; return 0
    fi
    step "glsim    hdl/scripts/conform.sh --against pnr (this design's acceptance oracle)"
    local rc=0
    bash "${REPO_DIR}/hdl/scripts/conform.sh" --design "${DESIGN}" --against pnr \
        --variant "${VARIANT}" > "${OUT}/glsim/conform.log" 2>&1 || rc=$?
    local secs=$((SECONDS - t0))
    local report="${REPO_DIR}/${DESIGN_BUILD}/conform/pnr"
    # 42 IS NOT A FAILURE AND NOT A PASS. It is conform.sh saying this design has
    # no oracle to point at an artifact -- a MISSING stage -- and that is exactly
    # what `n/a` means here. Asked before anything else is read, because there is
    # no verdict row to read.
    if [ "$(verdict_of_rc "${rc}" 0 1)" = MISSING ]; then
        record glsim n/a "${secs}" \
            "${DESIGN} has no functional gate to re-point at a netlist (fir has VER-GOLD-001)"
        local said
        said=$(sed -E 's/\x1b\[[0-9;]*m//g' "${OUT}/glsim/conform.log" 2>/dev/null \
                   | grep -m1 '↳' | sed 's/.*↳ *//')
        step "glsim    n/a — ${said:-see ${OUT#"${REPO_DIR}/"}/glsim/conform.log}"
        return 0
    fi
    # The verdict row conform.sh wrote, not a second reading of the same log: one
    # claim, one owner. Its columns are leg, status, seconds, artifact, headline.
    local tail_line
    tail_line=$(cut -f5 "${report}/verdict.tsv" 2>/dev/null | tail -1)
    # Whichever log the design's oracle left behind. The name is the oracle
    # kind's, so it is looked for rather than assumed.
    local leg_log=""
    for f in pytest.log conform_gate.log run.log; do
        [ -f "${report}/${f}" ] && { cp -f "${report}/${f}" "${OUT}/glsim/${f}"; leg_log="${f}"; break; }
    done
    # `fir`'s oracle, and its fork `fir10ghz`'s (TODO #130), gets named in words
    # because a clause id and a sentence say more than a path does; every other design's is whatever its own tally
    # recorded it compared against, and the design's tests directory when it
    # recorded nothing.
    local oracle_row
    case "${DESIGN}" in
        fir|fir10ghz)
             oracle_row="designs/${DESIGN}/tests — VER-GOLD-001, a six-line integer convolution" ;;
        *)   oracle_row=$(awk -F'\t' '$1 == "subject" { print $2 }' "${report}/stimulus.tsv" 2>/dev/null)
             oracle_row="${oracle_row:-${DESIGN_TESTS:-designs/${DESIGN}}}" ;;
    esac
    EXTRA_ROWS+=("glsim_oracle	${oracle_row}")
    EXTRA_ROWS+=("glsim_driver	hdl/scripts/conform.sh --against pnr (VER-DUT-001)")
    EXTRA_ROWS+=("glsim_log	${OUT#"${REPO_DIR}/"}/glsim/${leg_log:-conform.log}")
    if [ "${rc}" = 0 ]; then
        record glsim pass "${secs}" "${tail_line:-the oracle exited 0}"
        good "glsim    the routed netlist satisfies ${DESIGN}'s own acceptance oracle — ${tail_line}"
        return 0
    fi
    # A NON-ZERO EXIT IS NOT YET A DISPROOF, and conflating the two is the worst
    # thing this leg can do: `disagrees` is the only verdict in this script that
    # exits 1, and it asserts the thing on the mask computes something else.
    # An experiment that never ran is not an answer.
    #
    # Found on 2026-09-02 (TODO #76) doing exactly that: a shell whose PATH
    # lacked the miniforge base env produced "96 errors in 0.39s" -- far too fast
    # to have simulated anything -- and the leg called it a disproof of a netlist
    # #28 had already shown to be correct 115 times.
    #
    # conform.sh draws the same line and writes which side it landed on into
    # column 2 of its verdict row, so that is read rather than re-derived -- one
    # claim, one owner, the same rule ${tail_line} follows. Its exit code says it
    # too (2 = the harness could not run), and either is enough.
    local glsim_log="${OUT#"${REPO_DIR}/"}/glsim/${leg_log:-conform.log}"
    local status why
    status=$(cut -f2 "${report}/verdict.tsv" 2>/dev/null | tail -1)
    why=""

    # The pytest-shaped second opinion, and it earns its place rather than
    # duplicating the column above: conform.sh calls a run `blocked` only when
    # the log says `HarnessError`, and a suite that dies at import -- or on a
    # host missing a tool it does not name that way -- reaches here as
    # `disagrees` with zero failures and a pile of errors, which is not a
    # disproof of anything. Asked only of a pytest log, because only pytest
    # prints those two counts.
    if [ "${leg_log}" = pytest.log ]; then
        local failed errors
        failed=$(sed -nE 's/.*[^0-9]([0-9]+) failed.*/\1/p;s/^([0-9]+) failed.*/\1/p' \
                     "${OUT}/glsim/pytest.log" | tail -1)
        errors=$(sed -nE 's/.*[^0-9]([0-9]+) errors?.*/\1/p;s/^([0-9]+) errors?.*/\1/p' \
                     "${OUT}/glsim/pytest.log" | tail -1)
        if [ -n "${errors:-}" ] && [ "${errors:-0}" -gt 0 ] && [ "${failed:-0}" = 0 ]; then
            status=blocked
            why="${errors} pytest errors at setup, 0 failures: $(grep -oE 'HarnessError: [^\n]*' \
                    "${OUT}/glsim/pytest.log" | head -1 | cut -c1-160 || true)"
        fi
    fi

    if [ "${status}" = blocked ] || [ "${rc}" = 2 ]; then
        # The harness could not run. Name the reason if it named itself.
        why="${why:-${tail_line:-see the log}}"
        record glsim blocked "${secs}" "the harness could not run — ${why}"
        bad "glsim    BLOCKED — the harness never ran, so nothing was proved either way"
        bad "         ${why}"
        bad "         ${glsim_log}"
        return 0
    fi
    record glsim disagrees "${secs}" "the oracle exited ${rc}: ${tail_line:-see the log}"
    bad "glsim    the ROUTED netlist does not do what the model says — ${tail_line}"
    bad "         ${glsim_log}"
}

# A compute design's gate-level oracle is no longer a hole in this file. It is a
# program replayed through the routed netlist and its event stream compared --
# against a model of the same design for the whole output interface, and against
# an architecture authority outside the flow for the part that authority can
# reach. It is not written here, because it cannot be: the harness binds the
# design's own ports and the authority is the design's own. What is written here
# is the seam -- conform.sh --against pnr -- and a design that grows an oracle is
# served by this leg without either file learning its name.

# ------------------------------------------------- leg: drc, deck by deck ---
#
# A design whose GDS the full deck does not finish on declares, in its own
# design.yaml, the decks that together cover it: `signoff-drc: metal/tiled
# front/deep lup/deep` (TODO #122). The fact is the layout's, so it lives with
# the design and not in a list here. Each deck runs as this script with
# `--only drc --drc-deck <d> --drc-engine <e>`, under its own names and its own
# signoff-<tag>.txt, and this leg reads the records back into ONE drc row: an
# error if any deck could not answer, violations if any deck found some, a pass
# only if every deck is clean -- and the decks must add up to the whole deck
# (design.py check refuses a split that does not), which the kept-rule counts
# are checked against again here, because a pass over 264 of 266 rules is not
# a pass. An explicit --drc-deck still runs that one deck alone.
leg_drc_split() {
    local t0=${SECONDS} spec deck engine tag rec verdict secs note kept total=0 \
          rules=0 all=0 errs="" viol="" parts="" reused="" peak="" n_clean=0 n=0
    local -a decks=()
    read -r -a decks <<< "${DESIGN_SIGNOFF_DRC}"
    for spec in "${decks[@]}"; do
        deck=${spec%/*}; engine=${spec#*/}
        tag=${deck}; [ "${engine}" = tiled ] && tag="${tag}-tiled"
        rec="${OUT}/signoff-${tag}.txt"
        n=$((n + 1))
        local -a child=(bash "${HERE}/signoff.sh" --design "${DESIGN}" --variant "${VARIANT}"
                        --only drc --drc-deck "${deck}" --drc-engine "${engine}")
        if [ "${DRY}" = 1 ]; then
            "${child[@]}" --dry-run | grep -F '  $' || true
            continue
        fi
        step "drc      deck ${n}/${#decks[@]}: ${deck} (${engine}) — ${rec#"${REPO_DIR}/"}"
        local started; started=$(date +%s)
        local crc=0
        "${child[@]}" > "${OUT}/split-${tag}.log" 2>&1 || crc=$?
        if [ ! -f "${rec}" ]; then
            errs+="${deck}: no record written (see ${OUT#"${REPO_DIR}/"}/split-${tag}.log); "
            continue
        fi
        # A deck run exits 0 or 2 (a --only drc run is PARTIAL by construction).
        # Anything else -- killed by the OOM killer or a signal, or died in setup --
        # means the child never wrote its answer, and the record on disk is the
        # PREVIOUS run's: reading it would report an old layout's DRC as this one's.
        # Only the SIGNOFF_DRC_REUSE path keeps an older record, and it exits 0.
        case "$(verdict_of_record "${crc}" "${rec}" "${started}")" in
            died)   errs+="${deck}: the deck run exited ${crc} without an answer (see ${OUT#"${REPO_DIR}/"}/split-${tag}.log); "
                    continue ;;
            stale)  errs+="${deck}: the deck run exited ${crc} and left the previous run's record; "
                    continue ;;
            reused) reused+="${deck} ($(date -r "${rec}" '+%F %H:%M')) " ;;
        esac
        IFS=$'\t' read -r _ verdict secs note < <(awk -F'\t' '$1 == "drc"' "${rec}")
        kept=$(sed -nE 's/^drc_deck\t.* — ([0-9]+) of ([0-9]+) rules.*/\1 \2/p' "${rec}")
        rules=$((rules + ${kept%% *})); all=${kept##* }
        local count; count=$(awk -F'\t' '$1 == "drc_violations_total" { print $2 }' "${rec}")
        local p; p=$(awk -F'\t' '$1 == "drc_mem_peak" { print $2 }' "${rec}" | cut -d' ' -f1)
        [ -n "${p}" ] && peak+="${deck} ${p} GiB, "
        EXTRA_ROWS+=("drc_${deck}	${verdict}	${secs}	${count:--}	${rec#"${REPO_DIR}/"}")
        case "${verdict}" in
            clean-subset) n_clean=$((n_clean + 1)); parts+="${deck} 0, " ;;
            violations)   total=$((total + count)); viol+="${deck} "
                          parts+="${deck} ${count}${engine:+ (${engine})}, " ;;
            *)            errs+="${deck}: ${verdict} — ${note}; " ;;
        esac
    done
    [ "${DRY}" = 1 ] && { record drc dry 0 "--dry-run"; return 0; }
    local secs_all=$((SECONDS - t0))
    EXTRA_ROWS+=("drc_deck	split: ${DESIGN_SIGNOFF_DRC} — ${rules} of ${all:-?} rules, declared by ${DESIGN_DIR}/design.yaml signoff-drc (#122)")
    [ -n "${reused}" ] && EXTRA_ROWS+=("drc_reused	${reused% } — SIGNOFF_DRC_REUSE=1, deck and GDS unchanged since")
    [ -n "${peak}" ] && EXTRA_ROWS+=("drc_mem_peak	${peak%, }")
    if [ -n "${errs}" ]; then
        record drc error "${secs_all}" "split deck: ${errs%; }"
        bad "drc      the split deck did not answer: ${errs%; }"
    elif [ "${rules}" != "${all}" ]; then
        record drc error "${secs_all}" "split deck covers ${rules} of ${all:-?} rules — not the whole deck"
        bad "drc      the split deck covers ${rules} of ${all:-?} rules, not all of them"
    elif [ -z "${viol}" ]; then
        record drc pass "${secs_all}" "0 violations from all ${all} rules of asap7.lydrc, over ${n} decks (${DESIGN_SIGNOFF_DRC})"
        good "drc      0 violations — all ${all} rules of ASAP7's deck, over ${n} decks"
    else
        record drc violations "${secs_all}" "split deck, ${rules} of ${all} rules: ${parts%, } — tiled counts are PER INSTANCE, so the sum ${total} mixes units"
        warn "drc      violations from the split deck: ${parts%, }"
        warn "         every deck's own record: ${OUT#"${REPO_DIR}/"}/signoff-<deck>.txt"
    fi
}

# ---------------------------------------------------------------- the run ----
SPLIT_DRC=0
if [ "${DRC_DECK_GIVEN}" = 0 ] && [ -n "${DESIGN_SIGNOFF_DRC:-}" ] && [ "${DESIGN_SIGNOFF_DRC}" != full/deep ]; then
    SPLIT_DRC=1
fi
for leg in "${ALL_LEGS[@]}"; do
    if wanted "${leg}"; then
        if [ "${leg}" = drc ] && [ "${SPLIT_DRC}" = 1 ]; then leg_drc_split; else "leg_${leg}"; fi
    else
        record "${leg}" skipped 0 "not selected by --only/--skip"
    fi
done

# ---------------------------------------------------------------- the record -
#
# A dry run measured nothing, so it must not touch signoff.txt. Writing three
# `dry` rows over a real record is how `--dry-run` deleted fir6_top's 51-violation
# DRC result the first time it was tried -- the file exists to be the evidence,
# and a mode whose whole purpose is to run nothing has none to contribute.
if [ "${DRY}" = 1 ]; then
    step "--dry-run: ${SIGNOFF_TXT#"${REPO_DIR}/"} left as it was"
    exit 0
fi

{
    printf '# %s signed off (or not) by hdl/scripts/signoff.sh — TODO #28.\n' "${TOP}"
    printf '# Three legs over %s:\n' "${GDS#"${REPO_DIR}/"}"
    printf '#   drc    KLayout + ASAP7 asap7.lydrc over the DRAWN SHAPES. Independent of\n'
    printf '#          pnr.txt drc_violations, which is TritonRoute over the abstract LEF.\n'
    printf '#   lvs    ASAP7 in ORFS ships no LVS deck. Never a pass on this platform,\n'
    printf '#          and accepted as such (TODO #75) — hdl/README.md says what that costs.\n'
    printf '#   glsim  the ROUTED netlist simulated against this design own oracle.\n'
    printf '# A leg that could not run says so. Nothing here is inferred from another leg.\n'
    printf '# provenance: this repository %s%s + pyCircuit %s + ORFS %s\n' \
        "$(git -C "${REPO_DIR}" rev-parse --short HEAD 2>/dev/null || echo '?')" \
        "$([ -n "$(git -C "${REPO_DIR}" status --porcelain 2>/dev/null | head -1)" ] && echo '-dirty')" \
        "$(git -C "${PYCIRCUIT_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')" \
        "$(git -C "${OPENROAD_ROOT}" describe --tags --always 2>/dev/null || echo '?')"
    printf '#\n'
    printf 'design\t%s\n' "${DESIGN}"
    printf 'top\t%s\n' "${TOP}"
    printf 'variant\t%s\n' "${VARIANT}"
    printf 'gds\t%s\n' "${GDS#"${REPO_DIR}/"}"
    printf 'netlist\t%s\n' "${GATE_V#"${REPO_DIR}/"}"
    for leg in "${ALL_LEGS[@]}"; do
        printf '%s\t%s\t%s\t%s\n' "${leg}" "${VERDICT[$leg]:-?}" "${SECS[$leg]:-0}" "${NOTE[$leg]:-}"
    done
    # `if`, not `&&`: an empty EXTRA_ROWS expands to one empty element, the test
    # fails, and a failing `&&` list as the last statement of this group would be
    # the group's exit status -- which `set -e` reads as the report failing.
    for row in "${EXTRA_ROWS[@]:-}"; do
        if [ -n "${row}" ]; then printf '%s\n' "${row}"; fi
    done
    # The layout's closure verdict, copied out of the pnr record written beside
    # this GDS (pnr.sh, scripts/noise.py closure): the bar below asks that the
    # layout closes outside its noise floor, and copying it here keeps what the
    # gate judged in the record it judged. A record without one says so.
    pnr_rec="${WORK}/pnr.txt"
    [ "${VARIANT}" = base ] || pnr_rec="${WORK}/pnr-${VARIANT}.txt"
    closure=$(awk -F'\t' '$1 == "closure" { print $2; exit }' "${pnr_rec}" 2>/dev/null || true)
    closure_said=$(awk -F'\t' '$1 == "closure_said" { print $2; exit }' "${pnr_rec}" 2>/dev/null || true)
    printf 'pnr_closure\t%s\n' "${closure:--}"
    printf 'pnr_closure_said\t%s\n' "${closure_said:-${pnr_rec#"${REPO_DIR}/"} has no closure verdict}"
} > "${SIGNOFF_TXT}"
step "numbers  ${SIGNOFF_TXT#"${REPO_DIR}/"}"

# ---------------------------------------------------------------- the gate ---
#
# Read back out of the file that was just written, so the verdict and the record
# rest on the same bytes. See the header for the 0/1/2 split.
declare -a unmet=() unavailable=() accepted=() notrun=() seen=() legv=()
while IFS=$'\t' read -r leg verdict _ note; do
    among "${leg}" "${ALL_LEGS[@]}" || continue
    seen+=("${leg}")
    # Each leg's verdict, folded by verdict_worst below: a disproof is a FAIL,
    # and every other answer short of a pass leaves the question part-open.
    case "${verdict}" in
        pass)             legv+=(ok) ;;
        disagrees)        legv+=(FAIL) ;;
        *)                legv+=(PARTIAL) ;;
    esac
    case "${verdict}" in
        pass)             ;;
        disagrees)        unmet+=("${leg}: ${note}") ;;
        unsupported|n/a)
            # An accepted gap and an open one are both "no answer", and only one
            # of them is still a question. ASAP7 shipping no LVS deck was DECIDED
            # (TODO #75, argued once in hdl/README.md) rather than merely found,
            # so it is the one reason this script can be short about; anything
            # else unavailable is a hole nobody has written down yet.
            if [ "${leg}" = lvs ] && [ "${verdict}" = unsupported ]; then
                accepted+=("${leg}: ${note}")
            else
                unavailable+=("${leg}: ${note}")
            fi ;;
        skipped|dry)      notrun+=("${leg}: ${verdict}") ;;
        *)                unmet+=("${leg}: ${verdict} — ${note}") ;;
    esac
done < <(grep -v '^#' "${SIGNOFF_TXT}")

# A leg with no row at all is not a leg that passed. The record is written from
# `record` calls this script makes for every leg in ALL_LEGS, so a file missing
# one has been truncated or edited -- and a gate that reads three passes off two
# rows is a gate anybody can open with a text editor.
for leg in "${ALL_LEGS[@]}"; do
    if ! among "${leg}" ${seen[@]+"${seen[@]}"}; then
        unmet+=("${leg}: no row in ${SIGNOFF_TXT##*/} — this record answers fewer questions than it has")
        legv+=(PARTIAL)
    fi
done

# A leg the platform cannot make, a leg nobody has decided about, and a leg this
# invocation did not ask for are all reasons the three legs are not all made --
# fewer than three answers. They are kept in three arrays because they are
# three different facts: `--skip drc` is the operator's choice and says nothing
# about the design; `glsim n/a` is a hole in what this repository can check;
# and ASAP7 having no LVS deck is permanent, decided, and written down (TODO
# #75). The first two cost the run its exit 0 outright; the last one is what
# the user's bar below answers.
rc=$(verdict_code "$(verdict_worst "${legv[@]}")")

# ------------------------------------------------------ the user's bar -------
#
# The header says what it is and why (user, 2026-12-14; hdl/README.md). Judged from
# the same record, row by row, and every way it is not met is named: `short`
# holds them, and an empty `short` is the bar met.
sorow() { awk -F'\t' -v k="$1" -v f="${2:-2}" '$1 == k { print $f; exit }' "${SIGNOFF_TXT}"; }
BAR="own cells; bar 2026-12-14"
declare -a short=()
drc_v=$(sorow drc); own=$(sorow drc_violations_design); lib=$(sorow drc_violations_library)
case "${drc_v}" in
    # A pass is written only for the full deck, or for a split deck that covered
    # every rule: zero anywhere is zero in the design's own cells.
    pass) own=0; lib=0 ;;
    violations)
        case "$(sorow drc_deck)" in
            *"the platform's full deck"*)
                case "${own}" in
                    0) ;;
                    ''|*[!0-9]*) short+=("drc: the record attributes no count to ${TOP}'s own cells") ;;
                    *) short+=("drc: ${own} KLayout DRC violations in ${TOP}'s own cells") ;;
                esac ;;
            # A subset deck did not run every rule, and a split deck's tiled
            # parts count per instance with no cell attribution: neither can
            # say the design's own cells are clean.
            *) short+=("drc: not the full deck in one deep run, so no own-cell count covers every rule") ;;
        esac ;;
    *) short+=("drc: ${drc_v:-no row}") ;;
esac
lvs_v=$(sorow lvs)
case "${lvs_v}" in
    pass|unsupported) ;;
    *) short+=("lvs: ${lvs_v:-no row}") ;;
esac
glsim_v=$(sorow glsim)
[ "${glsim_v}" = pass ] || short+=("glsim: ${glsim_v:-no row}")
closure=$(sorow pnr_closure); closure_said=$(sorow pnr_closure_said)
[ "${closure}" = closes ] \
    || short+=("pnr: closure ${closure:-not recorded}, not \`closes\`${closure_said:+ — ${closure_said}}")
[ "${rc}" = 1 ] && short+=("glsim: the routed netlist disagrees with the model")

full=0
if [ "${rc}" = 0 ] && [ "${#unmet[@]}" = 0 ] && [ "${#notrun[@]}" = 0 ] \
        && [ "${#unavailable[@]}" = 0 ] && [ "${#accepted[@]}" = 0 ]; then
    full=1
fi
bar_said() { local s; s=$(printf '%s; ' "${short[@]}"); printf 'by the 2026-12-14 bar: %s' "${s%; }"; }

if [ "${rc}" = 1 ]; then
    verdict="DISPROVEN"; said="the routed netlist disagrees with the model"
    bad "NOT SIGNED OFF — the routed netlist disagrees with the model."
    for u in "${unmet[@]}"; do bad "  ${u}"; done
    bad "Everything downstream of a netlist that computes the wrong answer is void."
elif [ "${full}" = 1 ]; then
    verdict="SIGNED OFF"; said="drc pass, lvs pass, glsim pass"
    good "SIGNED OFF — ${TOP}/${VARIANT}: DRC clean over the drawn shapes, LVS clean,"
    good "             and the routed netlist does what the model says."
elif [ "${#short[@]}" = 0 ]; then
    rc=0
    lvs_said="lvs n/a"; [ "${lvs_v}" = pass ] && lvs_said="lvs pass"
    verdict="SIGNED OFF (${BAR})"
    said="drc ${own} own + ${lib:-0} vendored, ${lvs_said}, glsim pass, pnr closes outside its noise floor"
    good "SIGNED OFF (${BAR}) — ${TOP}/${VARIANT}, by the user's bar (hdl/README.md):"
    good "  drc    0 KLayout DRC violations in ${TOP}'s own cells; ${lib:-0} inside vendored ASAP7 cells (drc.tsv lists them)"
    if [ "${lvs_v}" = pass ]; then
        good "  lvs    pass — $(sorow lvs 4)"
    else
        good "  lvs    n/a — $(sorow lvs 4)"
    fi
    good "  glsim  pass — $(sorow glsim 4)"
    good "  pnr    ${closure_said:-closes}"
    [ "${lvs_v}" = pass ] \
        || warn "not the three-leg signoff: nothing checks that the GDS's connectivity is the netlist's — hdl/README.md"
else
    verdict="NOT SIGNED OFF"; said=$(bar_said)
    if [ "${#unmet[@]}" -gt 0 ]; then
        warn "NOT SIGNED OFF — ${#unmet[@]} check(s) ran and did not pass:"
        for u in "${unmet[@]}"; do warn "  ${u}"; done
        for u in "${unavailable[@]:-}" "${accepted[@]:-}" "${notrun[@]:-}"; do
            if [ -n "${u}" ]; then warn "  (and ${u})"; fi
        done
        warn "the numbers are in ${SIGNOFF_TXT#"${REPO_DIR}/"}"
    elif [ "${#notrun[@]}" -gt 0 ]; then
        warn "NOT SIGNED OFF — this run did not make every check:"
        for u in "${notrun[@]}"; do warn "  ${u}"; done
        for u in "${unavailable[@]:-}" "${accepted[@]:-}"; do
            if [ -n "${u}" ]; then warn "  ${u}"; fi
        done
    elif [ "${#unavailable[@]}" -gt 0 ]; then
        good "every signoff check this platform CAN make, ${TOP}/${VARIANT} passes."
        warn "it is still NOT signed off — ${#unavailable[@]} of the three cannot be made here:"
        for u in "${unavailable[@]}"; do warn "  ${u}"; done
        for u in "${accepted[@]:-}"; do if [ -n "${u}" ]; then warn "  ${u}"; fi; done
    else
        # Every leg ASAP7 can make passed, and LVS is the accepted gap: what is
        # left is in `short`, which the bar's line below names.
        good "every signoff check ASAP7 CAN make, ${TOP}/${VARIANT} passes; LVS is the accepted gap."
        warn "still NOT signed off:"
        for u in "${accepted[@]}"; do warn "  ${u}"; done
    fi
    warn "not signed off by the user's bar (hdl/README.md), either:"
    for u in "${short[@]}"; do warn "  ${u}"; done
fi

# The verdict joins the record it was read from, so the board and the ledger
# read one opinion and not three. Any earlier verdict row goes first: the gate
# re-run over the same record says the same thing once.
{ grep -vE '^verdict(_said)?	' "${SIGNOFF_TXT}" || true
  printf 'verdict\t%s\n' "${verdict}"
  printf 'verdict_said\t%s\n' "${said}"
} > "${SIGNOFF_TXT}.tmp" && mv "${SIGNOFF_TXT}.tmp" "${SIGNOFF_TXT}"
exit ${rc}
}; exit
