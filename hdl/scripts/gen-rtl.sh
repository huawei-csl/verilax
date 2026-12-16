#!/usr/bin/env bash
#
# Python DSL -> verified pyCircuit design -> synthesisable Verilog, for one design under designs/
# (or, under FLOW_HDL=spire, a Spire HDL source -> Verilog; see "the Spire route" below).
#
#   hdl/scripts/gen-rtl.sh                 # emit <build>/<top>.v
#   hdl/scripts/gen-rtl.sh --design fir    # ... for a sibling design instead
#   hdl/scripts/gen-rtl.sh --check         # ... and elaborate it under yosys
#   hdl/scripts/gen-rtl.sh --link-only     # stop after <build>/<top>.ac, the linked design
#   hdl/scripts/gen-rtl.sh --reuse-final   # emit Verilog from an existing <top>.ac
#
# The design decides the top module, the Python source root, the pyCircuit root
# module and the output directory; all four come from designs/<name>/design.yaml
# via scripts/design.py, so no path in this file names a design (TODO #61). The
# default is the same design scripts/flow.sh defaults to.
#
# This is the repository's only entrypoint that emits Verilog: everything
# downstream — synthesis, LEC, P&R, the gate-level conformance legs — reads
# what this writes.
#
# The route, since pyCircuit 6 (PTO-ISA/pyCircuit; the JIT frontend and pycc are
# gone upstream):
#
#   pycircuit compile   one published source unit per file of the design's
#                       import closure, in dependency order
#   pycircuit link      the closure, rooted at rtl.module -> <top>.ac, one
#                       verified final design (MLIR text)
#   pycircuit emit      --target verilog --rtl-mode physical: plain clock-edge
#                       RTL, no host lifecycle ports, in SystemVerilog
#   pyc_export.py       a <top> wrapper with the NDF's port names (clk, rst,
#                       each Struct field), wiring only, plus a value held
#                       while rst is high on each port rtl.in-reset names
#   sv2v -DSYNTHESIS    the lot, primitives included, as ONE Verilog-2005 file,
#                       so every downstream tool reads what it always read
#
# Environment (all overridable; see hdl/README.md):
#   PYCIRCUIT_ROOT   pyCircuit checkout      (default: <repo>/toolchains/pycircuit6)
#   PYCIRCUIT_BIN    its installed tools     (default: $PYCIRCUIT_ROOT/.pycircuit_out/toolchain/install/bin)
#   SV2V             sv2v binary             (default: sv2v on PATH)
#   PYTHON           interpreter with click+pyyaml (default: python3)
#   PYCIRCUIT_REV    expected pyCircuit rev  (default: the toolchains/pycircuit6 gitlink)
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
LINK_ONLY=0
REUSE_FINAL=0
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
      --link-only         stop after the linked design, <top>.ac
      --reuse-final       keep an existing <top>.ac instead of recompiling
      --check             elaborate the result under yosys (hierarchy -check)
      --no-rev-check      do not verify the pyCircuit revision
      --allow-multidriven emit even if nets have >1 driver (unsound; see below)
  -h, --help              this text
EOF
}

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"

. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
PYCIRCUIT_ROOT="${PYCIRCUIT_ROOT:-${REPO_DIR}/toolchains/pycircuit6}"
# The revision this flow is verified against is the submodule pin itself, read
# from the gitlink rather than hardcoded — so it cannot go stale when the pin
# moves. `ls-tree` reads the gitlink without needing the submodule's objects.
# There is no literal fallback: a hardcoded revision went stale the first time the
# pin moved, and then told a tarball user to check out the wrong commit. With no
# git to read the pin from, the check below says it cannot verify, and why.
PYCIRCUIT_REV="${PYCIRCUIT_REV:-$(git -C "${REPO_DIR}" ls-tree HEAD toolchains/pycircuit6 2>/dev/null | awk '$2 == "commit" { print substr($3, 1, 7) }')}"
PYTHON="${PYTHON:-python3}"
SV2V="${SV2V:-sv2v}"


