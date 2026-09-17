#!/usr/bin/env bash
#
# The whole flow for one design, from its NDF specification to GDS.
#
#   scripts/flow.sh                      # every stage in order, gaps reported
#   scripts/flow.sh --design fir         # a sibling design (default: fir)
#   scripts/flow.sh --designs            # what --design accepts, and what each can run
#   scripts/flow.sh --list               # the stage map and what exists today
#   scripts/flow.sh --to sweep           # stop where the repository stops
#   scripts/flow.sh rtl backends         # only these stages
#   scripts/flow.sh --from verify-rtl    # resume from a stage
#   scripts/flow.sh --exclude pnr        # every stage BUT these
#   scripts/flow.sh --dry-run            # print the commands, run nothing
#   scripts/flow.sh --clock-ns 10        # measure at an EXPLORATORY clock
#   scripts/flow.sh --relax-clock        # relax the clock until it CLOSES
#   scripts/flow.sh --no-report           # skip the HTML status report
#
# ONE DESIGN PER RUN, AND ONE BUILD ROOT PER DESIGN. Every artifact path below
# is derived from designs/<name>/design.yaml (scripts/design.py) rather than
# written out, because the names under a build root are named for their STAGE and
# not for the design: ndf-lint.txt, synth/, lec/, backends/, flow-logs/. Two
# designs sharing one build root would overwrite each other's evidence and the
# reports would not say so. So each design owns designs/<name>/build/
# exclusively: every file a run generates lands under the design that produced
# it, beside the ndf/, rtl/ and tests/ it was produced from (TODO #60).
#
# A stage a design does not have is `n/a` with the reason its manifest gives —
# `fir` has no ISA to conform to, `cva6-ara` has no pyCircuit source because its
# implementation is the SoC workspace's vendored SystemVerilog. That is a third verdict,
# not a quiet skip and not a MISSING: MISSING means the repository owes this
# design that stage, and n/a means it does not.
#
# Every run writes an HTML report into the design's own reports/status/ --
# gitignored, because a run's own record is an artifact of the tree and not a
# change to it:
#
#   designs/<name>/reports/status/status_<design>_<sha>.html       clean tree
#   designs/<name>/reports/status/status_<design>_<sha>_dirty<id>.html  uncommitted changes
#   designs/<name>/reports/status/patches/<patchid>.patch          the exact diff measured
#
# <patchid> is `git patch-id --stable` over the whole working tree against HEAD
# (untracked files included, previous status artifacts excluded), so an
# unchanged set of edits keeps its id and a re-run overwrites its own report and
# patch instead of accumulating near-duplicates.
#
# --clock-ns MEASURES A CLOCK; it does not retarget the design. The clock a
# design is FOR lives in designs/<name>/pnr/constraint.sdc and is owned by an
# NDF clause (CON-TIME-001 for fir6_top), and moving it means moving the clause
# first and the file second. But "does it close at 10 ns?" is a question the
# whole flow should be able to answer without editing either, which is what
# hdl/scripts/pnr.sh --clock-ns already does one stage down: a period-swapped
# SDC, artifacts under results/asap7/<top>/clk<ps>ps/, and its numbers in
# pnr-clk<ps>ps.txt so `base` cannot be clobbered by an exploration.
#
# This flag carries that variant through the rest of the run, so the exploration
# gets a status report of its own rather than a manual reading of a TSV:
#
#   pnr       runs at the exploratory clock, into its own variant directory
#   signoff   signs off THAT GDS, into <build>/signoff/clk<ps>ps/
#   report    reads pnr-clk<ps>ps.txt, and is named status_<design>_clk<ps>ps_<sha>
#
# THREE THINGS IT DELIBERATELY DOES NOT DO. It does not touch the committed SDC
# or the manifest's clock-ns — the target is still the target, and every table
# in the report says which clock produced it. It does not move `synth`: that
# stage writes ONE synth/area.txt with no variant of its own, so re-targeting it
# here would overwrite the design's own synthesis numbers to measure something
# else, and its abc target is a pre-layout bound in any case. And it does not
# make a non-closing exploration green: pnr.sh gates every run on the six
# constraint axes ORFS measured, so `--clock-ns 8` that misses still records
# PARTIAL — a non-zero exit is that question's answer, not a broken script.
#
# --relax-clock ASKS A DIFFERENT QUESTION. --clock-ns says "measure it at this
# clock"; --relax-clock says "find a clock this design closes at, and give me a
# GDS". Attempt 1 is the design's own target. Every attempt after it starts from
# what the previous one MEASURED -- a run that missed 1 ns by -6.639 ns achieved
# 7.639 ns, so the next asks for that plus a 5 % margin instead of doubling
# blindly -- and the LAST attempt asks for 100 ns, a period nothing in this
# design can miss. That last one is deliberate: the deliverable of a relaxation
# run is a layout, and "closes, but only at a hundredth of its target" is a
# number a reader can act on where "did not converge in four attempts" is not.
#
# It never retargets the design and it cannot make a slow design green:
#
#   designs/<name>/pnr/constraint.sdc unchanged -- its own NDF clause owns it
#   base/                             still the target's own evidence, untouched
#   pnr closing at a relaxed clock    PARTIAL, never ok, and the GDS box is amber
#   signoff, conform-pnr              measure the variant that HAS a GDS
#
# `base` closing is the only green `pnr` there is. The attempt history is
# <build>/pnr/relax.tsv and the report quotes it.
#
# Provenance is measured TWICE — the tree is snapshotted before stage 1 and
# again after the last stage, because a run takes twenty minutes and the tree
# is editable the whole time. If the snapshots differ the run is renamed
# status_<design>_<sha>_moved_<start>_<end>, both patches are kept, and the
# report says its numbers belong to no single tree state (TODO #58). Each
# snapshot is a Git tree object as well as a patch, so the run also records
# WHICH paths moved between the two (`moved_paths` in meta.tsv) — a report that
# withdraws its own numbers has to name what did it, or its reader is left
# diffing two patch files to find out (TODO #98).
#
# One live run per design: every artifact path under a design's build root is
# fixed, so a second concurrent run would garble the first's evidence while
# both still write it. The build root holds a pid lock (.flow.pid) while a run
# is live; a lock left behind by a dead run is detected and taken over.
#
# Stopping a run: ^C, or TERM/HUP to this driver, stops the stage that is
# running WITH the driver — each stage runs in a process group of its own, the
# driver forwards the signal to the whole group and records the stage as
# KILLED in run.tsv. A second signal escalates to SIGKILL. Only `kill -9` of
# the driver itself still orphans the running stage: nothing forwards a KILL.
#
# A run also stops ITSELF when the host runs out of memory (TODO #100). `pnr`'s
# detailed route was measured climbing 6.3 -> 66.9 GiB in thirteen minutes on a
# 91 GiB machine; it was killed 86 minutes in and took three background shells
# belonging to another project on the same host with it. Those shells were not
# the memory hog and nothing chose them for their size: `systemd-oomd` watches
# memory PRESSURE on the whole user slice and kills within it, so a run that
# exhausts the host picks off its own neighbours. --mem-floor stops the run
# while there is still room to stop cleanly: a background watcher polls
# MemAvailable every 5 s and, below the floor, sends the driver the same TERM a
# human would, so the stage is recorded KILLED, run.tsv keeps the reason and the
# run ends on its own terms rather than being chosen by something else. Like any
# stopped run it writes no report: its measurement ended mid-stage.
# It fires EARLIER than pressure does, which is the whole point -- once oomd is
# choosing victims, a victim is what the run has already become. The floor is
# armed by default because this finding's lesson is that a guard only binds the
# side that agreed to it, and a default-off floor agrees to nothing. It is off
# under SLURM: /proc/meminfo there reports the compute node and not the job's
# own cgroup, so another job's memory would stop ours for it.
#
# This is a driver, not an implementation: each stage calls the script that
# already owns that step, in the directory that owns it. Stages the repository
# has not implemented are present as a commented-out call plus the reason they
# are missing, so this file doubles as the work list for reaching GDS. They are
# reported as MISSING and, unless --allow-missing, make the run exit non-zero:
# a flow that cannot reach its target must not exit 0. Each one names the item in
# TODO.md that owns it, so the gap list and the plan cannot drift apart.
#
# Stage map: `scripts/flow.sh --list`, which is `scripts/harness.py stages`.
# It used to be an ASCII table in this comment block, with a marker and an owner
# per stage, and `--list` awked it back out of this file's own source. It is
# `harness.yaml`'s `stages:` block now — the order, each stage's command, its
# fail policy and, for a stage nobody implemented, the MISSING body it reports —
# so the map, the array this file looped over and the list `scripts/design.py`
# kept are one declaration instead of three (TODO #91).
#
# Environment (hdl/scripts/local.env is sourced first if present; real
# environment variables win, and are exported to every sub-script):
#   PYTHON          interpreter with click + pyyaml   (default: python3)
#   PYCIRCUIT_ROOT  pyCircuit checkout               (default: toolchains/pycircuit)
#   PYCC            pycc binary                      (default: under PYCIRCUIT_ROOT)
#   MLIR_PREFIX     LLVM/MLIR 19.1.7 prefix          (pycc links libLLVM.so.19.1)
#   DESIGN          design under designs/            (default: fir)
#   GEN_DIR         gen-backends.sh output           (default: <build>/backends)

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${HERE}/.." && pwd)"
cd "${REPO_DIR}"

# The flow's own host configuration. The hdl/ scripts source this themselves;
# doing it here too is what lets the sim/ and python stages — which do not —
# see the same PYTHON, MLIR_PREFIX and pyCircuit as the RTL stages.
[ -f hdl/scripts/local.env ] && . hdl/scripts/local.env

PYTHON="${PYTHON:-python3}"
PYCIRCUIT_ROOT="${PYCIRCUIT_ROOT:-${REPO_DIR}/toolchains/pycircuit}"
PYCC="${PYCC:-${PYCIRCUIT_ROOT}/.pycircuit_out/toolchain/install/bin/pycc}"
DESIGN="${DESIGN:-fir}"
export PYTHON PYCIRCUIT_ROOT PYCC
[ -n "${MLIR_PREFIX:-}" ] && export MLIR_PREFIX

# STAGES, SOFT_FAIL and PARTIAL_STAGES all arrive from `harness.py stage-env`
# below, with FLOW_ prefixes. What the two policies MEAN is still this file's,
# and the next two comments are it; which stages have them is the manifest's.

# Stages whose failure is recorded but does not stop the run. A failing `spec` says
# the *specification* has lint errors; it says nothing about whether the generator
# still elaborates, both backends still agree, or the traces still replay. Halting
# there would throw away the whole board to report one thing, and the one thing is
# already reported -- FAIL in the summary, red in the figure, and a non-zero exit at
# the end. Everything else still halts: a failing `verify-sys` means the numbers
# after it are meaningless, which is the opposite case.
#
# `isa` is soft-fail for the same reason as `spec`: a commit stream that does not
# conform to the pinned ASL is a finding about the design, already reported as
# FAIL in the summary and the figure — it says nothing about whether the same
# netlist still synthesises, proves equivalent, or places. Halting there would
# discard the physical tail to repeat something verify_isa.py just printed.
#
# The list is `harness.yaml`'s `on-fail: soft`, read into FLOW_SOFT_FAIL.

