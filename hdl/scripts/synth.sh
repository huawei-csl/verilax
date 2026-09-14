#!/usr/bin/env bash
#
# A design's RTL -> ASAP7 gate netlist, cell count and area, under yosys.
#
#   hdl/scripts/synth.sh                    # map, gate on the first CHECK, write stats
#   hdl/scripts/synth.sh --design fir       # a sibling design (default: fir)
#   hdl/scripts/synth.sh --corner SS        # liberty corner: TT (default), FF, SS
#   hdl/scripts/synth.sh --vt LVT           # threshold flavour: RVT (default), LVT, SLVT
#   hdl/scripts/synth.sh --flatten          # flatten before mapping (loses per-module area)
#   hdl/scripts/synth.sh --keep-script      # write the .ys and stop
#   hdl/scripts/synth.sh --reuse-log        # re-read the last log, do not re-map
#   hdl/scripts/synth.sh --derate 1.0       # do not over-constrain (default 0.9)
#   hdl/scripts/synth.sh --sdc <file>       # constraints (default designs/<name>/pnr/constraint.sdc)
#   hdl/scripts/synth.sh --block scalar_rs  # harden ONE module of the design, alone
#   hdl/scripts/synth.sh --top other_top    # a second top in the same build root
#
# Outputs, all under <out-dir>/synth/, where <out-dir> is the design's own build
# root from designs/<name>/design.yaml — no two designs share one:
#   <top>.mapped.v          the gate netlist
#   synth.ys                the exact script that produced it
#   synth.log               the full yosys log
#   area.txt                cells, area, sequential share, per-module breakdown,
#                           and the measured timing (WNS, TNS, fmax, critical path)
#   sta.tcl / sta.log       the OpenSTA run behind those timing numbers
#
# --block PUTS ITS ARTIFACTS SOMEWHERE ELSE, and that is the point (TODO #17).
# A block run writes the same six files under <out-dir>/synth/blocks/<module>/,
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

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[synth] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[synth]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[synth] warn:\033[0m %s\n' "$*" >&2; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"

# The design decides the top module and the build root it reads from; both come
# from designs/<name>/design.yaml (TODO #61). TOP and OUT_DIR still win when set
# explicitly, so every existing invocation keeps working unchanged.
DESIGN="${DESIGN:-fir}"
OUT_DIR="${OUT_DIR:-}"
TOP="${TOP:-}"
BLOCK=""
CORNER="${SYNTH_CORNER:-TT}"
VT="${SYNTH_VT:-RVT}"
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
PLATFORM="${ASAP7_PLATFORM:-${REPO_DIR}/toolchains/openroad/flow/platforms/asap7}"

while [ $# -gt 0 ]; do
    case "$1" in
        --design)     DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)        TOP=${2:?--top needs a module name}; shift 2 ;;
        --block)      BLOCK=${2:?--block needs a module name}; shift 2 ;;
        -o|--out-dir)   OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --corner)       CORNER=${2:?--corner needs TT, FF or SS}; shift 2 ;;
        --vt)           VT=${2:?--vt needs RVT, LVT or SLVT}; shift 2 ;;
        --flatten)      FLATTEN=1; shift ;;
        --keep-script)  KEEP_SCRIPT=1; shift ;;
        --reuse-log)    REUSE_LOG=1; shift ;;
        --derate)       DERATE=${2:?--derate needs a factor}; shift 2 ;;
        --sdc)          SDC=${2:?--sdc needs a path}; shift 2 ;;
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
if [ -z "${DESIGN_TOP}" ] && [ -f "${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk" ] \
       && grep -q '^export VERILOG_FILES' "${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk"; then
    step "design   ${DESIGN} — SystemVerilog, synthesised by ORFS's slang front-end"
    GEN="${REPO_DIR}/designs/${DESIGN}/hw/syn/gen-sources.sh"
    if [ -x "${GEN}" ]; then
        step "sources  ${GEN#"${REPO_DIR}/"}"
        bash "${GEN}" "${REPO_DIR}/${DESIGN_BUILD}/syn" >/dev/null || \
            die "the source set could not be assembled — run ${GEN#"${REPO_DIR}/"} to see why"
    fi
    exec bash "${REPO_DIR}/hdl/scripts/pnr.sh" --design "${DESIGN}" --to synth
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
# The filelist carries the +incdir+ for pyCircuit's runtime/verilog primitives,
# which the emitted <top>.v `include`s by bare name. Read it rather than reconstructing
# it, so this script cannot drift from what gen-rtl.sh actually wrote.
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
    period=$(awk -v ns="${DESIGN_CLOCK_NS}" 'BEGIN{printf "%d", ns*1000}')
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
LOG="${SYNTH_DIR}/synth.log"

