#!/usr/bin/env bash
#
# Emit a design's MLIR once, then lower that ONE file to BOTH backends — for a
# design written in pyCircuit 4 (`rtl.pycircuit:` unset or 4). gen-backends.sh
# hands such a design here; the pyCircuit 6 route is that file (TODO #152).
#
#   hdl/scripts/gen-backends.sh [--design <name>] [--out <dir>] [--pycircuit <root>]
#
# The point of doing it in one script is the invariant every backend-equivalence
# check rests on: the C++ simulator and the Verilog netlist must come from a
# byte-identical .mlir, or a difference between them could just be two different
# elaborations of the Python DSL rather than a backend disagreement. A run that
# emitted the MLIR twice, once per backend, would not give that guarantee.
#
# Everything lands in --out (default <the design's build root>/backends): the
# MLIR, both lowerings of it, and a provenance record of the pair they came
# from. The design decides the top module, the Python source root and that build
# root, all from designs/<name>/design.yaml (TODO #61); the default is the same
# design scripts/flow.sh defaults to.
#
# Environment (or hdl/scripts/local.env, which is sourced if present):
#   PYCIRCUIT_ROOT  pyCircuit checkout (default: <repo>/toolchains/pycircuit)
#   PYTHON          interpreter with click + pyyaml
#   MLIR_PREFIX     LLVM/MLIR 19.1.7 prefix; only needed if pycc is not
#                   self-contained
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
LOGIC_DEPTH="${LOGIC_DEPTH:-256}"
DESIGN="${DESIGN:-fir}"
TOP=""

PYCIRCUIT_ROOT=""
OUT_DIR=""
ALLOW_MULTIDRIVEN=0

die() { printf '\033[31m[gen-backends] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[gen-backends]\033[0m %s\n' "$*"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --design)    DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)       TOP=${2:?--top needs a module name};  shift 2 ;;
        --pycircuit) PYCIRCUIT_ROOT=${2:?}; shift 2 ;;
        --out)       OUT_DIR=${2:?};        shift 2 ;;
        --logic-depth) LOGIC_DEPTH=${2:?};  shift 2 ;;
        # Needed to regenerate the STOCK (pre-fix) baseline: pycc now refuses
        # multi-driver nets outright, so reproducing the broken netlist has to
        # be asked for explicitly. Harmless on a fixed frontend.
        --allow-multidriven) ALLOW_MULTIDRIVEN=1; shift ;;
        *) die "unknown argument: $1" ;;
    esac
done

# Reuse the flow's own local path config — the same git-ignored file
# gen-rtl.sh sources — so this script needs no arguments at all. Real
# environment variables, and anything already given on the command line, still
# win.
#
# PYCIRCUIT_ROOT is guarded explicitly for a reason: local.env is where a host
# points the flow at a pyCircuit other than the pinned submodule, and without
# the guard sourcing it would silently overrule --pycircuit. That is the one
# variable this script must never lose: it decides *which design* gets measured,
# and the whole point of doing both backends here is that they come from one
# source. A "stock" run that quietly emitted the patched netlist is exactly the
# class of silent-wrongness this harness exists to catch.
LOCAL_ENV="${HERE}/local.env"
if [ -f "${LOCAL_ENV}" ]; then
    _py_pre="${PYTHON:-}"; _mlir_pre="${MLIR_PREFIX:-}"; _root_pre="${PYCIRCUIT_ROOT:-}"
    # shellcheck disable=SC1090
    . "${LOCAL_ENV}"
    [ -n "${_py_pre}" ]   && PYTHON="${_py_pre}"
    [ -n "${_mlir_pre}" ] && MLIR_PREFIX="${_mlir_pre}"
    [ -n "${_root_pre}" ] && PYCIRCUIT_ROOT="${_root_pre}"
fi
PYTHON="${PYTHON:-python3}"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
PYCIRCUIT_ROOT="${PYCIRCUIT_ROOT:-${REPO_DIR}/toolchains/pycircuit}"

DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"
[ -n "${DESIGN_RTL_ROOT}" ] || die "design '${DESIGN}' declares no rtl.root — \
it is a specification, not a generator. scripts/design.py show ${DESIGN}"
TOP="${TOP:-${DESIGN_TOP}}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}/backends}"

