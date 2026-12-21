#!/usr/bin/env bash
#
# A design's RTL -> ASAP7 gate netlist, cell count and area, under yosys.
#
#   hdl/scripts/synth.sh                    # map, gate on the first CHECK, write stats
#   hdl/scripts/synth.sh --design fir       # a sibling design (default: fir)
#   hdl/scripts/synth.sh --corner SS        # liberty corner: TT (default), FF, SS
#   hdl/scripts/synth.sh --vt LVT           # threshold flavour: RVT, LVT, SLVT
#                                           # (default: the design's `vt:`, else RVT)
#   hdl/scripts/synth.sh --flatten          # flatten before mapping (loses per-module area)
#   hdl/scripts/synth.sh --keep-script      # write the .ys and stop
#   hdl/scripts/synth.sh --reuse-log        # re-read the last log, do not re-map
#   hdl/scripts/synth.sh --derate 1.0       # do not over-constrain (default 0.9)
#   hdl/scripts/synth.sh --sdc <file>       # constraints (default designs/<name>/pnr/constraint.sdc)
#   hdl/scripts/synth.sh --max-fanout 32    # fanout yardstick for the STA report (default 16)
#   hdl/scripts/synth.sh --block scalar_rs  # harden ONE module of the design, alone
#   hdl/scripts/synth.sh --top other_top    # a second top in the same build root
#   hdl/scripts/synth.sh --scramble-seed 3  # the same logic, every internal name permuted
#                                           #   (a noise sample, scripts/noise.py; own directory)
#
# Outputs, all under <out-dir>/synth/, where <out-dir> is the design's own build
# root from designs/<name>/design.yaml — no two designs share one:
#   <top>.mapped.v          the gate netlist
#   <top>.regs.json         the register map: which flop holds each register bit,
#                           or which constant replaced it (read by lec.sh)
#   synth.ys                the exact script that produced it
#   synth.log               the full yosys log
#   area.txt                cells, area, sequential share, per-module breakdown,
#                           and the measured timing (WNS, TNS, fmax, critical path,
#                           the path's dominant hop, and the netlist's worst fanout)
#   sta.tcl / sta.log       the OpenSTA run behind those timing numbers
#
# --block PUTS ITS ARTIFACTS SOMEWHERE ELSE, and that is the point (TODO #17).
# A block run writes the same seven files under <out-dir>/synth/blocks/<module>/,
# so hardening scalar_rs cannot overwrite the area.txt, the netlist or the STA
# that describe the whole design. It is the same discipline pnr.sh's
# FLOW_VARIANT keeps for an exploratory clock: the run the report quotes stays
# the run on disk.
#
# --block IS A TRIAGE INSTRUMENT AND ITS SLACK IS NOT THE DESIGN'S. It reads the
# one netlist gen-rtl.sh emitted and lets `hierarchy -top <module>` prune the
# rest, so the module is real -- but STA then budgets its boundary at zero input
# and output delay, which CUTS every path that leaves it. On this design that is
# not a small correction: #27 measured a limiting path that starts at a
# top-level register and ends inside a unit, and the 2026-09-02 flat run still
# reports one (pyc_reg_48_inst -> dv_srs/pyc_reg_329_inst). No block run can see
# that path, so a block reporting positive slack has not proven anything about
# the design. Use it to compare a module against ITSELF across a rewrite, the
# way depth.sh is used, and read the design's number from the flat run.
#
# --scramble-seed MEASURES THE MAPPER, NOT THE DESIGN (TODO #170). After the
# first CHECK, `rename -scramble-name -seed <n>` gives every wire and cell that is
# not a port a random name. The logic is the same netlist, provably: no cell, no
# connection and no port changes, only the names abc and the optimiser order their
# work by. What area and slack still move by is the floor below which a delta
# between two designs is the tool's noise and not the change. scripts/noise.py
# runs N seeds and records the spread in designs/<name>/noise.yaml. A seeded run
# writes under <out-dir>/noise/synth/[blocks/<module>/]s<n>/, never synth/, so the
# run the report quotes stays the run on disk -- the --block rule again.
#
# --block vs --top. --block names a module INSIDE the design's netlist and
# leaves the design alone; --top replaces the design's top module outright,
# which means <out-dir>/<top>.v and <top>.f must exist and the ordinary
# <out-dir>/synth/ artifacts are the ones it overwrites. Nothing in the
# repository passes --top; it is there for a build root that grows a second
# generator, and it is NOT the way to harden one module.
#
# Why this exists (TODO #24, report F25): the RTL flow stopped at
# `yosys hierarchy -check`, so every cell and area figure ever quoted for this
# design came from a script written by hand *outside* the repository. That makes
# the first question any reader asks -- how big is it? -- the one question the
# repository could not answer for itself.
#
# THE GATE IS THE FIRST CHECK PASS, NOT THE LAST. `check` after `proc` and before
# any optimisation is where a multi-driven or undriven net is still visible;
# afterwards the optimiser has pruned the evidence. The r4 measurement recorded a
# stock netlist reporting 2470 problems at the first pass while looking clean at
# the second, which is the whole reason this distinction is written down.
#
# ALSO NOT REDUNDANT: `gen-rtl.sh --check`'s single-driver gate stays upstream of
# this. Elaboration cannot tell a good netlist from a multi-driven one -- r4
# measured 23984 cells / 1718 processes identical to the digit, stock vs patched.
#
# TIMING IS MEASURED, NOT REQUESTED. `abc -D` is what the mapper was ASKED for;
# OpenSTA on the mapped netlist is what it achieved, and area.txt carries both.
# The period comes from the design's SDC when it has one, else from `clock-ns` in
# designs/<name>/design.yaml -- and area.txt records which, because those are not
# the same claim: an SDC is what P&R signs off against, a manifest clock is a
# target this design has stated and nothing has yet agreed to.
#
# The STA is PRE-LAYOUT and therefore optimistic in three named ways: zero wire
# load, zero clock skew and uncertainty, and input/output delay budgeted at 0 so
# the whole period is available to the block. It is a bound and a regression
# detector, not a signoff number -- #26 (P&R) and #28 (signoff) own the rest.
#
# The ASAP7 dont-use set is applied to `dfflibmap` but not to `abc`, which yosys
# has no flag for -- ORFS marks those cells in its own liberty copies. Treat the
# area here as a floor for comparison across runs, not as a signed-off number.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[synth] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[synth]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[synth] warn:\033[0m %s\n' "$*" >&2; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${HERE}/tech-keys.sh"                    # the technology rows area.txt records
. "${HERE}/clock.sh"                        # ns_to_ps, the one ns-to-ps conversion

# The design decides the top module and the build root it reads from; both come
# from designs/<name>/design.yaml (TODO #61). TOP and OUT_DIR still win when set
# explicitly, so every existing invocation keeps working unchanged.
DESIGN="${DESIGN:-fir}"
OUT_DIR="${OUT_DIR:-}"
TOP="${TOP:-}"
BLOCK=""
SCRAMBLE_SEED=""
CORNER="${SYNTH_CORNER:-TT}"
# Empty means "whatever the design's manifest says", resolved after the
# design.yaml eval below; SYNTH_VT and --vt both still win over it, and a design
# that names no `vt:` falls back to RVT exactly as before.
VT="${SYNTH_VT:-}"
YOSYS="${YOSYS_EXE:-yosys}"
NICE="${SYNTH_NICE:-15}"
FLATTEN=0
KEEP_SCRIPT=0
REUSE_LOG=0
# Synthesis aims TIGHTER than P&R on purpose. Placement adds wire delay and
# buffer insertion that synthesis only estimates, so a netlist that just makes
# the target at synthesis will miss it after routing. 0.9 is a starting margin,
# not a measurement -- #27 is what turns it into one.
DERATE="${SYNTH_DERATE:-0.9}"
SDC=""
# A YARDSTICK, NOT A CONSTRAINT. Nothing in this flow buffers anything, so this
# number changes no netlist -- ASAP7's liberty declares no fanout limit at all,
# and OpenSTA will not run a max_fanout check until some limit exists. Setting one
# is purely what turns the check on; the LOAD COUNT it then reports is the same
# whatever the limit is, and only the MET/VIOLATED label moves. 16 is where an x1
# drive in a 7nm library has stopped being a driver and become a problem for P&R.
MAX_FANOUT="${SYNTH_MAX_FANOUT:-16}"
PLATFORM="${ASAP7_PLATFORM:-${ORFS_DIR}/platforms/asap7}"

