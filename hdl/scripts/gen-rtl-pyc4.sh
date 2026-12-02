#!/usr/bin/env bash
#
# Python DSL -> MLIR -> synthesisable Verilog, for one design under designs/
# written in pyCircuit 4 (`rtl.pycircuit:` unset or 4). hdl/scripts/gen-rtl.sh
# hands such a design here; the pyCircuit 6 route is that file (TODO #152).
#
#   hdl/scripts/gen-rtl.sh                 # emit <build>/<top>.v
#   hdl/scripts/gen-rtl.sh --design fir    # ... for a sibling design instead
#   hdl/scripts/gen-rtl.sh --check         # ... and elaborate it under yosys
#   hdl/scripts/gen-rtl.sh --mlir-only     # stop after <top>.mlir
#   hdl/scripts/gen-rtl.sh --split         # per-module .v files + manifest.json
#
# The design decides the top module, the Python source root and the output
# directory; all three come from designs/<name>/design.yaml via
# scripts/design.py, so no path in this file names a design (TODO #61). The
# default is the same design scripts/flow.sh defaults to.
#
# This is the repository's only entrypoint that emits Verilog: everything
# downstream — synthesis, LEC, P&R, the gate-level conformance legs — reads
# what this writes.
#
# Environment (all overridable; see hdl/README.md):
#   PYCIRCUIT_ROOT   pyCircuit checkout      (default: <repo>/toolchains/pycircuit)
#   PYCC             pycc binary             (default: $PYCIRCUIT_ROOT/.pycircuit_out/toolchain/install/bin/pycc)
#   MLIR_PREFIX      LLVM/MLIR 19.1.7 prefix (prepended to LD_LIBRARY_PATH; pycc links libLLVM.so.19.1)
#   PYTHON           interpreter with click+pyyaml (default: python3)
#   PYCIRCUIT_REV    expected pyCircuit rev  (default: the toolchains/pycircuit gitlink)
#   OUT_DIR          output directory        (default: the design's build root)
#
# Persist local paths in hdl/scripts/local.env (git-ignored); it is sourced
# first and real environment variables still win.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"

DESIGN="${DESIGN:-fir}"
TOP=""                    # from the design manifest unless --top overrides it
LOGIC_DEPTH=256
MLIR_ONLY=0
REUSE_MLIR=0
SPLIT=0
RUN_CHECK=0
REV_CHECK=1
ALLOW_MULTIDRIVEN=0

die()  { printf '\033[31m[gen-rtl] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[gen-rtl]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[gen-rtl] warn:\033[0m %s\n' "$*" >&2; }

usage() {
    awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"
    cat <<'EOF'
Options:
      --design <name>     design under designs/         (default: fir)
      --top <module>      override the manifest's top module
  -o, --out-dir <dir>     output directory              (default: the design's build root)
      --logic-depth <n>   pycc combinational depth cap  (default: 256)
      --mlir-only         stop after MLIR emission
      --reuse-mlir        keep an existing .mlir instead of re-emitting
      --split             per-module Verilog + manifest.json instead of one file
      --check             elaborate the result under yosys (hierarchy -check)
      --no-rev-check      do not verify the pyCircuit revision
      --allow-multidriven emit even if nets have >1 driver (unsound; see below)
  -h, --help              this text
EOF
}

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"

. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
PYCIRCUIT_ROOT="${PYCIRCUIT_ROOT:-${REPO_DIR}/toolchains/pycircuit}"
# The revision this flow is verified against is the submodule pin itself, read
# from the gitlink rather than hardcoded — so it cannot go stale when the pin
# moves. `ls-tree` reads the gitlink without needing the submodule's objects.
# There is no literal fallback: a hardcoded revision went stale the first time the
# pin moved, and then told a tarball user to check out the wrong commit. With no
# git to read the pin from, the check below says it cannot verify, and why.
PYCIRCUIT_REV="${PYCIRCUIT_REV:-$(git -C "${REPO_DIR}" ls-tree HEAD toolchains/pycircuit 2>/dev/null | awk '$2 == "commit" { print substr($3, 1, 7) }')}"
PYTHON="${PYTHON:-python3}"

while [ $# -gt 0 ]; do
    case "$1" in
        --design)         DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)            TOP=${2:?--top needs a module name}; shift 2 ;;
        -o|--out-dir)     OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --logic-depth)    LOGIC_DEPTH=${2:?--logic-depth needs a number}; shift 2 ;;
        --mlir-only)      MLIR_ONLY=1; shift ;;
        --reuse-mlir)     REUSE_MLIR=1; shift ;;
        --split)          SPLIT=1; shift ;;
        --check)          RUN_CHECK=1; shift ;;
        --no-rev-check)   REV_CHECK=0; shift ;;
        --allow-multidriven) ALLOW_MULTIDRIVEN=1; shift ;;
        -h|--help)        usage; exit 0 ;;
        *)                usage >&2; die "unknown argument: $1" ;;
    esac