{
    printf '# generated by hdl/scripts/synth.sh — %s/%s, top=%s\n' "${CORNER}" "${VT}" "${MAP_TOP}"
    for s in ${SOURCES}; do printf 'read_verilog -sv%s %s\n' "${read_args}" "${s}"; done
    printf 'hierarchy -top %s -check\n' "${MAP_TOP}"
    printf 'proc\n'
    printf '\n# ── FIRST CHECK: the gate. Before any opt, while the evidence exists.\n'
    printf 'check\n\n'
    printf 'opt; memory; opt\n'
    if [ "${FLATTEN}" = 1 ]; then printf 'flatten\n'; fi
    printf 'synth -top %s\n' "${MAP_TOP}"
    printf 'dfflibmap%s%s\n' "${LIB_ARGS}" "${dfl_dont_use}"
    printf 'abc%s%s\n' "${LIB_ARGS}" "${ABC_D}"
    printf 'setundef -zero\n'
    printf 'hilomap -hicell TIEHIx1_ASAP7_75t_%s H -locell TIELOx1_ASAP7_75t_%s L\n' "${VT_TAG}" "${VT_TAG}"
    printf 'splitnets\n'
    printf 'opt_clean -purge\n'
    printf '\n# ── second check, after mapping. Reported, not gated: see the header.\n'
    printf 'check\n\n'
    printf 'stat -top %s%s\n' "${MAP_TOP}" "${LIB_ARGS}"
    printf 'write_verilog -noattr %s\n' "${MAPPED}"
    printf '\n# \u2500\u2500 flattened stat, for the TOTALS.\n'
    printf '# A hierarchical stat reports each module own cells and nothing that adds up:\n'
    printf '# its top block is "Local Count, excluding submodules". Flatten AFTER writing the\n'
    printf '# netlist, so the netlist stays hierarchical (readable, and what lec.sh compares)\n'
    printf '# while the numbers describe the whole design.\n'
    printf 'flatten\n'
    printf 'opt_clean -purge\n'
    printf 'stat -top %s%s\n' "${MAP_TOP}" "${LIB_ARGS}"
} > "${SCRIPT}"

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
WNS=""; TNS=""; STA_PATH=""; STA_NOTE=""
STA="${OPENSTA_EXE:-sta}"
if [ -z "${period}" ]; then
    STA_NOTE="no clock period — nothing to measure against"
elif ! command -v "${STA}" >/dev/null 2>&1; then
    STA_NOTE="OpenSTA not found (set OPENSTA_EXE) — timing not measured"
else
    STA_TCL="${SYNTH_DIR}/sta.tcl"
    STA_LOG="${SYNTH_DIR}/sta.log"
    {
        for l in ${LIB_ARGS}; do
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
        printf 'report_checks -path_delay max -group_path_count 1 -digits 4\n'
    } > "${STA_TCL}"
    if "${STA}" -no_init -exit "${STA_TCL}" > "${STA_LOG}" 2>&1; then
        WNS=$(sed -nE 's/^worst slack max +(-?[0-9.]+).*/\1/p' "${STA_LOG}" | head -1)
        TNS=$(sed -nE 's/^tns max +(-?[0-9.]+).*/\1/p' "${STA_LOG}" | head -1)
        # "Startpoint: X" / "Endpoint: Y" from the one reported path.
        sp=$(sed -nE 's/^Startpoint: (\S+).*/\1/p' "${STA_LOG}" | head -1)
        ep=$(sed -nE 's/^Endpoint: (\S+).*/\1/p' "${STA_LOG}" | head -1)
        [ -n "${sp}" ] && STA_PATH="${sp} -> ${ep}"
        [ -n "${WNS}" ] || STA_NOTE="OpenSTA ran but reported no slack — see $(basename "${STA_LOG}")"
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
    printf 'first_check_problems\t%s\n' "${first_check}"
    printf 'cells\t%s\n' "${cells}"
    printf 'sequential_cells\t%s\n' "${flops}"
    printf 'area_um2\t%s\n' "${area}"
    printf 'sequential_area_um2\t%s\n' "${seqarea}"
    printf 'sequential_share\t%s\n' "${seqpct}"
    printf '#\n# timing — OpenSTA on the mapped netlist, PRE-LAYOUT and therefore optimistic:\n'
    printf '# zero wire load, zero clock uncertainty, I/O delay budgeted at 0. A bound and a\n'
    printf '# regression detector, not a signoff number. No P&R has been run.\n'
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
        printf 'critical_path\t%s\n' "${STA_PATH:-—}"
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
if [ -n "${WNS}" ]; then
    step "timing   WNS ${WNS} ns at $(awk -v p="${period}" 'BEGIN{printf "%.2f", p/1000}') ns — $(awk -v p="${period}" -v w="${WNS}" \
        'BEGIN{d=p/1000.0-w; if (d>0) printf "fmax %.1f MHz", 1000.0/d; else printf "fmax ?"}'), critical path ${STA_PATH:-—}"
    step "         pre-layout: no wire load, no clock uncertainty, I/O budgeted at 0 — a bound, not a signoff number"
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
