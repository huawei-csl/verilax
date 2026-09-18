#!/usr/bin/env bash
# Run a design's own acceptance suite against ONE artifact of the flow.
#
#   hdl/scripts/conform.sh --design fir --against rtl        # the emitted Verilog
#   hdl/scripts/conform.sh --design fir --against synth      # the mapped netlist
#   hdl/scripts/conform.sh --design fir --against pnr        # the routed netlist
#
# The same oracle and the same stimulus, three times, against three descriptions
# of the same design. `fir`'s VER-DUT-001 is what asks for it: the oracle must be
# compared against the generated hardware and not against a second description of
# the source, and the later artifacts are the only comparisons in the flow that
# check the design after mapping and after placement against something other than
# a description of itself.
#
# One script rather than three, because the differences between the legs are
# exactly three lines — which netlist, which cell models, which verilator flags —
# and having them written down twice is how a gate-level run drifts from the RTL
# run it is supposed to be identical to.
#
# Options:
#   --design <name>    a design under designs/ (default: fir)
#   --against <leg>    rtl | synth | pnr                     (required)
#   --variant <name>   the pnr variant directory             (default: base)
#   --force            re-run even when the recorded stamp still matches
#   --dry-run          print the invocation and change nothing
#
# Exit codes, and they are the whole contract this script offers its caller:
#   0   the artifact satisfies the design's acceptance suite
#   1   it does not — a real disagreement, or the artifact is not there
#   2   the harness could not run (a missing tool, a build failure)
#   42  this design has no oracle to point at an artifact — a MISSING stage
#
# Never a skip. A conformance run that skips reports green over a hole, which is
# the one outcome the whole gate exists to prevent (fir's VER-DUT-001).
#
# Writes, under <build>/conform/<leg>/:
#   pytest.log     the oracle's own output, verbatim
#   stamp          what the verdict is a function of — netlist, cells, flags, tests
#   verdict.tsv    one row: leg, status, seconds, artifact, headline, compared, matched
#   deselected.tsv one row per test this leg did not ask, and which stage does
#   stimulus.tsv   what the leg DROVE — written by the suite, not by this script
#
# `stimulus.tsv` is the answer to a question the pass count cannot reach. "96
# passed" says how many clauses this leg was asked; it says nothing about how
# much of the artifact was exercised, and for this suite the two differ by five
# orders of magnitude — 96 tests, 6.5 million compared results (VER-BULK-001).
# A leg that silently drove one stream would still print "96 passed".
#
# So the tally the suite writes is read back here and put in the verdict row, and
# `scripts/flow.sh` and the status report state it beside the pass count:
#
#   compared   comparisons made against an INDEPENDENT oracle       required
#   matched    of those, the ones that agreed                       required
#   subject    what was compared, when it is not the design itself  optional
#   <other>    that design's own context — streams, traces, cycles, samples
#
# `compared` counts comparisons, not assertions, cycles or tests. `fir`'s suite
# is 108 tests over 6 499 015 compared results, and only the second number says
# how much of the artifact this leg exercised.
#
# The stamp is why `signoff` can call this for the routed netlist without paying
# for the run twice: `conform-pnr` did it three stages earlier over the same
# inputs, and re-running would not ask a different question. `--force` overrides,
# and a stamp that does not match re-runs without being asked.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
cd "${REPO_DIR}"

[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env

DESIGN="${DESIGN:-fir}"
AGAINST=""
VARIANT="base"
FORCE=0
DRY=0

step()  { printf '\033[36m[conform]\033[0m %s\n' "$*"; }
good()  { printf '\033[32m[conform]\033[0m %s\n' "$*"; }
bad()   { printf '\033[31m[conform]\033[0m %s\n' "$*" >&2; }
die()   { bad "$*"; exit 2; }

while [ $# -gt 0 ]; do
    case "$1" in
        --design)  DESIGN="$2"; shift 2 ;;
        --against) AGAINST="$2"; shift 2 ;;
        --variant) VARIANT="$2"; shift 2 ;;
        --force)   FORCE=1; shift ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 0 ;;
        *) die "unknown option: $1" ;;
    esac