while [ $# -gt 0 ]; do
    case "$1" in
        --design)         DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)            TOP=${2:?--top needs a module name}; shift 2 ;;
        -o|--out-dir)     OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --link-only)      LINK_ONLY=1; shift ;;
        --reuse-final)    REUSE_FINAL=1; shift ;;
        --check)          RUN_CHECK=1; shift ;;
        --no-rev-check)   REV_CHECK=0; shift ;;
        --allow-multidriven) ALLOW_MULTIDRIVEN=1; shift ;;
        -h|--help)        usage; exit 0 ;;
        *)                usage >&2; die "unknown argument: $1" ;;
    esac
done

# --- the design ------------------------------------------------------------
# One call, one eval: designs/<name>/design.yaml names the top module, the
# Python source root, the pyCircuit root module and the build root this design
# owns exclusively.

command -v "${PYTHON}" >/dev/null || die "PYTHON interpreter not found: ${PYTHON}"
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"

[ -n "${DESIGN_RTL_ROOT}" ] || die "design '${DESIGN}' declares no rtl.root in \
${DESIGN_DIR}/design.yaml — it is a specification, not a generator. \
scripts/design.py show ${DESIGN}"
[ -n "${DESIGN_MODULE}" ] || die "design '${DESIGN}' declares no rtl.module — the \
root module in ${DESIGN_ENTRY} that is the design"

TOP="${TOP:-${DESIGN_TOP}}"
SRC_ROOT="${REPO_DIR}/${DESIGN_RTL_ROOT}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"
TOP_PY="${REPO_DIR}/${DESIGN_ENTRY}"

if [ "${DESIGN_HDL}" = spire ]; then
# --- the Spire route (TODO #168b) ------------------------------------------
# `scripts/flow.sh --hdl spire` (FLOW_HDL) selects a design's `rtl-spire:`
# block, and design.py hands back its source root, entry, root class and reset
# style in place of the pyCircuit ones. Spire elaborates by running Python and
# emits one flat Verilog-2005 module itself, so the route is one step: no IR on
# disk, no sv2v, and no wrapper unless the design names `rtl.in-reset`. Everything after it — the file list, the
# multi-driver gate, the elaboration check — is the same as pyCircuit's.
#
#   spire-toolchain.sh check   the pinned checkout, its venv, a counter smoke
#   spire_export.py            rtl-spire.module -> <top>.v, with the clock and
#                              the reset style rtl-spire.reset names

[ "${LINK_ONLY}" = 0 ] && [ "${REUSE_FINAL}" = 0 ] || die "--link-only and \
--reuse-final are pyCircuit's linked design; a Spire source has no IR on disk"
[ -f "${TOP_PY}" ] || die "no Spire implementation for '${DESIGN}': ${DESIGN_ENTRY} does not exist"
[ -n "${DESIGN_RESET}" ] || die "rtl-spire.reset is not set — Spire needs to be told \
which reset to attach (scripts/design.py check ${DESIGN})"

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
VERILOG="${OUT_DIR}/${TOP}.v"
TOOLCHAIN_LOG="${OUT_DIR}/${TOP}.spire-toolchain.txt"
rm -f "${OUT_DIR}/${TOP}.ir"            # the artifact only pyCircuit writes

step "design      ${DESIGN} — ${DESIGN_TITLE} (Spire HDL)"
step "repo        ${REPO_DIR} @ $(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')"
step "spire       ${SPIRE_ROOT} @ $(git -C "${SPIRE_ROOT}" rev-parse --short=7 HEAD 2>/dev/null || echo '?')"
step "out         ${OUT_DIR}"

# The checkout on the pin, the venv's pins, the import origin and a smoke
# test: what `deps` checks, checked again here because this is the script that
# trusts the answer, and a moved checkout would otherwise emit silently.
step "1/2 checking the Spire toolchain"
if ! "${HERE}/spire-toolchain.sh" check >"${TOOLCHAIN_LOG}" 2>&1; then
    grep -E 'BAD|error|refus' "${TOOLCHAIN_LOG}" | head -5 >&2 || tail -5 "${TOOLCHAIN_LOG}" >&2
    die "the Spire toolchain check failed — full log: ${TOOLCHAIN_LOG}
       hdl/scripts/spire-toolchain.sh install   (toolchains/README.md § Spire)"
fi