while [ $# -gt 0 ]; do
    case "$1" in
        --design)     DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)        TOP=${2:?--top needs a module name}; shift 2 ;;
        --block)      BLOCK=${2:?--block needs a module name}; shift 2 ;;
        --scramble-seed) SCRAMBLE_SEED=${2:?--scramble-seed needs a non-zero integer}; shift 2 ;;
        -o|--out-dir)   OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --corner)       CORNER=${2:?--corner needs TT, FF or SS}; shift 2 ;;
        --vt)           VT=${2:?--vt needs RVT, LVT or SLVT}; shift 2 ;;
        --flatten)      FLATTEN=1; shift ;;
        --keep-script)  KEEP_SCRIPT=1; shift ;;
        --reuse-log)    REUSE_LOG=1; shift ;;
        --derate)       DERATE=${2:?--derate needs a factor}; shift 2 ;;
        --sdc)          SDC=${2:?--sdc needs a path}; shift 2 ;;
        --max-fanout)   MAX_FANOUT=${2:?--max-fanout needs a count}; shift 2 ;;
        -h|--help)      usage; exit 0 ;;
        *)              die "unknown argument $1 (try --help)" ;;
    esac
done

# ── the design ────────────────────────────────────────────────────────────
# One call, one eval. `synth` reads what an earlier stage wrote, so the build
# root here must be the same one gen-rtl.sh wrote into — which is why both take
# it from the manifest rather than each defaulting to a path written out here.
PYTHON="${PYTHON:-python3}"
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"
TOP="${TOP:-${DESIGN_TOP}}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"
# The threshold flavour is the design's, for the same reason the clock is: it is
# a property of what the design is FOR, not of this script. fir names SLVT
# because NDF CON-TECH-001 does, and its pnr/config.mk names the same flavour to
# ORFS -- two files, one number, and a synthesis leg measured against a library
# P&R did not use is the thing that keeps them in step.
VT="${VT:-${DESIGN_VT:-RVT}}"