done

case "${AGAINST}" in
    rtl|synth|pnr) ;;
    "") die "--against is required: rtl, synth or pnr" ;;
    *)  die "--against ${AGAINST} is not a leg: rtl, synth or pnr" ;;
esac

eval "$(python3 scripts/design.py env "${DESIGN}")" \
    || die "no manifest for ${DESIGN} — see scripts/design.py list"

BUILD="${REPO_DIR}/${DESIGN_BUILD}"
CELLS="${REPO_DIR}/toolchains/openroad/flow/platforms/asap7/verilog/stdcell"
OUT="${BUILD}/conform/${AGAINST}"

# The three legs, and the only three lines that differ between them.
#
# --x-assign 0 --x-initial 0: ASAP7's flip-flops have no reset pin — a
# synchronous reset is mapped into the D-side logic — so a gate netlist's
# registers come out of the simulator undefined. What makes the gate legs run is
# that every stimulus pattern starts with a reset cycle (VER-STIM-001), not
# these flags: measured on Verilator 5.044, the mapped netlist passes under the
# default `fast` policy and under `--x-initial unique` alike. The flags are here
# so the verdict does not rest on a simulator's X policy at all (D-0008).
GATE_FLAGS="--x-assign 0 --x-initial 0 -Wno-MULTIDRIVEN -Wno-PINMISSING"
# The ASAP7 behavioural models, for the flavour this design actually built at.
# hdl/scripts/asap7-cells.sh owns which files and why a non-RVT design needs
# derived ones; it is shared with power.sh rather than repeated, on the same
# grounds D-0008 gives for not writing a gate-level setup down twice.
. "${HERE}/asap7-cells.sh"
asap7_cell_models "${REPO_DIR}" "${BUILD}/conform/cells-${DESIGN_VT:-RVT}" "${DESIGN_VT:-RVT}" \
    || die "could not assemble the ASAP7 cell models for vt: ${DESIGN_VT:-RVT}"
CELL_V=("${ASAP7_CELL_V[@]}")
[ "${ASAP7_VT_TAG}" = R ] || \
    step "cells    derived ${DESIGN_VT} models from the platform's RVT set — ${BUILD#"${REPO_DIR}/"}/conform/cells-${DESIGN_VT}"

case "${AGAINST}" in
    rtl)
        NETLIST="${BUILD}/${DESIGN_TOP}.v"
        EXTRA_V=()
        VFLAGS=""
        WHAT="the emitted Verilog"
        WRITER="hdl/scripts/gen-rtl.sh --design ${DESIGN}"
        # The one leg that also carries the structural clauses. IO-SIG-001's
        # port list and CON-RES-001's flip-flop count are claims about THIS
        # file, and no gate netlist can answer them (designs/fir/tests/conftest.py).
        SELECT="needs_sim or needs_rtl"
        ;;
    synth)
        NETLIST="${BUILD}/synth/${DESIGN_TOP}.mapped.v"
        EXTRA_V=("${CELL_V[@]}")
        VFLAGS="${GATE_FLAGS}"
        WHAT="the synthesised netlist, ASAP7 cells"
        WRITER="hdl/scripts/synth.sh --design ${DESIGN}"
        SELECT="needs_sim"
        ;;
    pnr)
        NETLIST="${BUILD}/pnr/results/asap7/${DESIGN_TOP}/${VARIANT}/6_final.v"
        EXTRA_V=("${CELL_V[@]}")
        VFLAGS="${GATE_FLAGS}"
        WHAT="the routed netlist, ASAP7 cells"
        WRITER="hdl/scripts/pnr.sh --design ${DESIGN}"
        SELECT="needs_sim"
        ;;
esac

# A design with no pyCircuit source has no artifact to point at and never will
# from this flow — that is a MISSING stage, not a failing one. Asked before the
# artifact check, so the message names the real gap rather than pointing at a
# generator that has nothing to generate from.
if [ "${DESIGN_HAS_IMPL:-0}" != 1 ]; then
    printf '\033[33m  # %s\033[0m\n' "${WRITER}"
    printf '    \033[33m↳\033[0m %s\n' \
        "${DESIGN} has no pyCircuit implementation, so there is no ${AGAINST} artifact to check" \
        "scripts/ndf2rtl.py --design ${DESIGN}"
    exit 42