step "2/2 emitting ${TOP} from ${DESIGN_ENTRY} (${DESIGN_MODULE}, reset: ${DESIGN_RESET})"
# rtl.in-reset is the design's, not the front end's (EXEC-RESET-001 on rv32i):
# a Spire source cannot read the reset Spire attaches, so the same holds the
# pyCircuit wrapper applies are applied by a wrapper here (spire_export.py).
SPIRE_IN_RESET=()
[ -n "${DESIGN_IN_RESET:-}" ] && SPIRE_IN_RESET=(--in-reset "${DESIGN_IN_RESET}")
PYTHONPATH="${SPIRE_ROOT}/src" "${SPIRE_PYTHON}" "${HERE}/spire_export.py" \
    --root "${SRC_ROOT}" --entry "${TOP_PY}" --module "${DESIGN_MODULE}" \
    --top "${TOP}" --reset "${DESIGN_RESET}" "${SPIRE_IN_RESET[@]}" -o "${VERILOG}" \
    || die "Spire could not emit ${DESIGN_MODULE}"
[ -s "${VERILOG}" ] || die "spire_export reported success but ${VERILOG} is empty"

else

# --- preflight -------------------------------------------------------------
# Everything the flow needs is checked up front: a half-hour into a P&R run is
# the wrong place to discover that the compiler is not built.

[ -f "${TOP_PY}" ] || die "no implementation for '${DESIGN}': ${DESIGN_ENTRY} does not exist.
       The NDF is there and the generator is not. Write it, or have it written:
         scripts/ndf2rtl.py --design ${DESIGN}"

[ -d "${PYCIRCUIT_ROOT}" ] || die "PYCIRCUIT_ROOT does not exist: ${PYCIRCUIT_ROOT}
       populate the submodule:  git submodule update --init toolchains/pycircuit6"
PYCIRCUIT_ROOT="$(cd "${PYCIRCUIT_ROOT}" && pwd)"
PYCIRCUIT_BIN="${PYCIRCUIT_BIN:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin}"
PRIMITIVES="${PYCIRCUIT_ROOT}/include/verilog"
[ -d "${PRIMITIVES}" ] || die "no Verilog primitives at ${PRIMITIVES} — PYCIRCUIT_ROOT is not
       a pyCircuit 6 checkout (an empty toolchains/pycircuit6 is an uninitialized submodule)"

# The sources and the compiler must come from the SAME pyCircuit revision: the
# compiler installs its own Python capture package, and a checkout moved after
# the build is a pair nobody tests and nothing detects.
if [ "${REV_CHECK}" = 1 ] && [ -z "${PYCIRCUIT_REV}" ]; then
    warn "no toolchains/pycircuit6 pin to read (no git here) — the pyCircuit revision is not verified;"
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

PYC="${PYCIRCUIT_BIN}/pycircuit"
[ -x "${PYC}" ] || die "pycircuit not found or not executable: ${PYC}
       build it from the same checkout (see toolchains/README.md):
         LLVM_CONFIG=\$MLIR_PREFIX/bin/llvm-config PYC_BUILD_TESTING=OFF bash ${PYCIRCUIT_ROOT}/tools/pyc build"
if ! pyc_err=$("${PYC}" --help 2>&1); then
    die "pycircuit will not run. It said:
         $(printf '%s' "${pyc_err}" | tail -1)"
fi
if [ "${LINK_ONLY}" = 0 ]; then
    command -v "${SV2V}" >/dev/null || die "sv2v not found (${SV2V}) — it lowers pyCircuit's
       SystemVerilog to the Verilog-2005 every downstream tool reads; see toolchains/README.md"
fi

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
FINAL="${OUT_DIR}/${TOP}.ac"
VERILOG="${OUT_DIR}/${TOP}.v"
PYC_OUT="${OUT_DIR}/${TOP}.pyc"         # units/ and the emitted SystemVerilog

step "design      ${DESIGN} — ${DESIGN_TITLE}"
step "repo        ${REPO_DIR} @ $(git -C "${REPO_DIR}" describe --always --dirty 2>/dev/null || echo '?')"
step "pyCircuit   ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse --short=7 HEAD 2>/dev/null || echo '?')"
step "out         ${OUT_DIR}"

# --- 1. Python -> source units -> one linked design -------------------------
# Capture parses the sources; it never runs them. Each file of the entry's
# import closure becomes one published unit, and a unit may import only units
# published before it, so they compile in dependency order with every earlier
# unit on the interface path. There is no package prefix: a prefix qualifies
# every import, and the sources import each other by file name (`from mac_cell
# import MacCell`), so the emitted modules are ac_<file>_<Module>.

