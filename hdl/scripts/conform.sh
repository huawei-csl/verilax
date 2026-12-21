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
# WHICH DESIGNS THIS SERVES is not a list in this file. The oracle kind is
# derived from the manifest and from what the design carries, and the dispatch
# at the bottom is on the KIND — so a design that grows an oracle is served by
# the script the moment it has one, and a design that has none says 42 without
# ever being named here. Three kinds today: `golden`, `firmware`, `differential`
# (see "WHICH ORACLE THIS DESIGN HAS" below).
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
# and a stamp that does not match re-runs without being asked -- as does one
# that matches but is older than any input it hashes, the rule `--reuse` and the
# status board's out-of-sync mark apply to every stage.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HDL_DIR="$(cd "${HERE}/.." && pwd)"
REPO_DIR="$(cd "${HDL_DIR}/.." && pwd)"
cd "${REPO_DIR}"

[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${REPO_DIR}/hdl/scripts/verdict.sh"      # 42 is MISSING: hdl/scripts/verdict.sh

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
CELLS="${ORFS_DIR}/platforms/asap7/verilog/stdcell"
OUT="${BUILD}/conform/${AGAINST}"

# WHERE THIS LEG'S PROGRAM LOGS LAND, which is rtlsim.sh's choice and not this
# script's. The `rtl` leg runs the programs on the model `rtlsim` built, and it
# keeps the `fwsim/` path the folded `fwsim` stage used, so the published cycle
# count does not move
# (hdl/scripts/rtlsim.sh, "WHERE THE LEG WRITES"); a gate leg gets its own
# subtree, which is OUT. Mirrored here rather than re-derived, because the
# firmware oracle reads back the logs rtlsim.sh wrote and must look where it wrote.
case "${AGAINST}" in
    rtl)       RUN_DIR="${BUILD}/fwsim" ;;
    synth|pnr) RUN_DIR="${OUT}" ;;
esac

# WHICH ORACLE THIS DESIGN HAS, decided before anything is pointed at an artifact.
# An oracle is per design, and the two here are different in kind:
#
#   golden    an acceptance suite compared against a golden model. fir's, and
#             CHR-SCOPE-002 is what makes it conformance for that design.
#   firmware  the design's own self-checking programs, run on the artifact. A
#             `compute` design that boots: the program computes a kernel and
#             checks it, and a leg passes when the program's own end-of-test
#             marker says so. The rtl leg is that run against the RTL (it was the
#             `fwsim` stage until 2026-10-19); the gate legs are the same programs
#             against the netlists. Oracle level `self` in the README's ladder.
#   differential  a `compute` design whose conformance is a DIFFERENTIAL test:
#             a program replayed through the artifact and its ordered
#             architectural event stream compared against an authority outside
#             the flow. The harness is the design's, because the ports it binds
#             and the architecture model it is judged against are; what is
#             shared is this seam, the netlists, the cell models and the
#             simulator flags. A design brings one at
#             designs/<name>/sim/verif/conform_gate.sh — the same `<name>`
#             template that reaches its check-backends harness — and it must offer
#             this script's exit codes, because they are the whole contract.
#
# Derived from what the design carries rather than declared a second time: a
# gate leg means the third, a test root means the first, a running `rtlsim` --
# an RTL model there are programs to run on -- means the second. The gate leg is asked FIRST and deliberately: a differential
# design has a pytest tree too, and that tree is its unit and integration suite,
# not an oracle anything can point at a netlist. The design that brings a script
# whose whole job is to be pointed at one has already said which is which.
#
# The rule lives in `scripts/design.py` (`Design.oracle`), read here as
# DESIGN_ORACLE, because `harness.yaml`'s `oracle:` key splits this leg's
# declared artifacts by the same answer: two copies of it let the freshness
# check look for a firmware `run.log` after a golden suite wrote `pytest.log`.
GATE_LEG="${REPO_DIR}/designs/${DESIGN}/sim/verif/conform_gate.sh"
ORACLE="${DESIGN_ORACLE:-none}"

