#!/usr/bin/env bash
# apply.sh — put this design's fixups onto the vendored Ara working tree.
#
# The submodule is NEVER edited by hand and never committed to (../README.md
# says why, and `.githooks/protect-submodule.sh` enforces it). Everything that
# has to change in Ara or in its Bender-checked-out CVA6 lives beside this
# script as a patch or an apply-*.sh, and this driver is what puts them on.
#
# the SoC workspace drives the same five from its sim Makefile's `patches` target; this
# is that target, for this repository, with the same order and the same
# idempotence. Each step is marker-guarded, so running it twice is a no-op and
# running it after a `bender checkout` (which reverts the CVA6 half) re-applies
# what that removed.
#
#   0001  Ara: four unmerged masku/valu bugfixes from the ianfield fork
#   0002  Ara: two vfirst.m defects — ours, and APPLIES ON TOP OF 0001
#   divsqrt      Ara vmfpu + CVA6 fpu_wrap: PULP -> THMULTI, loop-free div/sqrt
#   dispatcher   Ara ara_dispatcher: break the residual NP2 false comb loops
#   sram         tech_cells_generic: ARA's OWN patch, shipped inside the
#                submodule at hardware/patches/ — not one of ours, and listed
#                here because the tree is not the tree Ara expects without it
#   verilator    CVA6 only: Verilator 5.044 parse fixups
#
# The last three touch Bender-checked-out dependencies, which `bender checkout`
# provides and this repository does not vendor. Without them those steps are
# SKIPPED and said so — a step that cannot run is not a step that passed.
#
# The markers are the SoC workspace's, verbatim, because a marker is a claim about what
# the patch leaves behind and inventing a second spelling of that claim is how
# an "already applied" verdict starts being wrong.
#
# NOT applied here: syn/ and syn-cva6/, plus the enum-method and parameter-name
# rewrites the SoC workspace's synth scripts do (`.next()` -> `vew_e'(x + 1)`, `NrLanes`
# -> `NrLanesArg`) so that sv2v and slang can read the sources. This repository
# has no synthesis path for this design -- ../design.yaml marks `synth`, `lec`,
# `pnr` and `signoff` n/a -- and applying a synth fixup for a synthesis nobody
# runs would put this tree in a state no flow here asked for. They are carried
# so a synthesis path added later has them. ../README.md records the resulting
# delta against the SoC workspace, measured.
#
# Usage:  designs/cva6-ara/hw/ara-patches/apply.sh [--check]
#         --check reports what is applied and changes nothing (exit 1 if any
#         step is missing, so a flow stage can gate on it).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARA="${HERE}/../ara"
CVA6="${ARA}/hardware/deps/cva6"
REPO="$(cd "${HERE}/../../../.." && pwd)"
STAMP="${REPO}/designs/cva6-ara/build/.patched"
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

say()  { printf '\033[36m[ara-patches]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[ara-patches] %s\033[0m\n' "$*"; }
die()  { printf '\033[31m[ara-patches] %s\033[0m\n' "$*" >&2; exit 1; }

[ -d "${ARA}/hardware/src" ] || die "no Ara checkout at designs/cva6-ara/hw/ara — run
       git submodule update --init designs/cva6-ara/hw/ara"

# A patch is applied when its marker is present in the file it edits. Grepping
# for the result rather than keeping a list of what ran is what survives someone
# re-checking out the submodule behind this script's back.
applied=0 skipped=0 missing=0

step() {                      # step <name> <marker-file> <marker> <command...>
    local name=$1 file=$2 marker=$3; shift 3
    if [ ! -f "${file}" ]; then
        warn "${name}: skipped — ${file#"${REPO}/"} is not checked out (bender checkout)"
        skipped=$((skipped + 1)); return 0
    fi
    if grep -qF -- "${marker}" "${file}"; then
        say "${name}: already applied"
        applied=$((applied + 1)); return 0
    fi
    if [ "${CHECK}" = 1 ]; then
        warn "${name}: NOT applied"
        missing=$((missing + 1)); return 0
    fi
    say "${name}: applying"
    "$@"
    grep -qF -- "${marker}" "${file}" || die "${name}: ran and left no marker in ${file#"${REPO}/"}"
    applied=$((applied + 1))
}

git_apply() { git -C "${ARA}" apply --verbose "$1" >/dev/null 2>&1 || git -C "${ARA}" apply "$1"; }

# 0001 before 0002: the second is written against the first's result.
step 0001 "${ARA}/hardware/src/masku/masku_operands.sv" "op == VID" \
     git_apply "${HERE}/0001-ara-masku-valu-fixes-ianfield-fork.patch"
step 0002 "${ARA}/hardware/src/masku/masku.sv" "vfirst_found_q" \
     git_apply "${HERE}/0002-ara-masku-vfirst-fixes.patch"
step divsqrt "${ARA}/hardware/src/lane/vmfpu.sv" "fpnew_pkg::THMULTI" \
     bash "${HERE}/apply-divsqrt-thmulti.sh"
step dispatcher "${ARA}/hardware/src/ara_dispatcher.sv" "np2-loopbreak applied" \
     bash "${HERE}/apply-dispatcher-np2-loopbreak.sh"
# Ara's own patch, against a Bender dependency, applied from inside that
# dependency the way Ara's tree expects.
step sram "${ARA}/hardware/deps/tech_cells_generic/src/rtl/tc_sram.sv" "simutil_memload" \
     bash -c 'cd "$1/hardware/deps/tech_cells_generic" \
              && git apply ../../patches/0001-tech-cells-generic-sram.patch' _ "${ARA}"
step verilator \
     "${CVA6}/core/cache_subsystem/hpdcache/rtl/src/utils/hpdcache_mem_resp_demux.sv" \
     'logic [RT_DEPTH-1:0][$bits(resp_id_t)-1:0]' \
     bash "${HERE}/apply-verilator-compat.sh"

say "${applied} applied, ${skipped} skipped (no CVA6 checkout), ${missing} not applied"

if [ "${CHECK}" = 1 ]; then
    [ "${missing}" = 0 ] || exit 1
    exit 0
fi

mkdir -p "$(dirname "${STAMP}")"
{
    printf '# designs/cva6-ara/hw/ara-patches/apply.sh — %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf '# ara pin\t%s\n' "$(git -C "${ARA}" rev-parse HEAD)"
    printf '# applied\t%s\nskipped\t%s\n' "${applied}" "${skipped}"
    git -C "${ARA}" diff --stat | tail -n +1
} > "${STAMP}"
say "stamp    ${STAMP#"${REPO}/"}"
