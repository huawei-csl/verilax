#!/usr/bin/env bash
# gen-soc.sh — generate this SoC's register blocks and its variant package.
#
# `spec/` is the hand-crafted source of truth and everything below comes out of
# it. The SoC workspace drives the same two generators from its `make spec` target and
# commits the results into its source tree; here they land in
# `designs/cva6-ara/build/soc/` and are not committed, because a file a script
# writes from a spec is a build artifact and `build/` is where those go.
#
#   spec/blocks/<b>.hjson    --regtool-->  build/soc/blocks/<b>_reg_{top,pkg}.sv
#                                          build/soc/sw/<b>.h
#                                          build/soc/doc/<b>.md
#   spec/variants/<v>.hjson  --topgen-->   build/soc/variants/<v>/cva6ara_soc_pkg.sv
#                                          build/soc/sw/variants/<v>/memory_map.h
#                                          build/soc/doc/variants/<v>/memory-map.md
#                                          build/soc/doc/variants/<v>/schematic.{md,dot}
#
# `cva6ara_soc_pkg.sv` is the one to notice: it carries the memory map the SoC
# top is compiled against, so the map in `spec/variants/baseline_cva6.hjson` is
# the only place it is written down — which is what makes that file the NDF's
# `sources: authoritative:` entry for the map rather than the RTL being it.
#
# Two host prerequisites, neither in this repository:
#   * the opentitan submodule, for `util/regtool.py` (reggen)
#   * Python modules hjson, mako, tabulate, semantic_version, yaml, mistletoe
#     and, for reggen at this opentitan pin, systemrdl-compiler,
#     peakrdl-systemrdl and pycryptodome
# Missing either is reported and nothing is written — a generator that half-ran
# leaves a build tree nobody can reason about.
#
# Usage:  designs/cva6-ara/hw/tools/gen-soc.sh [--variant <name>] [--check]
#         --check reports what is missing or stale and writes nothing.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HW="$(cd "${HERE}/.." && pwd)"
REPO="$(cd "${HW}/../../.." && pwd)"
OUT="${REPO}/designs/cva6-ara/build/soc"
VARIANT=baseline_cva6
CHECK=0
BLOCKS=(csr uart)

while [ $# -gt 0 ]; do
    case "$1" in
        --variant) VARIANT=${2:?--variant needs a name}; shift 2 ;;
        --check)   CHECK=1; shift ;;
        *) echo "gen-soc.sh: unknown argument $1" >&2; exit 2 ;;
    esac
done

say()  { printf '\033[36m[gen-soc]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[gen-soc] %s\033[0m\n' "$*"; }
die()  { printf '\033[31m[gen-soc] %s\033[0m\n' "$*" >&2; exit 1; }

PYTHON="${PYTHON:-python3}"
SPEC_V="${HW}/spec/variants/${VARIANT}.hjson"
[ -f "${SPEC_V}" ] || die "no spec for variant ${VARIANT} at ${SPEC_V#"${REPO}/"}"

# --- prerequisites, named before anything is written -------------------------
lacking=0
if [ ! -f "${HW}/opentitan/util/regtool.py" ]; then
    warn "opentitan is not checked out — the register blocks cannot be generated:
         git submodule update --init designs/cva6-ara/hw/opentitan
         (then the sparse-checkout in ../README.md)"
    lacking=1
fi
missing="$("${PYTHON}" - <<'PY'
import importlib.util
print(" ".join(m for m in ("hjson", "mako", "tabulate", "semantic_version",
                           "yaml", "mistletoe",
                           # reggen at this opentitan pin, beyond the SoC workspace's list:
                           "systemrdl", "peakrdl_systemrdl", "Crypto")
                if importlib.util.find_spec(m) is None))
PY
)"
if [ -n "${missing}" ]; then
    warn "these Python modules are missing from ${PYTHON}: ${missing}
         reggen and topgen-lite both need them; install into this repository's
         interpreter (.venv) or put an env that has them first on PATH"
    lacking=1
fi

if [ "${CHECK}" = 1 ]; then
    [ "${lacking}" = 0 ] || exit 1
    for f in "${OUT}/variants/${VARIANT}/cva6ara_soc_pkg.sv" \
             "${OUT}/blocks/csr_reg_top.sv" "${OUT}/blocks/uart_reg_top.sv"; do
        if [ ! -f "${f}" ]; then
            warn "not generated yet: ${f#"${REPO}/"}"; lacking=1
        elif [ "${f}" -ot "${SPEC_V}" ]; then
            warn "older than its spec: ${f#"${REPO}/"}"; lacking=1
        fi
    done
    [ "${lacking}" = 0 ] && say "generated tree is present and newer than its spec"
    exit "${lacking}"
fi
[ "${lacking}" = 0 ] || die "prerequisites missing — nothing written"

# --- blocks: one register block per hjson ------------------------------------
mkdir -p "${OUT}/blocks" "${OUT}/sw" "${OUT}/doc"
for b in "${BLOCKS[@]}"; do
    spec="${HW}/spec/blocks/${b}.hjson"
    [ -f "${spec}" ] || die "no spec for block ${b} at ${spec#"${REPO}/"}"
    bash "${HERE}/regtool.sh" -r -t "${OUT}/blocks" "${spec}"
    bash "${HERE}/regtool.sh" -D "${spec}" > "${OUT}/sw/${b}.h"
    bash "${HERE}/regtool.sh" -d "${spec}" > "${OUT}/doc/${b}.md"
    say "block    ${b} -> blocks/${b}_reg_{top,pkg}.sv, sw/${b}.h, doc/${b}.md"
done

# --- the variant top: one invocation, every artifact -------------------------
mkdir -p "${OUT}/variants/${VARIANT}" "${OUT}/sw/variants/${VARIANT}" \
         "${OUT}/doc/variants/${VARIANT}"
"${PYTHON}" "${HERE}/topgen-lite.py" "${SPEC_V}" \
    --sv-pkg    "${OUT}/variants/${VARIANT}/cva6ara_soc_pkg.sv" \
    --c-header  "${OUT}/sw/variants/${VARIANT}/memory_map.h" \
    --md        "${OUT}/doc/variants/${VARIANT}/memory-map.md" \
    --schematic "${OUT}/doc/variants/${VARIANT}/schematic.md" \
    --dot       "${OUT}/doc/variants/${VARIANT}/schematic.dot"
say "variant  ${VARIANT} -> variants/${VARIANT}/cva6ara_soc_pkg.sv + sw/ + doc/"
say "out      ${OUT#"${REPO}/"}"
