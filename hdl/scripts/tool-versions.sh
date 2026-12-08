#!/usr/bin/env bash
#
# Every tool the flow's stages run, as the stage scripts resolve it: name,
# version, path, checkout revision and gitlink pin, and the stages that run it.
#
#   hdl/scripts/tool-versions.sh               # TSV on stdout
#   hdl/scripts/tool-versions.sh --hdl spire   # the Spire front end instead of pyCircuit
#
# Columns: tool, version, path, rev, pin, stages. An absent tool is a row whose
# version is `not found`, never an error: this records what a run had, and a
# stage that cannot run without a tool says so itself. `-` is an empty cell.
# `stages` is space-separated stage names; `*` is every stage, `report` is the
# status renderer (flow_report.py), which no stage runs.
#
# WHY THE STAGE SCRIPTS' RESOLUTION AND NOT PATH. A run's provenance once said
# Yosys 0.51 -- the one PATH finds -- while synth.sh, lec.sh and ORFS ran
# YOSYS_EXE, a 0.63 build, and synth/area.txt said so two directories away. Each
# row below resolves its binary the way the script that runs it does: synth.sh's
# `${YOSYS_EXE:-yosys}`, pnr.sh's OPENROAD_EXE, klayout-capped.sh --resolve.
# Where two stages resolve the same tool differently (gen-rtl.sh's --check and
# ndf2rtl.py run `yosys` from PATH), it is two rows.
#
# The stage lists agree with harness.yaml's `needs:` (scripts/tests checks that)
# and name the others from the scripts themselves.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -uo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR="${REPO_DIR:-$(cd "${HERE}/../.." && pwd)}"
[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"

HDL="${DESIGN_HDL:-}"
while [ $# -gt 0 ]; do
    case "$1" in
        --hdl) HDL="${2:-}"; shift 2 ;;
        -h|--help) awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; exit 0 ;;
        *) printf 'tool-versions.sh: unknown argument %s\n' "$1" >&2; exit 2 ;;
    esac
done

PYTHON="${PYTHON:-python3}"
PYCIRCUIT_BIN="${PYCIRCUIT_BIN:-${PYCIRCUIT6_BIN:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin}}"

# row <tool> <version> <path> <rev> <pin> <stages>
row() {
    local c out=""
    for c in "${2:-not found}" "${3:--}" "${4:--}" "${5:--}"; do
        out="${out}${c//$'\t'/ }"$'\t'
    done
    printf '%s\t%s%s\n' "$1" "${out}" "$6"
}

# which <name-or-path> — the executable, or nothing.
which_bin() {
    case "$1" in
        */*) [ -x "$1" ] && printf '%s\n' "$1" ;;
        *)   command -v "$1" 2>/dev/null ;;
    esac
    return 0
}

# first_line <cmd...> — the first non-blank line the command prints, bounded in time.
first_line() {
    { timeout 30 "$@" </dev/null 2>&1 || true; } | sed -n '/[^[:space:]]/{s/^[[:space:]]*//;s/[[:space:]]*$//;p;q;}'
}

rev_of() { git -C "$1" rev-parse --short=8 HEAD 2>/dev/null || true; }
pin_of() { git -C "${REPO_DIR}" rev-parse --short=8 ":$1" 2>/dev/null || true; }

# tool <name> <binary> <stages> [version-args...] — one row for a binary.
tool() {
    local name="$1" bin="$2" stages="$3" path ver=""
    shift 3
    path=$(which_bin "${bin}")
    [ -n "${path}" ] && ver=$(first_line "${path}" "$@")
    ver="${ver%% (git sha1*}"          # yosys appends its whole compiler command line
    row "${name}" "${ver}" "${path:-${bin}}" "" "" "${stages}"
}

# ---- the front end ------------------------------------------------------------
if [ "${HDL}" = spire ]; then
    row "Spire" "$([ -d "${SPIRE_ROOT}/src" ] && echo "Spire @ $(rev_of "${SPIRE_ROOT}")")" \
        "${SPIRE_ROOT}" "$(rev_of "${SPIRE_ROOT}")" "$(pin_of toolchains/spire)" "deps impl-gate rtl"
    tool "Spire Python" "${SPIRE_PYTHON}" "deps impl-gate rtl" --version
