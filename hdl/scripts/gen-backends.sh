#!/usr/bin/env bash
#
# Link a design once, then emit that ONE linked design to BOTH backends — for a
# design written in pyCircuit 6 (`rtl.pycircuit: 6`). A pyCircuit 4 design is
# handed to gen-backends-pyc4.sh, the old route kept whole (TODO #152).
#
#   hdl/scripts/gen-backends.sh [--design <name>] [--out <dir>] [--pycircuit <root>]
#
# The point of doing it in one script is the invariant every backend-equivalence
# check rests on: the C++ model and the Verilog netlist must come from a
# byte-identical linked design (<top>.ac), or a difference between them could
# just be two different compilations of the Python source rather than a backend
# disagreement. A run that compiled twice, once per backend, would not give that
# guarantee.
#
# Everything lands in --out (default <the design's build root>/backends): the
# linked design and the Verilog exactly as gen-rtl.sh makes them (gen-rtl.sh
# writes both, into this directory), the C++ model as pyCircuit emits it (cpp/,
# a CMake-buildable source set over pyCircuit's Runtime), and a provenance
# record of the pair. The design decides the top module, the Python source root,
# the root module and that build root, all from designs/<name>/design.yaml
# (TODO #61); the default is the same design scripts/flow.sh defaults to.
#
# Environment (or hdl/scripts/local.env, which is sourced if present):
#   PYCIRCUIT6_ROOT  pyCircuit checkout (default: <repo>/toolchains/pycircuit6)
#   PYTHON          interpreter with click + pyyaml
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
DESIGN="${DESIGN:-fir}"
TOP=""

PYCIRCUIT6_ROOT=""
OUT_DIR=""
ALLOW_MULTIDRIVEN=0

die() { printf '\033[31m[gen-backends] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[gen-backends]\033[0m %s\n' "$*"; }

ORIG_ARGS=("$@")
while [ $# -gt 0 ]; do
    case "$1" in
        --design)    DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)       TOP=${2:?--top needs a module name};  shift 2 ;;
        --pycircuit) PYCIRCUIT6_ROOT=${2:?}; shift 2 ;;
        --out)       OUT_DIR=${2:?};        shift 2 ;;
        # Passed through to gen-rtl.sh's multi-driver gate, for inspecting a
        # netlist that gate would refuse. Never for a measured run.
        --allow-multidriven) ALLOW_MULTIDRIVEN=1; shift ;;
        *) die "unknown argument: $1" ;;
    esac
done

# Reuse the flow's own local path config — the same git-ignored file
# gen-rtl.sh sources — so this script needs no arguments at all. Real
# environment variables, and anything already given on the command line, still
# win.
#
# PYCIRCUIT6_ROOT is guarded explicitly for a reason: local.env is where a host
# points the flow at a pyCircuit other than the pinned submodule, and without
# the guard sourcing it would silently overrule --pycircuit. That is the one
# variable this script must never lose: it decides *which design* gets measured,
# and the whole point of doing both backends here is that they come from one
# source.
LOCAL_ENV="${HERE}/local.env"
if [ -f "${LOCAL_ENV}" ]; then
    _py_pre="${PYTHON:-}"; _root_pre="${PYCIRCUIT6_ROOT:-}"
    # shellcheck disable=SC1090
    . "${LOCAL_ENV}"
    [ -n "${_py_pre}" ]   && PYTHON="${_py_pre}"
    [ -n "${_root_pre}" ] && PYCIRCUIT6_ROOT="${_root_pre}"
fi
PYTHON="${PYTHON:-python3}"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
PYCIRCUIT6_ROOT="${PYCIRCUIT6_ROOT:-${REPO_DIR}/toolchains/pycircuit6}"

# A design still written in pyCircuit 4 takes the old route, kept whole in
# gen-backends-pyc4.sh (TODO #152); `--pycircuit` there names a pyc4 checkout.
if [ "$(pycircuit_version "${DESIGN}")" != 6 ]; then
    exec "${HERE}/gen-backends-pyc4.sh" "${ORIG_ARGS[@]}"
fi

DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"
[ -n "${DESIGN_RTL_ROOT}" ] || die "design '${DESIGN}' declares no rtl.root — \
it is a specification, not a generator. scripts/design.py show ${DESIGN}"
TOP="${TOP:-${DESIGN_TOP}}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}/backends}"