# Stages that tell "could not finish" apart from "failed" by exit code, and whose
# exit 2 therefore becomes PARTIAL rather than FAIL. `lec` exits 1 when a module is
# UNPROVEN or ERRORED -- the mapped netlist may not implement the RTL, which is a
# finding -- and 2 when a module simply did not converge inside its budget. Those
# are different claims, hdl/scripts/lec.sh goes to some length to keep them apart,
# and collapsing both into FAIL is how an unanswered question turns into "the
# netlist is unproven": `fir`'s 2026-08-31 run recorded `lec FAIL` for a run whose
# own summary line said one module had not converged and none was disproven.
#
# A PARTIAL stage never stops the run, whatever SOFT_FAIL says about it: halting on
# something that is not a failure is the definition getting lost. The run still
# exits non-zero (3), because a question nobody answered is not a green run either.
# `isa` makes the same distinction with the same codes: verify_isa.sh exits 1
# when the commit stream does not conform — a finding — and 2 when it could not
# run at all (no simulator built, no trace). Recording the second as FAIL would
# be the conflation this block exists to prevent.
#
# `pnr` is the same defect one stage later (TODO #71). ORFS reaching `finish` means
# the design ROUTED; `make` exits 0 for a GDS with 1 691 setup violations exactly
# as for one with none, so this row once read `ok` for a top module whose own
# pnr.txt led with WNS -6.755 ns against a 1 ns target. pnr.sh now exits 2 when any of the
# six constraint axes ORFS measured -- setup, hold, DRC, slew, fanout, cap -- is
# violated with the GDS on disk. A design that routes and does not close produced
# part of its deliverable, which is what PARTIAL means; it is not a FAIL, because
# FAIL would stop the run to report one thing, and it is emphatically not `ok`.
# `signoff` joins them for the reason its own stage comment gives: three legs,
# one of which ASAP7 cannot answer at all, so "not signed off" is the normal
# honest outcome of a run that worked. Exit 1 -- the routed netlist disagreeing
# with the model -- stays a FAIL and stops the run.
# `spec` joins them for the reason its own stage comment gives: the NDF lint
# separates a finding about what the tree SAYS from one about what it has not
# said yet, and only the first is a failure. exit 2 is ndf-check.sh --strict
# reporting a tree with zero errors that still owes clauses.
#
# The list is `harness.yaml`'s `on-exit-2: partial`, read into FLOW_PARTIAL.

DRY_RUN=0
KEEP_GOING=0
ALLOW_MISSING=0
WRITE_REPORT=1
LIST_DESIGNS=0
# The host-memory floor, in GiB, and how often the watcher looks (TODO #100).
# 4 GiB is chosen to be a stopping budget and not a working one: it is what the
# driver needs to kill a stage, collect run.tsv and write the report, on a host
# whose remaining memory is already being fought over. 0 disarms.
MEM_FLOOR_GIB=4
MEM_FLOOR_POLL_S=5
MEM_FLOOR_PID=""
FROM=""
TO=""
EXCLUDE=()
# Empty means "the clock the design states". Anything else is an exploration and
# every stage below that consumes a clock says so — see the --clock-ns note above.
CLOCK_NS=""
PNR_VARIANT=base
# --relax-clock's search. Slack-guided rather than a ladder, because a pnr
# attempt on a large top module is three quarters of an hour and attempt 1
# already measured how far off it is. RELAX_FLOOR_NS is the last attempt's period and
# is meant to be absurd: it exists so the run ends with a GDS.
RELAX_CLOCK=0
RELAX_ATTEMPTS=4
RELAX_FLOOR_NS=100
RELAX_MARGIN=1.05
WANT=()

die()   { printf '\033[31m[flow] error:\033[0m %s\n' "$*" >&2; exit 1; }
head1() { printf '\n\033[1;36m[flow] ── %s ──\033[0m %s\n' "$1" "${2:-}"; }
step()  { printf '\033[36m[flow]\033[0m %s\n' "$*"; }
warn()  { printf '\033[33m[flow] warn:\033[0m %s\n' "$*" >&2; }

usage() {
    awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"
    cat <<'EOF'
Options:
      --design <name>   which design under designs/ (default: fir)
      --designs         list the designs and what each can run, then exit
      --list            print the stage map and exit
      --from <stage>    start here
      --to <stage>      stop here (inclusive)
      --exclude <stage> drop it from whatever else was selected; repeatable,
                        and takes a comma-separated list
      --dry-run         print each command instead of running it
  -k, --keep-going      do not stop at the first failing stage
      --allow-missing   exit 0 even though stages are unimplemented
      --clock-ns <ns>   measure at this EXPLORATORY clock, beside the target
      --relax-clock     if it does not close, retry slower until it does
      --no-report       do not write designs/<name>/reports/status/status_*.html
      --mem-floor <GiB> stop the run when the host's available memory falls
                        below this (default 4; 0 disarms). Off under SLURM
      --no-mem-floor    do not watch host memory at all
  -h, --help            this text
EOF
}

# ---------------------------------------------------------------- bookkeeping
declare -A STATUS SECS
run() {
    printf '\033[35m  $\033[0m %s\n' "$*"
    [ "${DRY_RUN}" = 1 ] && return 0
    "$@"
}

# A stage the repository does not have yet. Prints the call that belongs here
# and why it cannot be made, and never pretends to have verified anything.
missing() {
    local what="$1"; shift
    printf '\033[33m  # %s\033[0m\n' "$what"
    for reason in "$@"; do printf '    \033[33m↳\033[0m %s\n' "${reason}"; done
    return 42
}

# A missing host tool is not a repository defect: say which tool and why this
# stage needs it, instead of letting the sub-script fail with a traceback.
need() {
    command -v "$1" >/dev/null 2>&1 && return 0
    warn "$1 is not on PATH — $2"
    return 1
}

# ---------------------------------------------------------------- the stages
stage_deps() {
    [ -d "${PYCIRCUIT_ROOT}/compiler/frontend" ] || die \
        "pyCircuit frontend not found at ${PYCIRCUIT_ROOT}. Populate the pin with
       git submodule update --init toolchains/pycircuit
     or set PYCIRCUIT_ROOT to another checkout."
    step "pyCircuit    ${PYCIRCUIT_ROOT} @ $(git -C "${PYCIRCUIT_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
    if [ -x "${PYCC}" ]; then
        step "pycc         ${PYCC}"
    else
        warn "pycc not found at ${PYCC} — build it from this checkout:"
        warn "  bash ${PYCIRCUIT_ROOT}/flows/scripts/pyc build"
        return 1
    fi
    # ORFS carries the ASAP7 platform `pnr` and `signoff` run against, and it is
    # uninitialised in a fresh clone. A warning and not a die: every stage above
    # `synth` runs perfectly well without a PDK, and saying so here is cheaper
    # than a make failure seventeen stages down.
    case "$(git submodule status toolchains/openroad 2>/dev/null)" in
        -*|'') warn "toolchains/openroad is not initialised (pnr and signoff cannot run)" ;;
        *) step "orfs         toolchains/openroad @ $(git -C toolchains/openroad rev-parse --short HEAD 2>/dev/null || echo '?')" ;;
    esac
    step "python       $(${PYTHON} --version 2>&1)"
    step "design       ${DESIGN} — ${DESIGN_TITLE}"
    step "  ndf        ${DESIGN_NDF}"
    step "  rtl        ${DESIGN_RTL_ROOT:-— none declared}${DESIGN_TOP:+ → }${DESIGN_TOP}"
    step "  build      ${DESIGN_BUILD}"
    "${PYTHON}" scripts/design.py check "${DESIGN}" || return 1
}

# Does this design have a pyCircuit implementation of its NDF at all? Two of the
# three designs under designs/ do not, and before this stage existed that fact
# surfaced as a file-not-found from inside gen-rtl.sh, carrying whichever design's
# top module was hard-coded there. Asking it here, by name, is what makes the gap
# countable (TODO #60).
stage_impl() {
    if [ "${DESIGN_HAS_IMPL}" != 1 ]; then
        missing "${DESIGN_ENTRY:-designs/${DESIGN}/rtl/<top>.py}" \
            "the NDF specifies ${DESIGN} completely; no pyCircuit source implements it" \
            "write it, or have it written:  scripts/ndf2rtl.py --design ${DESIGN}" \
            "planned as TODO.md #62/#63"
        return 42
    fi
    local n loc
    n=$(find "${REPO_DIR}/${DESIGN_RTL_ROOT}" -name '*.py' | wc -l)
    loc=$(find "${REPO_DIR}/${DESIGN_RTL_ROOT}" -name '*.py' -exec cat {} + | wc -l)
    step "source      ${DESIGN_RTL_ROOT}/ — ${n} file(s), ${loc} lines"
    step "top         ${DESIGN_ENTRY} → ${DESIGN_TOP}"
}

# Every stage below `impl` needs an implementation to act on. Without this they
# each fail with their own file-not-found four scripts deep, and FAIL is the
# wrong word for it: a design nobody has implemented is a gap the repository owes,
# which is MISSING. The distinction is the same one `n/a` draws at the other end.
needs_impl() {
    [ "${DESIGN_HAS_IMPL}" = 1 ] && return 0
    missing "$1" \
        "${DESIGN} has no pyCircuit implementation — see the impl stage above" \
        "scripts/ndf2rtl.py --design ${DESIGN}"
    return 42
}

# ---------------------------------------------------------------- dispatch

# One stage, out of `harness.yaml`. Four stages have `body: shell` there because
# their logic is real and lives in this file; every other stage in the flow IS
# its declaration, and this is the whole of what running one means (TODO #91).
#
# Every FLOW_* value arrives with its `${...}` intact and is expanded HERE, by
# eval, for two reasons that are not style: `${PNR_VARIANT}` is rewritten
# mid-run by the relax-clock search, and the command's words were quoted one per
# argument by the emitter, so `unit`'s `-m "not needs_sim and not needs_rtl"`
# reaches pytest as one argument rather than as five.
run_stage() {
    local s="$1" var="${1//-/_}" v cmd gap miss requires needs line rc
    case " ${FLOW_BODY_SHELL} " in
        *" ${s} "*) "stage_${var}"; return $? ;;
    esac

    v="FLOW_CMD_${var}";      cmd="${!v:-}"
    v="FLOW_GAP_${var}";      gap="${!v:-}"
    v="FLOW_MISSING_${var}";  miss="${!v:-}"
    v="FLOW_REQUIRES_${var}"; requires="${!v:-}"
    v="FLOW_NEEDS_${var}";    needs="${!v:-}"
    v="FLOW_IMPL_${var}";     local impl="${!v:-}"

    # A stage this repository does not implement. Its manifest headline and its
    # reasons, and exit 42 — never a call into a path no script here writes,
    # which is the difference between a gap and a file-not-found.
    if [ -z "${cmd}" ]; then
        [ -n "${miss}" ] || die "stage ${s}: harness.yaml gives it no command and no missing body"
        eval "missing ${miss}"
        return 42
    fi

    # Every stage below `impl` needs an implementation to act on, and a design
    # nobody has implemented is a gap the repository owes rather than a failure.
    [ -n "${impl}" ] && { eval "needs_impl ${gap}" || return 42; }

    # A tool the stage cannot run without. A warning and rc 1, never a skip: a
    # verification stage that skips reports green over a hole.
    if [ -n "${needs}" ]; then
        while IFS= read -r line; do
            [ -z "${line}" ] && continue
            eval "need ${line}" || return 1
        done <<< "${needs}"
    fi

    # An input the design declares and has not written. MISSING with the
    # manifest's own reasons, for `needs_impl`'s reason.
    if [ -n "${requires}" ]; then
        eval "local want=${requires}"
        [ -e "${want}" ] || { eval "missing ${miss}"; return 42; }
    fi

    # The commands, in order, each one only if the one before it succeeded —
    # which is what a second `owner:` line means.
    while IFS= read -r line; do
        [ -z "${line}" ] && continue
        eval "run ${line}" || return $?
    done <<< "${cmd}"
    return 0
}