if [ "${REUSE_FINAL}" = 1 ] && [ -f "${FINAL}" ]; then
    step "1/3 reusing existing linked design ($(wc -c <"${FINAL}") bytes)"
else
    rm -rf "${PYC_OUT}/units"
    mkdir -p "${PYC_OUT}/units"
    mapfile -t SOURCES < <("${PYTHON}" "${HERE}/pyc_export.py" closure "${SRC_ROOT}" "${TOP_PY}") \
        || die "could not read the import closure of ${DESIGN_ENTRY}"
    step "1/3 compiling ${#SOURCES[@]} source unit(s) from ${DESIGN_RTL_ROOT}"
    UNITS=()
    IFLAGS=()
    for src in "${SOURCES[@]}"; do
        rel="${src#"${SRC_ROOT}"/}"
        unit="${PYC_OUT}/units/${rel%.py}"
        mkdir -p "$(dirname "${unit}")"
        "${PYC}" compile -c "${src}" --source-root "${SRC_ROOT}" \
            "${IFLAGS[@]}" -o "${unit}" || die "pycircuit compile failed: ${rel}"
        UNITS+=("${unit}")
        IFLAGS+=(-I "${unit}")
    done
    ENTRY_REL="${TOP_PY#"${SRC_ROOT}"/}"
    ROOT_SYM="$(printf '%s' "${ENTRY_REL%.py}" | tr '/' '.').${DESIGN_MODULE}"
    rm -f "${FINAL}"
    "${PYC}" link "${UNITS[@]}" --top "${ROOT_SYM}" -o "${FINAL}" \
        || die "pycircuit link failed (root ${ROOT_SYM})"
    [ -f "${FINAL}" ] || die "expected ${FINAL}, nothing was written"
    step "linked      ${FINAL} (${ROOT_SYM})"
fi
# harness.yaml's `ir` artifact: the one IR both backends lower, whichever
# pyCircuit wrote it (<top>.mlir under 4, <top>.ac under 6).
ln -sfn "${TOP}.ac" "${OUT_DIR}/${TOP}.ir"

if [ "${LINK_ONLY}" = 1 ]; then
    step "done (--link-only): ${FINAL}"
    exit 0
fi

# --- 2. the linked design -> physical-edge SystemVerilog --------------------
# `--rtl-mode physical` is the clock-edge export: no host Work/commit ports,
# registers that update on the rising edge from old Q. The default (managed)
# RTL is a simulation lifecycle, not hardware.

step "2/3 emitting physical-mode RTL"
rm -rf "${PYC_OUT}/verilog"
"${PYC}" emit "${FINAL}" --target verilog --rtl-mode physical -o "${PYC_OUT}/verilog" \
    || die "pycircuit emit failed"
PORTS="${PYC_OUT}/verilog/ports.json"
[ -f "${PORTS}" ] || die "pycircuit emit wrote no ports.json"

# --- 3. one Verilog file, with the design's port names ----------------------
# The wrapper renames pyc_clk/pyc_rst to clk/rst and splits a Struct result into
# its fields. sv2v then folds packages, packed structs and type parameters into
# Verilog-2005 under SYNTHESIS — the simulation-only fault tracking in the
# primitives drops out, exactly as it does for any synthesis tool — and keeps
# only <top> and what it instantiates, primitives included. So the file is
# self-contained: no include path, no second source list. Last, the primitives'
# simulation-only parameter overrides go (pyc_export.py dead-params says why).

step "3/3 flattening to Verilog-2005 with sv2v"
WRAPPER="${PYC_OUT}/${TOP}_ports.sv"
IN_RESET=()
[ -n "${DESIGN_IN_RESET:-}" ] && IN_RESET=(--in-reset "${DESIGN_IN_RESET}")
"${PYTHON}" "${HERE}/pyc_export.py" wrapper "${PORTS}" "${TOP}" "${IN_RESET[@]}" > "${WRAPPER}" \
    || die "could not write the port wrapper"