fi

if [ ! -f "${NETLIST}" ]; then
    bad "${AGAINST}   no artifact at ${NETLIST#"${REPO_DIR}/"}"
    bad "         it is written by: ${WRITER}"
    exit 1
fi
for v in "${EXTRA_V[@]}"; do
    [ -f "$v" ] || die "cell model missing: ${v#"${REPO_DIR}/"} — the ASAP7 platform is not populated"
done

# What the verdict is a function of. Everything that could change the answer and
# nothing that could not: the artifact, the cell models it is read with, the
# verilator flags, and every file of the oracle itself.
stamp_now() {
    {
        printf '%s\n' "${DESIGN}" "${AGAINST}" "${VFLAGS}" "${SELECT}"
        sha256sum "${NETLIST}" "${EXTRA_V[@]}" 2>/dev/null
        find "${REPO_DIR}/${DESIGN_TESTS}" -type f -name '*.py' -o -type f -name '*.cpp' \
            | sort | xargs sha256sum 2>/dev/null
    } | sha256sum | cut -d' ' -f1
}

# ── what the leg drove ───────────────────────────────────────────────────
#
# The suite writes `stimulus.tsv` into FIR6_SIM_DIR, which is this leg's own
# output directory, so the tally cannot be another leg's. `stim_field` reads one
# key; `stimulus_line` renders the sentence both the pass and the reuse path
# print. A design whose suite writes no tally prints nothing rather than a row
# of zeros — a leg that recorded nothing has not established that it drove
# nothing.
stim_field() {                   # key -> value, or "" when absent
    [ -f "${OUT}/stimulus.tsv" ] || return 0
    awk -F'\t' -v k="$1" '$1 == k { print $2 }' "${OUT}/stimulus.tsv"
}

stim_group() { printf '%s' "$1" | rev | sed 's/[0-9]\{3\}/& /g' | rev | sed 's/^ //'; }

stimulus_line() {                # -> "" when the suite recorded no tally
    local compared matched pct
    compared="$(stim_field compared)"
    matched="$(stim_field matched)"
    [ -n "${compared}" ] && [ "${compared}" -gt 0 ] 2>/dev/null || return 0
    # Three decimals, and never rounded up to 100.000 from a number below it:
    # one mismatch in 6.5 million is the finding this whole leg exists to catch,
    # and a report that prints it as 100 % has lost it.
    pct="$(awk -v m="${matched}" -v c="${compared}" 'BEGIN {
        p = 100 * m / c
        if (m < c && p > 99.999) p = 99.999
        printf "%.3f", p }')"
    printf '%s compared · %s%% matched' "$(stim_group "${compared}")" "${pct}"
    local ctx=""
    for k in streams traces cycles samples; do
        local v; v="$(stim_field "$k")"
        [ -n "${v}" ] && [ "${v}" != 0 ] && ctx="${ctx}${ctx:+, }$(stim_group "${v}") ${k}"
    done
    [ -n "${ctx}" ] && printf ' · drove %s' "${ctx}"
    printf '\n'
}