[ -d "${PYCIRCUIT6_ROOT}" ] || die "PYCIRCUIT6_ROOT does not exist: ${PYCIRCUIT6_ROOT}"
PYCIRCUIT6_ROOT="$(cd "${PYCIRCUIT6_ROOT}" && pwd)"
PYC="${PYCIRCUIT6_BIN:-${PYCIRCUIT6_ROOT}/.pycircuit_out/toolchain/install/bin}/pycircuit"
TOP_PY="${REPO_DIR}/${DESIGN_ENTRY}"
[ -x "${PYC}" ]      || die "pycircuit not found or not executable: ${PYC} — see toolchains/README.md"
[ -f "${TOP_PY}" ]   || die "no implementation for '${DESIGN}': ${DESIGN_ENTRY} does not exist.
       Write it, or have it written:  scripts/ndf2rtl.py --design ${DESIGN}"

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
FINAL="${OUT_DIR}/${TOP}.ac"
VERILOG="${OUT_DIR}/${TOP}.v"
CPP_DIR="${OUT_DIR}/cpp"

step "pyCircuit  ${PYCIRCUIT6_ROOT} @ $(git -C "${PYCIRCUIT6_ROOT}" rev-parse --short=7 HEAD 2>/dev/null || echo '?')"
step "design     ${DESIGN} — ${DESIGN_TITLE}"
step "repo       ${REPO_DIR} @ $(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')"
step "out        ${OUT_DIR}"

# --- 1. compile, link and the Verilog: gen-rtl.sh, into this directory ------
# The Verilog leg IS the flow's rtl stage, run with this directory as its out
# dir, so what the equivalence checks compare is what synthesis reads — not a
# second lowering that merely looks like it.
step "1/2 linking and emitting Verilog (gen-rtl.sh)"
RTL_ARGS=(--design "${DESIGN}" --top "${TOP}" -o "${OUT_DIR}")
[ "${ALLOW_MULTIDRIVEN}" = 1 ] && RTL_ARGS+=(--allow-multidriven)
PYCIRCUIT6_ROOT="${PYCIRCUIT6_ROOT}" PYTHON="${PYTHON}" \
    bash "${HERE}/gen-rtl.sh" "${RTL_ARGS[@]}" > "${OUT_DIR}/gen-rtl.log" 2>&1 \
    || { tail -20 "${OUT_DIR}/gen-rtl.log" >&2; die "gen-rtl.sh failed — full log: ${OUT_DIR}/gen-rtl.log"; }
[ -f "${FINAL}" ] && [ -f "${VERILOG}" ] || die "gen-rtl.sh did not write ${FINAL} and ${VERILOG}"
step "    final   $(wc -c <"${FINAL}") bytes, sha256 $(sha256sum "${FINAL}" | cut -c1-16)"
step "    verilog $(wc -c <"${VERILOG}") bytes, $(grep -c '^module ' "${VERILOG}") modules"

# --- 2. that same linked design -> C++ -------------------------------------
step "2/2 emitting C++"
rm -rf "${CPP_DIR}"
"${PYC}" emit "${FINAL}" --target cpp -o "${CPP_DIR}" > "${OUT_DIR}/emit-cpp.log" 2>&1 \
    || { tail -20 "${OUT_DIR}/emit-cpp.log" >&2; die "pycircuit emit --target cpp failed"; }
step "    cpp     $(find "${CPP_DIR}" \( -name '*.cpp' -o -name '*.hpp' \) | wc -l) files in ${CPP_DIR}"

cpp_sum=$(cd "${CPP_DIR}" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
cat > "${OUT_DIR}/provenance.txt" <<EOF
generated    $(date -Is)
design       ${DESIGN} — top ${TOP}, root ${DESIGN_MODULE}, source ${DESIGN_RTL_ROOT}
pyCircuit    ${PYCIRCUIT6_ROOT} @ $(git -C "${PYCIRCUIT6_ROOT}" rev-parse HEAD 2>/dev/null || echo '?')
             branch $(git -C "${PYCIRCUIT6_ROOT}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')
             dirty:  $(git -C "${PYCIRCUIT6_ROOT}" status --porcelain | wc -l) file(s)
repo         ${REPO_DIR} @ $(git -C "${REPO_DIR}" rev-parse HEAD 2>/dev/null || echo '?')
             branch $(git -C "${REPO_DIR}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')
pycircuit    ${PYC}
final sha256 $(sha256sum "${FINAL}" | cut -d' ' -f1)
cpp/  sha256 ${cpp_sum}   (over the sorted per-file sums)
v     sha256 $(sha256sum "${VERILOG}" | cut -d' ' -f1)
EOF

step "done. provenance in ${OUT_DIR}/provenance.txt"
}; exit