# ---- the relaxation search (--relax-clock) ---------------------------------
# The loop is HERE rather than in pnr.sh on that script's own advice: its gate
# comment says a sweep that walks several clocks should read the exit code
# rather than run under `set -e`, because 2 -- ROUTED but did not CLOSE -- is
# the interesting result and not an accident. So pnr.sh stays a one-clock
# primitive and this walks it. See the --relax-clock note in the header for
# what the search does and does not claim.
#
# The record is <build>/pnr/relax.tsv, and it is a FILE for a reason that is not
# only the report: every stage runs in a subshell, so a variable this function
# sets cannot reach the driver that has to point `signoff` at the right variant.
# One `winner` row carries that decision, in the `attempt` column so neither
# side can mistake it for an attempt.
pnr_relax() {
    local tsv="${OUT_DIR}/pnr/relax.tsv"
    mkdir -p "${OUT_DIR}/pnr"
    {
        printf '# hdl/scripts/pnr.sh attempts — scripts/flow.sh --relax-clock.\n'
        printf '# The last row is `winner`: the variant whose GDS this run stands behind.\n'
        printf '# attempt\tperiod_ps\tvariant\trc\tsetup_slack_ns\tverdict\n'
    } > "${tsv}"

    [ -n "${CLOCK_TARGET_PS}" ] || { warn "--relax-clock has no target to start from: no \`set clk_period\` in ${DESIGN_SDC}"; return 1; }

    local n=1 period_ps="${CLOCK_TARGET_PS}" winner="" winner_ps="" rc slack verdict next_ps
    while [ "${n}" -le "${RELAX_ATTEMPTS}" ]; do
        local variant=base txt="${OUT_DIR}/pnr/pnr.txt"
        local -a args=(--design "${DESIGN}")
        if [ "${n}" -gt 1 ]; then
            variant="clk${period_ps}ps"
            txt="${OUT_DIR}/pnr/pnr-${variant}.txt"
            args+=(--clock-ns "$(awk -v ps="${period_ps}" 'BEGIN{printf "%.3f", ps/1000}')")
        fi
        step "relax    attempt ${n} of ${RELAX_ATTEMPTS} — ${period_ps} ps (variant ${variant})"

        # `|| rc=$?`, not a bare call: this function runs under `set -e` and a
        # non-zero pnr.sh is the input to the search, not the end of it.
        rc=0
        run bash hdl/scripts/pnr.sh "${args[@]}" || rc=$?

        slack="$(sed -nE 's/^setup_slack_ns\t(-?[0-9.]+).*/\1/p' "${txt}" 2>/dev/null | head -1)"
        case "${rc}" in
            0) verdict=closed ;;
            2) verdict=not-closed ;;
            *) verdict=error ;;
        esac
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
            "${n}" "${period_ps}" "${variant}" "${rc}" "${slack:-}" "${verdict}" >> "${tsv}"

        # A make failure is not an unmet constraint. There are no numbers to
        # judge and no slower clock that would fix it, so its own code is the
        # finding -- exactly the split pnr.sh keeps between exit 1 and exit 2.
        case "${rc}" in
            0) winner="${variant}"; winner_ps="${period_ps}"; break ;;
            2) ;;
            *) printf 'winner\t%s\t%s\t%s\t\terror\n' "${period_ps}" "${variant}" "${rc}" >> "${tsv}"
               warn "attempt ${n} did not produce a judgeable run (pnr.sh exit ${rc}) — the search stops here"
               return "${rc}" ;;
        esac

        n=$((n + 1))
        if [ "${n}" -ge "${RELAX_ATTEMPTS}" ]; then
            # The last attempt abandons the search — see the header. A period
            # nothing can miss is what makes the deliverable a GDS.
            period_ps=$(awk -v ns="${RELAX_FLOOR_NS}" 'BEGIN{printf "%d", ns*1000}')
        else
            # What the run just MEASURED, plus a margin: period minus a negative
            # slack is the period this attempt would have met. The guard is for
            # the case where setup is fine and some OTHER axis is unmet, where
            # that arithmetic would ask for a FASTER clock.
            next_ps=$(awk -v p="${period_ps}" -v sl="${slack:-}" -v m="${RELAX_MARGIN}" \
                'BEGIN{ n = (sl == "" ? p*1.5 : (p - sl*1000) * m); if (n <= p) n = p*1.5; printf "%d", n }')
            period_ps="${next_ps}"
        fi
    done

    if [ "${winner}" = base ]; then
        step "relax    closed at the design's own ${winner_ps} ps target — nothing was relaxed"
        printf 'winner\t%s\tbase\t0\t\tat-target\n' "${winner_ps}" >> "${tsv}"
        return 0
    fi
    if [ -n "${winner}" ]; then
        warn "${DESIGN_TOP} does NOT meet its ${CLOCK_TARGET_PS} ps target — it closes at ${winner_ps} ps"
        warn "  the layout this run stands behind is variant ${winner};"
        warn "  signoff and conform-pnr measure IT, and base keeps the target's own evidence."
        warn "  ${DESIGN_SDC} is unchanged: moving the target means moving its NDF clause first."
        printf 'winner\t%s\t%s\t0\t\trelaxed\n' "${winner_ps}" "${winner}" >> "${tsv}"
        return 2
    fi

    # Nothing closed, RELAX_FLOOR_NS included. The last attempt still ROUTED, so
    # there is a GDS and it is the one to carry forward; what there is not is any
    # clock in this search that this design met.
    local last_variant="" last_ps=""
    IFS=$'\t' read -r _ last_ps last_variant _ _ _ \
        < <(grep -vE '^#|^winner' "${tsv}" | tail -1) || true
    warn "${DESIGN_TOP} closed at NONE of the ${RELAX_ATTEMPTS} clocks tried, ${RELAX_FLOOR_NS} ns included"
    warn "  that is a finding about the design, not a failed search — relax.tsv lists every attempt"
    printf 'winner\t%s\t%s\t2\t\tnone\n' "${last_ps}" "${last_variant}" >> "${tsv}"
    return 2
}

# The winner travels back through the file, because stage_pnr ran in a subshell
# and its variables are gone. Called from the stage loop the moment `pnr` ends,
# so `conform-pnr` and `signoff` measure the variant that HAS a layout —
# otherwise they would look in base/, where an unclosed run's artifacts are.
# meta.tsv is append-and-last-wins, so the corrected rows reach the report the
# same way every other provenance row does.
adopt_relax_variant() {
    local tsv="${OUT_DIR}/pnr/relax.tsv" w_ps="" w_variant="" w_verdict=""
    [ -f "${tsv}" ] || return 0
    IFS=$'\t' read -r _ w_ps w_variant _ _ w_verdict < <(grep -E '^winner' "${tsv}" | head -1)
    [ -n "${w_variant}" ] || return 0
    PNR_VARIANT="${w_variant}"
    meta pnr_variant   "${PNR_VARIANT}"
    meta relax_verdict "${w_verdict}"
    meta relax_file    "${DESIGN_BUILD}/pnr/relax.tsv"
    if [ "${w_variant}" != base ]; then
        CLOCK_PS="${w_ps}"
        CLOCK_NS="$(awk -v ps="${w_ps}" 'BEGIN{printf "%g", ps/1000}')"
        meta clock_ns "${CLOCK_NS}"
        meta clock_ps "${CLOCK_PS}"
        step "relax    ${PNR_VARIANT} carries this run's GDS — signoff and conform-pnr follow it"
    fi
}

stage_pnr() {
    # The driver exists now (TODO #26, `fir` first). It still reports MISSING for
    # a design that has no ORFS config, because the gap is per design and the
    # list below says which files it is.
    if [ -f hdl/scripts/pnr.sh ] && [ -f "${DESIGN_DIR}/pnr/config.mk" ] \
       && [ -f "${DESIGN_DIR}/pnr/constraint.sdc" ]; then
        needs_impl "hdl/scripts/pnr.sh --design ${DESIGN}" || return 42
        need make "ORFS is a Makefile flow" || return 1
        # --clock-ns is passed through, not re-derived: pnr.sh owns the SDC swap
        # and the variant name, and this driver only has to agree with it about
        # which directory the run lands in (see the --clock-ns note at the top).
        [ "${RELAX_CLOCK}" = 1 ] && { pnr_relax; return $?; }
        local -a pnr_args=(--design "${DESIGN}")
        [ -n "${CLOCK_NS}" ] && pnr_args+=(--clock-ns "${CLOCK_NS}")
        run bash hdl/scripts/pnr.sh "${pnr_args[@]}"
        return $?
    fi

    local top="${DESIGN_TOP:-<top>}"
    local dir="${DESIGN_DIR}/pnr"
    local -a why=() have=()

    [ -f hdl/scripts/pnr.sh ] \
        && have+=("hdl/scripts/pnr.sh") \
        || why+=("hdl/scripts/pnr.sh does not exist — no design has a P&R driver yet (TODO #26)")
    [ -f "${dir}/config.mk" ] \
        && have+=("${dir}/config.mk") \
        || why+=("${dir}/config.mk — ORFS needs PLATFORM, DESIGN_NAME, VERILOG_FILES, SDC_FILE and a floorplan (CORE_UTILIZATION, or DIE_AREA/CORE_AREA)")
    if [ -f "${dir}/constraint.sdc" ]; then
        have+=("${dir}/constraint.sdc")
    elif [ -n "${DESIGN_CLOCK_NS:-}" ]; then
        why+=("${dir}/constraint.sdc — synthesis fell back to the manifest's ${DESIGN_CLOCK_NS} ns clock, which P&R will not do")
    else
        why+=("${dir}/constraint.sdc, and designs/${DESIGN}/design.yaml names no clock-ns — nothing states a target at all")
    fi

    # ORFS runs its OWN yosys, from the emitted RTL: the design's pnr/config.mk
    # sets VERILOG_FILES to <build>/<top>.v, not to synth.sh's mapped netlist
    # (hdl/scripts/pnr.sh's header says why the measurement and implementation paths
    # stay separate). So `synth` is NOT a prerequisite for `pnr`, and this used to
    # claim it was -- naming the mapped netlist here sent a reader to run a stage
    # P&R does not read, and withheld the one file it does.
    # `${top}`, not `${DESIGN_TOP}`: a design with no top module in its manifest
    # would otherwise be told about "<build>/.v", a path nothing can own.
    [ -f "${OUT_DIR}/${top}.v" ] \
        && have+=("${DESIGN_BUILD}/${top}.v — the RTL ORFS synthesises and places") \
        || why+=("${DESIGN_BUILD}/${top}.v — run the rtl stage first")
    [ -d "${REPO_DIR}/toolchains/openroad/flow/platforms/asap7" ] \
        && have+=("ORFS + ASAP7, vendored and verified on ORFS's own gcd reference") \
        || why+=("toolchains/openroad is not initialised")

    # `|| true`: missing() returns 42 and this stage runs under `set -e`, so
    # without it the subshell exits before the list of what IS ready is printed —
    # which is half the answer to "what stops P&R for this design".
    missing "hdl/scripts/pnr.sh --design ${DESIGN}   # → ${DESIGN_BUILD}/pnr/6_final.gds" "${why[@]}" || true
    for h in "${have[@]:-}"; do
        [ -n "${h}" ] && printf '    \033[32m✓\033[0m %s\n' "${h}"
    done
    printf '    \033[33m↳\033[0m no GDS has ever been produced for %s (report F25) — planned as TODO.md #26\n' "${DESIGN}"
    return 42
}