# A design whose RTL this repository does not generate synthesises through ORFS's
# own slang front-end rather than the yosys mapping below. Its sources are
# hundreds of SystemVerilog files and its `pnr/config.mk` already declares them,
# so there is nothing here to point yosys at — `<top>.v` is a pyCircuit artifact
# and this design has none.
#
# Delegating rather than declaring the stage n/a keeps ONE `synth` row meaning
# one thing for both kinds of design: RTL to a gate netlist, with cells and area.
# The source set is regenerated first, because it names the generated register
# blocks and the memory-map package, and those move when the spec does.
#
# The test is the design's `rtl` row, not an empty `DESIGN_TOP`. A top module is
# what ORFS hardens and what its results tree is named for, so a vendored design
# has every reason to declare one -- and until it did, this branch was reading
# that declaration as the pyCircuit path and sending yosys after a `<top>.v`
# nothing writes. It is also not `DESIGN_HAS_IMPL`: `rv32i` declares the whole
# generator path with no source on disk yet, and its `synth` still belongs here.
case " ${DESIGN_NA:-} " in *" rtl "*) GENERATES_RTL=0 ;; *) GENERATES_RTL=1 ;; esac
if [ "${GENERATES_RTL}" = 0 ] && [ -f "${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk" ] \
       && grep -q '^export VERILOG_FILES' "${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk"; then
    step "design   ${DESIGN} — SystemVerilog, synthesised by ORFS's slang front-end"
    GEN="${REPO_DIR}/designs/${DESIGN}/hw/syn/gen-sources.sh"
    if [ -x "${GEN}" ]; then
        step "sources  ${GEN#"${REPO_DIR}/"}"
        bash "${GEN}" "${REPO_DIR}/${DESIGN_BUILD}/syn" >/dev/null || \
            die "the source set could not be assembled — run ${GEN#"${REPO_DIR}/"} to see why"
    fi
    [ -z "${SCRAMBLE_SEED}" ] && exec bash "${REPO_DIR}/hdl/scripts/pnr.sh" --design "${DESIGN}" --to synth

    # A NOISE SAMPLE OF ORFS'S SYNTHESIS (TODO #245). The design's synth stage IS
    # ORFS's, so its floor is measured there too: pnr.sh permutes every non-port
    # name right after slang's read (its header says where and why) and runs ORFS
    # to `synth-report` as variant noise-s<k>, which adds ORFS's own pre-layout STA
    # of the mapped netlist (synth_metrics.tcl). The record is the three figures
    # scripts/noise.py reads, under the path it reads them from, with the files
    # they came from named: cells and area from ORFS's synth_stat.txt, the
    # critical path's arrival from 1_Post_synthesis.rpt. They are ORFS's figures,
    # not this script's mapping below, and are compared only with each other.
    [ "${OUT_DIR}" = "${REPO_DIR}/${DESIGN_BUILD}" ] || die "--out-dir: ORFS writes \
a slang design's samples into its own build root (pnr.sh has no --out-dir)"
    case "${SCRAMBLE_SEED}" in
        ''|*[!0-9]*|0) die "--scramble-seed needs a positive integer, got '${SCRAMBLE_SEED}'" ;;
    esac
    [ -z "${BLOCK}" ] || die "--block maps one module with this script's own yosys; ${DESIGN} \
synthesises through ORFS, which hardens the whole design"
    bash "${REPO_DIR}/hdl/scripts/pnr.sh" --design "${DESIGN}" --to synth-report \
        --scramble-seed "${SCRAMBLE_SEED}" || die "ORFS's synthesis of noise seed ${SCRAMBLE_SEED} failed"
    V="noise-s${SCRAMBLE_SEED}"
    RPT="${REPO_DIR}/${DESIGN_BUILD}/pnr/reports/asap7/${DESIGN_TOP}/${V}"
    STAT="${RPT}/synth_stat.txt"
    STA_RPT="${RPT}/1_Post_synthesis.rpt"
    [ -f "${STAT}" ] || die "no ${STAT#"${REPO_DIR}/"} — ORFS's synthesis wrote no statistics"
    [ -f "${STA_RPT}" ] || die "no ${STA_RPT#"${REPO_DIR}/"} — ORFS's synth-report did not run"
    s_cells=$(awk '$NF == "cells" && $1 ~ /^[0-9]+$/ { c = $1 } END { print c }' "${STAT}")
    s_area=$(awk '/Chip area for (top )?module/ { a = $NF } END { print a }' "${STAT}")
    # The max-delay section only: report_metrics prints the min path first.
    s_arr=$(awk '/report_checks -path_delay max$/ { inmax = 1; next }
                 /report_checks -/                { inmax = 0 }
                 inmax && $2 == "data" && $3 == "arrival" && $4 == "time" { a = $1; exit }
                 END { print a }' "${STA_RPT}")
    s_slack=$(awk '/report_checks -path_delay max$/ { inmax = 1; next }
                   /report_checks -/                { inmax = 0 }
                   inmax && $2 == "slack" { s = $1; exit }
                   END { print s }' "${STA_RPT}")
    [ -n "${s_cells}" ] && [ -n "${s_area}" ] || die "no cell count or area in ${STAT#"${REPO_DIR}/"}"
    [ -n "${s_arr}" ] || die "no max-delay path in ${STA_RPT#"${REPO_DIR}/"}"
    # ASAP7's liberties time in ps, and so does every ORFS report; the record is in
    # ns like synth.sh's own, at the report's own resolution (0.01 ps).
    s_arr=$(awk -v v="${s_arr}" 'BEGIN { printf "%.5f", v / 1000.0 }')
    [ -n "${s_slack}" ] && s_slack=$(awk -v v="${s_slack}" 'BEGIN { printf "%.5f", v / 1000.0 }')
    SDIR="${OUT_DIR}/noise/synth/s${SCRAMBLE_SEED}"
    mkdir -p "${SDIR}"
    {
        printf '# %s synthesised by ORFS (slang front end), ASAP7, via hdl/scripts/pnr.sh --to synth-report\n' "${DESIGN_TOP}"
        printf '# yosys: %s\n' "$("${YOSYS_EXE:-yosys}" -V 2>/dev/null | head -1)"
        printf '#\n# A NOISE SAMPLE (--scramble-seed %s, TODO #170, #245) -- not the design result.\n' "${SCRAMBLE_SEED}"
        printf '# The same logic with every non-port name permuted after slang read it; its\n'
        printf '# spread over seeds is the floor scripts/noise.py records, not a figure to quote.\n'
        printf '# cells, area_um2: %s\n' "${STAT#"${REPO_DIR}/"}"
        printf '# arrival_ns, slack_ns: the max-delay path of %s, pre-layout,\n' "${STA_RPT#"${REPO_DIR}/"}"
        printf '# converted from its ps\n#\n'
        printf 'scramble_seed\t%s\n' "${SCRAMBLE_SEED}"
        printf 'cells\t%s\n' "${s_cells}"
        printf 'area_um2\t%s\n' "${s_area}"
        printf 'arrival_ns\t%s\n' "${s_arr}"
        printf 'slack_ns\t%s\n' "${s_slack:-—}"
        printf 'orfs_variant\t%s\n' "${V}"
    } > "${SDIR}/area.txt"
    step "noise    seed ${SCRAMBLE_SEED}: ${s_cells} cells, ${s_area} µm², arrival ${s_arr} ns — ${SDIR#"${REPO_DIR}/"}/area.txt"
    exit 0
fi
[ -n "${TOP}" ] || die "design '${DESIGN}' declares no top module — it is a specification, \
not a generator. scripts/design.py show ${DESIGN}"
step "design   ${DESIGN} — top ${TOP}"

# TOP names the netlist gen-rtl.sh wrote; MAP_TOP names the module the mapper and
# the STA are pointed at. They are the same thing for a whole-design run, and
# --block is the one case where they differ -- which is why the reads below
# (${TOP}.f, ${TOP}.v, the design's pnr/constraint.sdc) keep using TOP: a block is
# hardened out of the design's own netlist, against the design's own clock.
MAP_TOP="${BLOCK:-${TOP}}"

command -v "${YOSYS}" >/dev/null 2>&1 || die "${YOSYS} is not on PATH — this stage maps to cells, which needs yosys"

SYNTH_DIR="${OUT_DIR}/synth"
[ -n "${BLOCK}" ] && SYNTH_DIR="${OUT_DIR}/synth/blocks/${BLOCK}"
if [ -n "${SCRAMBLE_SEED}" ]; then
    # yosys refuses seed 0 ("must be non-zero"); say so before reading the netlist.
    case "${SCRAMBLE_SEED}" in
        ''|*[!0-9]*|0) die "--scramble-seed needs a positive integer, got '${SCRAMBLE_SEED}'" ;;
    esac
    SYNTH_DIR="${OUT_DIR}/noise/synth/${BLOCK:+blocks/${BLOCK}/}s${SCRAMBLE_SEED}"
    step "noise    seed ${SCRAMBLE_SEED}: every non-port name permuted — artifacts under ${SYNTH_DIR#"${OUT_DIR}/"}/"
fi
FILELIST="${OUT_DIR}/${TOP}.f"
[ -f "${FILELIST}" ] || die "no ${FILELIST} — run hdl/scripts/gen-rtl.sh first (it writes the netlist and this filelist)"
[ -f "${OUT_DIR}/${TOP}.v" ] || die "no ${OUT_DIR}/${TOP}.v — run hdl/scripts/gen-rtl.sh first"
[ -d "${PLATFORM}" ] || die "no ASAP7 platform at ${PLATFORM} — init the submodule: git submodule update --init toolchains/openroad"

# Checked here rather than left to yosys, which answers a misspelled --block with
# "Module `\foo' not found!" after reading 3 MB of Verilog and says nothing about
# what it would have accepted.
if [ -n "${BLOCK}" ]; then
    grep -qE "^module ${BLOCK} " "${OUT_DIR}/${TOP}.v" || {
        warn "modules in $(basename "${OUT_DIR}/${TOP}.v"):"
        grep -oE '^module [A-Za-z0-9_]+' "${OUT_DIR}/${TOP}.v" | sed 's/^module /  /' >&2
        die "--block ${BLOCK} is not a module of ${OUT_DIR#"${REPO_DIR}/"}/${TOP}.v"
    }
    [ "${BLOCK}" = "${TOP}" ] && die "--block ${TOP} IS the design's top — drop the flag; \
a block run writes to synth/blocks/ and its STA cuts the paths that leave the block, \
neither of which is what you want for the whole design"
    step "block    ${BLOCK} of ${TOP}, hardened alone — artifacts under synth/blocks/${BLOCK}/"
fi

mkdir -p "${SYNTH_DIR}"

# ── the netlist, as gen-rtl.sh described it ───────────────────────────────
# The filelist names the sources and any +incdir+ they need — none since
# pyCircuit 6, whose primitives sv2v folds into <top>.v. Read it rather than
# reconstructing it, so this script cannot drift from what gen-rtl.sh wrote.
INCDIRS=$(grep -oE '^\+incdir\+.*' "${FILELIST}" | sed 's/^+incdir+//' || true)
SOURCES=$(grep -vE '^(//|\+)' "${FILELIST}" | grep -E '\.s?v$' || true)
[ -n "${SOURCES}" ] || die "${FILELIST} names no Verilog sources"

read_args=""
for d in ${INCDIRS}; do read_args="${read_args} -I ${d}"; done

# ── ASAP7 liberty: decompress, because abc cannot read .lib.gz ────────────
# yosys reads gzipped liberty transparently; abc does not, and it fails with
# "Can't open ABC output file" naming its own temp directory rather than the
# unreadable input. Decompressing first is cheaper than debugging that twice.
LIB_SRC="${PLATFORM}/lib/NLDM"
LIB_DIR="${OUT_DIR}/asap7-lib"
mkdir -p "${LIB_DIR}"

lib_names=(
    "asap7sc7p5t_AO_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_INVBUF_${VT}_${CORNER}_nldm_220122"
    "asap7sc7p5t_OA_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_SIMPLE_${VT}_${CORNER}_nldm_211120"
    "asap7sc7p5t_SEQ_${VT}_${CORNER}_nldm_220123"
)
LIB_ARGS=""
DFF_LIB=""
for n in "${lib_names[@]}"; do
    plain="${LIB_SRC}/${n}.lib"
    gz="${plain}.gz"
    dest="${LIB_DIR}/${n}.lib"
    if [ -f "${gz}" ]; then
        [ -f "${dest}" ] && [ "${dest}" -nt "${gz}" ] || gunzip -c "${gz}" > "${dest}"
    elif [ -f "${plain}" ]; then
        [ -f "${dest}" ] && [ "${dest}" -nt "${plain}" ] || cp -f "${plain}" "${dest}"
    else
        die "no liberty for ${n} under ${LIB_SRC} — is ${CORNER}/${VT} a corner this platform ships?"
    fi
    LIB_ARGS="${LIB_ARGS} -liberty ${dest}"
    case "${n}" in *_SEQ_*) DFF_LIB="${dest}" ;; esac
done
step "liberty  ${CORNER}/${VT}, ${#lib_names[@]} files in ${LIB_DIR#"${REPO_DIR}/"}"

