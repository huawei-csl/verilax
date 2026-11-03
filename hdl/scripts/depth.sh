#!/usr/bin/env bash
#
# How many gates deep is this design, module by module?
#
#   hdl/scripts/depth.sh                    # every module of the default design, deepest first
#   hdl/scripts/depth.sh --design fir       # a sibling design
#   hdl/scripts/depth.sh scalar_rs muldiv   # only these modules
#   hdl/scripts/depth.sh --top-only         # just the whole flattened design
#   hdl/scripts/depth.sh -o <dir>           # read and write another build root
#
# Reads the design's own <build>/<top>.v — run gen-rtl.sh first — and reports,
# per module, the longest chain of gates between two registers (yosys `ltp
# -noff` on the generic netlist, after synth and flatten). Output goes to
# <build>/depth.txt and to stdout.
#
# WHY THIS EXISTS, and why it measures what it does (TODO #74).
#
# TODO #27 left two depth numbers that disagree and no way to reconcile them.
# pycc's `max_logic_depth` counts DSL ops, and F14 showed it neither bounds nor
# tracks the mapped depth: a 64x64 `*` is ONE DSL op and ~50 gates, while a
# 224-deep one-hot mux chain is 224 DSL ops and maps far shallower. The other
# number came out of a 74-minute P&R run. Nothing in between could answer "is
# this rewrite shallower?" in less than an hour, so the RTL work #27 called for
# had no instrument.
#
# This is that instrument, and it is deliberately NOT a pre-layout STA arrival.
# abc maps to xp25/xp33 cells and nothing in yosys buffers or resizes, so one
# weak gate driving 200 loads reports 1.8 ns and the arrival measures FANOUT
# rather than depth — on this design a rewrite that cut series gates by 5.7x
# read as 2 % SLOWER that way. P&R's repair_design is what fixes drive strength,
# which is why the honest end-to-end number stays pnr.sh's. A gate count needs
# no such repair to be meaningful, and it is the same quantity #27 quoted for
# the route it measured ("335 real logic gates in series").
#
# Generic gates, not ASAP7 cells, on purpose: the count is then a property of
# the RTL rather than of a cell library's compound gates, so two runs are
# comparable even if the liberty moves. Expect roughly 0.7-1.0 mapped ASAP7
# stages per generic gate.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"

die()  { printf '\033[31m[depth] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[depth]\033[0m %s\n' "$*"; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's

DESIGN="${DESIGN:-fir}"
OUT_DIR="${OUT_DIR:-}"
TOP_ONLY=0
MODULES=()
while [ $# -gt 0 ]; do
    case "$1" in
        --design)   DESIGN=${2:?--design needs a name}; shift 2 ;;
        -o|--out-dir) OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --top-only) TOP_ONLY=1; shift ;;
        -h|--help)  usage; exit 0 ;;
        -*)         die "unknown argument $1 (try --help)" ;;
        *)          MODULES+=("$1"); shift ;;
    esac
done

eval "$("${PYTHON:-python3}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no such design: ${DESIGN} (try scripts/flow.sh --designs)"
[ "${DESIGN_HAS_IMPL:-0}" = 1 ] || die "${DESIGN} has no RTL to measure"

TOP="${DESIGN_TOP}"
BUILD="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"
VERILOG="${BUILD}/${TOP}.v"
[ -f "${VERILOG}" ] || die "no ${DESIGN_BUILD}/${TOP}.v — run hdl/scripts/gen-rtl.sh --design ${DESIGN} first"

YOSYS="${YOSYS_EXE:-yosys}"
command -v "${YOSYS}" >/dev/null 2>&1 || [ -x "${YOSYS}" ] || die "yosys not found (set YOSYS_EXE)"

WORK="${BUILD}/depth"
mkdir -p "${WORK}"
OUT="${BUILD}/depth.txt"

# pyc_root and the <top> wrapper are wiring, and dff_*/dffe_* (sv2v's
# specialisations of pyCircuit's register primitives) have no combinational
# path at all and would report 0: none of them are design modules.
if [ "${#MODULES[@]}" -eq 0 ]; then
    if [ "${TOP_ONLY}" = 1 ]; then
        MODULES=("${TOP}")
    else
        mapfile -t MODULES < <(grep -oE '^module [A-Za-z0-9_]+' "${VERILOG}" | awk '{print $2}' | grep -vE '^(pyc_|dffe?_)')
    fi
fi

step "design   ${DESIGN} (${VERILOG#"${REPO_DIR}/"}), ${#MODULES[@]} module(s)"

measure() {
    local mod="$1" ys="${WORK}/$1.ys" log="${WORK}/$1.log"
    {
        printf 'read_verilog -I %s %s\n' "${INC}" "${VERILOG}"
        printf 'hierarchy -check -top %s\n' "${mod}"
        printf 'proc\nopt; memory; opt\n'
        printf 'synth -top %s\n' "${mod}"
        printf 'flatten\nopt_clean -purge\n'
        printf 'stat -top %s\n' "${mod}"
        printf 'ltp -noff\n'
    } > "${ys}"
    "${YOSYS}" -q -l "${log}" "${ys}" >/dev/null 2>&1 || { echo "FAIL"; return 0; }
    grep -o 'length=[0-9]*' "${log}" | tail -1 | cut -d= -f2
}

{
    printf '# longest register-to-register gate chain, per module\n'
    printf '# %s %s, yosys `ltp -noff` on the generic netlist (hdl/scripts/depth.sh)\n' \
        "${DESIGN}" "$(git -C "${REPO_DIR}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    printf '#\n# depth\tmodule\n'
} > "${OUT}"

for mod in "${MODULES[@]}"; do
    d=$(measure "${mod}")
    printf '%s\t%s\n' "${d:-0}" "${mod}" >> "${OUT}"
    printf '  %-8s %s\n' "${d:-0}" "${mod}"
done

# Deepest first, header kept at the top.
{ head -4 "${OUT}"; tail -n +5 "${OUT}" | sort -k1,1nr; } > "${OUT}.tmp" && mv "${OUT}.tmp" "${OUT}"
step "wrote    ${OUT#"${REPO_DIR}/"}"
}; exit