# Three checks over the GDS `pnr` produced (TODO #28): KLayout DRC with ASAP7's
# own deck, LVS, and the ROUTED netlist simulated against this design's own
# oracle. The last of those is the only check in the repository that compares the
# design AFTER placement to something other than another description of itself --
# everything upstream of it, lec included, relates two pre-layout descriptions.
#
# Soft-fail (PARTIAL) rather than halting, on the same grounds as `pnr`: the
# three legs are independent, one of them is permanently unavailable on ASAP7
# (no LVS deck ships with the platform), and a design cannot be signed off with
# two of three answers -- which is a fact worth recording, not a reason to
# discard `area`, `cycle` and `model`. signoff.sh reserves exit 1 for the one
# outcome that does void everything after it: a routed netlist that computes
# something other than what the model says.
#
# It reports MISSING for a design that has never been routed, because the gap is
# per design and the missing thing is a GDS, not this script.
stage_signoff() {
    # The GDS this run is about, which under --clock-ns is the exploration's and
    # not the target's. Signing off `base` while `pnr` routed clk10000ps would put
    # two different layouts in one report and label them one design.
    local gds="${OUT_DIR}/pnr/results/asap7/${DESIGN_TOP:-x}/${PNR_VARIANT}/6_final.gds"
    local call="hdl/scripts/signoff.sh --design ${DESIGN}"
    [ "${PNR_VARIANT}" = base ] || call="${call} --variant ${PNR_VARIANT}"
    if [ -f hdl/scripts/signoff.sh ] && [ -f "${gds}" ]; then
        needs_impl "${call}" || return 42
        need make "the DRC leg runs through ORFS's own make target" || return 1
        run bash hdl/scripts/signoff.sh --design "${DESIGN}" --variant "${PNR_VARIANT}"
        return $?
    fi
    missing "${call}" \
        "${DESIGN_BUILD}/pnr/results/asap7/${DESIGN_TOP:-<top>}/${PNR_VARIANT}/6_final.gds does not exist — there is no layout to sign off" \
        "run the pnr stage first; DRC, LVS and gate-level simulation are all checks ON a GDS" \
        "planned as TODO.md #28"
}

# ---------------------------------------------------------------- arguments
FLOW_ARGS="$*"
while [ $# -gt 0 ]; do
    case "$1" in
        --design)        DESIGN=${2:?--design needs a name}; shift 2 ;;
        --designs)       LIST_DESIGNS=1; shift ;;
        --list)          "${PYTHON}" "${REPO_DIR}/scripts/harness.py" stages; exit $? ;;
        --from)          FROM=${2:?}; shift 2 ;;
        --to)            TO=${2:?};   shift 2 ;;
        --exclude)       IFS=, read -ra ex <<< "${2:?--exclude needs a stage name}"
                         EXCLUDE+=("${ex[@]}"); shift 2 ;;
        --clock-ns)      CLOCK_NS=${2:?--clock-ns needs a period in nanoseconds}; shift 2 ;;
        --relax-clock)   RELAX_CLOCK=1; shift ;;
        --dry-run)       DRY_RUN=1;   shift ;;
        -k|--keep-going) KEEP_GOING=1; shift ;;
        --allow-missing) ALLOW_MISSING=1; shift ;;
        --no-report)     WRITE_REPORT=0; shift ;;
        --mem-floor)     MEM_FLOOR_GIB=${2:?--mem-floor needs a size in GiB}; shift 2 ;;
        --no-mem-floor)  MEM_FLOOR_GIB=0; shift ;;
        -h|--help)       usage; exit 0 ;;
        -*)              usage >&2; die "unknown option: $1" ;;
        *)               WANT+=("$1"); shift ;;
    esac
done

if [ "${LIST_DESIGNS}" = 1 ]; then
    "${PYTHON}" "${REPO_DIR}/scripts/design.py" list
    exit $?
fi

# ---------------------------------------------------------------- the design
# One call, one eval: designs/<name>/design.yaml owns the top module, the Python
# source root, the build root, the test root and the per-stage applicability, so
# nothing below writes any one design's path out by hand.
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}" 2>&1)" || {
    printf '%s\n' "${DESIGN_ENV}" >&2
    die "no design manifest for '${DESIGN}' — scripts/flow.sh --designs"
}
eval "${DESIGN_ENV}"

# And one more, for the shape of the flow itself: harness.yaml's `stages:` and
# `artifacts:` blocks as FLOW_* assignments — the stage order, the command each
# stage runs, its fail policy, the MISSING body of a stage nobody implemented,
# and what the run collector keeps. The values hold `${...}` deliberately and are
# expanded where they are USED: ${PNR_VARIANT} is rewritten mid-run by the
# relax-clock search, and a value expanded here would be the one that was true
# when the run started (TODO #91).
STAGE_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/harness.py" stage-env "${DESIGN}" 2>&1)" || {
    printf '%s\n' "${STAGE_ENV}" >&2
    die "harness.yaml does not describe the flow — scripts/harness.py check"
}
eval "${STAGE_ENV}"
STAGES=(${FLOW_STAGES})
SOFT_FAIL=(${FLOW_SOFT_FAIL})
PARTIAL_STAGES=(${FLOW_PARTIAL})
# A manifest that says a stage's logic lives here, over a function that does not,
# used to reach `fn="stage_${s//-/_}"` and land as "command not found" — a FAIL
# for a stage that was never run. Asked once, at the top, by name.
for s in ${FLOW_BODY_SHELL}; do
    declare -F "stage_${s//-/_}" >/dev/null \
        || die "harness.yaml gives ${s} a shell body and stage_${s//-/_}() is not in this file"
done

OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"
GEN_DIR="${GEN_DIR:-${OUT_DIR}/backends}"
# Where this run's own record goes: under the design that produced it, beside
# the build root whose artifacts it describes. Repo-relative, because both
# collect_run and flow_report.py write into it and a report that names an
# absolute path is a report only this host can read.
REPORTS_DIR="${REPORTS_DIR:-${DESIGN_DIR}/reports/status}"
mkdir -p "${OUT_DIR}"
export DESIGN OUT_DIR GEN_DIR
# scripts/ndf-check.sh writes here; without this it would write one design's copy
# whichever design was measured, which is exactly the mixing --design exists to stop.
export NDF_LINT_REPORT="${OUT_DIR}/ndf-lint.txt"

# ------------------------------------------------- the clock this run measures
# The variant is DERIVED HERE and passed down, rather than each stage forming its
# own opinion: `pnr` writes into it, `signoff` reads out of it, the report renders
# it and the run is named after it, and four independent derivations of one
# directory name is four chances to publish a report about a different run than
# the one on disk. The rule is hdl/scripts/pnr.sh's and has to stay in step with
# it — same rounding, same tag — which is why the awk below is its awk verbatim.
#
# Note the rule tags whenever the flag is GIVEN, even at the design's own period:
# `--clock-ns 2` on a design whose target IS 2 ns is clk2000ps and not base. That is pnr.sh's
# behaviour, and matching it matters more than being clever, because a flow.sh
# that predicted `base` while pnr.sh wrote `clk1000ps` would render the previous
# run's numbers under this run's name.
CLOCK_PS=""
VARIANT_TAG=""
# harness.yaml's `constraints` role declares where a design's SDC lives, and
# FLOW_SDC is that role resolved for this design. The fallback is the same path
# the role derives, for a run whose manifest has no constraints role at all.
DESIGN_SDC="${FLOW_SDC:-${DESIGN_DIR}/pnr/constraint.sdc}"
CLOCK_TARGET_PS=""
[ -n "${DESIGN_TOP:-}" ] && [ -f "${DESIGN_SDC}" ] && CLOCK_TARGET_PS="$(
    sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${DESIGN_SDC}" | head -1)"
if [ -n "${CLOCK_NS}" ]; then
    case "${CLOCK_NS}" in
        ''|*[!0-9.]*|*.*.*) die "--clock-ns wants a number of nanoseconds, got '${CLOCK_NS}'" ;;
    esac
    CLOCK_PS=$(awk -v ns="${CLOCK_NS}" 'BEGIN{printf "%d", ns*1000}')
    [ "${CLOCK_PS}" -gt 0 ] || die "--clock-ns ${CLOCK_NS} rounds to ${CLOCK_PS} ps — pick a period ORFS can use"
    # Fail here, not seventy minutes into a route. pnr.sh refuses a swap it cannot
    # make, and the whole point of this flag is that the run it starts is worth
    # waiting for -- so the same refusal belongs before stage 1 rather than at
    # stage 16, where it would have cost every stage before it.
    [ -f "${DESIGN_SDC}" ] || die "--clock-ns has nothing to swap: ${DESIGN_SDC} does not exist.
       The period is swapped INTO this design's committed SDC, so a design
       without one has no constraints to explore from (see the pnr stage)."
    [ -n "${CLOCK_TARGET_PS}" ] || die "--clock-ns has nothing to swap: no \`set clk_period\` in ${DESIGN_SDC}"
    PNR_VARIANT="clk${CLOCK_PS}ps"
    VARIANT_TAG="_${PNR_VARIANT}"
    # Two flags, two questions, and no sensible reading of both at once:
    # --clock-ns fixes the clock, --relax-clock searches for one. Refusing here
    # costs nothing; guessing which the caller meant would cost a route.
    [ "${RELAX_CLOCK}" = 1 ] && die "--clock-ns and --relax-clock ask different questions:
       --clock-ns ${CLOCK_NS} measures AT ${CLOCK_NS} ns and reports whether it closed there;
       --relax-clock starts from ${DESIGN_SDC}'s own target and searches for a clock
       that closes. Pick one."