else
    row "pyCircuit" "$([ -d "${PYCIRCUIT_ROOT}/include/verilog" ] && echo "pyCircuit 6 @ $(rev_of "${PYCIRCUIT_ROOT}")")" \
        "${PYCIRCUIT_ROOT}" "$(rev_of "${PYCIRCUIT_ROOT}")" "$(pin_of toolchains/pycircuit6)" \
        "deps impl-gate rtl backends check-pycc check-backends"
    pyc="$(which_bin "${PYCIRCUIT_BIN}/pycircuit")"
    row "pycircuit (compiler)" "$([ -n "${pyc}" ] && echo "built from the checkout above")" \
        "${pyc:-${PYCIRCUIT_BIN}/pycircuit}" "" "" "impl-gate rtl backends check-pycc check-backends"
    # The MLIR/LLVM the compiler was linked against: pycircuit-opt is an mlir-opt,
    # and `--version` prints the LLVM release it was built from.
    opt="$(which_bin "${PYCIRCUIT_BIN}/pycircuit-opt")"
    llvm=""
    [ -n "${opt}" ] && llvm=$({ timeout 30 "${opt}" --version </dev/null 2>&1 || true; } \
        | sed -n 's/.*LLVM version \([^ ]*\).*/MLIR\/LLVM \1/p' | head -1)
    row "MLIR/LLVM" "${llvm}" "${opt:-${PYCIRCUIT_BIN}/pycircuit-opt}" "" "" \
        "impl-gate rtl backends check-pycc check-backends"
fi
tool "sv2v" "${SV2V:-sv2v}" "rtl check-pycc" --version

# ---- simulation and software ---------------------------------------------------
tool "Python" "${PYTHON}" "*" --version
tool "Verilator" "verilator" "rtlsim check-pycc check-backends conform-rtl conform-synth conform-pnr signoff power" --version
tool "g++" "g++" "rtlsim check-pycc check-backends" --version
tool "cmake" "cmake" "esl model" --version

# ---- synthesis, equivalence, layout --------------------------------------------
# Two Yosys rows when they are two binaries: gen-rtl.sh --check and ndf2rtl.py's
# gate elaborate under the one on PATH; synth.sh, lec.sh and ORFS run YOSYS_EXE.
path_yosys=$(which_bin yosys)
exe_yosys=$(which_bin "${YOSYS_EXE:-yosys}")
if [ -n "${path_yosys}" ] && [ -n "${exe_yosys}" ] \
   && [ "$(readlink -f "${path_yosys}")" = "$(readlink -f "${exe_yosys}")" ]; then
    tool "Yosys" "${exe_yosys}" "impl-gate rtl synth lec pnr signoff" -V
else
    tool "Yosys (on PATH)" "yosys" "impl-gate rtl" -V
    tool "Yosys (YOSYS_EXE)" "${YOSYS_EXE:-yosys}" "synth lec pnr signoff" -V
fi
tool "OpenSTA" "${OPENSTA_EXE:-sta}" "synth pnr signoff" -version
tool "OpenROAD" "${OPENROAD_EXE:-openroad}" "pnr signoff power" -version
klayout=$("${HERE}/klayout-capped.sh" --resolve 2>/dev/null || true)
tool "KLayout" "${klayout:-klayout}" "pnr signoff" -v

# ---- the flow scripts and the PDK ----------------------------------------------
orfs_rev=$(rev_of "${OPENROAD_ROOT}")
orfs_pin=$(pin_of toolchains/openroad)
row "ORFS" "$([ -d "${ORFS_DIR}" ] && echo "OpenROAD-flow-scripts @ ${orfs_rev}")" \
    "${OPENROAD_ROOT}" "${orfs_rev}" "${orfs_pin}" "synth pnr signoff power"
# The PDK is the ORFS platform directory, so it is pinned by ORFS's gitlink; the
# version is the last ORFS commit that touched it, which is what changes when
# the libraries or the rule decks do.
asap7="${ORFS_DIR}/platforms/asap7"
asap7_ver=""
if [ -d "${asap7}" ]; then
    asap7_ver="ASAP7, asap7sc7p5t 7.5-track"
    last=$(git -C "${OPENROAD_ROOT}" log -1 --abbrev=8 --format='%h %cs' -- "${asap7}" 2>/dev/null || true)
    [ -n "${last}" ] && asap7_ver="${asap7_ver}, platform last changed ${last}"
fi
row "ASAP7 PDK" "${asap7_ver}" "${asap7}" "${orfs_rev}" "${orfs_pin}" \
    "synth lec conform-synth conform-pnr pnr signoff power"
tool "pandoc" "pandoc" "report" --version
exit 0
}; exit