[ -d "${PYCIRCUIT_ROOT}" ] || die "PYCIRCUIT_ROOT does not exist: ${PYCIRCUIT_ROOT}"
PYCIRCUIT_ROOT="$(cd "${PYCIRCUIT_ROOT}" && pwd)"
FRONTEND="${PYCIRCUIT_ROOT}/compiler/frontend"
PYCC="${PYCC:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin/pycc}"
PRIMITIVES="${PYCIRCUIT_ROOT}/runtime/verilog"
TOP_PY="${REPO_DIR}/${DESIGN_ENTRY}"

[ -d "${FRONTEND}" ] || die "pyCircuit frontend not found: ${FRONTEND}
       populate the submodule:  git submodule update --init toolchains/pycircuit"
[ -x "${PYCC}" ]     || die "pycc not found or not executable: ${PYCC}"
[ -f "${TOP_PY}" ]   || die "no implementation for '${DESIGN}': ${DESIGN_ENTRY} does not exist.
       Write it, or have it written:  scripts/ndf2rtl.py --design ${DESIGN}"

[ -n "${MLIR_PREFIX:-}" ] && export LD_LIBRARY_PATH="${MLIR_PREFIX}/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
"${PYCC}" --version >/dev/null 2>&1 || die "pycc will not run (libLLVM.so.19.1?)"

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
MLIR="${OUT_DIR}/${TOP}.mlir"
CPP="${OUT_DIR}/${TOP}.cpp"
VERILOG="${OUT_DIR}/${TOP}.v"

step "pyCircuit  ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse --short=7 HEAD 2>/dev/null || echo '?')"
step "design     ${DESIGN} — ${DESIGN_TITLE}"
step "repo       ${REPO_DIR} @ $(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')"
step "out        ${OUT_DIR}"

# --- 1. Python DSL -> MLIR (hierarchical; flat MLIR is rejected by pycc) ----
step "1/3 emitting MLIR"
(
    cd "${OUT_DIR}"
    PYTHONPATH="${FRONTEND}:${REPO_DIR}/${DESIGN_RTL_ROOT}${PYTHONPATH:+:${PYTHONPATH}}" \
        "${PYTHON}" "${TOP_PY}" --hierarchical > "${OUT_DIR}/emit-mlir.log"
) || { tail -20 "${OUT_DIR}/emit-mlir.log" >&2; die "MLIR emission failed"; }
[ -f "${MLIR}" ] || die "expected ${MLIR}, nothing was written"
step "    mlir   $(wc -c <"${MLIR}") bytes, sha256 $(sha256sum "${MLIR}" | cut -c1-16)"

# Balance-register gate: the pinned V5 frontend inserts an implicit `_v5_bal`
# register for any cycle-0 value read in an expression built after
# domain.next() — a one-cycle-stale read that both backends lower identically,
# so verify-system cannot see it (TODO #73: it cost every tile completion).
# gen-rtl.sh carries the same gate; the per-module version is a design's own
# test_no_balance_registers.py.
BAL_COUNT=$(grep -c '_v5_bal' "${MLIR}" || true)
if [ "${BAL_COUNT}" -gt 0 ]; then
    # Attribute every _v5_bal line, not just the __next ones, so the table's
    # total equals BAL_COUNT and no offending module can be missing from it.
    awk 'match($0, /^func\.func @[A-Za-z0-9_]+/) {
             mod = substr($0, RSTART + 11, RLENGTH - 11); next
         }
         /_v5_bal/ { c[mod]++ }
         END { for (m in c) printf "  %s\t%d\n", (m == "" ? "<top-level>" : m), c[m] }' \
        "${MLIR}" | sort -k2,2nr >&2
    die "the emitted MLIR contains ${BAL_COUNT} _v5_bal balance-register line(s) — \
some module builds an expression after domain.next() that reads a cycle-0 value, \
so both backends would run on one-cycle-stale state (TODO #73). Compute the value \
before domain.next() and only commit it after."
fi

# --- 2. that same MLIR -> C++ ----------------------------------------------
step "2/3 lowering -> C++"
"${PYCC}" --emit=cpp --cpp="${CPP}" --logic-depth="${LOGIC_DEPTH}" "${MLIR}" \
    > "${OUT_DIR}/emit-cpp.log" 2>&1 || { tail -20 "${OUT_DIR}/emit-cpp.log" >&2; die "pycc --emit=cpp failed"; }