fi

# ---------------------------------------------------------------- stop safety
# Killing the driver used to orphan its work: a pkill of flow.sh matched this
# script and not the sweep it was running, which ran on for another fourteen
# minutes and, beside a fresh run, produced a false regression (TODO #58).
# Each stage now runs in a process group of its own; a trapped INT/TERM/HUP is
# forwarded to that whole group and the stage is recorded as KILLED. A second
# signal escalates to SIGKILL, for a stage that ignores the polite one.
STAGE_PGID=""
STOPPED=""
on_stop() {
    if [ -n "${STOPPED}" ]; then
        [ -n "${STAGE_PGID}" ] && kill -KILL -- "-${STAGE_PGID}" 2>/dev/null
        return 0
    fi
    STOPPED="$1"
    [ -n "${STAGE_PGID}" ] && kill -TERM -- "-${STAGE_PGID}" 2>/dev/null
    return 0
}
trap 'on_stop INT'  INT
trap 'on_stop TERM' TERM
trap 'on_stop HUP'  HUP

# ------------------------------------------------------------ the memory floor
# The other half of stopping a run: the host runs out of memory and something
# else decides who dies (TODO #100). See the --mem-floor note in the header for
# the measurement that prompted this and why the floor is armed by default.
#
# The watcher does NOT kill the stage itself. It signals the DRIVER, exactly as
# a human's `kill` would, and everything after that is the path above: on_stop
# forwards TERM to the stage's process group, the stage is recorded KILLED in
# run.tsv, the sequence stops and the lock is released. A second kill path would
# have to re-derive all of that and would be the one that rots, because nothing
# routine exercises it.
#
# Why a file and not a variable: the watcher is a background subshell, so what
# it learns cannot reach the driver by assignment. The reason file is also what
# separates "the host ran out" from "somebody pressed ^C" in the report — both
# arrive as STOPPED=TERM and they are not the same finding.
mem_avail_kib() { awk '/^MemAvailable:/ { print $2; exit }' /proc/meminfo 2>/dev/null; }

mem_floor_gib_fmt() { awk -v k="$1" 'BEGIN { printf "%.1f", k / 1048576 }'; }

# Off, and SAYING SO, beats a floor that silently never fires. Each refusal
# names itself so `meta mem_floor` can carry the reason into the report.
mem_floor_why_off() {
    case "${MEM_FLOOR_GIB}" in
        0|0.0|0.00) printf 'off (--mem-floor 0)'; return 0 ;;
    esac
    [ -n "${SLURM_JOB_ID:-}" ] && {
        printf 'off (SLURM_JOB_ID=%s — /proc/meminfo reports the node, not this job)' \
            "${SLURM_JOB_ID}"; return 0; }
    [ -n "$(mem_avail_kib)" ] || { printf 'off (no MemAvailable in /proc/meminfo)'; return 0; }
    return 1
}

mem_floor_arm() {
    local why floor_kib
    if why="$(mem_floor_why_off)"; then
        meta mem_floor "${why}"
        step "mem-floor: ${why}"
        return 0
    fi
    floor_kib="$(awk -v g="${MEM_FLOOR_GIB}" 'BEGIN { printf "%d", g * 1048576 }')"
    [ "${floor_kib}" -gt 0 ] 2>/dev/null \
        || die "--mem-floor was given '${MEM_FLOOR_GIB}', which is not a size in GiB"
    meta mem_floor "${MEM_FLOOR_GIB} GiB"
    step "mem-floor: armed at ${MEM_FLOOR_GIB} GiB (host has $(mem_floor_gib_fmt "$(mem_avail_kib)") GiB now)"
    # $$ inside a subshell is the DRIVER's pid, not the subshell's — which is
    # the pid this wants. The watcher outlives no run: cleanup kills it, and it
    # also stops itself the moment the reason file exists, so a driver that is
    # already shutting down is not signalled twice.
    (
        trap '' INT HUP
        while :; do
            sleep "${MEM_FLOOR_POLL_S}"
            [ -e "${RUN_DIR}/.mem-floor" ] && exit 0
            avail="$(mem_avail_kib)"
            [ -n "${avail}" ] || continue
            [ "${avail}" -ge "${floor_kib}" ] && continue
            printf '%s\t%s\n' "$(mem_floor_gib_fmt "${avail}")" "${MEM_FLOOR_GIB}" \
                > "${RUN_DIR}/.mem-floor"
            kill -TERM "$$" 2>/dev/null
            exit 0
        done
    ) &
    MEM_FLOOR_PID=$!
    return 0
}

mem_floor_disarm() {
    [ -n "${MEM_FLOOR_PID:-}" ] || return 0
    kill -TERM "${MEM_FLOOR_PID}" 2>/dev/null
    MEM_FLOOR_PID=""
    return 0
}

# "" when the run was stopped by anything else, so the caller can tell the two
# apart without knowing how the watcher records itself.
mem_floor_fired() {
    [ -e "${RUN_DIR}/.mem-floor" ] || return 1
    cut -f1 "${RUN_DIR}/.mem-floor" 2>/dev/null
    return 0
}

cleanup() {
    mem_floor_disarm
    [ -n "${STAGE_PGID:-}" ] && kill -TERM -- "-${STAGE_PGID}" 2>/dev/null
    [ -n "${WT_PATCH:-}" ] && rm -f "${WT_PATCH}"
    [ "${OWN_LOCK:-0}" = 1 ] && rm -f "${LOCK}"
    return 0
}
trap cleanup EXIT

# One live run per design (TODO #58). Everything under ${OUT_DIR} sits at a
# fixed path — backends/, synth/, flow-logs/<name>/run.tsv — so a second
# concurrent run of the same design overwrites the first's evidence while both
# are still writing it: two concurrent sweeps once reported PASS 22 and PASS 20
# from the same tree. The lock is a pid, so one left behind by a dead run
# (reboot, kill -9) identifies itself and is taken over without ceremony.
LOCK="${OUT_DIR}/.flow.pid"
OWN_LOCK=0
if [ -f "${LOCK}" ]; then
    OTHER="$(cat "${LOCK}" 2>/dev/null)"
    if [ -n "${OTHER}" ] && grep -aq flow.sh "/proc/${OTHER}/cmdline" 2>/dev/null; then
        die "another flow run (pid ${OTHER}) is measuring ${DESIGN_BUILD} right now.
       Two runs of one design share every artifact path under that root and
       garble each other's evidence. Wait for it — or stop it with
       'kill ${OTHER}', which also stops the stage it is running."
    fi
    [ -n "${OTHER}" ] && warn "stale lock ${LOCK#"${REPO_DIR}/"} (pid ${OTHER} is gone) — taking it over"
fi
printf '%s\n' "$$" > "${LOCK}"
OWN_LOCK=1

# A stage this design does not have, and the reason its manifest gives.
# DESIGN_NA is the list; DESIGN_NA_<STAGE> is the sentence.
na_stage()  { case " ${DESIGN_NA} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
na_reason() { local v="DESIGN_NA_${1^^}"; v=${v//-/_}; printf '%s' "${!v:-not applicable to this design}"; }

# ── what a verification stage DROVE, not just whether it passed ──────────────
#
# "ok" is the same word for a stage that compared sixteen cycles and one that
# compared six and a half million, and the difference is the whole question a
# verification stage is asked. So a stage that has an oracle writes a tally, in
# one shape, and the summary states it beside the verdict:
#
#   compared   comparisons made against an INDEPENDENT oracle
#   matched    of those, the ones that agreed
#   <other>    that stage's own context — streams, cycles, samples, traces
#
# The two required fields are the contract; everything else is optional and is
# printed as context when it is there. A stage that writes no tally prints
# nothing: silence is "this stage did not record what it drove", and a row of
# zeros would say "it drove nothing", which is a different and false claim.
#
# The file is written by whoever made the measurement — the suite for the
# conform legs (hdl/scripts/conform.sh documents the shape), verify_rtl.py for
# its own — for the same reason `synth` writes area.txt: the stage that measured
# is the stage that gets to state it.
stimulus_path() {                # stage -> tally path, or "" if it has none
    # The artifact this stage writes that `harness.yaml` marks `records:
    # stimulus`. A stage with none prints nothing — the five program-driven
    # stages have no tally because nothing here runs them, and a stage that
    # cannot drive anything cannot record what it drove.
    local v="FLOW_TALLY_${1//-/_}"
    [ -n "${!v:-}" ] && eval "printf '%s' \"${!v}\""
    return 0
}

# What the comparison was made against. `independent` — a model written apart
# from the design — means a disagreement is a finding about the design.
# `co-generated` means two lowerings of one MLIR checked against each other,
# which cannot in principle disagree with the source they came from. The totals
# below are kept apart on it, because adding them would let a million
# co-generated cycles read as a million checks of the design. A tally with no
# `oracle` line is independent: every writer that predates the field is one.
stim_oracle() {
    local v; v="$(awk -F'\t' '$1 == "oracle" { print $2 }' "$1" 2>/dev/null)"
    printf '%s' "${v:-independent}"
}

stim_group() { printf '%s' "$1" | rev | sed 's/[0-9]\{3\}/& /g' | rev | sed 's/^ //'; }

# stage -> "<compared> compared · <pct>% matched[ · drove …]", or "" for none.
stimulus_line() {
    local f c m pct ctx="" k v
    f="$(stimulus_path "$1")"
    [ -n "${f}" ] && [ -f "${f}" ] || return 0
    c="$(awk -F'\t' '$1 == "compared" { print $2 }' "${f}")"
    m="$(awk -F'\t' '$1 == "matched"  { print $2 }' "${f}")"
    [ -n "${c}" ] && [ "${c}" -gt 0 ] 2>/dev/null || return 0
    # Three decimals, and never rounded UP to 100.000 from below it. One
    # mismatch in six million is the finding the stage exists to catch, and a
    # summary that prints it as 100 % has thrown that finding away.
    pct="$(awk -v m="${m:-0}" -v c="${c}" 'BEGIN {
        p = 100 * m / c
        if (m < c && p > 99.999) p = 99.999
        printf "%.3f", p }')"
    for k in streams traces cycles samples; do
        v="$(awk -F'\t' -v k="${k}" '$1 == k { print $2 }' "${f}")"
        [ -n "${v}" ] && [ "${v}" != 0 ] && ctx="${ctx}${ctx:+, }$(stim_group "${v}") ${k}"
    done
    printf '%s compared · %s%% matched%s' \
        "$(stim_group "${c}")" "${pct}" "${ctx:+ · drove ${ctx}}"
}

# The run's total for ONE oracle kind. Summing `compared` across stages is
# legitimate and summing percentages is not, which is why the ratio is
# recomputed from the totals rather than averaged.
stimulus_total() {               # kind -> "compared<TAB>matched<TAB>stages" or ""
    local kind="$1" c=0 m=0 n=0 f ci mi
    for s in "${SELECTED[@]}"; do
        [ "${STATUS[$s]:-}" = ok ] || [ "${STATUS[$s]:-}" = FAIL ] || continue
        f="$(stimulus_path "$s")"
        [ -n "${f}" ] && [ -f "${f}" ] || continue
        [ "$(stim_oracle "${f}")" = "${kind}" ] || continue
        ci="$(awk -F'\t' '$1 == "compared" { print $2 }' "${f}")"
        mi="$(awk -F'\t' '$1 == "matched"  { print $2 }' "${f}")"
        [ -n "${ci}" ] && [ "${ci}" -gt 0 ] 2>/dev/null || continue
        c=$((c + ci)); m=$((m + mi)); n=$((n + 1))
    done
    [ "${n}" -gt 0 ] || return 0
    printf '%s\t%s\t%s' "${c}" "${m}" "${n}"
}

# One line per oracle kind, never one line for both.
stimulus_summary() {
    local kind label total c m n pct colour
    for kind in independent co-generated; do
        total="$(stimulus_total "${kind}")"
        [ -n "${total}" ] || continue
        c="${total%%$'\t'*}"; total="${total#*$'\t'}"
        m="${total%%$'\t'*}"; n="${total##*$'\t'}"
        pct="$(awk -v m="${m}" -v c="${c}" 'BEGIN {
            p = 100 * m / c; if (m < c && p > 99.999) p = 99.999; printf "%.3f", p }')"
        colour=32; [ "${m}" = "${c}" ] || colour=31
        case "${kind}" in
            independent)  label="against an independently written model" ;;
            co-generated) label="between the two generated backends" ;;
        esac
        printf '  \033[%sm stimulus: %s compared %s over %s stage(s) — %s matched (%s%%)\033[0m\n' \
            "${colour}" "$(stim_group "${c}")" "${label}" "${n}" "$(stim_group "${m}")" "${pct}"
    done
}