done

# --- the design ------------------------------------------------------------
# One call, one eval: designs/<name>/design.yaml names the top module, the
# Python source root and the build root this design owns exclusively.

command -v "${PYTHON}" >/dev/null || die "PYTHON interpreter not found: ${PYTHON}"
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"

[ -n "${DESIGN_RTL_ROOT}" ] || die "design '${DESIGN}' declares no rtl.root in \
${DESIGN_DIR}/design.yaml — it is a specification, not a generator. \
scripts/design.py show ${DESIGN}"

TOP="${TOP:-${DESIGN_TOP}}"
SRC_ROOT="${REPO_DIR}/${DESIGN_RTL_ROOT}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"

# --- preflight -------------------------------------------------------------
# Everything the flow needs is checked up front: a half-hour into a P&R run is
# the wrong place to discover that pycc cannot find libLLVM.

TOP_PY="${REPO_DIR}/${DESIGN_ENTRY}"
[ -f "${TOP_PY}" ] || die "no implementation for '${DESIGN}': ${DESIGN_ENTRY} does not exist.
       The NDF is there and the generator is not. Write it, or have it written:
         scripts/ndf2rtl.py --design ${DESIGN}"

[ -d "${PYCIRCUIT_ROOT}" ] || die "PYCIRCUIT_ROOT does not exist: ${PYCIRCUIT_ROOT}
       populate the submodule:  git submodule update --init toolchains/pycircuit"
PYCIRCUIT_ROOT="$(cd "${PYCIRCUIT_ROOT}" && pwd)"

FRONTEND="${PYCIRCUIT_ROOT}/compiler/frontend"
[ -d "${FRONTEND}" ] || die "pyCircuit frontend not found: ${FRONTEND}
       an empty toolchains/pycircuit is an uninitialized submodule:
         git submodule update --init toolchains/pycircuit"

PRIMITIVES="${PYCIRCUIT_ROOT}/runtime/verilog"
PYCC="${PYCC:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin/pycc}"

# The frontend and pycc must come from the SAME pyCircuit revision: pycc
# consumes MLIR that the frontend stamps with pyc.* metadata, and a mismatched
# pair is a configuration nobody tests and nothing detects.
if [ "${REV_CHECK}" = 1 ] && [ -z "${PYCIRCUIT_REV}" ]; then
    warn "no toolchains/pycircuit pin to read (no git here) — the pyCircuit revision is not verified;"
    warn "  set PYCIRCUIT_REV to the commit this tree pins, or pass --no-rev-check"
elif [ "${REV_CHECK}" = 1 ]; then
    if have_rev=$(git -C "${PYCIRCUIT_ROOT}" rev-parse --short=7 HEAD 2>/dev/null); then
        want_rev=${PYCIRCUIT_REV:0:7}
        if [ "${have_rev}" != "${want_rev}" ]; then
            warn "pyCircuit is at ${have_rev}, this flow is verified against ${want_rev}"
            warn "  git -C ${PYCIRCUIT_ROOT} checkout ${want_rev}   (or --no-rev-check)"
        fi
    else
        warn "PYCIRCUIT_ROOT is not a git checkout — cannot verify revision ${PYCIRCUIT_REV}"
    fi