# ── technology macros (TODO #167g) ─────────────────────────────────────────
# A design whose RTL instantiates memory macros (gen-rtl.sh's <top>.macros)
# keeps them as instances: each macro's liberty view is read with -lib first, so
# it is a black box the netlist instantiates and `hierarchy -check` accepts, and
# its models (<top>.macros.f) are never read, so no memory becomes flip-flops.
# The same views go to `stat` (so the area counts each macro's) and to the STA
# (so a path into or out of one is timed through its arcs) -- never to
# dfflibmap or abc, which map logic. The views are single-corner (FakeRAM2.0
# writes one); a --corner other than TT still reads them as they are.
MACRO_LIBS=""
MACRO_N=0
MACRO_LIST="${OUT_DIR}/${TOP}.macros"
if [ -s "${MACRO_LIST}" ]; then
    [ -n "${DESIGN_MACRO_VIEWS:-}" ] || die "${MACRO_LIST#"${REPO_DIR}/"} lists macros and design.yaml names no macro-views:"
    while read -r m; do
        [ -n "${m}" ] || continue
        l="${REPO_DIR}/${DESIGN_MACRO_VIEWS}/lib/${m}.lib"
        [ -f "${l}" ] || die "macro ${m}: no ${DESIGN_MACRO_VIEWS}/lib/${m}.lib"
        MACRO_LIBS="${MACRO_LIBS} -liberty ${l}"
        MACRO_N=$((MACRO_N + 1))
    done < "${MACRO_LIST}"
    step "macros   ${MACRO_N} kind(s), black boxes from ${DESIGN_MACRO_VIEWS}/lib: $(tr '\n' ' ' < "${MACRO_LIST}")"
fi
STAT_LIB_ARGS="${LIB_ARGS}${MACRO_LIBS}"

# ASAP7's dont-use set, taken from the platform's own config rather than retyped.
DONT_USE=$(grep -hoE '^export DONT_USE_CELLS +\+?= *.*' "${PLATFORM}/config.mk" 2>/dev/null \
           | sed 's/^[^=]*= *//' | tr ' ' '\n' | grep -v '^$' | sort -u || true)
dfl_dont_use=""
for c in ${DONT_USE}; do dfl_dont_use="${dfl_dont_use} -dont_use ${c}"; done

# ── the delay target, from the same SDC P&R will sign off against ─────────
# One clock definition for both, with synthesis allowed to aim tighter through a
# period override rather than a second SDC. ORFS models exactly this as
# ABC_CLOCK_PERIOD_IN_PS, and its own gf12/bp_* designs set it explicitly. The
# regex is ORFS's own (flow/scripts/variables.mk), so a period this script accepts
# is a period ORFS accepts.
SDC="${SDC:-${REPO_DIR}/${DESIGN_DIR}/pnr/constraint.sdc}"
ABC_D=""
period=""
period_src=""
if [ -f "${SDC}" ]; then
    period=$(sed -nE "s/^set\s+clk_period\s+(\S+).*|.*-period\s+(\S+).*/\1\2/p" "${SDC}" | head -1 | awk '{print $1}')
    if [ -n "${period}" ]; then
        target=$(awk -v p="${period}" -v d="${DERATE}" 'BEGIN{printf "%d", p*d}')
        ABC_D=" -D ${target}"
        period_src="${SDC#"${REPO_DIR}/"}"
        step "target   ${target} ps for abc = ${period} ps (SDC) x ${DERATE} derate — $(awk -v t="${target}" 'BEGIN{printf "%.2f", 1e6/t/1000}') GHz (see the delay-target note below)"
    else
        warn "no clk_period found in ${SDC#"${REPO_DIR}/"} — mapping for area only"
    fi
elif [ -n "${DESIGN_CLOCK_NS:-}" ]; then
    # No SDC, but the design manifest names a clock. Using it is better than
    # mapping for area with no target at all, and it is NOT the same claim: an
    # SDC is what P&R signs off against, a manifest clock is a target this
    # design has stated and nothing has yet agreed to. area.txt says which one
    # produced the number, so a reader is never left guessing.
    period=$(ns_to_ps "${DESIGN_CLOCK_NS}")
    period_src="designs/${DESIGN}/design.yaml clock-ns"
    target=$(awk -v p="${period}" -v d="${DERATE}" 'BEGIN{printf "%d", p*d}')
    ABC_D=" -D ${target}"
    step "target   ${target} ps for abc = ${period} ps (${period_src}) x ${DERATE} derate — $(awk -v t="${target}" 'BEGIN{printf "%.2f", 1e6/t/1000}') GHz"
    warn "no ${SDC#"${REPO_DIR}/"} — the target is the manifest's clock, not an SDC P&R will honour (TODO #26)"
else
    warn "no ${SDC#"${REPO_DIR}/"} and no clock-ns in designs/${DESIGN}/design.yaml —"
    warn "  mapping for area only, with no delay target (TODO #26)"
fi

VT_TAG=${VT%VT}
SCRIPT="${SYNTH_DIR}/synth.ys"
MAPPED="${SYNTH_DIR}/${MAP_TOP}.mapped.v"
REGMAP="${SYNTH_DIR}/${MAP_TOP}.regs.json"
LOG="${SYNTH_DIR}/synth.log"

{
    printf '# generated by hdl/scripts/synth.sh — %s/%s, top=%s\n' "${CORNER}" "${VT}" "${MAP_TOP}"
    for l in ${MACRO_LIBS}; do [ "${l}" = "-liberty" ] || printf 'read_liberty -lib %s\n' "${l}"; done; for s in ${SOURCES}; do printf 'read_verilog -sv%s %s\n' "${read_args}" "${s}"; done
    printf 'hierarchy -top %s -check\n' "${MAP_TOP}"
    printf 'proc\n'
    printf '\n# ── FIRST CHECK: the gate. Before any opt, while the evidence exists.\n'
    printf 'check\n\n'
    if [ -n "${SCRAMBLE_SEED}" ]; then
        printf '# a noise sample (--scramble-seed): the same netlist, every non-port name permuted\n'
        printf 'rename -scramble-name -seed %s w:* c:* a:port_id %%d\n' "${SCRAMBLE_SEED}"
        printf '# rename alone keeps every object where it was in the module dicts, and abc and\n'
        printf '# opt walk those in that order: eight seeds mapped to one identical netlist.\n'
        printf '# sort re-files them by the new names, which is the permutation being measured.\n'
        printf 'sort\n\n'
    fi
    printf '# every register wire, tagged while proc has just made it a flop output, so the\n'
    printf '# register map below can name it after synthesis (an attribute; no logic moves)\n'
    printf 'setattr -set vlx_reg 1 t:$*dff* t:$_*DFF*_ %%u %%co:+[Q] w:* %%i\n'
    printf 'opt; memory; opt\n'
    if [ "${FLATTEN}" = 1 ]; then printf 'flatten\n'; fi
    printf 'synth -top %s\n' "${MAP_TOP}"
    printf '\n# ── the register map, for lec.sh. Each flop is named after the register bit it\n'
    printf '# holds while that name still exists; mapping puts an inverter behind the\n'
    printf '# QN-only ASAP7 flops and abc absorbs it, taking the name with it. The JSON\n'
    printf '# says, per register bit, which flop holds it or which constant replaced it.\n'
    printf 'rename -wire -suffix _reg t:$_*DFF*_\n'
    printf 'select w:* a:vlx_reg %%i t:$_*DFF*_ %%u\n'
    printf 'write_json -selected %s\n' "${REGMAP}"
    printf 'select -clear\n\n'
    printf 'dfflibmap%s%s\n' "${LIB_ARGS}" "${dfl_dont_use}"
    printf 'abc%s%s\n' "${LIB_ARGS}" "${ABC_D}"
    printf 'setundef -zero\n'
    printf 'hilomap -hicell TIEHIx1_ASAP7_75t_%s H -locell TIELOx1_ASAP7_75t_%s L\n' "${VT_TAG}" "${VT_TAG}"
    printf 'splitnets\n'
    printf 'opt_clean -purge\n'
    printf '\n# ── second check, after mapping. Reported, not gated: see the header.\n'
    printf 'check\n\n'
    printf 'stat -top %s%s\n' "${MAP_TOP}" "${STAT_LIB_ARGS}"
    printf 'write_verilog -noattr %s\n' "${MAPPED}"
    printf '\n# \u2500\u2500 flattened stat, for the TOTALS.\n'
    printf '# A hierarchical stat reports each module own cells and nothing that adds up:\n'
    printf '# its top block is "Local Count, excluding submodules". Flatten AFTER writing the\n'
    printf '# netlist, so the netlist stays hierarchical (readable, and what lec.sh compares)\n'
    printf '# while the numbers describe the whole design.\n'
    printf 'flatten\n'
    printf 'opt_clean -purge\n'
    printf 'stat -top %s%s\n' "${MAP_TOP}" "${STAT_LIB_ARGS}"
} > "${SCRIPT}"