has()   { local n="$1" e; shift; for e in "$@"; do [ "$e" = "$n" ] && return 0; done; return 1; }
known() { has "$1" "${STAGES[@]}"; }
for s in "${WANT[@]:-}" "${EXCLUDE[@]:-}" ${FROM:-} ${TO:-}; do
    [ -z "$s" ] && continue
    known "$s" || die "unknown stage: $s (see --list)"
done

# Selection: explicit stage list, or the --from/--to window, or everything.
#
# A named list runs in the MANIFEST's order and not the order it was typed.
# `flow.sh --relax-clock signoff pnr` used to sign off `base` while pnr routed an
# exploration, because the variant the search adopts is adopted after pnr runs
# and nothing re-sorted the request (TODO #91).
SELECTED=()
if [ "${#WANT[@]}" -gt 0 ]; then
    for s in "${STAGES[@]}"; do
        for w in "${WANT[@]}"; do
            [ "$w" = "$s" ] && { SELECTED+=("$s"); break; }
        done
    done
else
    started=0
    for s in "${STAGES[@]}"; do
        [ -n "${FROM}" ] && [ "${started}" = 0 ] && [ "$s" != "${FROM}" ] && continue
        started=1
        SELECTED+=("$s")
        [ -n "${TO}" ] && [ "$s" = "${TO}" ] && break
    done
fi

# --exclude SUBTRACTS, from whatever the lines above selected -- the whole flow,
# a --from/--to window, or a named list. Subtraction rather than a mode of its
# own, because "everything except pnr" is not a window --from and --to can spell,
# and it is the shape a re-run has after one stage was fixed: the run that proves
# the fix is still the whole flow, minus the three-quarter-hour stage whose
# artifacts are already on disk and still good.
#
# It never turns a stage into a skip the report can be read as excusing: an
# excluded stage is simply not in this run, exactly as `--to` leaves the stages
# after it, and stages_selected is what the figure and the artifact collector
# both read. n/a, unserved and MISSING are claims about the DESIGN and the
# repository; --exclude is a claim about one invocation and outlives nothing.
if [ "${#EXCLUDE[@]}" -gt 0 ]; then
    for x in "${EXCLUDE[@]}"; do
        has "$x" "${SELECTED[@]}" || warn "--exclude ${x}: this run was not going to run it"
    done
    kept=()
    for s in "${SELECTED[@]}"; do has "$s" "${EXCLUDE[@]}" || kept+=("$s"); done
    SELECTED=("${kept[@]}")
    [ "${#SELECTED[@]}" -gt 0 ] || die "--exclude left no stages to run"
fi

# ---------------------------------------------------------------- provenance
# The whole working tree as one patch against HEAD, built in a throwaway index
# so the real one is untouched. Untracked files are included — most of a
# work-in-progress lives there — and this run's own status artifacts are
# excluded, or every run would change its own patch id. A function because it
# runs twice: here, and again after the last stage, to catch a tree that was
# edited while the run measured it (TODO #58).
#
# It prints TWO fields, `<tree-sha> <patch-id>`, because the two snapshots have
# two different jobs. The patch id answers "did the tree move?" — it is the
# run's identity and its name. The tree object answers "WHICH paths moved?":
# `git diff-tree` between the two trees is the list of files that were edited
# while the run measured, and that list is what a report withdrawing its own
# numbers has to name, or a reader is left diffing two patch files to find out
# whether the flow moved under itself or a parallel session touched one script
# (TODO #98). The patch id field is empty when the tree is clean.
snapshot_tree() {   # $1: file for the patch
    # `id` is initialised and not merely declared: `local id` leaves it UNSET,
    # and the last line reads it whether or not the clean-tree path assigned it
    # — which under this script's `set -u` is an unbound variable, i.e. every
    # run over a clean tree dying in provenance.
    local out="$1" tmp_index tree id=""
    tmp_index="$(mktemp)"
    GIT_INDEX_FILE="${tmp_index}" git read-tree HEAD
    # The `/*` is load-bearing: a wildcard pathspec is wildmatch'd against the
    # whole path, so `:(exclude)designs/*/reports/status` matches the directory
    # and nothing inside it — the exclusion this comment claims was being done
    # by .gitignore alone. No tracked file lives under there, so adding it
    # changes no id today; it makes the guard real if one ever does.
    GIT_INDEX_FILE="${tmp_index}" git add -A -- . \
        ':(exclude)designs/*/reports/status/*' >/dev/null 2>&1 || true
    tree="$(GIT_INDEX_FILE="${tmp_index}" git write-tree 2>/dev/null || true)"
    GIT_INDEX_FILE="${tmp_index}" git diff --cached --binary HEAD > "${out}" || true
    rm -f "${tmp_index}"
    if [ -s "${out}" ]; then
        id="$(git patch-id --stable < "${out}" 2>/dev/null | awk '{print substr($1,1,12)}')"
        [ -n "${id}" ] || id="$(sha1sum "${out}" | cut -c1-12)"
    fi
    printf '%s %s' "${tree}" "${id}"
}

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
COMMIT="$(git rev-parse --short HEAD)"
PATCH_FILE=""
WT_PATCH="$(mktemp)"
read -r START_TREE PATCH_ID <<<"$(snapshot_tree "${WT_PATCH}")"
if [ -n "${PATCH_ID}" ]; then
    DIRTY=yes
    NAME="status_${DESIGN}${VARIANT_TAG}_${COMMIT}_dirty${PATCH_ID}"
    PATCH_FILE="${REPORTS_DIR}/patches/${PATCH_ID}.patch"
else
    DIRTY=no
    NAME="status_${DESIGN}${VARIANT_TAG}_${COMMIT}"
fi

# The design is in the name as well as in the directory: a report copied out of
# the tree, or attached to a message, has to say which design it measured
# without its path, and two designs measured at one commit are two different
# measurements.
#
# ${VARIANT_TAG} is there for the same reason one step in: a 10 ns exploration and
# the 1 ns target run measure the same design at the same commit and are still two
# different measurements, and the one that finished last must not be the only one
# a reader can find. An exploration is status_<design>_clk<ps>ps_<sha>...; the
# target run keeps the plain name it has always had.
RUN_DIR="${RUN_DIR:-${OUT_DIR}/flow-logs/${NAME}}"
mkdir -p "${RUN_DIR}"
: > "${RUN_DIR}/run.tsv"

meta() { printf '%s\t%s\n' "$1" "$2" >> "${RUN_DIR}/meta.tsv"; }
: > "${RUN_DIR}/meta.tsv"
meta name           "${NAME}"
meta design         "${DESIGN}"
meta design_title   "${DESIGN_TITLE}"
meta design_ndf     "${DESIGN_NDF}"
meta design_rtl     "${DESIGN_RTL_ROOT}"
meta design_top     "${DESIGN_TOP}"
meta design_build   "${DESIGN_BUILD}"
# Which P&R directory this run's numbers came out of. flow_report.py reads
# pnr.txt for `base` and pnr-<variant>.txt otherwise, so this one row is what
# stops the report quoting the target run's slack under an exploration's name.
meta pnr_variant    "${PNR_VARIANT}"
[ -n "${CLOCK_TARGET_PS}" ] && meta clock_target_ps "${CLOCK_TARGET_PS}"
[ -n "${CLOCK_NS}" ] && { meta clock_ns "${CLOCK_NS}"; meta clock_ps "${CLOCK_PS}"; }
meta repo           "${REPO_DIR}"
meta branch         "${BRANCH}"
meta commit         "${COMMIT}"
meta dirty          "${DIRTY}"
[ "${DIRTY}" = yes ] && { meta patchid "${PATCH_ID}"; meta patch "${PATCH_FILE}"; }
meta date           "$(date -u '+%Y-%m-%d %H:%M UTC')"
meta invocation     "scripts/flow.sh ${FLOW_ARGS:-}"
meta stages_selected "${SELECTED[*]}"
meta pycircuit_root "${PYCIRCUIT_ROOT}"
meta pycircuit_rev  "$(git -C "${PYCIRCUIT_ROOT}" rev-parse --short HEAD 2>/dev/null || echo '?')"
meta pycircuit_pin  "$(git rev-parse --short :toolchains/pycircuit 2>/dev/null || echo 'not pinned')"
meta pycc           "${PYCC}"
meta orfs           "$(git submodule status toolchains/openroad 2>/dev/null | awk '{print substr($1,1,8)" "$2}')"
meta python         "$(${PYTHON} --version 2>&1)"
meta yosys          "$(yosys -V 2>/dev/null | head -1 | sed 's/ (git sha1.*//' || echo 'not on PATH')"
meta verilator      "$(verilator --version 2>/dev/null || echo 'not on PATH')"
meta gpp            "$(g++ --version 2>/dev/null | head -1 || echo 'not on PATH')"
meta cmake          "$(command -v cmake >/dev/null 2>&1 && cmake --version | head -1 || echo 'not on PATH')"
meta pandoc         "$(pandoc --version 2>/dev/null | head -1 || echo 'not on PATH')"
meta host           "$(uname -n)"
meta kernel         "$(uname -sr)"