fi

if [ "${MLIR_ONLY}" = 0 ]; then
    [ -x "${PYCC}" ] || die "pycc not found or not executable: ${PYCC}
       build it from the same checkout (see hdl/README.md § Prerequisites):
         export LLVM_DIR=\$MLIR_PREFIX/lib/cmake/llvm MLIR_DIR=\$MLIR_PREFIX/lib/cmake/mlir
         bash ${PYCIRCUIT_ROOT}/flows/scripts/pyc build"
    [ -n "${MLIR_PREFIX:-}" ] && export LD_LIBRARY_PATH="${MLIR_PREFIX}/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
    if ! pycc_err=$("${PYCC}" --version 2>&1); then
        die "pycc will not run — it links libLLVM.so.19.1 dynamically.
       Set MLIR_PREFIX to an LLVM/MLIR 19.1.7 prefix and retry. It said:
         $(printf '%s' "${pycc_err}" | head -1)"
    fi
fi

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
MLIR="${OUT_DIR}/${TOP}.mlir"
VERILOG="${OUT_DIR}/${TOP}.v"

step "design      ${DESIGN} — ${DESIGN_TITLE}"
step "repo        ${REPO_DIR} @ $(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')"
step "pyCircuit   ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse --short=7 HEAD 2>/dev/null || echo '?')"
step "out         ${OUT_DIR}"

# --- 1. Python DSL -> MLIR -------------------------------------------------
# The design's top-level module imports `pycircuit` and its own package roots
# as top-level modules and resolves no path helper of its own, so both roots
# have to be on PYTHONPATH explicitly. It also writes <top>.mlir into the
# working directory, hence the subshell chdir.
#
# Hierarchical mode is not optional: flat MLIR omits the per-func pyc.* metadata
# and pycc rejects it.

if [ "${REUSE_MLIR}" = 1 ] && [ -f "${MLIR}" ]; then
    step "1/2 reusing existing MLIR ($(wc -c <"${MLIR}") bytes)"
else
    step "1/2 emitting MLIR from ${DESIGN_ENTRY} (hierarchical)"
    (
        cd "${OUT_DIR}"
        PYTHONPATH="${FRONTEND}:${SRC_ROOT}${PYTHONPATH:+:${PYTHONPATH}}" \
            "${PYTHON}" "${TOP_PY}" --hierarchical
    ) || die "MLIR emission failed"
    [ -f "${MLIR}" ] || die "expected ${MLIR}, nothing was written"
fi
# harness.yaml's `ir` artifact: the one IR both backends lower, whichever
# pyCircuit wrote it (<top>.mlir under 4, <top>.ac under 6).
ln -sfn "${TOP}.mlir" "${OUT_DIR}/${TOP}.ir"

