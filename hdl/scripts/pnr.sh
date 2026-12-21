#!/usr/bin/env bash
#
# A design's RTL -> placed, routed, GDS, through the vendored OpenROAD flow.
#
#   hdl/scripts/pnr.sh                      # the default design, all the way to 6_final.gds
#   hdl/scripts/pnr.sh --design fir         # a sibling design
#   hdl/scripts/pnr.sh --to floorplan       # stop early: synth floorplan place cts route finish
#   hdl/scripts/pnr.sh --util 40            # core utilisation % (default from config.mk)
#   hdl/scripts/pnr.sh --clock-ns 8         # run at an EXPLORATORY clock, beside the target
#   hdl/scripts/pnr.sh --cores 8            # tool-internal threads (make itself stays -j 1);
#                                           #   default $PNR_CORES, else nproc. Lower it after an OOM
#   hdl/scripts/pnr.sh --scramble-seed 3    # the same logic, every internal name permuted:
#                                           #   a noise sample (scripts/noise.py), its own variant
#   hdl/scripts/pnr.sh --dry-run            # print the make invocation and stop
#
# Outputs land under <build>/pnr/, which is WORK_HOME for the ORFS make:
#   results/asap7/<top>/base/6_final.gds    the target
#   logs/ reports/ objects/                 ORFS's own trees
#
# --clock-ns EXPLORES; it does not retarget the design. designs/<name>/pnr/constraint.sdc
# carries the clock the design is FOR -- 2 ns for fir6_top, against NDF CON-TIME-001 --
# and its own header says to move the clause first and the file second. Finding the
# frequency that closes (TODO #27) means running several clocks that are not that
# one, and editing the committed SDC for each would erase the target to measure it.
# So the flag derives a period-swapped copy under <build>/pnr/sdc/, hands ORFS that
# with FLOW_VARIANT=clk<ps>ps, and every artifact lands in a sibling directory:
#
#   results/asap7/<top>/base/       the design's stated target, 1 ns   -> pnr.txt
#   results/asap7/<top>/clk8000ps/  an 8 ns exploration                -> pnr-clk8000ps.txt
#   results/asap7/<top>/u65/        65 % utilisation, same clock       -> pnr-u65.txt
#
# `--util` earns a variant on the same grounds and for the same reason: it departs
# from the committed config.mk, and until it did so it wrote into base/ -- so
# `pnr.sh --util 65` silently overwrote the target run's GDS and pnr.txt. It counts
# only when it DIFFERS from config.mk, so re-running the documented command with the
# value config.mk already carries still lands in base.
#
# Two things this buys beyond tidiness. `base` cannot be clobbered by an exploration,
# so the run the report quotes stays the run on disk. And FLOW_VARIANT is ORFS's own
# mechanism, so make's incrementality still works per variant rather than rebuilding
# whichever clock ran last. flow_report.py reads pnr.txt and only pnr.txt: an
# exploration is evidence for a TODO item, not the design's headline number.
#
# --scramble-seed IS A NOISE SAMPLE, NOT AN EXPLORATION OF THE DESIGN (TODO #170).
# It elaborates the emitted <top>.v, gives every wire and cell that is not a port
# a seeded random name, re-sorts the design by them (hdl/scripts/synth.sh says why
# the sort is the half that matters), and hands ORFS that Verilog as VERILOG_FILES.
# Same logic, same config, same SDC:
# whatever area, slack and wirelength still move by across seeds is the tool's
# noise, and scripts/noise.py records that spread in designs/<name>/noise.yaml.
# The run is FLOW_VARIANT noise-s<n>, so its results and pnr-noise-s<n>.txt sit
# beside base/ like any other variant and never in it.
#
# THE VENDORED SUBMODULE STAYS CLEAN. ORFS writes into WORK_HOME, not into its own
# tree, which is how TODO #15 verified the gcd reference without dirtying
# toolchains/openroad. `git -C toolchains/openroad status --porcelain` after a run
# is the check, and it must stay empty.
#
# ORFS runs its OWN yosys, so this stage does not consume hdl/scripts/synth.sh's
# netlist. That is deliberate and worth understanding rather than fixing: synth.sh
# is the *measurement* (one command, comparable numbers, checked by lec.sh against
# the RTL), and ORFS's internal synthesis is the *implementation* path, which
# needs its own tie cells, dont-use handling and abc setup to hand a legal netlist
# to placement. Both start from the same emitted RTL. If their areas disagree,
# that is a finding about the two setups, not a bug in either.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[pnr] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[pnr]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[pnr] warn:\033[0m %s\n' "$*" >&2; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${HERE}/tech-keys.sh"                    # the technology rows pnr.txt records
. "${HERE}/clock.sh"                        # ns_to_ps, the one ns-to-ps conversion
. "${HERE}/verdict.sh"                      # the 0 / 2 / 42 convention

DESIGN="${DESIGN:-fir}"
ORFS="${ORFS_DIR}"
TO=""
UTIL=""
CLOCK_NS=""
SCRAMBLE_SEED=""
DRY=0
# make runs the ORFS stages SEQUENTIALLY. -j on the top-level make does not speed
# the flow up, it breaks it: with -j 32 make reached for 2_1_floorplan.sdc before
# synthesis had written 1_synth.odb and died with "No rule to make target",
# producing nothing but clock_period.txt. Parallelism belongs inside the tools,
# which ORFS exposes as NUM_CORES (scripts/load.tcl passes it to --jobs).
JOBS=1
CORES="${PNR_CORES:-$(nproc 2>/dev/null || echo 4)}"

while [ $# -gt 0 ]; do
    case "$1" in
        --design)  DESIGN=${2:?--design needs a name}; shift 2 ;;
        --to)      TO=${2:?--to needs a stage}; shift 2 ;;
        --util)    UTIL=${2:?--util needs a percentage}; shift 2 ;;
        --clock-ns) CLOCK_NS=${2:?--clock-ns needs a period in nanoseconds}; shift 2 ;;
        --jobs)    JOBS=${2:?--jobs needs a number}; shift 2 ;;
        --cores)   CORES=${2:?--cores needs a number}; shift 2 ;;
        --scramble-seed) SCRAMBLE_SEED=${2:?--scramble-seed needs a positive integer}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *)         die "unknown argument $1 (try --help)" ;;
    esac
done

eval "$("${PYTHON:-python3}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no such design: ${DESIGN} (try scripts/flow.sh --designs)"
# Two ways a design can have something to place and route, and `has_impl` only
# knows the first: a pyCircuit implementation this repository generates, or
# SystemVerilog it vendors and whose `pnr/config.mk` names the sources itself.
# The guard is about having RTL at all, not about who wrote it.
if [ "${DESIGN_HAS_IMPL:-0}" != 1 ] \
   && ! grep -q '^export VERILOG_FILES' "${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk" 2>/dev/null; then
    die "${DESIGN} has no RTL to place and route — no ${DESIGN_HDL:-pyCircuit} implementation, and no
     pnr/config.mk naming its own sources"
fi

TOP="${DESIGN_TOP}"
BUILD="${REPO_DIR}/${DESIGN_BUILD}"
CONFIG="${REPO_DIR}/${DESIGN_DIR}/pnr/config.mk"
SDC="${REPO_DIR}/${DESIGN_DIR}/pnr/constraint.sdc"
WORK="${BUILD}/pnr"

[ -d "${ORFS}" ]     || die "no ORFS at ${ORFS#"${REPO_DIR}/"} — git submodule update --init toolchains/openroad"
[ -f "${CONFIG}" ]   || die "no ${CONFIG#"${REPO_DIR}/"} — this design has no P&R config yet"
[ -f "${SDC}" ]      || die "no ${SDC#"${REPO_DIR}/"} — P&R needs a clock"
# The emitted-netlist precondition applies to the pyCircuit path only. A design
# whose config.mk names its own sources has no `<top>.v` to wait for -- ORFS
# reads its SystemVerilog directly -- and what it needs instead is the source
# set the synth stage assembles.
if [ "${DESIGN_HAS_IMPL:-0}" = 1 ]; then
    [ -f "${BUILD}/${TOP}.v" ] || die "no ${DESIGN_BUILD}/${TOP}.v — run hdl/scripts/gen-rtl.sh --design ${DESIGN} first"
else
    [ -s "${BUILD}/syn/${TOP}.files.f" ] 2>/dev/null || \
        [ -n "$(ls "${BUILD}"/syn/*.files.f 2>/dev/null)" ] || \
        die "no source set under ${DESIGN_BUILD}/syn — run hdl/scripts/synth.sh --design ${DESIGN},
     which assembles it before calling this script"