# ── the flat-mapped figure (P-0017, decided 2026-12-16: option c) ────────
# The netlist above is mapped HIERARCHICALLY, and a pyCircuit 6 design puts every
# register in a primitive module of its own, so a register whose D is a constant
# stays a flop: fir maps to 717 flops and 786.8 um2 here, where the same circuit
# from Spire -- one flat module -- maps to 510 and 386.1, and layout, which ORFS
# flattens before mapping, builds 453 and 456. Neither number is wrong; they
# measure different things, and a comparison across front ends needs the one
# that measures the circuit. So a second, independent run maps the same RTL
# flattened FIRST and reports only its stat: `flat_*` in area.txt. It writes no
# netlist; everything else here -- the netlist lec reads, the per-module area,
# the STA, every existing figure -- is the hierarchical run, unchanged. Skipped
# for --flatten (the run above already is this one), a --block and a noise
# sample (--scramble-seed), none of which is compared across front ends.
FLAT_SCRIPT="${SYNTH_DIR}/synth-flat.ys"
FLAT_LOG="${SYNTH_DIR}/synth-flat.log"
FLAT_PASS=1
if [ "${FLATTEN}" = 1 ] || [ -n "${BLOCK}" ] || [ -n "${SCRAMBLE_SEED}" ]; then FLAT_PASS=0; fi
if [ "${FLAT_PASS}" = 1 ]; then
    {
        printf '# generated by hdl/scripts/synth.sh — the flat-mapped figure only (no netlist), %s/%s, top=%s\n' "${CORNER}" "${VT}" "${MAP_TOP}"
        for l in ${MACRO_LIBS}; do [ "${l}" = "-liberty" ] || printf 'read_liberty -lib %s\n' "${l}"; done; for s in ${SOURCES}; do printf 'read_verilog -sv%s %s\n' "${read_args}" "${s}"; done
        printf 'hierarchy -top %s -check\n' "${MAP_TOP}"
        printf 'proc\n'
        printf 'opt; memory; opt\n'
        printf 'flatten\n'
        printf 'synth -top %s\n' "${MAP_TOP}"
        printf 'dfflibmap%s%s\n' "${LIB_ARGS}" "${dfl_dont_use}"
        printf 'abc%s%s\n' "${LIB_ARGS}" "${ABC_D}"
        printf 'setundef -zero\n'
        printf 'hilomap -hicell TIEHIx1_ASAP7_75t_%s H -locell TIELOx1_ASAP7_75t_%s L\n' "${VT_TAG}" "${VT_TAG}"
        printf 'opt_clean -purge\n'
        printf 'stat -top %s%s\n' "${MAP_TOP}" "${STAT_LIB_ARGS}"
    } > "${FLAT_SCRIPT}"
fi

step "script   ${SCRIPT#"${REPO_DIR}/"}"
[ "${KEEP_SCRIPT}" = 1 ] && { step "--keep-script: stopping before yosys"; exit 0; }

# --reuse-log exists because mapping takes minutes and the parsing below is the
# fragile part: every field lives somewhere non-obvious in a 2 MB log, and getting one
# wrong used to cost a whole re-map to discover. Re-reading a log is not a measurement,
# so it says so.
if [ "${REUSE_LOG}" = 1 ]; then
    [ -f "${LOG}" ] || die "--reuse-log but no ${LOG#"${REPO_DIR}/"} to reuse"
    warn "--reuse-log: re-reading $(basename "${LOG}") from $(date -r "${LOG}" '+%Y-%m-%d %H:%M') — NOT re-mapping"
else
    step "mapping  ${MAP_TOP} under $(${YOSYS} -V | head -1 | cut -d' ' -f1-2), nice -n ${NICE} (minutes, not seconds)"
    set +e
    nice -n "${NICE}" "${YOSYS}" -l "${LOG}" -s "${SCRIPT}" >/dev/null 2>&1
    rc=$?
    set -e
    [ "${rc}" = 0 ] || { warn "yosys exited ${rc} — last lines of ${LOG#"${REPO_DIR}/"}:"; tail -20 "${LOG}" >&2; die "synthesis failed"; }
fi
# The flat-mapped figure's own run. A failure here costs the flat_* rows, never
# the stage: they are a comparison beside the result, not the result.
FLAT_OK=0
if [ "${FLAT_PASS}" = 1 ]; then
    if [ "${REUSE_LOG}" = 1 ]; then
        [ -f "${FLAT_LOG}" ] && FLAT_OK=1
    else
        step "mapping  ${MAP_TOP} again, flattened first, for the flat_* figure (P-0017)"
        set +e
        nice -n "${NICE}" "${YOSYS}" -l "${FLAT_LOG}" -s "${FLAT_SCRIPT}" >/dev/null 2>&1
        rc=$?
        set -e
        if [ "${rc}" = 0 ]; then FLAT_OK=1
        else warn "the flat-mapped run exited ${rc} (${FLAT_LOG#"${REPO_DIR}/"}) — no flat_* figure"; fi
    fi
fi

# ── read the numbers back out of the log ─────────────────────────────────
first_check=$(grep -m1 'Found and reported .* problems' "${LOG}" | grep -oE '[0-9]+' | head -1 || echo "?")
checks_all=$(grep -c 'Found and reported .* problems' "${LOG}" || true)