# ---------------------------------------------------------------- run
printf '\033[1;36m[flow]\033[0m %s: NDF → GDS · %s @ %s%s\n' \
    "${DESIGN}" "${BRANCH}" "${COMMIT}" "$([ "${DIRTY}" = yes ] && echo " (dirty, patch ${PATCH_ID})")"
step "design: ${DESIGN_TITLE}"
step "stages: ${SELECTED[*]}"
step "build:  ${DESIGN_BUILD}"
step "logs:   ${RUN_DIR#"${REPO_DIR}/"}"
if [ -n "${CLOCK_NS}" ]; then
    warn "EXPLORATORY clock ${CLOCK_NS} ns (${CLOCK_PS} ps), not ${DESIGN_SDC}'s ${CLOCK_TARGET_PS} ps target"
    warn "  pnr and signoff measure variant ${PNR_VARIANT}; base is left untouched"
    warn "  synth still maps against the SDC — its area.txt has no variant to write into"
fi

FAILED=0
MISSING_N=0
NA_N=0
PARTIAL_N=0
# Armed here and not earlier: everything above this line is argument parsing and
# provenance, which costs seconds and no memory, and a floor that fired during it
# would stop a run that had not yet started measuring anything.
rm -f "${RUN_DIR}/.mem-floor"
mem_floor_arm
for s in "${SELECTED[@]}"; do
    [ -n "${STOPPED}" ] && break     # a stop that landed between two stages
    # A stage this design does not have. Reported by name and with the reason,
    # and counted separately from MISSING: MISSING means the repository owes this
    # design that stage, n/a means it does not. Collapsing the two would make the
    # gap list wrong in the direction that flatters it.
    if na_stage "$s"; then
        head1 "$s" "n/a"
        printf '\033[90m  ↳ %s\033[0m\n' "$(na_reason "$s")" | tee "${RUN_DIR}/${s}.log"
        STATUS[$s]="n/a"; SECS[$s]=0; NA_N=$((NA_N + 1))
        printf '%s\t%s\t%s\t%s\n' "$s" "n/a" "0" "$(na_reason "$s")" >> "${RUN_DIR}/run.tsv"
        continue
    fi
    head1 "$s"
    t0=${SECONDS}
    # Each stage runs in a subshell with -e (one failing step aborts its stage)
    # and everything it prints is teed into its own log, which is what the status
    # report quotes back rather than re-deriving the numbers.
    #
    # The pipeline is a BACKGROUND job under `set -m`, and the driver waits.
    # Both halves of that are signal delivery (TODO #58): bash sits on a trapped
    # signal until the foreground pipeline finishes — a TERM during a
    # fourteen-minute sweep would wait out the sweep — while `wait` returns the
    # moment one arrives; and -m gives the job a process group of its own, which
    # is the handle on_stop kills. The stage's exit code travels through a file
    # because PIPESTATUS does not survive backgrounding.
    rm -f "${RUN_DIR}/.stage-rc"
    set -m
    { ( set -e; run_stage "$s" ); printf '%s' "$?" > "${RUN_DIR}/.stage-rc"; } \
        </dev/null 2>&1 | tee "${RUN_DIR}/${s}.log" &
    STAGE_PGID="$(ps -o pgid= -p "$!" 2>/dev/null | tr -d ' ')"
    set +m
    wait "$!" 2>/dev/null            # interrupted at once by a trapped signal
    if [ -n "${STOPPED}" ]; then
        wait "$!" 2>/dev/null        # reap the group on_stop just killed
        STAGE_PGID=""
        mem_floor_disarm
        SECS[$s]=$((SECONDS - t0))
        STATUS[$s]=KILLED
        # A stop the host forced and a stop a human asked for both arrive as
        # SIGTERM, and a run.tsv that cannot tell them apart makes the first one
        # look like somebody changing their mind. The reason goes in the fourth
        # column, where `n/a` already puts one.
        KILLED_WHY=""
        if avail="$(mem_floor_fired)"; then
            KILLED_WHY="host memory fell to ${avail} GiB, below the ${MEM_FLOOR_GIB} GiB --mem-floor"
            warn "mem-floor: ${KILLED_WHY} — stopped ${s} after ${SECS[$s]}s"
            warn "  The run stopped ITSELF. Nothing was OOM-killed and no neighbouring process"
            warn "  was touched, which is the whole difference this makes: run.tsv, meta.tsv and"
            warn "  every stage log are intact and name the cause. Like any stopped run it"
            warn "  writes no report — its measurement ends mid-stage (see the note below)."
            warn "  --mem-floor 0 disarms it, and a host that then runs out is left to"
            warn "  systemd-oomd, which kills on pressure across the whole user slice and not"
            warn "  only this run — that is how one run took three of another project's"
            warn "  shells with it (TODO #100)."
        fi
        if [ -n "${KILLED_WHY}" ]; then
            printf '%s\t%s\t%s\t%s\n' "$s" "KILLED" "${SECS[$s]}" "${KILLED_WHY}" >> "${RUN_DIR}/run.tsv"
        else
            printf '%s\t%s\t%s\n' "$s" "KILLED" "${SECS[$s]}" >> "${RUN_DIR}/run.tsv"
        fi
        break
    fi
    STAGE_PGID=""
    rc="$(cat "${RUN_DIR}/.stage-rc" 2>/dev/null || echo 1)"
    rm -f "${RUN_DIR}/.stage-rc"
    if [ "${rc}" = 0 ]; then
        STATUS[$s]=ok
    elif [ "${rc}" = 42 ]; then
        STATUS[$s]=MISSING; MISSING_N=$((MISSING_N + 1))
    elif [ "${rc}" = 2 ] && printf '%s\n' "${PARTIAL_STAGES[@]}" | grep -qxF "$s"; then
        # Not green and not a finding: the stage ran, answered part of its
        # question and said which part it could not reach. Its own log names the
        # modules; this row must not claim more or less than that.
        STATUS[$s]=PARTIAL; PARTIAL_N=$((PARTIAL_N + 1))
        printf '\033[33m[flow] %s did not answer its whole question — continuing, and the run still exits non-zero\033[0m\n' "$s"
    else
        STATUS[$s]=FAIL; FAILED=$((FAILED + 1))
        printf '\033[31m[flow] %s failed\033[0m\n' "$s"
        soft=0
        for sf in "${SOFT_FAIL[@]}"; do [ "$sf" = "$s" ] && soft=1; done
        [ "${soft}" = 1 ] && printf '\033[33m[flow] %s is soft-fail — continuing, and the run still exits non-zero\033[0m\n' "$s"
        [ "${KEEP_GOING}" = 1 ] || [ "${soft}" = 1 ] || {
            SECS[$s]=$((SECONDS - t0))
            printf '%s\t%s\t%s\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" >> "${RUN_DIR}/run.tsv"
            break
        }
    fi
    SECS[$s]=$((SECONDS - t0))
    printf '%s\t%s\t%s\n' "$s" "${STATUS[$s]}" "${SECS[$s]}" >> "${RUN_DIR}/run.tsv"
    # Which variant the rest of the run measures, decided by --relax-clock's
    # search inside the subshell that has just exited. Must happen before
    # conform-pnr and signoff, and it does: they come after pnr in STAGES.
    [ "$s" = pnr ] && [ "${RELAX_CLOCK}" = 1 ] && adopt_relax_variant || true
done

# Every stage is done and what remains is the summary, the second provenance
# snapshot and the report — seconds of work, and the part of a run that must not
# be lost (TODO #101). A floor that fired here would take the evidence with it,
# which is the failure the floor exists to prevent.
mem_floor_disarm

# ---------------------------------------------------------------- summary
printf '\n\033[1;36m[flow] ── summary ──\033[0m\n'
reached=""
for s in "${SELECTED[@]}"; do
    st="${STATUS[$s]:-not-run}"
    case "${st}" in
        ok)      colour=32; reached="$s" ;;
        MISSING) colour=33 ;;
        PARTIAL) colour=33 ;;
        FAIL)    colour=31 ;;
        KILLED)  colour=31 ;;
        *)       colour=90 ;;
    esac
    if [ "${st}" = "n/a" ]; then
        printf '  \033[90m%-12s %-8s\033[0m %s\n' "$s" "${st}" "$(na_reason "$s")"
    else
        printf '  \033[%sm%-12s %-8s\033[0m %ss\n' "${colour}" "$s" "${st}" "${SECS[$s]:-0}"
        # What the stage drove, under the verdict it drove it for. Only a stage
        # that recorded a tally prints one — see stimulus_line.
        stim="$(stimulus_line "$s")"
        [ -n "${stim}" ] && printf '  \033[90m%-12s %s\033[0m\n' "" "${stim}"
    fi
done
printf '  reached: %s\n' "${reached:-nothing}"
# The run's stimulus. A flow that reaches every stage and compares nothing is a
# green board over an unexercised design, and this is the number that says so.
stimulus_summary
[ "${NA_N}" -gt 0 ] && printf '  \033[90m%s stage(s) do not apply to %s — see designs/%s/design.yaml\033[0m\n' \
    "${NA_N}" "${DESIGN}" "${DESIGN}"

# A stopped run writes no report: its measurement ends mid-stage. The stage
# logs and run.tsv — the KILLED row included — stay behind for whoever asks
# what the run had established when it was stopped.
if [ -n "${STOPPED}" ]; then
    # Named, not merely reported: "stopped by SIGTERM" over a run nobody signalled
    # sends its reader looking for a human who does not exist. The exit code stays
    # 143, because the floor stops the run the way a TERM does and rc_word already
    # calls that KILLED; what the floor adds is in run.tsv and meta.tsv, which is
    # where a reader asking WHY a run ended looks anyway.
    if avail="$(mem_floor_fired)"; then
        # Recorded HERE and not in the KILLED branch above, because a floor can
        # also fire in the gap between two stages — the loop breaks at its top
        # then and writes no KILLED row at all. Both paths arrive here.
        meta mem_floor_fired "${avail} GiB, below ${MEM_FLOOR_GIB} GiB${reached:+, after ${reached}}"
        warn "stopped by the ${MEM_FLOOR_GIB} GiB --mem-floor (host was at ${avail} GiB), not by a signal from anyone"
    else
        warn "stopped by SIG${STOPPED}"
    fi
    warn "  no report written — the measurement ends mid-stage; the partial record, the"
    warn "  KILLED row and its reason are ${RUN_DIR#"${REPO_DIR}/"}"
    case "${STOPPED}" in INT) exit 130 ;; HUP) exit 129 ;; *) exit 143 ;; esac
fi