fi

: "${OPENROAD_EXE:?OPENROAD_EXE is unset — set it in hdl/scripts/local.env or the environment}"
[ -x "${OPENROAD_EXE}" ] || die "OPENROAD_EXE=${OPENROAD_EXE} is not executable"
: "${YOSYS_EXE:?YOSYS_EXE is unset — set it in hdl/scripts/local.env or the environment}"
[ -x "${YOSYS_EXE}" ] || die "YOSYS_EXE=${YOSYS_EXE} is not executable"

mkdir -p "${WORK}"
# Disk guard (TODO #157d). A full filesystem does not stop OpenROAD up front: it
# runs for days and then fails the .odb write at the end of the stage. That nearly
# happened to #155's 8-day grt on 2026-11-08, when ENOSPC had already broken its
# memory sampler. So refuse to start below PNR_MIN_FREE_GB (default 10; 0 turns it off).
free_gb=$(df -Pk "${WORK}" | awk 'NR==2{printf "%d", $4/1048576}')
[ "${PNR_MIN_FREE_GB:-10}" -gt 0 ] && [ "${free_gb}" -lt "${PNR_MIN_FREE_GB:-10}" ] && \
    die "only ${free_gb} GiB free under ${WORK} (PNR_MIN_FREE_GB=${PNR_MIN_FREE_GB:-10}): a stage's .odb write would fail after the run; free space or set PNR_MIN_FREE_GB"
# Freshness marker: everything this run produces is newer than this file.
STAMP=$(mktemp "${WORK}/.pnr-start.XXXXXX")
trap 'rm -f "${STAMP}"' EXIT INT TERM

# ---- the clock this run is for, and where its artifacts live ----------------
# `base` is the design's stated target and nothing else may write there; see the
# --clock-ns note in the header. SDC_EFF is what ORFS actually reads, and every
# number below is derived from IT rather than from the committed file, or a
# variant's pnr-*.txt would report the target's period beside the exploration's
# slack -- two clocks in one record, which is the defect that makes a number
# unreproducible rather than merely wrong.
# One tag per thing this run changes about the committed config; `base` when it
# changes nothing. A run that departs from config.mk and still writes into base/
# overwrites the target's own evidence -- which `--util` did until now.
VARIANT_TAGS=()
SDC_EFF="${SDC}"
TARGET_PS=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${SDC}" | head -1)
if [ -n "${CLOCK_NS}" ]; then
    case "${CLOCK_NS}" in
        ''|*[!0-9.]*|*.*.*) die "--clock-ns wants a number of nanoseconds, got '${CLOCK_NS}'" ;;
    esac
    ps=$(ns_to_ps "${CLOCK_NS}")
    [ "${ps}" -gt 0 ] || die "--clock-ns ${CLOCK_NS} rounds to ${ps} ps — pick a period ORFS can use"
    [ -n "${TARGET_PS}" ] || die "no \`set clk_period\` in ${SDC#"${REPO_DIR}/"} — --clock-ns has nothing to swap"
    # A period swap only when it IS one. `--clock-ns 0.5` against an SDC that
    # already says 500 ps is this design's own target asked for by a redundant
    # flag, and calling that an exploration gets two things wrong at once: the
    # record says the run CHOSE a clock the design is not for — which is read
    # downstream, `scripts/flow_report.py` keys "this exploratory clock" off
    # the banner this variant writes — and the target's own evidence is filed
    # in a variant directory beside base/ rather than in it. Same rule as
    # `--util` below, and for the same reason: a flag that asks for what the
    # config already says has changed nothing, so it must not fragment the
    # evidence.
    if [ "$(awk -v a="${ps}" -v b="${TARGET_PS}" 'BEGIN{print (a==b)?1:0}')" = 1 ]; then
        step "clock    ${CLOCK_NS} ns (${ps} ps) IS this design's target — no swap, no variant"
    else
        VARIANT_TAGS+=("clk${ps}ps")
        mkdir -p "${WORK}/sdc"
        SDC_EFF="${WORK}/sdc/constraint-clk${ps}ps.sdc"
        # A period swap, not a rewrite: everything else in the file -- the I/O budget
        # at 20 % of $clk_period, the port names, current_design -- is scaled or reused
        # verbatim, so the exploration differs from the target in exactly one number.
        # ORFS scrapes `set clk_period` out of THIS file for ABC_CLOCK_PERIOD_IN_PS
        # too, so its synthesis target moves with it and cannot disagree.
        {
            # `#`, not `//`: an SDC is Tcl, and a `//` line is a call to a command
            # named `//`. read_sdc would fail on the comment rather than on anything
            # about the constraints -- caught by dry-running the derivation.
            printf '# GENERATED by hdl/scripts/pnr.sh --clock-ns %s. Do not edit; do not commit.\n' "${CLOCK_NS}"
            printf '# %s with clk_period %s ps -> %s ps. The design TARGET is still\n' \
                "${DESIGN_DIR}/pnr/constraint.sdc" "${TARGET_PS}" "${ps}"
            printf '# %s ps (NDF-owned); this file exists to measure, not to retarget.\n' "${TARGET_PS}"
            sed -E "s/^(set[[:space:]]+clk_period[[:space:]]+)[0-9.]+/\\1${ps}/" "${SDC}"
        } > "${SDC_EFF}"
        grep -qE "^set[[:space:]]+clk_period[[:space:]]+${ps}\$" "${SDC_EFF}" \
            || die "the derived SDC has no 'set clk_period ${ps}' — the swap did not take"
        warn "EXPLORATORY clock ${CLOCK_NS} ns (${ps} ps), not the design's ${TARGET_PS} ps target"
    fi
fi

# Only when it DIFFERS from config.mk. `--util 50` on a config that already says 50
# is the same floorplan, so sending it to a variant directory would fragment the
# evidence for no reason and surprise anyone re-running the documented command.
CFG_UTIL=$(sed -nE 's/^[[:space:]]*export[[:space:]]+CORE_UTILIZATION[[:space:]]*[?]?=[[:space:]]*([0-9.]+).*/\1/p' \
    "${CONFIG}" | head -1)
if [ -n "${UTIL}" ] && [ "${UTIL}" != "${CFG_UTIL}" ]; then
    VARIANT_TAGS+=("u${UTIL}")
    warn "utilisation ${UTIL} %, not config.mk's ${CFG_UTIL} % — this is an exploration"
fi