STAMP="$(stamp_now)"
prior=""
[ -f "${OUT}/verdict.tsv" ] && prior="$(cut -f2 "${OUT}/verdict.tsv" 2>/dev/null | tail -1)"
# Reuse a verdict only when there IS one. `blocked` means the harness never ran
# — a missing verilator, a build that failed — and the inputs it is a function
# of do not include the host, so caching it would let one bad shell keep
# answering for every run after it. Re-run and find out.
# `--dry-run` is a question about what this invocation would do, so it does not
# take the fast path either — an answer of "it would reuse" is not the answer
# that was asked for.
if [ "${FORCE}" = 0 ] && [ "${DRY}" = 0 ] && [ -f "${OUT}/stamp" ] \
   && [ "$(cat "${OUT}/stamp")" = "${STAMP}" ] \
   && { [ "${prior}" = "pass" ] || [ "${prior}" = "disagrees" ]; }; then
    line="$(cut -f5 "${OUT}/verdict.tsv" 2>/dev/null | tail -1)"
    step "${AGAINST}   reusing the verdict for this exact artifact and oracle — ${line}"
    step "         ${OUT#"${REPO_DIR}/"}/pytest.log · --force re-runs it"
    [ -f "${OUT}/deselected.tsv" ] && step "         $(awk -F'\t' 'NF { print $1 " (" $2 ")" }' \
        "${OUT}/deselected.tsv" | sort | uniq -c \
        | awk '{ c = $1; $1 = ""; sub(/^ /, "");
                 printf "%s%s %s", (NR > 1 ? " · " : ""), c, $0 }') deselected, named in ${OUT#"${REPO_DIR}/"}/deselected.tsv"
    # The stimulus belongs to the verdict being reused, not to a run that did not
    # happen: it is read from the same directory the stamp just matched.
    stim="$(stimulus_line)"
    [ -n "${stim}" ] && step "         ${stim}"
    [ "${prior}" = "pass" ] && exit 0
    exit 1
fi

# What a leg leaves out, and to whom it belongs.
#
# `-m needs_sim` deselects, and a bare "134 deselected" cannot tell a test this
# leg *cannot* ask from a test nobody asks — which is the same hole VER-DUT-001
# is about, one report further out. So every deselected test is named and
# bucketed by the stage that does run it:
#
#   needs_rtl   structural claims about the emitted Verilog — IO-SIG-001's port
#               list, CON-RES-001's flip-flop count. The rtl leg reads that
#               file; a netlist of ASAP7 cells cannot answer them either way.
#   unmarked    needs no artifact at all — the oracle's own self-check
#               (VER-SELF-001) and the clause-to-code surface map, both run by
#               the unit stage before anything has been built.
#
# Collection only, no fixtures, ~0.1s for all three calls — the run it annotates
# is a hundred seconds of Verilator.
collect() {                      # marker expression -> nodeids, one per line
    "${PYTHON:-python3}" -m pytest "${REPO_DIR}/${DESIGN_TESTS}" \
        -q --collect-only -m "$1" 2>/dev/null | grep '::' | sort
}

deselection_report() {           # -> bucket<TAB>owning stage<TAB>nodeid
    local rtl
    rtl="$(collect "not (${SELECT}) and needs_rtl")"
    collect "not (${SELECT})" | awk -v rtl="${rtl}" '
        BEGIN { n = split(rtl, a, "\n"); for (i = 1; i <= n; i++) is[a[i]] = 1 }
        { print (($0 in is) ? "needs_rtl\tthe rtl leg" \
                            : "unmarked\tthe unit stage") "\t" $0 }'
}

record() {                       # leg status seconds headline
    mkdir -p "${OUT}"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "${AGAINST}" "$1" "$2" "${NETLIST#"${REPO_DIR}/"}" "$3" \
        "$(stim_field compared)" "$(stim_field matched)" > "${OUT}/verdict.tsv"
    printf '%s\n' "${STAMP}" > "${OUT}/stamp"
}