mapfile -t EMITTED < <(find "${PYC_OUT}/verilog" -name '*.v' -o -name '*.sv' | sort)
"${SV2V}" -DSYNTHESIS --top "${TOP}" "${EMITTED[@]}" "${WRAPPER}" "${PRIMITIVES}"/*.v \
    > "${VERILOG}.tmp" || { rm -f "${VERILOG}.tmp"; die "sv2v failed"; }
"${PYTHON}" "${HERE}/pyc_export.py" dead-params "${VERILOG}.tmp" \
    || { rm -f "${VERILOG}.tmp"; die "could not drop the simulation-only parameter overrides"; }
mv "${VERILOG}.tmp" "${VERILOG}"
[ -s "${VERILOG}" ] || die "sv2v reported success but ${VERILOG} is empty"

fi   # the pyCircuit route; the Spire one is above

FILELIST="${OUT_DIR}/${TOP}.f"
{
    echo "// generated by hdl/scripts/gen-rtl.sh — do not edit"
    echo "${VERILOG}"
} > "${FILELIST}"

# --- the technology macros (TODO #167g) --------------------------------------
# A Spire source instantiates a memory macro it never defines
# (spire_hier.macro); spire_export.py lists them in <top>.macros. Each must be
# in the design's `macro-views:`, a Verilog model and a liberty view at least.
# The models go in their own filelist, <top>.macros.f, which simulation and
# lint read beside <top>.f and synthesis never does: synth.sh and lec.sh take
# the macro as a black box from its liberty view instead.
MACRO_LIST="${OUT_DIR}/${TOP}.macros"
MACRO_F="${OUT_DIR}/${TOP}.macros.f"
rm -f "${MACRO_F}"
[ "${DESIGN_HDL}" = spire ] || rm -f "${MACRO_LIST}"
MACRO_LIBS=()
if [ -s "${MACRO_LIST}" ]; then
    [ -n "${DESIGN_MACRO_VIEWS:-}" ] || die "the design instantiates macros ($(tr '\n' ' ' <"${MACRO_LIST}"))\
but design.yaml names no macro-views: — the directory with their lef/, lib/ and verilog/"
    VIEWS="${REPO_DIR}/${DESIGN_MACRO_VIEWS}"
    echo "// generated by hdl/scripts/gen-rtl.sh — the macros' models, for simulation and lint only" > "${MACRO_F}"
    while read -r m; do
        [ -n "${m}" ] || continue
        for v in "verilog/${m}.v" "lib/${m}.lib"; do
            [ -f "${VIEWS}/${v}" ] || die "macro ${m}: no ${DESIGN_MACRO_VIEWS}/${v} — generate the views (hdl/scripts/gen-srams.sh)"
        done
        echo "${VIEWS}/verilog/${m}.v" >> "${MACRO_F}"
        MACRO_LIBS+=("${VIEWS}/lib/${m}.lib")
        step "macro       ${m}  (${DESIGN_MACRO_VIEWS}/{verilog,lib,lef})"
    done < "${MACRO_LIST}"
fi

YS="${OUT_DIR}/${TOP}.elab.ys"
cat > "${YS}" <<EOF
# generated by hdl/scripts/gen-rtl.sh — elaboration check, no mapping
$(for l in "${MACRO_LIBS[@]}"; do echo "read_liberty -lib ${l}"; done)
read_verilog ${VERILOG}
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
    elif [ "${DESIGN_HDL}" = spire ]; then
        die "refusing to hand off a multiply-driven netlist.

  A net with two continuous drivers is undefined Verilog; yosys and verilator each resolve it
  silently and differently, so the netlist elaborates, synthesises and reports a plausible
  area while not implementing the design. Spire 0.4.0 does not refuse a signal driven twice
  (\`<<=\` on one wire from two places), so in a Spire source this is usually a design defect:
  find the net above in ${DESIGN_RTL_ROOT} and give it one driver.

  Or pass --allow-multidriven to emit it anyway for inspection. Do not quote area, timing or
  power from a netlist produced that way."
    else
        die "refusing to hand off a multiply-driven netlist.

  A net with two continuous drivers is undefined Verilog; yosys and verilator each resolve it
  silently and differently, so the netlist elaborates, synthesises and reports a plausible
  area while not implementing the design. pyCircuit's emitter is meant to make this
  impossible — every state owner has one storage child and one merged proposal — so seeing
  this gate fire is a toolchain defect: reduce it to a repro and report it against
  toolchains/pycircuit6. hdl/verif/verify_rtl.py is the standing check of that guarantee.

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

step "done."
}; exit