step "    cpp    $(wc -c <"${CPP}") bytes"
# harness.yaml's `cpp` artifact is the directory pyCircuit 6 emits its model
# into; under 4 it holds a link to the one file (TODO #152).
mkdir -p "${OUT_DIR}/cpp"
ln -sfn "../${TOP}.cpp" "${OUT_DIR}/cpp/${TOP}.cpp"

# --- 3. that same MLIR -> Verilog -----------------------------------------
step "3/3 lowering -> Verilog"
V_ARGS=(--emit=verilog --hierarchical --logic-depth="${LOGIC_DEPTH}" --include-primitives)
[ "${ALLOW_MULTIDRIVEN}" = 1 ] && V_ARGS+=(--allow-multidriven)
"${PYCC}" "${V_ARGS[@]}" -o "${VERILOG}" "${MLIR}" \
    > "${OUT_DIR}/emit-verilog.log" 2>&1 || { tail -20 "${OUT_DIR}/emit-verilog.log" >&2; die "pycc --emit=verilog failed
       If this is a pre-fix (stock) frontend, the emitter is refusing 322
       multi-driver nets on purpose — pass --allow-multidriven to reproduce
       the historical broken netlist anyway."; }
step "    verilog $(wc -c <"${VERILOG}") bytes, $(grep -c '^module ' "${VERILOG}") modules"

# --- per-module multi-driver count -----------------------------------------
"${PYTHON}" - "${VERILOG}" "${OUT_DIR}/${TOP}.multidriven.txt" <<'PY'
import collections, re, sys
src, out = sys.argv[1], sys.argv[2]
ASSIGN = re.compile(r'^\s*assign ([\w$\\\[\]:.]+)\s*=')
MODULE = re.compile(r'^\s*module\s+(\w+)')
mod, per, multi = None, collections.Counter(), {}
with open(src, errors="replace") as fh:
    for line in fh:
        m = MODULE.match(line)
        if m:
            for n, c in per.items():
                if c > 1: multi[(mod, n)] = c
            mod, per = m.group(1), collections.Counter()
            continue
        a = ASSIGN.match(line)
        if a and mod: per[a.group(1)] += 1
for n, c in per.items():
    if c > 1: multi[(mod, n)] = c
with open(out, "w") as fh:
    fh.write(f"# {len(multi)} multiply-driven nets, {sum(multi.values())} drivers\n")
    for (mo, n), c in sorted(multi.items(), key=lambda kv: (-kv[1], kv[0])):
        fh.write(f"{mo}.{n}\t{c}\n")
print(f"[gen-backends]     multi-driven nets (per module): {len(multi)}")
PY

# Handoff for verilator/yosys: --include-primitives emits `include directives.
{
    echo "// generated by hdl/scripts/gen-backends.sh — do not edit"
    echo "+incdir+${PRIMITIVES}"
    echo "${VERILOG}"
} > "${OUT_DIR}/${TOP}.f"

cat > "${OUT_DIR}/provenance.txt" <<EOF
generated   $(date -Is)
design      ${DESIGN} — top ${TOP}, source ${DESIGN_RTL_ROOT}
pyCircuit   ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse HEAD 2>/dev/null || echo '?')
            branch $(git -C "${PYCIRCUIT_ROOT}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')
            dirty:  $(git -C "${PYCIRCUIT_ROOT}" status --porcelain | wc -l) file(s)
repo        ${REPO_DIR} @ $(git -C "${REPO_DIR}" rev-parse HEAD 2>/dev/null || echo '?')
            branch $(git -C "${REPO_DIR}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')
pycc        ${PYCC}
logic-depth ${LOGIC_DEPTH}
mlir sha256 $(sha256sum "${MLIR}" | cut -d' ' -f1)
cpp  sha256 $(sha256sum "${CPP}" | cut -d' ' -f1)
v    sha256 $(sha256sum "${VERILOG}" | cut -d' ' -f1)
EOF

step "done. provenance in ${OUT_DIR}/provenance.txt"
}; exit
