#!/usr/bin/env bash
#
# PRM-ACCW-001 swept: fir6_top at W = 18 and W = 32, each through the flow to a
# routed layout and its power, scored on CON-OBJ-001 (TODO #212).
#
#   scripts/experiment.py run fir10ghz/acc-width                       # both points
#   scripts/experiment.py run fir10ghz/acc-width -- --points 32        # one point
#   scripts/experiment.py run fir10ghz/acc-width -- --stages rtl       # only emit (no conform pass)
#   scripts/experiment.py run fir10ghz/acc-width -- --score-only       # rescore what is there
#   scripts/experiment.py run fir10ghz/acc-width -- --cores 8          # PNR_CORES per point
#
# ── WHAT A POINT IS ───────────────────────────────────────────────────────
# `W`. Each point is the design at HEAD, checked out detached into
# <out>/tree-w<W> (a git worktree, removed when the point ends), with `hw/`
# replaced by gen.py's W = 32 copy for the explore point, and run through
# `scripts/flow.sh --build <out>/w<W>` for the stages below. So both points are
# fresh, from one commit, under one tool set, and nothing here opens the
# design's own build root: its board, its pnr.txt and its power.txt are as the
# run found them.
#
# Stages: rtl synth pnr, then hdl/scripts/power.sh on the routed layout
# (below, at run_point: why not the flow's power stage), then conform-rtl and conform-pnr as a second
# flow call into the same root. The conform stages are there because a cheaper
# wrong answer is not a point: the W = 32 copy is held to the same oracle as the
# design, at the emitted RTL and at the routed netlist. They run second, and
# their verdict is recorded in <out>/w<W>.conform rather than stopping the
# point, because at W = 32 three tests of tests/test_params.py fail by
# construction: they count the netlist's register bits against W = 18
# (MAC-CELL-001's shape, ARCH-BLOCK-001's top level, CON-RES-001's 2052). The
# stimulus comparison is what says the copy is right, and the README quotes it.
# The stages that check the RTL against fir_params.py alone (params, unit,
# impl-gate) are left out for the same reason.
#
# ── THE SCORE ─────────────────────────────────────────────────────────────
# `scripts/noise.py objective --a <out>/w18 --b <out>/w32`: each point's
# figures at CON-OBJ-001's rates against its reference, and the delta, held to
# the design's noise floor (noise.yaml). The output is <out>/objective.txt, and
# the number worth keeping goes into README.md with the commit.
#
# ── WHAT IT IS NOT ────────────────────────────────────────────────────────
# Not an implementation: gen.py's copy is never committed as the design's RTL.
# If a sweep ever picks the explore point, moving the design to it is a change
# to hw/, the clause's default= and its D-* in one commit (HAR-FREE-001/003).

set -uo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)}"
cd "${REPO_DIR}"

step() { printf '\033[36m[accw]\033[0m %s\n' "$*"; }
good() { printf '\033[32m[accw]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[accw]\033[0m %s\n' "$*" >&2; exit 1; }

HERE="designs/fir10ghz/experiments/acc-width"
PY="${PYTHON:-python3}"
POINTS="18,32"
STAGES="rtl synth pnr"
CONFORM="conform-rtl conform-pnr"
CORES=8
SCORE_ONLY=0
STAGES_GIVEN=""

while [ $# -gt 0 ]; do
    case "$1" in
        --points)     POINTS="$2"; shift 2 ;;
        --stages)     STAGES="$2"; CONFORM=""; STAGES_GIVEN=1; shift 2 ;;
        --cores)      CORES="$2"; shift 2 ;;
        --score-only) SCORE_ONLY=1; shift ;;
        -h|--help)    awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *)            die "unknown option: $1" ;;
    esac
done