# The noise sample's source: the design's emitted RTL, elaborated, every non-port
# name permuted and the design re-sorted by the new names, written back as
# Verilog for ORFS to read in place of <top>.v. After `proc`, not before it: a
# permutation made at ORFS's own canonicalize hook (which runs before `proc`)
# was measured to reach nothing -- seeds 1 and 2 synthesised to byte-identical
# netlists -- exactly as it reaches nothing before `proc` in synth.sh.
#
# A design whose config.mk reads its own SystemVerilog through slang (the PULP
# four, TODO #245) has no one netlist to permute and write back: ORFS elaborates
# its hundreds of files itself. Its sample is taken INSIDE that read instead, at
# the same canonicalize hook, but with `proc` first: the hook runs after
# read_slang and `hierarchy -check`, so the design it sees is the base run's own,
# read with the base run's own defines, include path, clock-gate map and slang
# arguments, and the permutation is the last thing that touches it before ORFS
# writes 1_1_yosys_canonicalize.rtlil. A Verilog round trip would have read the
# sample through a different front end from the base run it is a sample of.
# Seeds 1 and 2 must give different netlists; hdl/scripts/synth.sh's slang branch
# records each sample, and scripts/tests/test_noise.py pins the hook's commands.
SCRAMBLE_V=""
SCRAMBLE_TCL=""
if [ -n "${SCRAMBLE_SEED}" ]; then
    case "${SCRAMBLE_SEED}" in
        ''|*[!0-9]*|0) die "--scramble-seed needs a positive integer, got '${SCRAMBLE_SEED}'" ;;
    esac
    if [ "${DESIGN_HAS_IMPL:-0}" != 1 ] && grep -qE '^export SYNTH_HDL_FRONTEND[[:space:]]*\??=[[:space:]]*slang' "${CONFIG}"; then
        grep -q 'SYNTH_CANONICALIZE_TCL' "${CONFIG}" && die "--scramble-seed puts its \
permutation in SYNTH_CANONICALIZE_TCL, and ${DESIGN_DIR}/pnr/config.mk already sets one"
        VARIANT_TAGS+=("noise-s${SCRAMBLE_SEED}")
        mkdir -p "${WORK}/noise"
        SCRAMBLE_TCL="${WORK}/noise/${TOP}-s${SCRAMBLE_SEED}.tcl"
        # `yosys proc`, not `proc`: in ORFS's Tcl a bare `proc` is Tcl's own.
        #
        # PUBLIC STAYS PUBLIC. `rename -scramble-name` gives every name a PRIVATE one
        # ($_<n>_), and yosys treats the two kinds differently (what opt may drop,
        # what `rename -wire` names a cell after); the pyCircuit path is spared by
        # its Verilog round trip, which reads every written name back as public. So
        # the names that were public are marked first and, after the scramble and
        # sort, given public names again in the scrambled order (`rename
        # -enumerate`); private names stay private, and only the order differs from
        # the base run. Measured on cvfpu-fma (docs/ndf-harness D-0055): the base
        # run is NOT a typical order -- 773 µm², where `sort` alone gives 720 and
        # four permuted samples, public names kept or not, 703-739.
        printf '%s\n' \
            "# hdl/scripts/pnr.sh --scramble-seed ${SCRAMBLE_SEED}: a noise sample (TODO #170, #245)" \
            "yosys proc" \
            "yosys setattr -set vlx_noise_pub 1 w:* c:* %u a:port_id %d {n:\$*} %d" \
            "yosys rename -scramble-name -seed ${SCRAMBLE_SEED} w:* c:* %u a:port_id %d" \
            "yosys sort" \
            "yosys rename -enumerate -pattern vlx_n%_ a:vlx_noise_pub" \
            "yosys setattr -unset vlx_noise_pub a:vlx_noise_pub" \
            "yosys sort" > "${SCRAMBLE_TCL}"
        step "noise    seed ${SCRAMBLE_SEED}: every non-port name permuted after slang's read — ${SCRAMBLE_TCL#"${REPO_DIR}/"}"
    else
        [ "${DESIGN_HAS_IMPL:-0}" = 1 ] && [ -f "${BUILD}/${TOP}.v" ] || die "--scramble-seed \
permutes the emitted ${TOP}.v, and ${DESIGN} has none — its config.mk reads its own sources"
        VARIANT_TAGS+=("noise-s${SCRAMBLE_SEED}")
        mkdir -p "${WORK}/noise"
        SCRAMBLE_V="${WORK}/noise/${TOP}-s${SCRAMBLE_SEED}.v"
        # Memory macros the RTL instantiates (gen-rtl.sh's <top>.macros) are read as
        # black boxes from their liberty views, as synth.sh reads them, so the
        # elaboration's -check finds them and write_verilog leaves them out (ORFS
        # reads them from ADDITIONAL_LEFS/LIBS). `memory_collect` after `proc` turns
        # an inferred memory into a cell write_verilog writes: without it the module
        # holding one is skipped, and the permuted netlist silently loses it (h264's
        # dpb and ps). A design with neither reads exactly as before.
        SCRAMBLE_LIBS=""
        if [ -s "${BUILD}/${TOP}.macros" ]; then
            [ -n "${DESIGN_MACRO_VIEWS:-}" ] || die "${DESIGN_BUILD}/${TOP}.macros lists macros and design.yaml names no macro-views:"
            while read -r m; do
                [ -n "${m}" ] || continue
                l="${REPO_DIR}/${DESIGN_MACRO_VIEWS}/lib/${m}.lib"
                [ -f "${l}" ] || die "macro ${m}: no ${DESIGN_MACRO_VIEWS}/lib/${m}.lib"
                SCRAMBLE_LIBS="${SCRAMBLE_LIBS}read_liberty -lib ${l}; "
            done < "${BUILD}/${TOP}.macros"
        fi
        if [ "${DRY}" != 1 ]; then
            "${YOSYS_EXE}" -q -l "${WORK}/noise/${TOP}-s${SCRAMBLE_SEED}.log" -p \
                "${SCRAMBLE_LIBS}read_verilog -sv ${BUILD}/${TOP}.v; hierarchy -top ${TOP} -check; proc; \
memory_collect; rename -scramble-name -seed ${SCRAMBLE_SEED} w:* c:* a:port_id %d; sort; \
write_verilog -noattr ${SCRAMBLE_V}" >/dev/null 2>&1 \
                || die "the permuted netlist could not be written — see ${WORK#"${REPO_DIR}/"}/noise/${TOP}-s${SCRAMBLE_SEED}.log"
        fi
        step "noise    seed ${SCRAMBLE_SEED}: every non-port name permuted — ORFS reads ${SCRAMBLE_V#"${REPO_DIR}/"}"
    fi
fi

VARIANT=base
if [ "${#VARIANT_TAGS[@]}" -gt 0 ]; then
    VARIANT=$(IFS=_; printf '%s' "${VARIANT_TAGS[*]}")
    step "variant  ${VARIANT} — artifacts beside base, which is left untouched"
fi

# gen-rtl.sh's netlist is self-contained since pyCircuit 6 (sv2v folds the
# primitives in), so its filelist normally carries no +incdir+; one that does is
# read out of it rather than named again here, so this cannot drift from what
# actually built. A design whose config.mk carries its own VERILOG_FILES/INCLUDE_DIRS -- the
# SystemVerilog path, where ORFS reads the sources itself through slang -- has no
# pyCircuit filelist and must not be handed an EMPTY one: these travel as make
# COMMAND-LINE arguments, and a command-line assignment beats the makefile's, so
# passing `VERILOG_INCLUDE_DIRS=` would silently erase the include path the
# config just set and the read would stop at the first `include.
INCDIRS=""
if [ -f "${BUILD}/${TOP}.f" ]; then
    INCDIRS=$(grep -oE '^\+incdir\+.*' "${BUILD}/${TOP}.f" 2>/dev/null | sed 's/^+incdir+//' | tr '\n' ' ' || true)
elif grep -q 'VERILOG_INCLUDE_DIRS' "${CONFIG}"; then
    step "sources  from ${DESIGN_DIR}/pnr/config.mk — the design reads its own SystemVerilog"
else
    warn "neither ${DESIGN_BUILD}/${TOP}.f nor VERILOG_INCLUDE_DIRS in config.mk"
fi

# ISSUE_VARIABLES is emptied on the command line. ORFS's variables.mk exports it as ONE
# string holding every make variable and its value, file lists included, for its `make
# vars` bug-report helper (util/generate-vars.sh), which nothing here runs. It grows with
# the checkout's path, and Linux refuses to exec with any single environment string over
# 128 KiB (MAX_ARG_STRLEN): cva6-ara's is ~112 KB in the main checkout and 139 KB in a
# .agents/worktrees/<slug> worktree, where every recipe then died with "/usr/bin/env:
# Argument list too long" (2026-10-06, TODO #113g). A command-line value beats variables.mk's
# `export ... :=`, and the variable stays exported, just empty.
#
# Tool paths travel as make COMMAND-LINE arguments, never as environment: every
# ORFS stage runs through UNSET_AND_MAKE, which unsets ~250 exported variables
# (OPENROAD_EXE and YOSYS_EXE included) and re-passes only COMMAND_LINE_ARGS to
# the sub-make. An exported tool path is silently discarded there and the stage
# falls back to `command -v` on PATH — whatever this shell happens to have, which
# for klayout is how /usr/bin's 0.30.7 shadows the qualified 0.28.12.
# Long stages that can be checkpointed, stopped and resumed (hdl/scripts/longrun.sh,
# TODO #157): with LONGRUN_DMTCP set, every OpenROAD step runs under DMTCP, through a
# wrapper with the settings baked in (UNSET_AND_MAKE would drop them as environment).
# `longrun.sh ls ${WORK}/longrun` lists the steps; re-running a stopped step resumes it.
if [ -n "${LONGRUN_DMTCP:-}" ]; then
    OPENROAD_EXE="$("${HERE}/longrun.sh" wrapper "${OPENROAD_EXE}" "${WORK}/longrun")"
    printf '[pnr] OpenROAD under DMTCP: %s (checkpoint/stop with hdl/scripts/longrun.sh)\n' "${OPENROAD_EXE}" >&2