# --- 1b. balance-register gate ----------------------------------------------
# The pinned pyCircuit's V5 frontend treats domain.next() as a pipeline-stage
# boundary: an expression built after next() that reads a cycle-0 value gets an
# implicit `_v5_bal` register — a one-cycle-stale read, not a wire. On this
# design that silently doubled the register count and killed every tile
# completion (TODO #73); nothing downstream notices, because both backends
# lower the same wrong MLIR and agree with each other. The repository idiom is
# to compute next-state values BEFORE domain.next() and only commit them after
# (a design's own test_no_balance_registers.py pins it per module); this gate
# holds it on the full elaboration.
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
so the netlist would run on one-cycle-stale state (TODO #73). Compute the value \
before domain.next() and only commit it after."
fi

if [ "${MLIR_ONLY}" = 1 ]; then
    step "done (--mlir-only): ${MLIR}"
    exit 0
fi

# --- 2. MLIR -> Verilog ----------------------------------------------------

step "2/2 lowering MLIR -> Verilog via pycc (logic-depth=${LOGIC_DEPTH})"
PYCC_ARGS=(--emit=verilog --hierarchical --logic-depth="${LOGIC_DEPTH}" --include-primitives)
if [ "${SPLIT}" = 1 ]; then
    rm -rf "${OUT_DIR}/${TOP}.split"
    PYCC_ARGS+=(--out-dir="${OUT_DIR}/${TOP}.split")
else
    PYCC_ARGS+=(-o "${VERILOG}")
fi
"${PYCC}" "${PYCC_ARGS[@]}" "${MLIR}" || die "pycc failed"

if [ "${SPLIT}" = 1 ]; then
    # pycc writes one .v per module plus pyc_primitives.v, and drops its own
    # manifest.json / compile_stats.json / yosys_synth.ys beside them.
    SPLIT_DIR="${OUT_DIR}/${TOP}.split"
    step "verilog     ${SPLIT_DIR}/ ($(find "${SPLIT_DIR}" -name '*.v' | wc -l) files)"
    step "manifest    ${SPLIT_DIR}/manifest.json, yosys script: ${SPLIT_DIR}/yosys_synth.ys"
    step "done."
    exit 0
fi
[ -f "${VERILOG}" ] || die "pycc reported success but ${VERILOG} is missing"

# --- 3. downstream handoff -------------------------------------------------
# --include-primitives emits `include directives for pyCircuit's Verilog
# primitives, so every consumer needs the runtime dir on its include path.
# Emit both handoff forms rather than making each downstream flow rediscover it.

FILELIST="${OUT_DIR}/${TOP}.f"
{
    echo "// generated by hdl/scripts/gen-rtl.sh — do not edit"
    echo "+incdir+${PRIMITIVES}"
    echo "${VERILOG}"
} > "${FILELIST}"

YS="${OUT_DIR}/${TOP}.elab.ys"
cat > "${YS}" <<EOF
# generated by hdl/scripts/gen-rtl.sh — elaboration check, no mapping
read_verilog -I ${PRIMITIVES} ${VERILOG}
hierarchy -top ${TOP} -check
stat -top ${TOP}
EOF

MODULES=$(grep -c '^module ' "${VERILOG}" || true)
step "verilog     ${VERILOG} ($(wc -c <"${VERILOG}") bytes, ${MODULES} modules)"
step "filelist    ${FILELIST}"
step "yosys       ${YS}"

# --- 3b. multi-driver gate -------------------------------------------------
# A net with two continuous `assign`s has two drivers, which Verilog leaves
# undefined; yosys/verilator resolve it arbitrarily and silently. This used to
# be a comment at the bottom of this script; it is a gate now, because the
# failure is invisible downstream — the netlist elaborates, synthesises and
# reports a plausible area while not implementing the design.
#
# Count PER MODULE. Net names like pyc_comb_3 recur in every module, so a
# whole-file name count is meaningless (it reports ~7 682 where the real
# figure is 322).

MD_REPORT="${OUT_DIR}/${TOP}.multidriven.txt"
"${PYTHON}" - "${VERILOG}" "${MD_REPORT}" <<'PY' || md_rc=$?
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
                if c > 1:
                    multi[(mod, n)] = c
            mod, per = m.group(1), collections.Counter()
            continue
        a = ASSIGN.match(line)
        if a and mod:
            per[a.group(1)] += 1
for n, c in per.items():
    if c > 1:
        multi[(mod, n)] = c
with open(out, "w") as fh:
    fh.write(f"# {len(multi)} multiply-driven nets, {sum(multi.values())} drivers\n")
    for (mo, n), c in sorted(multi.items(), key=lambda kv: (-kv[1], kv[0])):
        fh.write(f"{mo}.{n}\t{c}\n")
if multi:
    print(f"{len(multi)}\t{sum(multi.values())}")
    for (mo, n), c in sorted(multi.items(), key=lambda kv: (-kv[1], kv[0]))[:5]:
        print(f"  {mo}.{n} <- {c} drivers")
    sys.exit(3)
PY
md_rc=${md_rc:-0}

if [ "${md_rc}" = 3 ]; then
    MD_NETS=$(sed -n '1s/# \([0-9]*\).*/\1/p' "${MD_REPORT}")
    warn "${MD_NETS} multiply-driven net(s) in ${VERILOG} — full list: ${MD_REPORT}"
    sed -n '2,6p' "${MD_REPORT}" | while IFS=$'\t' read -r net n; do
        warn "  ${net} <- ${n} drivers"
    done
    if [ "${ALLOW_MULTIDRIVEN}" = 1 ]; then
        warn "continuing anyway (--allow-multidriven): this netlist does NOT implement the design"
    else
        die "refusing to hand off a multiply-driven netlist.

  Root cause is upstream in pyCircuit, not in this repository: hw.py::Reg.set emits one
  \`pyc.assign\` per guarded write (\`sig.assign(v, when=c)\`), each defaulting to the
  register's CURRENT value instead of chaining onto the running next-state value. N guarded
  writes to one signal therefore become N drivers, and under last-write-wins semantics every
  guard but the last is dead — so the C++ backend is wrong here too, not just the Verilog.

  It bites anywhere a register is written under more than one guard: a free list that
  loses reclaims, a busy flag that can never be set. Any design that does it hits the
  same emitter bug.

  Fix: the pinned pyCircuit (toolchains/pycircuit) already carries it —
  'fix(frontend): chain guarded register writes into one driver', 67 lines of pure Python, no
  pycc rebuild needed. Seeing this gate fire means PYCIRCUIT_ROOT points somewhere else, or at
  an older revision. hdl/verif/verify_rtl.py checks the emitted RTL against the Python
  reference model and fails when they disagree.

  Or pass --allow-multidriven to emit it anyway for inspection. Do not quote area, timing or
  power from a netlist produced that way."
    fi
elif [ "${md_rc}" != 0 ]; then
    die "multi-driver check failed to run (exit ${md_rc})"
else
    step "drivers     one per net (checked per module) ✓"
fi

# --- 4. optional elaboration check -----------------------------------------

if [ "${RUN_CHECK}" = 1 ]; then
    command -v yosys >/dev/null || die "--check needs yosys on PATH"
    LOG="${OUT_DIR}/${TOP}.elab.log"
    step "elaborating under $(yosys -V | cut -d' ' -f1,2)"
    if ! yosys -s "${YS}" >"${LOG}" 2>&1; then
        grep -E '^ERROR' "${LOG}" | head -10 >&2 || true
        die "yosys elaboration failed — full log: ${LOG}"
    fi
    NWARN=$(grep -c '^Warning:' "${LOG}" || true)   # not the "Warnings: N total" roll-up
    [ "${NWARN}" -gt 0 ] && warn "${NWARN} yosys warning(s) — see ${LOG}"
    # `stat -top` ends with a whole-design roll-up; the per-module blocks come
    # first, so the design totals are the LAST occurrence of each line.
    step "elaboration ok — $(grep 'Number of cells' "${LOG}" | tail -1 | tr -s ' ' | sed 's/^ *//')," \
         "$(grep 'Number of processes' "${LOG}" | tail -1 | tr -s ' ' | sed 's/^ *//') (registers)"
    step "log         ${LOG}"
fi

# The multiply-driven-net caveat this script used to carry here is now the gate in
# step 3b, and its root cause is known: pyCircuit's hw.py::Reg.set emits one driver
# per guarded write, each defaulting to the register's current value instead of
# chaining onto the running next-state value. Under last-write-wins every guard but
# the last is then dead — so the C++ backend is wrong too, not merely "the Verilog
# disagrees with the model". Measured on this design: 322 nets / 1 476 drivers with
# stock pyCircuit, 0 with the review's rtl/f13-guarded-write-chaining.patch applied,
# which also moves ASAP7 area from 9 430.72 to 12 184.97 um2 — the broken netlist was
# letting synthesis prune five of every six mux cones and delete the flops behind them.
step "done."
}; exit