eval "$("${PY}" scripts/design.py env fir10ghz)"
BUILD="${FLOW_BUILD_ROOT:-${DESIGN_BUILD}}"
case "${BUILD}" in /*) ;; *) BUILD="${REPO_DIR}/${BUILD}" ;; esac
OUT="${BUILD}/experiments/acc-width"
mkdir -p "${OUT}"
HEAD_SHA="$(git rev-parse --short=8 HEAD)"

run_point() {
    local w="$1" tree="${OUT}/tree-w$1" log="${OUT}/w$1.log"
    : >"${log}"
    git worktree remove --force "${tree}" 2>/dev/null; rm -rf "${tree}"
    git worktree add --detach "${tree}" HEAD >/dev/null 2>&1 || { echo "worktree add failed" >>"${log}"; return 1; }
    # The host-local, gitignored files a fresh tree lacks (scripts/wt.sh's LINKS
    # the flow reads): the toolchain paths and the Python environment.
    local p
    for p in .venv hdl/scripts/local.env; do
        [ -e "${REPO_DIR}/${p}" ] && ln -s "$(readlink -f "${REPO_DIR}/${p}")" "${tree}/${p}"
    done
    case "${w}" in
        18) ;;
        32) "${PY}" "${tree}/${HERE}/gen.py" --out "${tree}/designs/fir10ghz/hw" >>"${log}" 2>&1 || return 1 ;;
        *)  echo "no such point: W = ${w} (18 or 32)" >>"${log}"; return 1 ;;
    esac
    # shellcheck disable=SC2086
    ( cd "${tree}" && PNR_CORES="${CORES}" scripts/flow.sh --design fir10ghz \
        --build "${OUT}/w${w}" --no-report ${STAGES} ) >>"${log}" 2>&1 </dev/null
    local rc=$?
    # A layout that routed but misses 113 ps is PARTIAL, and the flow's power
    # stage will not act on it. The objective still scores it -- at its achieved
    # period -- so its power is measured here, by the stage's own script and at
    # the stage's own period (the SDC's), the convention CON-OBJ-001's energy
    # reference was taken under.
    if [ -f "${OUT}/w${w}/pnr/pnr.txt" ] && [ -z "${STAGES_GIVEN}" ]; then
        # Relative: power.sh joins the root to its repository path, so an
        # absolute FLOW_BUILD_ROOT does not resolve there; the tree is a sibling.
        ( cd "${tree}" && FLOW_BUILD_ROOT="../w${w}" bash hdl/scripts/power.sh \
            --design fir10ghz ) >>"${log}" 2>&1 </dev/null
        rc=$?
    fi
    if [ "${rc}" -eq 0 ] && [ -n "${CONFORM}" ]; then
        # shellcheck disable=SC2086
        ( cd "${tree}" && scripts/flow.sh --design fir10ghz --build "${OUT}/w${w}" \
            --no-report ${CONFORM} ) >"${OUT}/w${w}.conform" 2>&1 </dev/null
        grep -E 'conform\].*(AGREES|DISAGREES|compared)|^FAILED' "${OUT}/w${w}.conform" \
            "${OUT}/w${w}"/conform/*/pytest.log 2>/dev/null | tail -12 >>"${log}"
    fi
    git worktree remove --force "${tree}" 2>/dev/null; rm -rf "${tree}"
    return "${rc}"
}

if [ "${SCORE_ONLY}" -eq 0 ]; then
    pids=()
    for w in ${POINTS//,/ }; do
        step "W = ${w}: ${STAGES} at ${HEAD_SHA} -> ${OUT}/w${w} (log w${w}.log)"
        run_point "${w}" & pids+=("$!:${w}")
    done
    fail=0
    for p in "${pids[@]}"; do
        if wait "${p%%:*}"; then good "W = ${p##*:} done"; else
            printf '\033[31m[accw]\033[0m W = %s failed, see %s\n' "${p##*:}" "${OUT}/w${p##*:}.log" >&2; fail=1; fi
    done
    git worktree prune
    [ "${fail}" -eq 0 ] || exit 1
fi

if [ -f "${OUT}/w18/pnr/pnr.txt" ] && [ -f "${OUT}/w32/power/power.txt" ]; then
    { echo "# acc-width at ${HEAD_SHA}, $(date -u +%FT%TZ)"
      "${PY}" scripts/noise.py objective --design fir10ghz --a "${OUT}/w18" --b "${OUT}/w32"
    } | tee "${OUT}/objective.txt"
else
    step "not scoring: both points need pnr/pnr.txt and power/power.txt under ${OUT}"
fi