fi
# ASAP7's corner temperatures as its liberties state them, on the command line:
# ORFS's platforms/asap7/config.mk swaps TC (0C) and BC (25C), and TEMPERATURE
# derives from them. A label at the pinned ORFS -- nothing there reads it -- but
# pnr.txt records it, and it is corrected here rather than in the submodule
# (hdl/scripts/tech-keys.sh orfs_temperature_args, docs/ndf-harness D-0032).
mapfile -t ORFS_TEMP_ARGS < <(orfs_temperature_args "${ORFS}/platforms/asap7")
make_args=(
    -C "${ORFS}"
    DESIGN_CONFIG="${CONFIG}"
    WORK_HOME="${WORK}"
    NUM_CORES="${CORES}"
    OPENROAD_EXE="${OPENROAD_EXE}"
    YOSYS_EXE="${YOSYS_EXE}"
    ISSUE_VARIABLES=
    ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"}
    -j "${JOBS}"
)
[ -n "${INCDIRS}" ] && make_args+=(VERILOG_INCLUDE_DIRS="${INCDIRS% }")
[ -n "${OPENSTA_EXE:-}" ] && make_args+=(OPENSTA_EXE="${OPENSTA_EXE}")
# KLayout -- the GDS merge, 6_1_merge -- runs under a memory cap it cannot
# outgrow (hdl/scripts/klayout-capped.sh, TODO #123): the real binary travels as
# KLAYOUT_BIN, a KLAYOUT* name UNSET_AND_MAKE keeps, and KLAYOUT_CMD, the thing
# ORFS launches, is the wrapper. Always passed: a host with no KLayout at all is
# the wrapper's exit 127 at the merge, with the same words ORFS would have used.
export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"
KLAYOUT_CMD="${HERE}/klayout-capped.sh"
make_args+=(KLAYOUT_CMD="${KLAYOUT_CMD}")
[ -n "${UTIL}" ] && make_args+=(CORE_UTILIZATION="${UTIL}")
# Command line, not environment, and for a second reason beyond UNSET_AND_MAKE:
# config.mk assigns SDC_FILE with `=`, and only a command-line override beats a
# makefile assignment. FLOW_VARIANT is ORFS's own (`?=base`), so passing it is
# what keeps an exploration's odb/logs/reports out of the target's directories.
if [ "${VARIANT}" != base ]; then
    make_args+=(SDC_FILE="${SDC_EFF}" FLOW_VARIANT="${VARIANT}")
fi
[ -n "${SCRAMBLE_V}" ] && make_args+=(VERILOG_FILES="${SCRAMBLE_V}")
[ -n "${SCRAMBLE_TCL}" ] && make_args+=(SYNTH_CANONICALIZE_TCL="${SCRAMBLE_TCL}")
# Everything above is a variable or an option; the goal goes on last, and only on
# the build's own command line. A query that asks make for a variable reuses
# make_vars, never make_args: given `--to synth` (which is how synth.sh calls this
# script) a query over make_args has `synth` as a goal beside its print target and
# runs synthesis to answer it (TODO #144c).
make_vars=("${make_args[@]}")
[ -n "${TO}" ]   && make_args+=("${TO}")

# ── WHICH CORNER(S), ASKED RATHER THAN ASSUMED ─────────────────────
# Setup is worst where the silicon is slow and hold is worst where it is fast, so
# ONE corner cannot answer both and a single-corner run gets one of them right by
# accident. The vendored asap7 platform defaults to `CORNER ?= BC` -- the FF, fast
# liberty -- which made hold incidentally right and every setup number optimistic.
# fir closed at +15 ps that way on 2026-09-18 and its NDF read it as a TT closure.
#
# So both are resolved back OUT of make and reported: CORNER, which the
# single-corner consumers read (yosys maps against LIB_FILES, PWR_NETS_VOLTAGES
# against VOLTAGE), and CORNERS, ORFS's multi-corner list, which is what the STA
# and `repair_timing` actually analyse against. Resolved with a minimal argument
# list rather than "${make_args[@]}" on purpose -- make_args carries the `--to`
# goal, and a query that drags a build target along would place and route to
# answer a question about a variable.
corner_lib() {  # ORFS corner tag -> the name the liberty spells it with
    case "$(printf '%s' "$1" | tr '[:lower:]' '[:upper:]')" in
        TC) printf 'TT' ;; BC) printf 'FF' ;; WC) printf 'SS' ;;
        *)  printf '%s' "$1" ;;
    esac
}
#
# The same query answers the rest of what pnr.txt states about the technology:
# the threshold flavour ORFS resolved (ASAP7_USE_VT, which the platform defaults
# to RVT when a design names none), the temperature ORFS assigns its CORNER, and
# the liberty files each corner reads -- so the record says what ORFS used, not
# what this script would have guessed from config.mk.
CORNER_Q=$(make -C "${ORFS}" DESIGN_CONFIG="${CONFIG}" WORK_HOME="${WORK}" \
                ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"} \
                --eval='print-corner: ; @echo "$(CORNER)|$(VOLTAGE)|$(CORNERS)|$(strip $(VT_LIST))|$(strip $(ASAP7_USE_VT))|$(TEMPERATURE)|$(TC_$(LIB_MODEL)_LIB_FILES)|$(BC_$(LIB_MODEL)_LIB_FILES)|$(WC_$(LIB_MODEL)_LIB_FILES)|$(strip $(REPORT_CORNERS))"' \
                print-corner -s 2>/dev/null | tail -1 || true)
CORNER_EFF=${CORNER_Q%%|*}
CORNER_V=$(printf '%s' "${CORNER_Q}" | cut -d'|' -f2)
CORNERS_EFF=$(printf '%s' "${CORNER_Q}" | cut -d'|' -f3)
VT_EFF=$(printf '%s' "${CORNER_Q}" | cut -d'|' -f4)
# field 5, ASAP7_USE_VT as resolved, is not read: ORFS defaults it, so it
# cannot say who named it -- orfs_vt_source (tech-keys.sh) asks make's database.
CORNER_T=$(printf '%s' "${CORNER_Q}" | cut -d'|' -f6)
# REPORT_CORNERS: corners only REPORTED beside the ones in CORNERS -- read by the
# per-corner STA of the finished layout below and by nothing that optimises.
# The slow corner sits here: TT decides setup, and SS's slack is stated beside it.
REPORT_CORNERS_EFF=$(printf '%s' "${CORNER_Q}" | cut -d'|' -f10)
# corner_libfiles <TT|FF|SS> — the liberty files ORFS reads for that corner.
corner_libfiles() {
    case "$1" in
        TT) printf '%s' "${CORNER_Q}" | cut -d'|' -f7 ;;
        FF) printf '%s' "${CORNER_Q}" | cut -d'|' -f8 ;;
        SS) printf '%s' "${CORNER_Q}" | cut -d'|' -f9 ;;
    esac
}

# Which corner BOUNDS each check, which is the only thing worth reporting. With
# several corners defined OpenSTA's max analysis reports the worst setup across
# all of them and its min analysis the worst hold, so the slowest library bounds
# setup and the fastest bounds hold. Ordered SS slower than TT slower than FF.
SETUP_CORNER="" HOLD_CORNER=""
if [ -n "${CORNERS_EFF}" ]; then
    for c in ${CORNERS_EFF}; do
        l=$(corner_lib "${c}")
        case "${l}" in
            SS) SETUP_CORNER=SS ;;
            TT) [ "${SETUP_CORNER}" = SS ] || SETUP_CORNER=TT ;;
            FF) [ -n "${SETUP_CORNER}" ] || SETUP_CORNER=FF ;;
        esac
        case "${l}" in
            FF) HOLD_CORNER=FF ;;
            TT) [ "${HOLD_CORNER}" = FF ] || HOLD_CORNER=TT ;;
            SS) [ -n "${HOLD_CORNER}" ] || HOLD_CORNER=SS ;;
        esac
    done
    step "corner   setup ${SETUP_CORNER} · hold ${HOLD_CORNER} — ORFS corners '${CORNERS_EFF}', map ${CORNER_EFF}/${CORNER_V}V"
    [ -z "${REPORT_CORNERS_EFF}" ] || step "         reported beside them, not optimised against: '${REPORT_CORNERS_EFF}'"
    [ "${HOLD_CORNER}" = FF ] || warn "hold is analysed at ${HOLD_CORNER}, not at a fast corner — it is not bounded here"
elif [ -n "${CORNER_EFF}" ]; then
    SETUP_CORNER=$(corner_lib "${CORNER_EFF}")
    HOLD_CORNER="${SETUP_CORNER}"
    warn "ONE corner (${CORNER_EFF} = ${SETUP_CORNER}, ${CORNER_V}V): setup AND hold are both read at it."
    warn "  Setup is bounded by the SLOW corner and hold by the FAST one, so at most one"
    warn "  of the two numbers below means anything. Declare both with \`export CORNERS = tc bc\`"
    warn "  in the design's pnr/config.mk."
    [ "${SETUP_CORNER}" = TT ] || warn "  ${SETUP_CORNER} is also not the typical case, so the figures are not a typical-part view."