# The oracle, per design — because an oracle is per design. A design not listed
# here has none to re-point, and says so as a MISSING stage rather than a pass.
conform_fir() {
    local t0="${SECONDS}" rc=0
    local desel n_sel n_all by
    desel="$(deselection_report)"
    n_sel=$(collect "${SELECT}" | grep -c . || true)
    n_all=$(printf '%s' "${desel}" | grep -c . || true)
    # Only the buckets that are actually there: the rtl leg deselects nothing
    # marked, and a printed "0 needs_rtl" is a line that has to be read to learn
    # it says nothing.
    by="$(printf '%s\n' "${desel}" | awk -F'\t' 'NF { print $1 " (" $2 ")" }' \
        | sort | uniq -c \
        | awk '{ c = $1; $1 = ""; sub(/^ /, "");
                 printf "%s%s %s", (NR > 1 ? " · " : ""), c, $0 }')"

    if [ "${DRY}" = 1 ]; then
        printf '\033[35m  $\033[0m %s\n' \
            "FIR6_VERILOG=${NETLIST#"${REPO_DIR}/"} pytest ${DESIGN_TESTS} -m '${SELECT}'"
        step "         ${n_sel} selected · ${n_all} deselected — ${by}"
        printf '%s\n' "${desel}" | sed 's/^/    /'
        return 0
    fi
    mkdir -p "${OUT}"
    printf '%s\n' "${desel}" > "${OUT}/deselected.tsv"
    # This leg's tally, or none. An earlier run's file left in place would be
    # attributed to this one by `record` — and a leg whose harness never ran
    # would inherit the previous leg's six million comparisons.
    rm -f "${OUT}/stimulus.tsv"
    step "${AGAINST}   ${DESIGN_TESTS} -m '${SELECT}' against ${WHAT}"
    step "         ${NETLIST#"${REPO_DIR}/"}"
    step "         ${n_sel} selected · ${n_all} deselected — ${by}"
    FIR6_VERILOG="${NETLIST}" \
    FIR6_EXTRA_V="$(printf '%s\n' "${EXTRA_V[@]:-}")" \
    FIR6_SIM_DIR="${OUT}" \
    FIR6_VERILATOR_ARGS="${VFLAGS}" \
        "${PYTHON:-python3}" -m pytest "${REPO_DIR}/${DESIGN_TESTS}" -q -m "${SELECT}" \
        > "${OUT}/pytest.log" 2>&1 || rc=$?
    local secs=$((SECONDS - t0))
    local tail_line
    tail_line=$(grep -E '[0-9]+ (passed|failed|error)' "${OUT}/pytest.log" | tail -1)

    local stim; stim="$(stimulus_line)"

    if [ "${rc}" = 0 ]; then
        record pass "${secs}" "${tail_line:-pytest exited 0}"
        good "${AGAINST}   ${WHAT} satisfies ${DESIGN}'s acceptance suite — ${tail_line}"
        [ -n "${stim}" ] && good "         ${stim}"
        good "         ${OUT#"${REPO_DIR}/"}/deselected.tsv names each of the ${n_all}"
        return 0
    fi
    # pytest tells a failure from an error and the distinction is the one that
    # matters here: a failure is the netlist disagreeing with the oracle, an
    # error is the harness never having run. VER-DUT-001 makes the second a
    # failure too, but the report must not call it a disagreement.
    local errors
    errors=$(grep -cE '^ERROR ' "${OUT}/pytest.log" || true)
    if grep -q 'HarnessError' "${OUT}/pytest.log"; then
        local why
        why=$(grep -oE 'HarnessError: [^\n]*' "${OUT}/pytest.log" | head -1)
        record blocked "${secs}" "the harness could not run: ${why:-see the log}"
        bad "${AGAINST}   the harness could not be built or run — ${why:-see the log}"
        bad "         ${OUT#"${REPO_DIR}/"}/pytest.log"
        return 2
    fi
    record disagrees "${secs}" "pytest exited ${rc}: ${tail_line:-see the log}"
    bad "${AGAINST}   ${WHAT} DISAGREES with ${DESIGN}'s oracle — ${tail_line}"
    [ -n "${stim}" ] && bad "         ${stim}"
    bad "         ${OUT#"${REPO_DIR}/"}/pytest.log · deselected.tsv names the ${n_all} not asked"
    return 1
}

case "${DESIGN}" in
    fir) conform_fir; exit $? ;;
    *)
        printf '\033[33m  # hdl/scripts/conform.sh --design %s --against %s\033[0m\n' \
            "${DESIGN}" "${AGAINST}"
        printf '    \033[33m↳\033[0m %s\n' \
            "${DESIGN} has no oracle this script can point at an artifact" \
            "fir has one because CHR-SCOPE-002 defines conformance as equality with a golden model" \
            "a compute design's is a differential test against its architecture model, which nothing here runs"
        exit 42
        ;;
esac