# The log each kind leaves behind, so the reuse path below can name the file a
# reader should open without knowing which kind ran.
case "${ORACLE}" in
    golden)       LEG_LOG=pytest.log ;;
    firmware)     LEG_LOG=run.log ;;
    differential) LEG_LOG=conform_gate.log ;;
    *)            LEG_LOG=pytest.log ;;
esac

# A GOLDEN SUITE OVER HAND-WRITTEN SYSTEMVERILOG (mempool, TODO #141e). Such a
# design has no pyCircuit source and no `hw/soc`, but it has RTL all the same:
# its manifest marks `rtl` n/a and its `pnr/config.mk` names the sources ORFS's
# slang front-end reads, the predicate synth.sh and pnr.sh already branch on.
# Its suite builds its own model from the design's filelist, so the rtl leg's
# artifact is that filelist and the gate legs' are ORFS's own results tree.
HANDWRITTEN=0
if [ "${ORACLE}" = golden ] && [ "${DESIGN_HAS_IMPL:-0}" != 1 ] \
   && case " ${DESIGN_NA:-} " in *" rtl "*) true ;; *) false ;; esac \
   && grep -q '^export VERILOG_FILES' "${REPO_DIR}/designs/${DESIGN}/pnr/config.mk" 2>/dev/null; then
    HANDWRITTEN=1
fi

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
        # A design this repository does not emit RTL for still HAS RTL: it is
        # vendored in the tree, and `rtlsim.sh --leg rtl` has always built a
        # model from it -- that is exactly what the `rtlsim` stage builds.
        # So the artifact this leg is about is the design's own filelist, the
        # last `-f` rtlsim.sh hands verilator, and not a file `gen-rtl.sh` would
        # have written. Same shape as the synth leg's redirect below, and for
        # the same reason: without it the leg pointed at a generator with
        # nothing to generate from and failed for want of an artifact that is
        # sitting in the tree.
        if [ "${ORACLE}" = firmware ]; then
            NETLIST="${REPO_DIR}/designs/${DESIGN}/hw/soc/cva6ara_rtl.f"
            WHAT="the vendored RTL"
            WRITER="vendored in designs/${DESIGN}/hw -- see its README"
        fi
        if [ "${HANDWRITTEN}" = 1 ]; then
            NETLIST="$(ls "${REPO_DIR}/designs/${DESIGN}"/hw/rtl/*.f 2>/dev/null | head -1)"
            WHAT="the hand-written RTL"
            WRITER="hand-written in designs/${DESIGN}/hw/rtl"
        fi
        # The one leg that also carries the structural clauses. IO-SIG-001's
        # port list and CON-RES-001's flip-flop count are claims about THIS
        # file, and no gate netlist can answer them (designs/fir/tests/conftest.py).
        SELECT="needs_sim or needs_rtl"
        ;;
    synth)
        NETLIST="${BUILD}/synth/${DESIGN_TOP}.mapped.v"
        # A design this repository does not emit RTL for is synthesised by ORFS's
        # slang front-end (`synth.sh` execs `pnr.sh --to synth`), so its gate
        # netlist is in ORFS's own results tree and there is no `.mapped.v`.
        { [ "${ORACLE}" = firmware ] || [ "${HANDWRITTEN}" = 1 ]; } && \
            NETLIST="${BUILD}/pnr/results/asap7/${DESIGN_TOP}/${VARIANT}/1_2_yosys.v"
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
# Asked of the GENERATOR path only. A firmware-oracle design has no pyCircuit
# source by definition — its RTL is vendored — and it has a netlist all the
# same, so this gate would refuse the very legs that can run.
if [ "${ORACLE}" != firmware ] && [ "${HANDWRITTEN}" = 0 ] && [ "${DESIGN_HAS_IMPL:-0}" != 1 ]; then
    printf '\033[33m  # %s\033[0m\n' "${WRITER}"
    printf '    \033[33m↳\033[0m %s\n' \
        "${DESIGN} has no ${DESIGN_HDL:-pyCircuit} implementation, so there is no ${AGAINST} artifact to check" \
        "scripts/ndf2rtl.py --design ${DESIGN}"
    verdict_exit MISSING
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
#
# WHAT COUNTS AS "the oracle itself" IS PER KIND, and getting it wrong is wrong
# in both directions: too wide and the verdict is busted by edits that cannot
# reach the leg, too narrow and a changed oracle keeps answering with the old
# verdict.
#
# Only when there IS a test root. An empty DESIGN_TESTS made this `find
# ${REPO_DIR}/`, which walked the whole repository -- 6 600 files, toolchains
# included -- so a firmware design's stamp was a function of every .py and .cpp
# in the tree and was busted by changes that cannot reach the leg. A firmware
# oracle's inputs are its programs, and rtlsim.sh is what stamps those.
#
# Two lists, because the stamp hashes them differently: `oracle_files` one
# line per file, `oracle_authority` collapsed to one line. `stamp_inputs` is
# both, plus the artifact, for the timestamp check below.
oracle_files() {
    case "${ORACLE}" in
        differential)
            # NOT the pytest tree, which for such a design is its unit and
            # integration suite and reaches no netlist. The inputs that decide
            # this leg are the harness it builds and the pinned architecture
            # authority it is judged against.
            find "${REPO_DIR}/designs/${DESIGN}/sim" -type f \
                 \( -name '*.sh' -o -name '*.py' -o -name '*.cpp' -o -name '*.hpp' \) | sort ;;
        *)
            [ -n "${DESIGN_TESTS}" ] && \
                find "${REPO_DIR}/${DESIGN_TESTS}" -type f -name '*.py' -o -type f -name '*.cpp' | sort
            # A hand-written design's suite also brings its testbench as
            # SystemVerilog and its programs as C, and its rtl leg's artifact is a
            # filelist whose bytes are names: the sources it names are what that
            # verdict is about.
            if [ "${HANDWRITTEN}" = 1 ]; then
                find "${REPO_DIR}/${DESIGN_TESTS}" -type f \( -name '*.sv' -o -name '*.v' \
                     -o -name '*.c' -o -name '*.h' -o -name '*.S' -o -name '*.ld' \) | sort
                [ "${AGAINST}" = rtl ] && \
                    find "$(dirname "${NETLIST}")" -type f \( -name '*.sv' -o -name '*.svh' \) | sort
            fi
            ;;
    esac
    return 0
}