else
    warn "the ORFS corner could not be resolved — this run's timing numbers"
    warn "  will not say which library produced them"
fi

# ── AND REFUSED, NOT MERELY REPORTED, WHEN IT IS THE FAST ONE ──────
# A warning was not enough: fir and cva6-ara both ran synthesis and P&R at the
# platform's `CORNER ?= BC` with nothing in the run saying so. The
# FF liberty is the corner HOLD is checked at and nothing else, so two things
# are errors rather than advice. CORNER is what ORFS's own yosys maps against and
# what the resizer sizes with, so it must be TC -- the typical case every NDF
# CON-TECH-* clause states. And the corner that bounds SETUP must not be FF; SS
# is allowed, being a stricter setup view, not an optimistic one. FF belongs in
# `CORNERS`, beside tc, where OpenSTA's min analysis reads hold at it. A design
# with no `export CORNER` line inherits BC and lands here, which is the point: a
# new design cannot take the fast corner by omission.
if [ -n "${CORNER_EFF}" ]; then
    [ "$(corner_lib "${CORNER_EFF}")" = TT ] \
        || die "CORNER resolves to ${CORNER_EFF} ($(corner_lib "${CORNER_EFF}")) — synthesis and P&R must map
     at TT. Add \`export CORNER = TC\` to ${CONFIG#"${REPO_DIR}/"}; the fast corner
     belongs in \`export CORNERS = tc bc\`, where only hold is read at it"
    [ "${SETUP_CORNER}" != FF ] \
        || die "setup is bounded by the FF corner (ORFS corners '${CORNERS_EFF}') — FF is a hold view
     only. Put tc (or wc) in \`CORNERS\` in ${CONFIG#"${REPO_DIR}/"}"
fi

step "design   ${DESIGN} · top ${TOP} · clock ${CLOCK_NS:-${DESIGN_CLOCK_NS:-?}} ns"
step "config   ${CONFIG#"${REPO_DIR}/"}"
step "sdc      ${SDC_EFF#"${REPO_DIR}/"}"
step "work     ${WORK#"${REPO_DIR}/"}  (the submodule stays clean)"
step "make     make ${make_args[*]}"

if [ "${DRY}" = 1 ]; then step "--dry-run: stopping"; exit 0; fi

# ── A CACHED klayout.lyt CAN OUTLIVE THE LIBRARY IT NAMES ─────────────────
# ORFS generates <objects>/klayout.lyt with the standard-cell LEF written into
# it, and its make rule depends on the TECH lef alone -- $(SC_LEF) reaches the
# recipe but is not a prerequisite. So a build root that switched threshold
# flavour keeps a .lyt naming the old library, and make has no reason to think
# it stale. Everything downstream of it still runs: place, route and STA all use
# OpenROAD's own database and close normally, and only the final GDS merge
# fails, because KLayout reads the routed DEF's `..._SL` macros through an RVT
# LEF. `def2stream` then says `Macro not found in LEF file` and the run has a
# full set of timing numbers and no layout.
#
# Measured here on 2026-09-18, switching this design from RVT to SLVT: a
# klayout.lyt from an RVT run three weeks earlier, a clean route, and no GDS.
# Dropping the stale file is enough -- make regenerates it from the current
# SC_LEF -- and it is dropped rather than patched because it is a generated
# object in our own WORK_HOME, never anything in the vendored submodule.
sc_lef=$(make "${make_vars[@]}" --eval='print-sc-lef: ; @echo $(SC_LEF)' \
             print-sc-lef -s 2>/dev/null | tail -1 || true)
if [ -n "${sc_lef}" ]; then
    for lyt in "${WORK}"/objects/*/"${TOP}"/"${VARIANT}"/klayout.lyt; do
        [ -f "${lyt}" ] || continue
        if ! grep -qF "$(basename "${sc_lef}")" "${lyt}"; then
            warn "${lyt#"${REPO_DIR}/"} names a different standard-cell LEF than"
            warn "  ${sc_lef#"${REPO_DIR}/"} — regenerating it, or the GDS merge reads the wrong library"
            rm -f "${lyt}"
        fi
    done
fi

t0=${SECONDS}
set +e
make "${make_args[@]}"
rc=$?
set -e
secs=$((SECONDS - t0))

# The submodule must be untouched. This is the invariant TODO #15 established and
# the one a P&R flow is most likely to break, so it is checked rather than trusted.
dirty=$(git -C "${OPENROAD_ROOT}" status --porcelain 2>/dev/null | head -5 || true)
[ -z "${dirty}" ] || { warn "the ORFS submodule is no longer clean:"; printf '%s\n' "${dirty}" >&2; }

# A GDS on disk is not evidence THIS run made one. The first version of this script
# reported "GDS ... 5.3M in 1s" for a run that died in yosys after 0.4 s, because a
# previous run had left the file behind -- a false success of exactly the kind the
# rest of this flow exists to prevent. Compare against the marker written at start.
gds="${WORK}/results/asap7/${TOP}/${VARIANT}/6_final.gds"
if [ ! -f "${gds}" ]; then
    # Only when the whole flow was asked for. `--to synth` reaching synth and no
    # further is the run doing what it was told, and warning that it "did not
    # reach finish" reads as a failure of a run that had no such ambition.
    [ -n "${TO}" ] || warn "no 6_final.gds after ${secs}s — the flow did not reach finish"
elif [ "${gds}" -nt "${STAMP}" ]; then
    step "GDS      ${gds#"${REPO_DIR}/"} ($(du -h "${gds}" | cut -f1)) in ${secs}s"
else
    warn "6_final.gds exists but is OLDER than this run ($(date -r "${gds}" '+%H:%M')) — it is"
    warn "  a leftover from a previous attempt, not something this run produced."
fi

for r in 6_finish.rpt 5_route_drc.rpt; do
    f="${WORK}/reports/asap7/${TOP}/${VARIANT}/${r}"
    [ -f "${f}" ] && step "report   ${r}: $(wc -l < "${f}") lines"
done

# ---- pnr.txt: the numbers, written down once, with their caveats attached ----
#
# flow_report.py renders <build>/pnr/pnr.txt instead of forming a second opinion
# from the console, the same contract synth.sh's area.txt keeps. The file is
# DERIVED from ORFS's own reports, so it is written only while those reports are
# a coherent set: 6_finish.rpt present, no earlier stage rebuilt after it, GDS on
# disk. Anything less and the file is removed rather than left to describe
# artifacts that no longer exist — a stale pnr.txt is how a flow report once
# quoted 477 µm² for a run whose own reports said 386.
RPT_DIR="${WORK}/reports/asap7/${TOP}/${VARIANT}"
LOG_DIR="${WORK}/logs/asap7/${TOP}/${VARIANT}"
# pnr.txt is the design's stated target and flow_report.py reads that name only.
# An exploration writes pnr-<variant>.txt, so a --clock-ns run can never become
# the number the flow report publishes -- the failure that made this file
# tool-written in the first place was a stale pnr.txt outliving its own run.
PNR_TXT="${WORK}/pnr.txt"
[ "${VARIANT}" = base ] || PNR_TXT="${WORK}/pnr-${VARIANT}.txt"
finish_rpt="${RPT_DIR}/6_finish.rpt"
newest_pre=$(ls -t "${LOG_DIR}"/[1-5]_*.log 2>/dev/null | head -1 || true)

coherent=1
[ -f "${finish_rpt}" ] && [ -f "${gds}" ] || coherent=0
[ -n "${newest_pre}" ] && [ "${newest_pre}" -nt "${finish_rpt}" ] && coherent=0

# Did THIS invocation do the work, or did make find everything up to date? The
# GDS cannot answer that: `6_1_merge` re-copies it in seconds, so a no-op re-run
# leaves a GDS newer than the start marker and would record its own 13 s as the
# cost of a 74-minute route. Judge by the route log, the expensive stage nothing
# refreshes cheaply. (Same defect class as the stale-GDS one above -- a number
# this run did not produce -- which is why it is tested and not assumed.)
route_log="${LOG_DIR}/5_2_route.log"
did_work=0
[ -f "${route_log}" ] && [ "${route_log}" -nt "${STAMP}" ] && did_work=1

# What the artifacts on disk actually cost, from ORFS's OWN per-stage accounting
# rather than from this invocation's clock. genElapsedTime.py reads the stage logs,
# so the number is a property of the run that produced them and survives any number
# of no-op re-runs -- where carrying the previous pnr.txt's value forward would
# propagate whatever the last incremental call happened to write. Same principle as
# reading +incdir+ out of the .f file: use the tool's record, do not restate it.
orfs_total=$("${PYTHON:-python3}" "${ORFS}/util/genElapsedTime.py" -d "${LOG_DIR}" 2>/dev/null \
    | sed -nE 's/^Total[[:space:]]+([0-9]+)[[:space:]]+.*/\1/p' | head -1 || true)

# ---- setup and hold PER CORNER, not only the worst of them -----------------
#
# 6_finish.rpt's `worst slack max` and `tns max` are each the worst over every
# corner in CORNERS (tc bc: TT's), and the corners only REPORTED -- the slow
# one, in REPORT_CORNERS -- are in no report at all. corner-sta.tcl reads the
# finished layout once more, through ORFS's own `run` target and this run's own
# make variables with CORNERS widened by REPORT_CORNERS for that one STA, and
# prints each corner's setup and hold worst slack and TNS. The layout was
# optimised against CORNERS alone; the widening changes what is read, not what
# was built. Absent rows, never guessed ones, when it cannot: the report then
# says the per-corner split was not measured.
CORNER_STA=""
if [ "${coherent}" = 1 ] && [ -n "${CORNERS_EFF}" ]; then
    sta_log="${LOG_DIR}/corners.log"
    rm -f "${sta_log}"
    sta_corners="${CORNERS_EFF}"
    for c in ${REPORT_CORNERS_EFF}; do
        case " ${sta_corners} " in *" ${c} "*) ;; *) sta_corners="${sta_corners} ${c}" ;; esac
    done
    if make "${make_vars[@]}" CORNERS="${sta_corners}" \
            RUN_SCRIPT="${HERE}/corner-sta.tcl" RUN_LOG_NAME_STEM=corners run \
           > "${WORK}/corners-${VARIANT}.make.log" 2>&1 \
       && grep -q '^corner_sta_done' "${sta_log}" 2>/dev/null; then
        CORNER_STA=$(grep -E $'^corner_sta\t' "${sta_log}" || true)
        step "corners  $(printf '%s\n' "${CORNER_STA}" | awk -F'\t' '{ printf "%s%s setup %s ps", s, $2, $3; s = " · " }')"
    else
        warn "per-corner STA did not finish (${sta_log#"${REPO_DIR}/"}); pnr.txt states only the worst corner"
    fi
fi

if [ "${coherent}" = 1 ]; then
    # ASAP7's liberty is in picoseconds, so every slack ORFS prints is ps;
    # convert once here so pnr.txt and synth/area.txt carry the same unit.
    wns_ps=$(sed -nE 's/^worst slack max +(-?[0-9.]+).*/\1/p' "${finish_rpt}" | head -1)
    tns_ps=$(sed -nE 's/^tns max +(-?[0-9.]+).*/\1/p' "${finish_rpt}" | head -1)
    # ORFS prints one `<clock> period_min = P fmax = F` line per clock, and the
    # first line is not the one the worst slack belongs to: serial-link's first
    # clock, clk, read 2333.9 MHz while its -205 ps worst slack was clk_sl's
    # (705 ps = its 500 ps target + 205). The figure is the clock with the
    # longest period_min -- the one that limits the design -- and pnr.txt names
    # it; every clock's figure is kept beside it.
    fmax_line=$(awk '$2 == "period_min" && $3 == "=" && $5 == "fmax" && $4 + 0 > 0 \
        { if ($4 + 0 > best) { best = $4 + 0; line = $1 " " $7 } } END { print line }' \
        "${finish_rpt}")
    fmax=${fmax_line#* }
    fmax_clock=${fmax_line%% *}
    fmax_clocks=$(awk '$2 == "period_min" && $3 == "=" && $5 == "fmax" && $4 + 0 > 0 \
        { printf "%s%s=%s", sep, $1, $7; sep = " " }' "${finish_rpt}")
    area_util=$(sed -nE 's/^Design area ([0-9.]+) um\^2 ([0-9.]+)% utilization\.?$/\1 \2/p' \
        "${LOG_DIR}/6_report.log" 2>/dev/null | tail -1 || true)
    period=$(sed -nE 's/^set[[:space:]]+clk_period[[:space:]]+([0-9.]+).*/\1/p' "${SDC_EFF}" | head -1)
    # An absent 5_route_drc.rpt is no DRC answer at all, not zero violations: the
    # row is left out, and the gate below names the axis as unreported. (A clean
    # route writes the file empty, so existence is the test.)
    drc=""
    [ -f "${RPT_DIR}/5_route_drc.rpt" ] \
        && drc=$(grep -c 'violation type:' "${RPT_DIR}/5_route_drc.rpt" || true)
    {
        printf '# %s placed and routed on ASAP7 by hdl/scripts/pnr.sh, through ORFS.\n' "${TOP}"
        printf '# POST-ROUTE, and therefore real in a way the synthesis numbers are not --\n'
        printf '# but NOT signoff: no LVS, no independent DRC, no gate-level simulation of\n'
        printf '# the routed netlist (TODO #28). These are ORFS'\''s own numbers, unchecked.\n'
        printf '# Slack is converted from the picoseconds the ASAP7 liberty reports, so this\n'
        printf '# file and synth/area.txt carry the same unit.\n'
        # The front end that emitted the design: pyCircuit (6: the version stays
        # in the line), or Spire for a run of the design's rtl-spire: block.
        if [ "${DESIGN_HDL:-}" = spire ]; then
            _fe="Spire" _fe_root="${SPIRE_ROOT}"
        else
            _fe="pyCircuit 6" _fe_root="${PYCIRCUIT_ROOT}"
        fi
        printf '# provenance: this repository %s%s + %s %s at P&R time -- a GDS labelled\n' \
            "$(git -C "${REPO_DIR}" rev-parse --short HEAD 2>/dev/null || echo '?')" \
            "$([ -n "$(git -C "${REPO_DIR}" status --porcelain 2>/dev/null | head -1)" ] && echo '-dirty')" \
            "${_fe}" "$(git -C "${_fe_root}" rev-parse --short HEAD 2>/dev/null || echo '?')"
        printf '# with one commit of the two is unreproducible.\n'
        # A noise sample alone keeps the design's own clock: its variant is not an
        # exploration, and the banner below would be false on it.
        if [ -n "${SCRAMBLE_SEED}" ]; then
            printf '# A NOISE SAMPLE (--scramble-seed %s, TODO #170) -- not the design result.\n' "${SCRAMBLE_SEED}"
            printf '# The same logic with every non-port name permuted before ORFS read it;\n'
            printf '# its spread over seeds is the floor scripts/noise.py records, not a figure to quote.\n'
        fi
        if [ "${VARIANT}" != base ] && [ "${VARIANT}" != "noise-s${SCRAMBLE_SEED}" ]; then
            printf '# EXPLORATORY CLOCK, not this design'\''s target. The clock below is %s ps,\n' "${period}"
            printf '# swapped in by --clock-ns; %s/pnr/constraint.sdc still says %s ps and\n' "${DESIGN_DIR}" "${TARGET_PS}"
            printf '# the NDF still owns that number. Quote this run as "closes at X", never\n'
            printf '# as "meets its target" -- it was not asked to.\n'
        fi
        if [ "${did_work}" = 0 ]; then
            printf '# INCREMENTAL RE-RUN: make found the routed artifacts up to date, so this\n'
            printf '# invocation did not place or route. The numbers describe what is on disk,\n'
            printf '# and `seconds` is ORFS own accounting for the run that produced them --\n'
            printf '# this call itself took %s s.\n' "${secs}"
        fi
        printf '#\n'
        [ -n "${SCRAMBLE_SEED}" ] && printf 'scramble_seed\t%s\n' "${SCRAMBLE_SEED}"
        printf 'orfs_target\t%s\n' "${TO:-finish}"
        # The corners, spelled the way the LIBERTY spells them rather than the way
        # ORFS labels them, so these rows and power.txt's `corner` row are the
        # same vocabulary and a reader can see whether the legs agree. Two rows
        # because setup and hold are bounded by different corners and one row
        # claiming a single one would be false on a multi-corner run: `corner` is
        # the corner every SETUP figure below (slack, TNS, Fmax) belongs to, and
        # `hold_corner` the one hold_violations was counted at.
        #
        # `corner` and the rows tech_keys writes with it (hdl/scripts/tech-keys.sh)
        # are the SETUP corner's: its liberty, its voltage and temperature as that
        # liberty states them, and the Vt ORFS resolved. synth/area.txt and
        # power.txt carry the same rows, which is how the report sees two legs
        # that mapped against different libraries.
        if [ -n "${SETUP_CORNER}" ]; then
            # shellcheck disable=SC2046  # the liberty list is space-separated paths
            tech_keys "${VT_EFF%% *}" "${SETUP_CORNER}" "$(orfs_corner_of "${SETUP_CORNER}")" \
                $(corner_libfiles "${SETUP_CORNER}")
            printf 'vt_from\t%s\n' "$(orfs_vt_source "${ORFS}" "${CONFIG}" "${WORK}" "${REPO_DIR}" \
                ${ORFS_TEMP_ARGS[@]+"${ORFS_TEMP_ARGS[@]}"})"
            [ "${VT_EFF}" = "${VT_EFF%% *}" ] || printf 'vt_list\t%s\n' "${VT_EFF}"
        fi
        [ -n "${HOLD_CORNER}" ]  && printf 'hold_corner\t%s\n' "${HOLD_CORNER}"
        if [ -n "${HOLD_CORNER}" ] && [ "${HOLD_CORNER}" != "${SETUP_CORNER}" ]; then
            # shellcheck disable=SC2046
            hold_pvt=$(liberty_pvt $(corner_libfiles "${HOLD_CORNER}" | cut -d' ' -f1))
            printf 'hold_voltage_v\t%s\n' "${hold_pvt%% *}"
            hold_pvt=${hold_pvt#* }
            printf 'hold_temperature_c\t%s\n' "${hold_pvt%% *}"
        fi
        # ORFS's own spelling of the corner set and of CORNER's conditions. Kept
        # apart from voltage_v/temperature_c: ORFS's asap7 config gives TC 0C
        # where the TT liberty says 25 C, and the liberty is what the cells mean.
        # Since ORFS_TEMP_ARGS the two agree; a record where they do not is a run
        # from before the override, and the report says so.
        [ -n "${CORNER_EFF}" ]  && printf 'orfs_map_corner\t%s\n' "${CORNER_EFF}"
        [ -n "${CORNERS_EFF}" ] && printf 'orfs_corners\t%s\n' "${CORNERS_EFF}"
        [ -n "${CORNER_V}" ]    && printf 'orfs_voltage_v\t%s\n' "${CORNER_V}"
        [ -n "${CORNER_T}" ]    && printf 'orfs_temperature\t%s\n' "${CORNER_T}"
        # ORFS's summed stage time when it is readable; this invocation's clock only
        # as a fallback, and never as the headline for work it did not do.
        if [ -n "${orfs_total}" ]; then
            printf 'seconds\t%s\n' "${orfs_total}"
        elif [ "${did_work}" = 1 ]; then
            printf 'seconds\t%s\n' "${secs}"
        fi
        printf 'invocation_s\t%s\n' "${secs}"
        # Peak RSS of the dominant stage, TritonRoute's own accounting. This is the
        # number that decides whether a host can run this design at all: a large
        # top module was killed twice at 60 GiB before it routed under a 72 GiB budget.
        rpeak=$(sed -nE 's/.*peak = ([0-9.]+) \(MB\).*/\1/p' "${route_log}" 2>/dev/null \
            | sort -n | tail -1 || true)
        [ -n "${rpeak}" ] && printf 'route_peak_mb\t%s\n' "${rpeak}"
        [ -n "${period}" ]    && printf 'clock_period_ps\t%s\n' "${period}"
        # The floorplan this was BUILT for, beside the one it ACHIEVED below.
        # `--util` overrides config.mk, so without this the record cannot say
        # which floorplan produced the GDS — same argument as the two commits.
        printf 'core_utilization_requested\t%s\t%s\n' \
            "${UTIL:-$(sed -nE 's/^[[:space:]]*export[[:space:]]+CORE_UTILIZATION[[:space:]]*[?]?=[[:space:]]*([0-9.]+).*/\1/p' "${CONFIG}" | head -1)}" \
            "$([ -n "${UTIL}" ] && echo '--util' || echo 'config.mk')"
        [ -n "${area_util}" ] && printf 'design_area_um2\t%s\n' "${area_util%% *}"
        [ -n "${area_util}" ] && printf 'utilization_pct\t%s\n' "${area_util##* }"
        [ -n "${wns_ps}" ] && printf 'setup_slack_ns\t%s\n' \
            "$(awk -v v="${wns_ps}" 'BEGIN{printf "%.3f", v/1000.0}')"
        [ -n "${tns_ps}" ] && printf 'tns_ns\t%s\n' \
            "$(awk -v v="${tns_ps}" 'BEGIN{printf "%.3f", v/1000.0}')"
        # Each corner's own figures beside the worst-of-all above, keyed by the
        # liberty's spelling (`setup_slack_ns_tt`, `_ss`, `hold_slack_ns_ff`), and
        # `deciding_corner`: the corner that bounds setup among CORNERS -- the one
        # the layout was optimised against and setup_slack_ns/tns_ns/fmax_mhz
        # belong to -- never a REPORT_CORNERS one, however much worse its slack.
        # A figure the STA could not give (`?`, or `inf` for an unconstrained
        # check) has no row.
        if [ -n "${CORNER_STA}" ]; then
            while IFS=$'\t' read -r _ c sws stns hws htns; do
                l=$(corner_lib "${c}" | tr '[:upper:]' '[:lower:]')
                for kv in "setup_slack_ns:${sws}" "tns_ns:${stns}" "hold_slack_ns:${hws}" "hold_tns_ns:${htns}"; do
                    case "${kv#*:}" in ''|'?'|inf) continue ;; esac
                    printf '%s_%s\t%s\n' "${kv%%:*}" "${l}" \
                        "$(awk -v v="${kv#*:}" 'BEGIN{printf "%.3f", v/1000.0}')"
                done
            done <<< "${CORNER_STA}"
            [ -n "${SETUP_CORNER}" ] && printf 'deciding_corner\t%s\n' "${SETUP_CORNER}"
            [ -n "${REPORT_CORNERS_EFF}" ] && printf 'reported_corners\t%s\n' \
                "$(for c in ${REPORT_CORNERS_EFF}; do corner_lib "${c}"; printf ' '; done | sed 's/ $//')"
            printf 'corners_measured\t%s\n' "$(printf '%s\n' "${CORNER_STA}" | cut -f2 \
                | while read -r c; do corner_lib "${c}"; printf ' '; done | sed 's/ $//')"
        fi
        # fmax_mhz is ORFS's report_clock_min_period, and that is EXACTLY
        # 1/(clock_period - worst_slack) -- verified on four runs across two designs.
        # So it inherits the target twice over and is NOT comparable between two runs
        # with different clock_period_ps:
        #   * the optimiser stops once it meets T, so a slack target buys a slower
        #     circuit (fir: worst-path arrival 1376 ps at T=2000, 2578 ps at T=8000,
        #     same netlist); and
        #   * where the critical endpoint is an output PORT and the SDC budgets I/O as
        #     a FRACTION of the period -- which designs/*/pnr/constraint.sdc does, at 20 %
        #     -- required time is 0.8*T, so period_min = 0.2*T + arrival and a slacker
        #     clock charges the design for a board model that does not exist.
        #     Measured on a port-critical design: arrival 7554.89 ps at T=1000 against
        #     7599.56 at T=8000, a 0.6 % difference, reported as 128.95 MHz against 108.70.
        # To compare designs or runs, compare `arrival` on a register-to-register path
        # with the I/O budget fixed in absolute picoseconds. Comparing fmax_mhz across
        # targets measures the SDC, not the silicon.
        # So it is labelled as what it is: fmax_basis says it is the target minus
        # the slack, not a maximum anything searched for, and fmax_clock which
        # clock it is; the corner is `corner` above.
        if [ -n "${fmax}" ]; then
            printf 'fmax_mhz\t%s\n' "${fmax}"
            printf 'fmax_clock\t%s\n' "${fmax_clock}"
            printf 'fmax_basis\ttarget-minus-slack\n'
            [ "${fmax_clocks}" != "${fmax_clock}=${fmax}" ] \
                && printf 'fmax_clocks\t%s\n' "${fmax_clocks}"
        fi
        [ -n "${drc}" ] && printf 'drc_violations\t%s\n' "${drc}"
        for k in setup hold; do
            v=$(sed -nE "s/^${k} violation count +([0-9]+).*/\1/p" "${finish_rpt}" | head -1)
            [ -n "${v}" ] && printf '%s_violations\t%s\n' "${k}" "${v}"
        done
        for k in slew fanout cap; do
            v=$(sed -nE "s/^max ${k} violation count +([0-9]+).*/\1/p" "${finish_rpt}" | head -1)
            [ -n "${v}" ] && printf 'max_%s_violations\t%s\n' "${k}" "${v}"
        done
        printf 'gds_bytes\t%s\n' "$(stat -c %s "${gds}")"
        printf 'gds\t%s\n' "${gds#"${REPO_DIR}/"}"
    } > "${PNR_TXT}"
    step "numbers  ${PNR_TXT#"${REPO_DIR}/"}"
elif [ -f "${PNR_TXT}" ]; then
    warn "removing ${PNR_TXT#"${REPO_DIR}/"} — the ORFS reports it summarised are gone or superseded"
    rm -f "${PNR_TXT}"
fi

# ---- the gate: ROUTED is not CLOSED (TODO #71) ------------------------------
#
# ORFS reaching `finish` means the design routed. It does not mean the design met
# anything, and `make` cannot tell the two apart: it exits 0 for a GDS with 1 691
# setup violations exactly as it does for one with none. That is how this flow
# printed a green `pnr` row for a top module whose own pnr.txt led with WNS
# -6.755 ns against a 1 ns target -- every file honest, and the one line a reader
# skims saying `ok`. A green stage is the strongest claim the flow makes, and
# nothing here was entitled to make it.
#
# So the constraint counts decide the exit code, read back out of PNR_TXT rather
# than from the variables that wrote it: the gate and the report then rest on the
# same bytes by construction and cannot drift into disagreeing about whether this
# run closed.
#
# ALL SIX AXES ORFS ITSELF MEASURED -- setup, hold, DRC, slew, fanout, cap -- not
# setup alone. Gating on setup while the file records five more would imply the
# other five were checked, which is the objection #71 raised against its own
# sketch. What is still NOT checked is unchanged and still stated in pnr.txt's
# header and in `signoff`'s MISSING row: no LVS, no independent DRC, no
# gate-level simulation of the routed netlist (TODO #28). This gate makes `pnr`
# honest about the constraints ORFS checked; it does not make `pnr` signoff.
#
# EXIT 2, NOT 1. `flow.sh` lists `pnr` in PARTIAL_STAGES, so this records PARTIAL
# and the run carries on to exit 3. The stage produced a real GDS and a real
# measurement -- what it cannot say is that this is the design at its target
# clock, which is part of its deliverable and not all of it. Same split lec.sh
# keeps between a module disproven (1, a finding) and one that never converged
# (2, an unanswered question), and the reason `pnr` must not simply FAIL: halting
# the run to report one thing throws away the rest of the board.
#
# EXPLORATIONS ARE GATED TOO. `--clock-ns 8` asks "does it close at 8 ns?" and a
# non-zero exit is that question's answer, not a failure of the script. A sweep
# that walks several clocks should therefore read the code rather than run under
# `set -e` -- 2 is the interesting result, not the accident.
gate_verdict=ok
if [ "${coherent}" = 1 ]; then
    unmet=()
    while IFS=$'\t' read -r k v _; do
        case "${k}" in *_violations) ;; *) continue ;; esac
        if [ -n "${v}" ] && [ "${v}" != 0 ]; then
            unmet+=("${k%_violations}: ${v} violation(s)")
        fi
    done < <(grep -v '^#' "${PNR_TXT}")
    # The worst slack as well as the count. 6_finish.rpt does not always print a
    # `setup violation count` line -- it is absent when the count is zero, and a
    # report that changes shape is exactly what a gate must not depend on -- while
    # a negative worst slack is the headline number either way. Only added when
    # `setup` is not already named, or one axis would be reported twice.
    gate_wns=$(sed -nE 's/^setup_slack_ns\t(-?[0-9.]+).*/\1/p' "${PNR_TXT}" | head -1)
    case "${gate_wns}" in
        -*) grep -q '^setup:' <<<"$(printf '%s\n' "${unmet[@]:-}")" \
                || unmet+=("setup: worst slack ${gate_wns} ns") ;;
    esac
    # An axis with no row was not measured, and "met" is not a claim an absent
    # line supports: a missing 5_route_drc.rpt, or a 6_finish.rpt without the
    # hold/slew/fanout/cap count, is an unanswered question about that axis. Setup
    # is answered by either its count or its worst slack.
    for a in setup hold drc max_slew max_fanout max_cap; do
        grep -q "^${a}_violations"$'\t' "${PNR_TXT}" && continue
        [ "${a}" = setup ] && [ -n "${gate_wns}" ] && continue
        unmet+=("${a#max_}: not reported — no count in ORFS's reports, so not known to be met")
    done

    # The period this invocation was measured at -- the variant's under
    # --clock-ns, the target's otherwise -- read from the record both verdicts
    # rest on. Not ${TARGET_PS}: that is the committed SDC's, and a closed
    # --clock-ns exploration announced at it names a period that did not run
    # (P-0021). No row is `?`, not the target.
    gate_period=$(sed -nE 's/^clock_period_ps\t([0-9.]+).*/\1/p' "${PNR_TXT}" | head -1)

    # A non-negative slack CLOSES only outside the design's measured noise floor
    # of that slack, at the corner it was read at (scripts/noise.py closure): a
    # margin no larger than how far the slack moves when only the names move has
    # measured the tool. Inside it is unmet, like a negative slack; no floor is
    # met, and the record says the floor is unmeasured. The rows go into pnr.txt
    # so the board and the ledger read this verdict rather than re-deriving it.
    # A noise sample is not judged against the floor it is measuring.
    # PNR_NOISE_FILE names a floor other than the design's noise.yaml (the tests).
    if [ -z "${SCRAMBLE_SEED}" ]; then
        crc=0
        closure_rows=$("${PYTHON:-python3}" "${REPO_DIR}/scripts/noise.py" closure \
                           --design "${DESIGN}" --record "${PNR_TXT}" \
                           ${PNR_NOISE_FILE:+--noise "${PNR_NOISE_FILE}"} 2>/dev/null) || crc=$?
        if [ "${crc}" = 0 ] || [ "${crc}" = 2 ]; then
            printf '%s\n' "${closure_rows}" >> "${PNR_TXT}"
            said=$(printf '%s\n' "${closure_rows}" | sed -nE 's/^closure_said\t//p')
            case "$(printf '%s\n' "${closure_rows}" | sed -nE 's/^closure\t//p')" in
                inside-noise)     unmet+=("setup: ${said}") ;;
                floor-unmeasured) warn "${said}" ;;
            esac
        else
            warn "scripts/noise.py closure could not judge ${PNR_TXT#"${REPO_DIR}/"} (exit ${crc})"
        fi
    fi

    if [ "${#unmet[@]}" -gt 0 ]; then
        warn "${TOP} ROUTED but did not CLOSE at ${gate_period:-?} ps — ${#unmet[@]} constraint axis(es) unmet:"
        for u in "${unmet[@]}"; do warn "  ${u}"; done
        warn "the GDS is real and its numbers are in ${PNR_TXT#"${REPO_DIR}/"};"
        warn "  \"meets its ${gate_period:-?} ps target\" is not a claim this run supports."
        gate_verdict=PARTIAL
    else
        step "closed   every constraint ORFS measured is met at ${gate_period:-?} ps (setup, hold, DRC, slew, fanout, cap)"
        gate_corner=$(awk -F'\t' '$1 == "deciding_corner" { d = $2 } $1 == "corner" && c == "" { c = $2 }
                         END { print (d != "" ? d : c) }' "${PNR_TXT}")
        [ -n "${gate_corner}" ] && step "         setup decided at ${gate_corner}; ${said:-the noise floor was not judged}"
        step "         still NOT signoff — no LVS, no independent DRC, no gate-level sim (TODO #28)"
    fi
elif [ -z "${TO}" ]; then
    # Asked for the whole flow, `make` said it succeeded, and there is no coherent
    # set of reports to judge. That is the same shape of answer as a violation --
    # the stage ran and cannot say whether the design closed -- so it must not be
    # green either. `--to <stage>` is excluded: a run that asked for part of the
    # flow got what it asked for.
    warn "no coherent 6_finish.rpt + GDS to judge — this run cannot say whether ${TOP} closed"
    gate_verdict=PARTIAL
fi

# `make`'s own failure outranks the gate: a run that died in placement has no
# numbers to judge and its failure is the finding, not a missing constraint
# report. It is a FAIL whatever make's code: GNU make exits 2 on any error, and
# passed through, that 2 read as PARTIAL -- "routed, did not close" -- on the
# board, and --relax-clock took it for a clock to relax rather than an error.
if [ "${rc}" != 0 ]; then
    warn "make exited ${rc} — the flow did not finish, so there is no layout to judge"
    verdict_exit FAIL
fi
verdict_exit "${gate_verdict}"
}; exit