# ---------------------------------------------------------------- collection
# Every artifact the flow writes lives at a FIXED path under the design's build
# root and is overwritten by the next run, so a status report a week old
# described files that no longer exist. Collect the run's evidence beside its
# report instead.
#
# Small artifacts are copied. The three big ones -- the Verilog, the MLIR and the
# yosys log, about 12 MB together -- are not: they are fingerprinted into
# MANIFEST.tsv by size and sha256, which is what a later reader actually needs.
# The question is never "can I have the netlist back" (regenerate it: gen-rtl.sh is
# deterministic) but "is the netlist I am holding the one this report measured",
# and a hash answers that for 64 bytes instead of 7 MB.
collect_run() {
    local dest="${REPORTS_DIR}/${NAME}"
    mkdir -p "${dest}/logs"
    cp -f "${RUN_DIR}"/*.log "${dest}/logs/" 2>/dev/null || true
    for f in run.tsv meta.tsv; do
        [ -f "${RUN_DIR}/${f}" ] && cp -f "${RUN_DIR}/${f}" "${dest}/${f}"
    done

    # Every path is under this design's build root and named with its top module,
    # so the same list serves every design and no run can collect another design's
    # artifacts by accident. B is the root relative to the repository.
    local B="${DESIGN_BUILD}" T="${DESIGN_TOP:-top}"

    # Each entry is `stage:path` -- the stage that WRITES that file, and the file.
    # Naming the writer is load-bearing, not decoration: these paths are fixed, so
    # a file left by an earlier run is still on disk when a later run does not
    # reach the stage that writes it. Collecting it anyway puts a stale artifact
    # in a report that never produced one, which is the exact failure this whole
    # directory exists to prevent. A stage that was n/a, MISSING or never selected
    # contributes nothing; a stage that FAILED still does, because a file its
    # producing stage refused to stand behind is a claim the report makes.
    #
    # Both lists are `harness.yaml`'s `collect: keep` and `collect: stamp`,
    # tagged there with the stage that writes each file — the same `by:` the
    # figure draws its arrows from. They were written out twice here.
    local -a keep=() stamp=()
    local grp st f v
    for grp in KEEP STAMP; do
        v="FLOW_COLLECT_${grp}"
        while IFS=$'\t' read -r st f; do
            [ -n "${st}" ] || continue
            eval "f=\"${f}\""
            [ "${grp}" = KEEP ] && keep+=("${st}:${f}") || stamp+=("${st}:${f}")
        done <<< "${!v}"
    done

    local sha=""
    command -v sha256sum >/dev/null 2>&1 && sha=sha256sum

    {
        printf '# Artifacts behind %s/%s.html — collected %s\n' "${REPORTS_DIR}" "${NAME}" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
        printf '# kept=yes is in this directory; kept=no is fingerprinted only, because it is\n'
        printf '# large and regenerable. Compare the hash to check a file you still have.\n'
        printf '# A file whose writing stage did not run in THIS run is listed not-run and not\n'
        printf '# collected, however recently an earlier run left one on disk.\n'
        printf '#\n# artifact\tstage\tbytes\tsha256\tkept\n'
        for entry in "${keep[@]}" "${stamp[@]}"; do
            local st="${entry%%:*}" f="${entry#*:}"
            local kept=no
            case " ${keep[*]} " in *" ${entry} "*) kept=yes ;; esac
            case "${STATUS[$st]:-not-run}" in
                ok|FAIL) ;;
                *) printf '%s\t%s\t-\t-\tnot-run\n' "${f}" "${st}"; continue ;;
            esac
            if [ -f "${f}" ]; then
                local h="-"
                [ -n "${sha}" ] && h=$(${sha} "${f}" | cut -d' ' -f1)
                printf '%s\t%s\t%s\t%s\t%s\n' "${f}" "${st}" "$(stat -c %s "${f}")" "${h}" "${kept}"
                [ "${kept}" = yes ] && cp -f "${f}" "${dest}/$(basename "${f}")"
            else
                printf '%s\t%s\t-\t-\tabsent\n' "${f}" "${st}"
            fi
        done
    } > "${dest}/MANIFEST.tsv"

    step "artifacts ${dest}/ ($(du -sh "${dest}" | cut -f1), $(grep -cv '^#' "${dest}/MANIFEST.tsv") artifact(s), $(ls "${dest}/logs" | wc -l) stage log(s))"
}

# ------------------------------------------------- provenance, measured again
# DIRTY and PATCH_ID were derived before stage 1, and the tree stayed editable
# for the twenty minutes the stages took: a run that starts clean and is edited
# while it measures would sign its report with a bare SHA (hit on 2026-08-27;
# that run had to be discarded). So the tree is snapshotted again HERE, and if
# it moved, the run is renamed so the name itself says what happened — both
# patches are kept, and the report states that its numbers belong to no single
# tree state (TODO #58).
#
# The rename says THAT it moved; `moved_paths` says WHAT moved. Two patch ids
# are opaque, and the first question a reader of a withdrawn report asks is
# whether the flow rewrote something under itself or a parallel session edited
# a script beside it — one list of paths answers that without diffing the two
# patch files (TODO #98).
if [ "${DRY_RUN}" = 0 ]; then
    END_PATCH="$(mktemp)"
    read -r END_TREE END_PATCH_ID <<<"$(snapshot_tree "${END_PATCH}")"
    if [ "${END_PATCH_ID}" != "${PATCH_ID}" ]; then
        OLD_NAME="${NAME}"
        NAME="status_${DESIGN}${VARIANT_TAG}_${COMMIT}_moved_${PATCH_ID:-clean}_${END_PATCH_ID:-clean}"
        warn "the working tree CHANGED DURING THIS RUN: ${PATCH_ID:-clean} → ${END_PATCH_ID:-clean}"
        warn "no single tree state owns these numbers — the run is renamed ${NAME}"
        MOVED=()
        if [ -n "${START_TREE}" ] && [ -n "${END_TREE}" ]; then
            mapfile -t MOVED < <(git diff-tree -r --name-only \
                "${START_TREE}" "${END_TREE}" 2>/dev/null)
        fi
        MOVED_N="${#MOVED[@]}"
        # Recorded in full, one line, `, `-joined: meta.tsv is the run's own
        # record and keeps every path, and flow_report.py decides how many of
        # them fit in a table cell. The count is recorded separately so a cell
        # that shows three of forty can still say it is showing three of forty.
        meta moved_paths_n "${MOVED_N}"
        if [ "${MOVED_N}" -gt 0 ]; then
            meta moved_paths "$(printf '%s, ' "${MOVED[@]}" | sed 's/, $//')"
            if [ "${MOVED_N}" -gt 6 ]; then
                warn "paths that changed (${MOVED_N}): $(printf '%s ' "${MOVED[@]:0:6}")…"
            else
                warn "paths that changed (${MOVED_N}): $(printf '%s ' "${MOVED[@]}")"
            fi
        else
            # Two patch ids that differ over trees that do not: nothing to name,
            # and saying so beats an empty row a reader reads as "not recorded".
            warn "the two snapshots name no differing path — the ids differ, the trees do not"
        fi
        meta name        "${NAME}"
        meta tree_moved  yes
        meta dirty_end   "$([ -n "${END_PATCH_ID}" ] && echo yes || echo no)"
        if [ -n "${END_PATCH_ID}" ]; then
            meta patchid_end "${END_PATCH_ID}"
            if [ "${WRITE_REPORT}" = 1 ]; then
                mkdir -p "${REPORTS_DIR}/patches"
                cp "${END_PATCH}" "${REPORTS_DIR}/patches/${END_PATCH_ID}.patch"
                chmod 644 "${REPORTS_DIR}/patches/${END_PATCH_ID}.patch"
                meta patch_end "${REPORTS_DIR}/patches/${END_PATCH_ID}.patch"
            fi
        fi
        if [ "${RUN_DIR}" = "${OUT_DIR}/flow-logs/${OLD_NAME}" ] \
           && mv "${RUN_DIR}" "${OUT_DIR}/flow-logs/${NAME}" 2>/dev/null; then
            RUN_DIR="${OUT_DIR}/flow-logs/${NAME}"
        fi
    fi
    rm -f "${END_PATCH}"
fi

# ---------------------------------------------------------------- report
# The patch is the provenance for a dirty run: without it, "measured at 051eb3f"
# is false and there is no way back to what was actually measured.
if [ "${WRITE_REPORT}" = 1 ] && [ "${DRY_RUN}" = 0 ]; then
    if [ "${DIRTY}" = yes ]; then
        mkdir -p "${REPORTS_DIR}/patches"
        cp "${WT_PATCH}" "${PATCH_FILE}"
        chmod 644 "${PATCH_FILE}"          # mktemp gives 0600; this is a shared artifact
        step "patch    ${PATCH_FILE} — $(grep -c '^diff --git' "${PATCH_FILE}") file(s), id ${PATCH_ID}"
    fi
    if "${PYTHON}" scripts/flow_report.py --run-dir "${RUN_DIR}" --out-dir "${REPORTS_DIR}"; then
        [ -f "${REPORTS_DIR}/${NAME}.html" ] && step "report   ${REPORTS_DIR}/${NAME}.html"
    else
        warn "status report could not be written"
    fi
    collect_run
    # The newest run at the top of the design's reports/status/, every older one
    # under archive/. Sixteen runs accumulated in two weeks once, and the current
    # state of the design was somewhere in the middle of forty-five loose files,
    # which is the opposite of what a status directory is for. Nothing is deleted,
    # and a directory that cannot be tidied is not a reason to fail a run that
    # measured.
    "${PYTHON}" scripts/status_archive.py --out-dir "${REPORTS_DIR}" --quiet \
        || warn "${REPORTS_DIR} could not be tidied — the report itself is written"
fi
# "does not reach GDS" was true of every run until 2026-08-28 and is now a claim
# that has to be checked rather than asserted: `fir` reaches 6_final.gds with
# `signoff` still MISSING, and printing the old line under a GDS that exists on
# disk would be the report lying in the safe direction.
if [ "${MISSING_N}" -gt 0 ]; then
    _gds="${OUT_DIR}/pnr/results/asap7/${DESIGN_TOP}/${PNR_VARIANT}/6_final.gds"
    # PARTIAL counts here as much as ok (TODO #71): a design that routed and did
    # not close still HAS a GDS, and this line is about whether one exists, not
    # about whether it closed. Testing `ok` alone would have made the timing gate
    # print "this flow does not reach GDS" over a 267 MB .gds on disk.
    case "${STATUS[pnr]:-}" in ok|PARTIAL) _has_gds=1 ;; *) _has_gds=0 ;; esac
    if [ "${_has_gds}" = 1 ] && [ -f "${_gds}" ]; then
        printf '  \033[33m%s stage(s) unimplemented — a GDS exists, but nothing has signed it off\033[0m\n' "${MISSING_N}"
    else
        printf '  \033[33m%s stage(s) unimplemented — this flow does not reach GDS\033[0m\n' "${MISSING_N}"
    fi
fi
if [ "${PARTIAL_N}" -gt 0 ]; then
    printf '  \033[33m%s stage(s) answered part of their question — see the stage detail for which part\033[0m\n' \
        "${PARTIAL_N}"
fi
[ "${FAILED}" -gt 0 ] && exit 1
[ "${MISSING_N}" -gt 0 ] && [ "${ALLOW_MISSING}" = 0 ] && exit 2
[ "${PARTIAL_N}" -gt 0 ] && exit 3
exit 0