# One pass, and every value is the LAST occurrence on purpose: the script runs two
# stats (hierarchical, then flattened), and `synth` runs a third of its own before
# any mapping. That first one is full of generic $_AND_ cells with no area at all --
# reading it is how this script first reported "0 cells, 0 um2" over a netlist that
# had mapped perfectly well.
#
# Where each number lives, because none of it is where you would guess:
#   cells  -- "=== design hierarchy ===", the row for the top: Count INCLUDING
#             submodules. A "=== <module> ===" block reports "Local Count,
#             EXCLUDING submodules", which for the top is a few hundred of 590k.
#   area   -- "Chip area for top module", which is the only precise figure; the
#             hierarchy block rounds it to 3 significant figures (5.28E+04).
#   flops  -- summed per cell type out of the flattened top block, where with
#             -liberty the columns are `count area name`, so the count is $1.
#
# A LEAF TOP HAS NEITHER OF THOSE LINES, which --block made reachable (TODO #17):
# yosys prints "=== design hierarchy ===" and "Chip area for TOP module" only
# when the top instantiates something, so `--block decoder` -- 58 cells, purely
# combinational, no pyc_reg inside it -- reported 0 cells and 0 um2 over a
# netlist that had mapped fine. Both fall back to the top block own figures,
# which are then the whole module because nothing is excluded from them: the
# "N cells" row for the count, and "Chip area for module" for the area. The
# fallbacks are read only when the hierarchical lines are absent, so a design
# run still takes the numbers it always did.
#
# The END block prints matched STRINGS, never `x+0`: awk's default OFMT is %.6g, which
# turns 52788.668760 into 52788.7 -- and area is the one number this script exists to
# produce.
#
# Two shell traps in the awk below, both of which cost a synthesis run to find and
# neither of which `bash -n` reports, because a command substitution is only parsed
# when it runs:
#   * NO APOSTROPHES in awk comments. The program is single-quoted, so one apostrophe
#     ends it and bash parses the rest as code, failing several lines later with a
#     message pointing at the wrong line. That is what "awk's default OFMT" did.
#   * NO $(...) in the awk program -- use `nf1 = NF - 1; $nf1`, not `$(NF-1)`. Bash
#     reads it as a nested command substitution and eats the closing paren.
read -r cells area seqarea seqpct flops <<EOF
$(awk -v top="${MAP_TOP}" '
    # sprintf rather than a literal quote: this program is single-quoted inside a
    # command substitution inside a heredoc, and one apostrophe ends it.
    BEGIN { q = sprintf("%c", 39); leafarea = "Chip area for module " q "\\" top q ":" }
    /^=== design hierarchy ===/ { inh = 1; next }
    inh && $NF == top          { cells = $1; inh = 0 }
    $0 == "=== " top " ==="    { inflat = 1; fl = 0; next }
    /^=== / && $0 != "=== " top " ===" { inflat = 0 }
    inflat && $NF ~ /^(DFF|SDF|ASYNC|LATCH)[A-Za-z0-9]*_ASAP7/ { fl += $1 }
    /Chip area for top module/ { a = $NF }
    inflat && $NF == "cells"   { cl = $1 }
    index($0, leafarea)        { la = $NF }
    # nf1 rather than $(NF-1): this awk program sits inside a $( ) inside a heredoc, and
    # bash parses "$(NF-1)" as a NESTED command substitution -- it swallows the closing
    # paren and the whole substitution then fails to parse, several lines later and with
    # a message pointing at the wrong line. `bash -n` does not catch it either.
    /of which used for sequential elements/ { nf1 = NF - 1; sa = $nf1; sp = $NF }
    END { if (cells == "") cells = cl
          if (a == "")     a = la
          printf "%s %s %s %s %s\n", (cells==""?0:cells), (a==""?0:a), (sa==""?0:sa), (sp==""?"?":sp), fl+0 }
' "${LOG}")
EOF
seqpct=$(printf '%s' "${seqpct}" | tr -d '()')

# The flat run maps one module, so its top block holds everything: the "N cells"
# row, the flops summed per cell type, and "Chip area for module" (a leaf top has
# no "Chip area for top module" line). Last occurrence, as above: `synth` prints
# its own unmapped stat first.
flat_cells=""; flat_area=""; flat_flops=""
if [ "${FLAT_OK}" = 1 ]; then
    read -r flat_cells flat_area flat_flops <<FLATEOF
$(awk -v top="${MAP_TOP}" '
    $0 == "=== " top " ===" { inb = 1; fl = 0; next }
    /^=== /                 { inb = 0 }
    inb && $NF ~ /^(DFF|SDF|ASYNC|LATCH)[A-Za-z0-9]*_ASAP7/ { fl += $1 }
    inb && $NF == "cells"   { cl = $1 }
    /Chip area for (top )?module/ { a = $NF }
    END { printf "%s %s %s\n", cl, a, fl+0 }
' "${FLAT_LOG}")
FLATEOF
elif [ "${FLATTEN}" = 1 ] && [ -z "${BLOCK}" ] && [ -z "${SCRAMBLE_SEED}" ]; then
    flat_cells=${cells}; flat_area=${area}; flat_flops=${flops}
fi

# Did the delay target actually reach abc? Checked against the log rather than
# assumed, because the answer is not obvious: yosys runs abc TWICE per module.
# `synth -top` does its own generic pass first, which prints a bare `map` with no
# liberty and no target -- and reading only that line is how this script briefly
# concluded, wrongly, that -D was being ignored. The mapping that matters is the
# explicit `abc -liberty ... -D`, which takes the abc9 path and prints
# `&nf -D <ps>`. Match on that, and on `map -D` in case a future yosys routes the
# liberty mapping through the genlib script instead.
D_HONOURED=no
if [ -n "${ABC_D}" ]; then
    if grep -qE 'ABC: \+ (map|&nf) +-D' "${LOG}" 2>/dev/null; then
        D_HONOURED=yes
    else
        warn "abc ignored the delay target: it ran a bare 'map'. This netlist is mapped for AREA,"
        warn "  not for ${target} ps. The SDC still governs P&R; only synthesis is unconstrained."
    fi
fi

# ── timing, measured rather than requested ────────────────────────────────
# `-D` is what abc was ASKED for. It is not what the netlist achieves, and up to
# here nothing measured that -- so a green synth stage reported an area and said
# nothing at all about speed. OpenSTA on the mapped netlist closes that: same
# liberty, same corner, the period the target came from.
#
# What this number is, precisely. It is a pre-layout STA: zero wire load, zero
# clock skew and uncertainty, and input/output delay budgeted at 0 so the whole
# period is available to the block. Every one of those makes it OPTIMISTIC, and
# P&R will take some of it back (which is what the 0.9 derate above is for). It
# is a bound and a regression detector, not a signoff number, and area.txt says so.
#
# Skipped, not faked, when there is no STA binary or no period: a timing number
# nobody measured is worse than none.
#
# ── AND WHY THE SLACK ALONE IS NOT READABLE (TODO #94) ────────────────────
# This stage maps with one abc pass, sets no max_fanout and no max_capacitance,
# and buffers nothing afterwards -- so every broadcast in the netlist is a single
# x1 cell driving its whole cone. OpenSTA then charges that cone's capacitance to
# one hop, and the WNS that comes back can be a statement about FANOUT rather
# than about logic depth. A design in this tree reported WNS -509.39 ns at a 1 ns
# target, of which 489.40 ns was ONE hop: an INVx1 with 8265 loads. The forty
# gates after it cost 1.2 ns between them. "fmax 2.0 MHz" as a headline is not
# wrong so much as unreadable -- the reader cannot tell it from a design that is
# genuinely forty levels deep, and P&R, which does buffer, came back 250x better.
#
# So the same OpenSTA run is asked two more questions, and they cost two lines:
#
#   * `report_checks -fields {fanout capacitance slew}` puts a Fanout and a Cap
#     column beside every hop of the reported path, so the DOMINANT HOP -- the
#     single largest Delay on it -- can be named with its load count.
#   * `report_check_types -max_fanout -max_capacitance` names the worst-fanout
#     pin in the whole netlist and its load count, and the pin most over the
#     drive its own liberty cell declares. Reported whether or not they violate:
#     without `-violators` OpenSTA prints the worst of each kind either way.
#
# The verdict those two settle is `timing_limited_by` in area.txt. It says
# `fanout` when ONE hop is at least half the arrival time AND its net has more
# loads than the yardstick -- one gate costing more than the whole rest of the
# path put together, because of what it drives. Otherwise `logic`. Both numbers
# are printed in either case; only the word depends on a threshold.
WNS=""; TNS=""; STA_PATH=""; STA_NOTE=""
HOP_PIN=""; HOP_CELL=""; HOP_NS=""; HOP_FANOUT=""; HOP_SHARE=""; ARRIVAL_NS=""
WF_PIN=""; WF_LIMIT=""; WF_LOADS=""
WC_PIN=""; WC_LIMIT_PF=""; WC_PF=""
LIMITED_BY=""
STA="${OPENSTA_EXE:-sta}"
if [ -z "${period}" ]; then
    STA_NOTE="no clock period — nothing to measure against"
elif ! command -v "${STA}" >/dev/null 2>&1; then
    STA_NOTE="OpenSTA not found (set OPENSTA_EXE) — timing not measured"
else
    STA_TCL="${SYNTH_DIR}/sta.tcl"
    STA_LOG="${SYNTH_DIR}/sta.log"
    {
        for l in ${STAT_LIB_ARGS}; do
            [ "${l}" = "-liberty" ] && continue
            printf 'read_liberty %s\n' "${l}"
        done
        printf 'read_verilog %s\n' "${MAPPED}"
        printf 'link_design %s\n' "${MAP_TOP}"
        # ASAP7's liberty declares `time_unit : "1ps"`, and OpenSTA reports in the
        # library's unit unless told otherwise -- so a period given as 2.0 meant
        # 2 PICOSECONDS, and the first run of this reported WNS -1311 ns for a
        # design that closes comfortably. Pin the units instead of trusting the
        # library's, and every number below is in nanoseconds by construction.
        printf 'set_cmd_units -time ns -capacitance pF -voltage V -current mA -resistance kOhm -distance um\n'
        printf 'create_clock -name clk -period %s [get_ports clk]\n' \
            "$(awk -v p="${period}" 'BEGIN{printf "%.4f", p/1000}')"
        # Stated, not assumed away: the block gets the whole period at its
        # boundary. Report both so a reader can tell an I/O path from a reg-to-reg
        # one -- for this flow the reg-to-reg number is the one that survives P&R.
        printf 'set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]\n'
        printf 'set_output_delay 0 -clock clk [all_outputs]\n'
        printf 'report_worst_slack -max\n'
        printf 'report_tns\n'
        # The fields are the point, not decoration: Fanout and Cap beside each
        # hop's Delay are what tell a deep path from an unbuffered net.
        printf 'report_checks -path_delay max -group_path_count 1 -digits 4 -fields {fanout capacitance slew}\n'
        # A limit has to exist before OpenSTA will run the max_fanout check at
        # all -- ASAP7 declares none. It changes no netlist and no slack, and the
        # load count reported below is the same whatever it is set to. The
        # capacitance check needs no such line: ASAP7's cells carry their own
        # max_capacitance, which is the library's own word for "past this I am
        # not a driver any more".
        printf 'set_max_fanout %s [current_design]\n' "${MAX_FANOUT}"
        printf 'report_check_types -max_fanout -max_capacitance -digits 4\n'
    } > "${STA_TCL}"
    if "${STA}" -no_init -exit "${STA_TCL}" > "${STA_LOG}" 2>&1; then
        WNS=$(sed -nE 's/^worst slack max +(-?[0-9.]+).*/\1/p' "${STA_LOG}" | head -1)
        TNS=$(sed -nE 's/^tns max +(-?[0-9.]+).*/\1/p' "${STA_LOG}" | head -1)
        # "Startpoint: X" / "Endpoint: Y" from the one reported path.
        sp=$(sed -nE 's/^Startpoint: (\S+).*/\1/p' "${STA_LOG}" | head -1)
        ep=$(sed -nE 's/^Endpoint: (\S+).*/\1/p' "${STA_LOG}" | head -1)
        [ -n "${sp}" ] && STA_PATH="${sp} -> ${ep}"
        [ -n "${WNS}" ] || STA_NOTE="OpenSTA ran but reported no slack — see $(basename "${STA_LOG}")"

        # The dominant hop, and the arrival it is a share of. Read out of the
        # FIRST path block only: `-group_path_count 1` is one path per group,
        # and the groups after the first are other clocks' worst paths, not more
        # of this one. `done` is what stops the second Startpoint from reopening
        # the scan, and it is also why `data arrival time` is matched inside the
        # block -- the summary at the foot of the report says it a second time,
        # negated.
        #
        # A row of the path table with the fanout fields on is
        #     18   0.0083   0.0751   0.0434   0.0902 ^ cell1/.../_38_/Y (INVx1_...)
        # ie fanout, cap, slew, delay, arrival, edge, pin, cell. Matched on the
        # SHAPE of those fields rather than on a regex over the whole line: the
        # clock rows carry three numbers and no fanout, and an integer first
        # field plus a ^/v sixth is what separates them cleanly.
        read -r HOP_PIN HOP_CELL HOP_NS HOP_FANOUT ARRIVAL_NS <<< "$(awk '
            /^Startpoint:/          { if (done) exit; inpath = 1; next }
            inpath && NF >= 8 && $1 ~ /^[0-9]+$/ && ($6 == "^" || $6 == "v") {
                if ($4 + 0 > best + 0) { best = $4 + 0; pin = $7; cell = $8; fo = $1 }
            }
            inpath && $2 == "data" && $3 == "arrival" && $4 == "time" {
                arr = $1 + 0; done = 1; inpath = 0
            }
            END { if (pin != "") printf "%s %s %.4f %s %.4f\n", pin, cell, best, fo, arr }
        ' "${STA_LOG}")" || true

        # The netlist's worst fanout and its worst capacitance overload, from
        # the two report_check_types tables. One data row each (no -violators),
        # so the first line under a section header whose 2nd and 3rd fields are
        # numbers IS the answer; the "Pin Limit Fanout Slack" header and the
        # rule beneath it both fail that test.
        read -r WF_PIN WF_LIMIT WF_LOADS <<< "$(awk '
            /^max fanout$/       { sect = 1; next }
            /^max capacitance$/  { sect = 0; next }
            sect && NF >= 4 && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9]+$/ { print $1, $2, $3; exit }
        ' "${STA_LOG}")" || true
        read -r WC_PIN WC_LIMIT_PF WC_PF <<< "$(awk '
            /^max capacitance$/  { sect = 1; next }
            /^max fanout$/       { sect = 0; next }
            sect && NF >= 4 && $2 ~ /^[0-9.]+$/ && $3 ~ /^[0-9.]+$/ { print $1, $2, $3; exit }
        ' "${STA_LOG}")" || true

        # Half the arrival in one hop, on a net with more loads than the
        # yardstick. Both conditions, because either alone means something else:
        # a hop that is half the path on a fanout of 2 is a genuinely slow cell,
        # and a 9000-load net that is not on the critical path has not cost this
        # run anything yet.
        if [ -n "${HOP_NS}" ] && [ -n "${ARRIVAL_NS}" ]; then
            HOP_SHARE=$(awk -v h="${HOP_NS}" -v a="${ARRIVAL_NS}" \
                'BEGIN{ if (a+0 > 0) printf "%.1f%%", 100.0*h/a; else printf "?" }')
            LIMITED_BY=$(awk -v h="${HOP_NS}" -v a="${ARRIVAL_NS}" \
                             -v f="${HOP_FANOUT:-0}" -v y="${MAX_FANOUT}" \
                'BEGIN{ if (a+0 > 0 && h/a >= 0.5 && f+0 > y+0) print "fanout"; else print "logic" }')
        fi
    else
        STA_NOTE="OpenSTA failed — see ${STA_LOG#"${REPO_DIR}/"}"
        warn "${STA_NOTE}"
    fi
fi

# Hierarchical stat only: after the flatten there is just the top, so reading both
# stats listed the top module twice.
#
# Computed here rather than inside the redirection group below, and allowed to come
# back empty: a LEAF top has no hierarchy section at all, and with `set -o pipefail`
# the grep then failed the whole group -- `--block decoder` exited 1 having written a
# perfectly good area.txt, and never reached the CHECK gate that is the point of this
# script. A module that instantiates nothing has no breakdown to print, which is a
# fact about the module and not an error.
PER_MODULE=$(awk '/^=== design hierarchy ===/ {seen++} seen==1' "${LOG}" \
    | { grep "Chip area for .*module '" || true; } | sed "s/.*module '//; s/': */\t/" \
    | sort -k2 -rn | head -30)

{
    printf '# %s mapped to ASAP7 %s/%s by hdl/scripts/synth.sh\n' "${MAP_TOP}" "${CORNER}" "${VT}"
    printf '# yosys: %s\n' "$(${YOSYS} -V | head -1)"
    if [ -n "${BLOCK}" ]; then
        printf '#\n# A BLOCK OF %s, HARDENED ALONE (--block, TODO #17) -- not the design.\n' "${TOP}"
        printf '# Cells and area are this module and whatever it instantiates, and they are\n'
        printf '# real. The SLACK IS NOT: STA budgets the block boundary at zero input and\n'
        printf '# output delay, which cuts every path that leaves the module -- including the\n'
        printf '# one that limits this design, which starts at a top-level register (#27).\n'
        printf '# Compare a block against ITSELF across a rewrite; read the design number\n'
        printf '# from %s/synth/area.txt.\n' "${OUT_DIR#"${REPO_DIR}/"}"
    fi
    if [ -n "${SCRAMBLE_SEED}" ]; then
        printf '#\n# A NOISE SAMPLE (--scramble-seed %s, TODO #170) -- not the design result.\n' "${SCRAMBLE_SEED}"
        printf '# The same logic with every non-port name permuted before opt and abc; its\n'
        printf '# spread over seeds is the floor scripts/noise.py records, not a figure to quote.\n'
    fi
    if [ "${D_HONOURED:-no}" = yes ]; then
        printf '# delay target %s ps (%s: %s ps x %s derate), honoured by abc. No P&R.\n#\n' \
            "${target}" "${period_src:-unknown}" "${period}" "${DERATE}"
    elif [ -n "${ABC_D}" ]; then
        printf '# AREA-ORIENTED. A %s ps target was requested (%s: %s ps x %s derate) and abc\n' \
            "${target}" "${period_src:-unknown}" "${period}" "${DERATE}"
        printf '# IGNORED it -- yosys -D does not reach the liberty mapping path here.\n#\n'
    else
        printf '# NOT a signed-off number: area-oriented abc, no delay target, no SDC.\n#\n'
    fi
    [ -n "${SCRAMBLE_SEED}" ] && printf 'scramble_seed\t%s\n' "${SCRAMBLE_SEED}"
    printf 'first_check_problems\t%s\n' "${first_check}"
    printf 'cells\t%s\n' "${cells}"
    printf 'sequential_cells\t%s\n' "${flops}"
    printf 'area_um2\t%s\n' "${area}"
    printf 'sequential_area_um2\t%s\n' "${seqarea}"
    printf 'sequential_share\t%s\n' "${seqpct}"
    if [ -n "${flat_area}" ]; then
        printf '#\n# flat-mapped (P-0017): the same RTL flattened BEFORE mapping, so constants\n'
        printf '# cross module boundaries as in one flat module, or in ORFS. Compare front ends\n'
        printf '# on these; every other figure here is the hierarchical netlist above.\n'
        printf 'flat_cells\t%s\n' "${flat_cells}"
        printf 'flat_sequential_cells\t%s\n' "${flat_flops}"
        printf 'flat_area_um2\t%s\n' "${flat_area}"
    fi
    # The library these cells and this slack belong to, in the rows pnr.txt and
    # power.txt use too (hdl/scripts/tech-keys.sh), so a report can say whether
    # synthesis and P&R mapped against the same one.
    tech_keys "${VT}" "${CORNER}" "$(orfs_corner_of "${CORNER}")" \
        $(for n in "${lib_names[@]}"; do printf '%s ' "${LIB_DIR}/${n}.lib"; done)
    printf '#\n# timing — OpenSTA on the mapped netlist, PRE-LAYOUT and therefore optimistic:\n'
    printf '# zero wire load, zero clock uncertainty, I/O delay budgeted at 0. A bound and a\n'
    printf '# regression detector, not a signoff number. No P&R has been run.\n'
    printf '#\n# NOTHING HERE IS BUFFERED. This stage sets no max_fanout and no max_capacitance\n'
    printf '# and inserts no buffers, so a broadcast net is one cell driving its whole cone and\n'
    printf '# its delay lands on a single hop. critical_hop_* and worst_fanout_* are what let a\n'
    printf '# reader tell that apart from logic depth, and timing_limited_by is the verdict:\n'
    printf '# `fanout` = one hop is >= half the arrival AND drives more than %s loads.\n' "${MAX_FANOUT}"
    if [ "${LIMITED_BY}" = "fanout" ]; then
        printf '#\n# >>> THIS WNS IS A FANOUT NUMBER, NOT A LOGIC ONE. %s of the critical path is\n' "${HOP_SHARE}"
        printf '# >>> one hop, %s, driving %s loads. P&R buffers that net and this\n' "${HOP_PIN}" "${HOP_FANOUT}"
        printf '# >>> stage does not, so the two numbers are not comparable and this one is not\n'
        printf '# >>> a bound on the other. Read fmax from pnr, or re-map with a buffered flow.\n'
    fi
    if [ -n "${period}" ]; then
        printf 'clock_period_ps\t%s\n' "${period}"
        printf 'clock_period_from\t%s\n' "${period_src:-unknown}"
        printf 'abc_target_ps\t%s\n' "${target:-—}"
        printf 'abc_target_honoured\t%s\n' "${D_HONOURED:-no}"
    fi
    if [ -n "${WNS}" ]; then
        printf 'wns_ns\t%s\n' "${WNS}"
        printf 'tns_ns\t%s\n' "${TNS:-0}"
        printf 'fmax_mhz\t%s\n' "$(awk -v p="${period}" -v w="${WNS}" \
            'BEGIN{d=p/1000.0-w; if (d>0) printf "%.1f", 1000.0/d; else printf "?"}')"
        # What the figure is: 1/(period - WNS) on the one clock sta.tcl creates,
        # not a maximum anything searched for. The corner is `corner` above.
        printf 'fmax_clock\tclk\n'
        printf 'fmax_basis\ttarget-minus-slack\n'
        printf 'critical_path\t%s\n' "${STA_PATH:-—}"
        if [ -n "${HOP_PIN}" ]; then
            printf 'critical_hop\t%s %s\n' "${HOP_PIN}" "${HOP_CELL}"
            printf 'critical_hop_ns\t%s\n' "${HOP_NS}"
            printf 'critical_hop_share\t%s\n' "${HOP_SHARE:-—}"
            printf 'critical_hop_fanout\t%s\n' "${HOP_FANOUT:-—}"
            printf 'arrival_ns\t%s\n' "${ARRIVAL_NS}"
        fi
        if [ -n "${WF_PIN}" ]; then
            printf 'worst_fanout_pin\t%s\n' "${WF_PIN}"
            printf 'worst_fanout_loads\t%s\n' "${WF_LOADS}"
        fi
        if [ -n "${WC_PIN}" ]; then
            printf 'worst_cap_pin\t%s\n' "${WC_PIN}"
            printf 'worst_cap_pf\t%s\n' "${WC_PF}"
            printf 'worst_cap_limit_pf\t%s\n' "${WC_LIMIT_PF}"
        fi
        printf 'max_fanout_yardstick\t%s\n' "${MAX_FANOUT}"
        printf 'timing_limited_by\t%s\n' "${LIMITED_BY:-unknown}"
    else
        printf 'wns_ns\t—\t%s\n' "${STA_NOTE:-not measured}"
    fi
    if [ -n "${PER_MODULE}" ]; then
        printf '#\n# per-module area before the flatten, largest first\n'
        printf '%s\n' "${PER_MODULE}"
    else
        printf '#\n# no per-module breakdown: %s instantiates nothing, so the area above is all of it\n' "${MAP_TOP}"
    fi
} > "${SYNTH_DIR}/area.txt"



step "netlist  ${MAPPED#"${REPO_DIR}/"} ($(du -h "${MAPPED}" | cut -f1))"
step "area     ${SYNTH_DIR#"${REPO_DIR}/"}/area.txt"
step "stats    ${cells} cells, ${flops} sequential, ${area} µm², ${seqpct} sequential"
if [ -n "${flat_area}" ]; then
    step "flat     ${flat_cells} cells, ${flat_flops} sequential, ${flat_area} µm² — mapped flattened, for comparing front ends"
fi
if [ -n "${WNS}" ]; then
    step "timing   WNS ${WNS} ns at $(awk -v p="${period}" 'BEGIN{printf "%.2f", p/1000}') ns — $(awk -v p="${period}" -v w="${WNS}" \
        'BEGIN{d=p/1000.0-w; if (d>0) printf "fmax %.1f MHz", 1000.0/d; else printf "fmax ?"}'), critical path ${STA_PATH:-—}"
    step "         pre-layout: no wire load, no clock uncertainty, I/O budgeted at 0 — a bound, not a signoff number"
    if [ -n "${HOP_PIN}" ]; then
        step "         worst hop ${HOP_NS} ns (${HOP_SHARE:-?} of the ${ARRIVAL_NS} ns arrival) at ${HOP_PIN} ${HOP_CELL}, driving ${HOP_FANOUT} loads"
    fi
    if [ -n "${WF_PIN}" ]; then
        step "         worst fanout in the netlist ${WF_LOADS} loads on ${WF_PIN} — nothing here is buffered (yardstick ${MAX_FANOUT})"
    fi
    if [ "${LIMITED_BY}" = "fanout" ]; then
        warn "timing   THIS WNS IS A FANOUT NUMBER, NOT A LOGIC ONE: ${HOP_SHARE} of the path is one hop"
        warn "         driving ${HOP_FANOUT} loads. synth buffers nothing; P&R does. Do not read this as a bound"
        warn "         on the post-route number — see timing_limited_by in ${SYNTH_DIR#"${REPO_DIR}/"}/area.txt"
    fi
elif [ -n "${STA_NOTE}" ]; then
    warn "timing   ${STA_NOTE}"
fi

if [ "${first_check}" = "0" ]; then
    step "first CHECK clean (of ${checks_all} check pass(es)) ✓"
else
    printf '\033[31m[synth] FAIL:\033[0m first CHECK reported %s problem(s) — see %s\n' \
        "${first_check}" "${LOG#"${REPO_DIR}/"}" >&2
    echo "  This is the pass that matters: before opt, a multi-driven or undriven net is" >&2
    echo "  still visible. Run hdl/scripts/gen-rtl.sh --check first; its single-driver" >&2
    echo "  gate is upstream of this one and catches the usual cause." >&2
    exit 1
fi
}; exit