oracle_authority() {
    # Collapsed to one line: the authority is hundreds of files and the stamp
    # is a hash either way, but a stamp input that is itself hundreds of lines
    # is slower to compute than the leg it guards is to describe.
    [ "${ORACLE}" = differential ] || return 0
    find "${REPO_DIR}/designs/${DESIGN}/isa" -type f -name '*.asl' | sort
}

stamp_inputs() {
    printf '%s\n' "${NETLIST}" "${EXTRA_V[@]}"
    oracle_files
    oracle_authority
}

stamp_now() {
    {
        printf '%s\n' "${DESIGN}" "${AGAINST}" "${VFLAGS}" "${SELECT}"
        sha256sum "${NETLIST}" "${EXTRA_V[@]}" 2>/dev/null
        oracle_files | xargs -r sha256sum 2>/dev/null
        [ "${ORACLE}" = differential ] && \
            oracle_authority | xargs -r sha256sum 2>/dev/null | sha256sum
    } | sha256sum | cut -d' ' -f1
}

# The first input written after the verdict was, or nothing. A matching hash
# says the bytes are the same; it does not say the file is the one the verdict
# was taken over. A rewrite of the artifact -- `rtl` regenerating fir6_top.v
# with the same contents -- is a new artifact as far as every timestamp in the
# flow is concerned, and the status board marks this leg out of sync against
# it. A leg that reused its verdict across that rewrite would be green and out
# of sync in the same row, so a newer input re-runs the leg instead.
newer_input() {
    [ -f "${OUT}/stamp" ] || return 0
    local f
    while IFS= read -r f; do
        [ -n "$f" ] && [ "$f" -nt "${OUT}/stamp" ] && { printf '%s\n' "$f"; return 0; }
    done < <(stamp_inputs)
    return 0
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
NEWER="$(newer_input)"
if [ "${FORCE}" = 0 ] && [ "${DRY}" = 0 ] && [ -f "${OUT}/stamp" ] \
   && [ "$(cat "${OUT}/stamp")" = "${STAMP}" ] && [ -z "${NEWER}" ] \
   && { [ "${prior}" = "pass" ] || [ "${prior}" = "disagrees" ]; }; then
    line="$(cut -f5 "${OUT}/verdict.tsv" 2>/dev/null | tail -1)"
    step "${AGAINST}   reusing the verdict for this exact artifact and oracle — ${line}"
    step "         ${OUT#"${REPO_DIR}/"}/${LEG_LOG} · --force re-runs it"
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
[ -n "${NEWER}" ] && [ "${FORCE}" = 0 ] && \
    step "${AGAINST}   re-running: ${NEWER#"${REPO_DIR}/"} was written after the verdict in ${OUT#"${REPO_DIR}/"}/stamp"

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
    # Collected as the leg will run, artifact named: a suite may parametrise on it.
    FIR6_VERILOG="${NETLIST}" FIR6_SIM_DIR="${OUT}" \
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

# The oracle, per KIND — because an oracle is per design and the kinds are what
# this file can know about one. Named for the kind and not for `fir`, which is
# the worked example of it and not the only design that can have one; a design
# whose kind is none says so as a MISSING stage rather than as a pass.
conform_golden() {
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

# The firmware oracle: the design's own self-checking programs, on this artifact.
#
# WHAT A PASS HERE MEANS, and it is narrower than the golden-model legs'. The
# programs check themselves — hello_world computes a kernel on Ara and compares
# it against a scalar reference IT computed — so a green leg says the netlist
# executed a real program to completion and the program was satisfied with what
# it computed. A defect the vector and scalar paths share would pass. That is
# the same claim the rtl leg makes for the RTL, which is exactly the point: three
# descriptions of one design, one oracle, and the only thing that varies is
# which description ran.
#
# So this leg writes NO `compared`/`matched` tally. Those columns count
# comparisons against an INDEPENDENT oracle (this script's header), and there is
# no independent oracle here — writing a number into them would make a
# self-check look like a differential test. What the run does establish goes in
# the design's own context fields instead.
conform_firmware() {
    local t0="${SECONDS}" rc=0
    local rtlsim="${REPO_DIR}/hdl/scripts/rtlsim.sh"

    # The other two kinds print and return; this one used to fall through and
    # start the multi-hour gate-level verilate it was asked only to describe.
    if [ "${DRY}" = 1 ]; then
        printf '\033[35m  $\033[0m %s\n' \
            "hdl/scripts/rtlsim.sh --design ${DESIGN} --leg ${AGAINST} --build" \
            "hdl/scripts/rtlsim.sh --design ${DESIGN} --leg ${AGAINST} --run"
        step "         ${NETLIST#"${REPO_DIR}/"}"
        return 0
    fi
    mkdir -p "${OUT}"

    step "${AGAINST}   building a model of ${WHAT}"
    if ! bash "${rtlsim}" --design "${DESIGN}" --leg "${AGAINST}" --build \
             > "${OUT}/build.log" 2>&1; then
        record blocked "$((SECONDS - t0))" "the model could not be built — see build.log"
        bad "${AGAINST}   the gate-level model could not be built"
        bad "         $(tail -3 "${OUT}/build.log" | tr '\n' ' ')"
        bad "         ${OUT#"${REPO_DIR}/"}/build.log"
        return 2
    fi

    bash "${rtlsim}" --design "${DESIGN}" --leg "${AGAINST}" --run \
        > "${OUT}/run.log" 2>&1 || rc=$?
    local secs=$((SECONDS - t0))

    # The programs' own verdicts, counted from their logs rather than from
    # rtlsim.sh's summary line, so this cannot disagree with the evidence it keeps.
    local logs passed total cycles=""
    shopt -s nullglob
    logs=("${RUN_DIR}"/*.run.log)
    total=${#logs[@]}
    passed=0
    for l in "${logs[@]}"; do
        grep -q 'exit code = 0' "$l" && passed=$((passed + 1))
    done
    for l in "${logs[@]}"; do
        cycles=$(grep -oE 'Executed cycles:[[:space:]]*[0-9a-f]+' "$l" | head -1 | grep -oE '[0-9a-f]+$')
        [ -n "${cycles}" ] && break
    done
    [ -n "${cycles}" ] && cycles=$((16#${cycles}))

    { printf 'programs\t%s\n' "${total}"
      printf 'passed\t%s\n'   "${passed}"
      [ -n "${cycles}" ] && printf 'cycles\t%s\n' "${cycles}"
      printf 'subject\t%s\n'  "${WHAT}"
    } > "${OUT}/stimulus.tsv"

    local headline="${passed}/${total} program(s) passed"
    [ -n "${cycles}" ] && headline="${headline}, ${cycles} cycles"

    if [ "${rc}" = 0 ] && [ "${total}" -gt 0 ] && [ "${passed}" = "${total}" ]; then
        record pass "${secs}" "${headline}"
        good "${AGAINST}   ${WHAT} runs ${DESIGN}'s firmware — ${headline}"
        good "         ${OUT#"${REPO_DIR}/"}/"
        return 0
    fi
    if [ "${total}" = 0 ]; then
        record blocked "${secs}" "the model ran no programs — see run.log"
        bad "${AGAINST}   no program produced a log — the model ran nothing"
        bad "         ${OUT#"${REPO_DIR}/"}/run.log"
        return 2
    fi
    record disagrees "${secs}" "${headline}"
    bad "${AGAINST}   ${WHAT} did NOT satisfy ${DESIGN}'s firmware — ${headline}"
    bad "         ${OUT#"${REPO_DIR}/"}/run.log and each program's own *.run.log"
    return 1
}

# The differential oracle: the design's own program-driven harness, pointed at
# this artifact, and the architecture authority it is judged against.
#
# WHAT A PASS HERE MEANS, and like the firmware leg it is narrower than the
# golden-model legs' — in a different direction, and the difference matters
# enough to be written down where a reader will meet it.
#
# The design's harness replays a program through the netlist and through a model
# of the same design, and compares the whole output interface every cycle. Both
# descend from one source, so this cannot catch a defect that is IN that source;
# what it is independent of is everything the netlist went through on the way
# here, which is precisely what `conform-synth` and `conform-pnr` are for. A
# divergence is a finding about MAPPING or PLACEMENT. Beside it the design joins
# the artifact's own event stream to an authority outside the flow, and that
# comparison is independent and narrow.
#
# So the tally this leg writes is the design's to get right, and a design whose
# wide comparison is not against an independently written model must say
# `oracle=co-generated` in `stimulus.tsv` — the field `scripts/flow_report.py`
# totals separately, so that a million co-generated cycles cannot read as a
# million checks of the design.
#
# Everything a gate-level run must not have two definitions of is resolved HERE
# and handed over: which netlist, which cell models, which artifact the stamp is
# a function of. The design's script decides only what it drives and what a pass
# means, which is the half of the question only it can answer.
conform_differential() {
    local t0="${SECONDS}" rc=0
    # The RTL leg of a differential design is not this script's. Its harness
    # already drives the emitted Verilog every run — that is what the manifest
    # says when it marks `conform-rtl` n/a and the design's own system stage
    # `run` — so pointing this at it would be a second address for one
    # comparison, which is the thing the whole file is arranged against.
    if [ "${AGAINST}" = rtl ]; then
        printf '\033[33m  # hdl/scripts/conform.sh --design %s --against rtl\033[0m\n' "${DESIGN}"
        printf '    \033[33m↳\033[0m %s\n' \
            "${DESIGN}'s RTL leg is its own system harness, not this script" \
            "see its design.yaml: conform-rtl is n/a and names the stage that does it"
        return "${VERDICT_MISSING}"
    fi

    local -a cellargs=()
    local v
    for v in "${EXTRA_V[@]}"; do cellargs+=(--cell-file "${v}"); done

    if [ "${DRY}" = 1 ]; then
        bash "${GATE_LEG}" --design "${DESIGN}" --against "${AGAINST}" \
            --netlist "${NETLIST}" "${cellargs[@]:+${cellargs[@]}}" \
            --out "${OUT}" --variant "${VARIANT}" --dry-run
        return 0
    fi

    mkdir -p "${OUT}"
    # This leg's tally, or none — the same rule the golden leg follows. A run
    # whose harness never got going must not inherit the last run's figures.
    rm -f "${OUT}/stimulus.tsv"
    step "${AGAINST}   designs/${DESIGN}/sim/verif/conform_gate.sh against ${WHAT}"
    step "         ${NETLIST#"${REPO_DIR}/"}"
    bash "${GATE_LEG}" --design "${DESIGN}" --against "${AGAINST}" \
        --netlist "${NETLIST}" "${cellargs[@]:+${cellargs[@]}}" \
        --out "${OUT}" --variant "${VARIANT}" \
        > "${OUT}/${LEG_LOG}" 2>&1 || rc=$?
    local secs=$((SECONDS - t0))

    # The headline is READ, not parsed out of the log: the design's script writes
    # one line saying what it found, because scraping a verdict out of coloured
    # output is how a report comes to disagree with the run it describes.
    local headline stim
    headline=$(head -1 "${OUT}/headline.txt" 2>/dev/null)
    stim="$(stimulus_line)"

    case "${rc}" in
        0)
            record pass "${secs}" "${headline:-conform_gate.sh exited 0}"
            good "${AGAINST}   ${WHAT} satisfies ${DESIGN}'s conformance harness — ${headline}"
            [ -n "${stim}" ] && good "         ${stim}"
            good "         ${OUT#"${REPO_DIR}/"}/"
            return 0 ;;
        1)
            record disagrees "${secs}" "${headline:-conform_gate.sh exited 1}"
            bad "${AGAINST}   ${WHAT} DISAGREES with ${DESIGN}'s oracle — ${headline}"
            [ -n "${stim}" ] && bad "         ${stim}"
            bad "         ${OUT#"${REPO_DIR}/"}/${LEG_LOG}"
            return 1 ;;
        *)
            # Same distinction the golden leg draws and for the same reason: a
            # harness that never ran has proved nothing, and calling that a
            # disproof of a netlist is the worst thing this script can do.
            record blocked "${secs}" "the harness could not run: ${headline:-see the log}"
            bad "${AGAINST}   the harness could not be built or run — ${headline:-see the log}"
            bad "         ${OUT#"${REPO_DIR}/"}/${LEG_LOG}"
            return 2 ;;
    esac
}

# The dispatch is on the ORACLE KIND and not on the design's name. A name list
# here would be a second address for a fact the manifest already carries, and
# the kind is derived from it above — so a design that grows an oracle is served
# the moment it has one, and a design with none says 42 without being named.
case "${ORACLE}" in
    golden)       conform_golden; exit $? ;;
    firmware)     conform_firmware; exit $? ;;
    differential) conform_differential; exit $? ;;
    *)
        printf '\033[33m  # hdl/scripts/conform.sh --design %s --against %s\033[0m\n' \
            "${DESIGN}" "${AGAINST}"
        printf '    \033[33m↳\033[0m %s\n' \
            "${DESIGN} has no oracle this script can point at an artifact" \
            "fir has one because CHR-SCOPE-002 defines conformance as equality with a golden model" \
            "a compute design's is a differential test against its architecture model, and it brings the harness that runs it"
        verdict_exit MISSING
        ;;
esac
}; exit
