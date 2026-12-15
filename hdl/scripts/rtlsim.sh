#!/usr/bin/env bash
# rtlsim.sh — build a Verilator model of a design's SoC, and run its programs.
#
# A bare RTL simulation (the RTL level of the README's model ladder), and NOT the
# C++ model pycc generates. Named cppsim.sh until 2026-10-26 (TODO #131e), a name
# older than that distinction. Two uses, one script, because they share every path and the second
# is worthless without the first:
#
#   --build   the `rtlsim` stage. Verilator over three file lists -- the
#             OpenTitan/generated-block subset (soc/lint.f), the Bender flist for
#             the vendored Ara/CVA6, and the design's own RTL (soc/cva6ara_rtl.f)
#             -- plus the testbench, into <build>/sim/.
#   --run     conform-rtl's firmware oracle (the `fwsim` stage until 2026-10-19).
#             Each ELF the `fw` stage built, executed on that
#             model, and the run is only a pass if the program's own end-of-test
#             marker is in the log.
#
# WHAT A PASS HERE MEANS, and it is narrower than it looks. The programs are
# self-checking: hello_world computes a kernel on Ara and compares it against a
# scalar reference it computed itself, then reports through the SoC's UART. So a
# green run says the RTL executed a real program to completion and the program
# was satisfied with what it computed -- oracle level `self`. Nothing here
# compares an architectural event stream against an independent model, and a
# defect both the vector and the scalar path share would pass.
#
# LEASE-CLASS, and now with a number of its own. THIS build was measured at
# 3.5 GiB peak RSS and 15 minutes wall clock, from `sacct` on a compute node at
# -j 16 -- not from a recollection, and not from the SoC workspace's ~9 GiB, which is
# their configuration's figure and was the only one available until this flow
# had run somewhere that records MaxRSS. Either could be right for its own
# config; this one is ours. The script still caps parallelism at half the host's
# cores (RTLSIM_JOBS overrides) so it cannot take a shared machine down, and a
# build is still worth announcing before starting one.
#
# The recipe -- the file-list order, the Bender targets, the waiver set, the -G
# parameters, the libelf link -- is the SoC workspace's `hw/sim` Makefile, which owns the
# knowledge of what this RTL needs to elaborate. Kept in that order on purpose:
# lint.f FIRST so OpenTitan's prim_assert.sv wins the shared include guard
# against pulp's, then the Bender flist so ara_pkg is declared, then our RTL,
# which wildcard-imports it.
#
# THE SAME PROGRAMS, AGAINST A NETLIST. `--leg synth` and `--leg pnr` build the
# model out of a GATE NETLIST instead of the RTL and run the same ELFs on it —
# `conform-synth` and `conform-pnr` for a design whose oracle is its firmware.
# `hdl/scripts/conform.sh` is what calls them; this is where the three lines that
# differ live, and they are the three conform.sh's header names: which netlist,
# which cell models, which verilator flags. Everything else — the testbench, the
# ELFs, the pass condition, the object-dir host check — is shared, because a
# gate-level run that drifts from the RTL run is not a comparison of the two.
#
# A DESIGN WITHOUT AN SOC goes to hdl/scripts/rtlsim.py, the shared builder,
# for --build; everything else in this file is the SoC's (TODO #131c).
#
# Usage:  hdl/scripts/rtlsim.sh --design <name> [--leg rtl|synth|pnr]
#                               (--build | --run | --check)
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ -f "${REPO}/hdl/scripts/local.env" ] && . "${REPO}/hdl/scripts/local.env"
REPO_DIR="${REPO}" . "${REPO}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${REPO}/hdl/scripts/verdict.sh"      # 42 is MISSING: hdl/scripts/verdict.sh

DESIGN="" MODE="" LEG=""
while [ $# -gt 0 ]; do
    case "$1" in
        --design) DESIGN=${2:?--design needs a name}; shift 2 ;;
        --leg)    LEG=${2:?--leg needs rtl, synth or pnr}; shift 2 ;;
        --build)  MODE=build; shift ;;
        --run)    MODE=run; shift ;;
        --check)  MODE=check; shift ;;
        *) echo "rtlsim.sh: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -n "${DESIGN}" ] || { echo "rtlsim.sh: --design is required" >&2; exit 2; }
[ -n "${MODE}" ]   || { echo "rtlsim.sh: one of --build, --run, --check" >&2; exit 2; }

PYTHON="${PYTHON:-python3}"
eval "$("${PYTHON}" "${REPO}/scripts/design.py" env "${DESIGN}")"

# ANY DESIGN WITH VERILOG, NOT ONLY AN SOC (TODO #131c). Everything below is
# the SoC's: three file lists, Bender, the SoC testbench, firmware ELFs. A
# design without `hw/soc` is built by hdl/scripts/rtlsim.py instead, from the
# `model()` its own simulator module declares — the same builder its conform
# legs use, so the stage and the suite build one model. That script exits 42,
# the flow's MISSING, for a design that brings neither.
if [ ! -d "${REPO}/designs/${DESIGN}/hw/soc" ]; then
    case "${MODE}:${LEG}" in
        build:|build:rtl) exec "${PYTHON}" "${REPO}/hdl/scripts/rtlsim.py" --design "${DESIGN}" --build ;;
        *) echo "rtlsim.sh: ${DESIGN} has no hw/soc; only --build (the rtl leg) is shared —" \
                "its programs and gate legs run in its own suite (hdl/scripts/conform.sh)" >&2
           verdict_exit MISSING ;;
    esac
fi

HW="${REPO}/designs/${DESIGN}/hw"
BUILD="${REPO}/${DESIGN_BUILD}"
SIM="${BUILD}/sim"
ARA_HW="${HW}/ara/hardware"
TBV="${ARA_HW}/tb/verilator"
TB="${HW}/tb/tb_cva6ara_soc"
VTOP=cva6ara_tb_verilator
# WHERE THE LEG WRITES. `rtl` is the default and keeps every path it had, so the
# `rtlsim` stage and conform-rtl's run of it are untouched. A gate leg gets its own subtree under
# conform/, which is where conform.sh's other artifacts already go — one model
# and one set of run logs per leg, never overwriting the RTL run's.
LEG="${LEG:-rtl}"
case "${LEG}" in
    rtl)   LEG_DIR="${BUILD}";               RUN_DIR="${BUILD}/fwsim" ;;
    synth|pnr) LEG_DIR="${BUILD}/conform/${LEG}"; RUN_DIR="${LEG_DIR}" ;;
    *) echo "rtlsim.sh: --leg wants rtl, synth or pnr, got '${LEG}'" >&2; exit 2 ;;
esac
SIM="${LEG_DIR}/sim"
MODEL="${SIM}/V${VTOP}"

# The gate legs' three inputs: the netlist this leg is about, the ASAP7 cell
# models, and the SRAM macro bodies. The netlist is ORFS's own output — `synth`
# here IS `pnr.sh --to synth`, so both legs read out of the same results tree.
ORFS_OUT="${BUILD}/pnr/results/asap7/${DESIGN_TOP:-top}/${PNR_VARIANT:-base}"
case "${LEG}" in
    synth) NETLIST="${ORFS_OUT}/1_2_yosys.v" ;;
    pnr)   NETLIST="${ORFS_OUT}/6_final.v"   ;;
    *)     NETLIST="" ;;
esac
CELLS="${ORFS_DIR}/platforms/asap7/verilog/stdcell"
SRAMS="${REPO}/designs/${DESIGN}/pnr/verilog"

# WHERE THE PROGRAM IMAGE GOES IN. The testbench loads it by hierarchical path,
# and the path is not the same after synthesis: `tc_sram` is gone and its array
# is inside the macro it mapped to. What survives is the RTL hierarchy, kept by
# yosys in the macro's INSTANCE NAME and not renamed by P&R, so the gate path is
# the RTL one plus the tc_sram generate block and the macro inside it — and the
# same string serves both gate legs. The testbench defaults to the RTL pair when
# these are unset, so the `rtl` leg passes them and changes nothing.
DUT_SCOPE="TOP.cva6ara_tb_verilator.dut"
case "${LEG}" in
    rtl) ROM_SCOPE="${DUT_SCOPE}.i_rom.i_tc_sram"
         RAM_SCOPE="${DUT_SCOPE}.i_ram.i_tc_sram" ;;
    *)   ROM_SCOPE="${DUT_SCOPE}.i_rom.i_tc_sram.g_rom.i_macro"
         RAM_SCOPE="${DUT_SCOPE}.i_ram.i_tc_sram.g_ram.i_macro" ;;
esac

# When the power-on reset lands. The RTL leg keeps the testbench's own 5-cycle
# delay so the RTL leg's published cycle count does not move; a gate netlist has no
# zero-initialised registers to free-run through and needs reset before the
# first edge, which is what real silicon gets.
case "${LEG}" in
    rtl) RESET_DELAY=5 ;;
    *)   RESET_DELAY=0 ;;
esac
# Which host filled ${SIM}; see the clearing block in --build.
MARKER="${SIM}/.build-host"
NR_LANES="${NR_LANES:-2}"
VLEN="${VLEN:-2048}"
SIM_TIMEOUT="${SIM_TIMEOUT:-1800}"
JOBS="${RTLSIM_JOBS:-$(( $(nproc) / 2 > 0 ? $(nproc) / 2 : 1 ))}"

say()  { printf '\033[36m[rtlsim]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[rtlsim] %s\033[0m\n' "$*"; }
die()  { printf '\033[31m[rtlsim] %s\033[0m\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not on PATH — $2"; }

# WHAT MAKES AN OBJECT DIR HOST-SHAPED. Everything a .d, a .o, a precompiled
# header or the model's -rpath carries by absolute path or by binary format, and
# nothing else: a dir whose answer to all four still matches can be built on
# incrementally, and a dir whose answer to any of them has changed cannot.
#
# The HOSTNAME is deliberately not one of the four. Every compute node mounts the
# same checkout and the same conda env at the same absolute paths, so comparing
# names would throw away a good fifteen-minute build every time SLURM scheduled
# the next job on a different node. It is recorded as a comment instead, because
# "which host" is the question whoever opens this file is actually asking, and
# `uname -m` carries the part of it that decides: cluster.env may keep ARM
# partitions in reach, and objects from those are not this host's.
#
# A FIELD THIS HOST CANNOT READ IS OMITTED, not recorded empty. `root` and
# `arch` need nothing installed, but the other two are answers from tools that
# may not be here at all, and "verilator is not on this PATH" is ignorance, not
# a verilator that differs. Writing it down as an empty string made the two
# indistinguishable, and compare_to_marker below could only read the difference
# as disagreement -- see TODO #99 and the comment there.
host_identity() {
    local tool
    printf 'root\t%s\n' "${REPO}"
    printf 'arch\t%s\n' "$(uname -m)"
    tool="$(command -v verilator || :)"
    [ -n "${tool}" ] && printf 'verilator\t%s\n' "${tool} $(verilator --version 2>/dev/null)"
    tool="$(command -v g++ || :)"
    [ -n "${tool}" ] && printf 'cxx\t%s\n' "$(g++ --version 2>/dev/null | head -1)"
    :
}

# Computed once: nothing below this line changes what this host can answer, and
# --build's `need verilator` only asserts an answer it has already read.
HERE="$(host_identity)"

# What the dir SAYS about itself, its comment lines dropped so they can never
# decide anything, or empty for an object dir that predates this marker. The
# three modes read that empty answer differently and on purpose: --build treats
# "will not say" as "not this host" and clears the dir, because being wrong
# there costs the rebuild it was about to do anyway, while --run and --check
# refuse nothing on a silence, because being wrong THERE costs the user a model
# that was very likely fine. compare_to_marker applies the same split to a
# marker that is only PARTLY silent -- one field of it this host cannot read.
built_by() { [ -f "${MARKER}" ] && grep -v '^#' "${MARKER}" || :; }

# The marker as a person reads it, indented under the warning that prints it --
# the hostname comment included, since that line is the whole point of showing it.
show_marker() { sed 's/\t/  /; s/^/           /' "${MARKER}"; }

# WHY THE MARKER IS COMPARED FIELD BY FIELD AND NOT AS ONE STRING (TODO #99).
# host_identity used to record `verilator` and `cxx` as whatever the tools said,
# empty string included, and the three modes compared the whole block with `!=`.
# --build could get away with that because `need verilator` has already run by
# the time it asks. --check and --run have not: on a host with no verilator
# installed those fields came back empty, the block differed, and --run refused
# a model whose `root` line -- printed directly underneath the refusal -- named
# this very checkout. It read a question it was in no position to ask as a
# failed answer.
#
# So a field is compared only when BOTH sides carry a value for it. `root` and
# `arch` always do, on any host, so the identity never degrades to nothing and
# the checkout path that caused #95 is still checked everywhere.
#
# Sets DIFFERS to the first field the two genuinely disagree about -- in the
# MARKER's order, so `root`, the one that carries #95, is the one reported when
# a whole foreign checkout walks in -- and UNCOMPARED to the fields that could
# not be held against each other at all. Those are looked for in both
# directions: a field this host cannot read, and a field the marker never
# recorded (an older marker, or one written where the tool was missing). Either
# way the check did not happen, and the two are the same fact from opposite
# sides.
#
# The modes read that second list exactly as they already read a marker that is
# missing altogether: --build counts it against the directory, because being
# wrong costs the rebuild it was about to do anyway, while --check and --run do
# not, because being wrong THERE costs the user a model that was very likely
# fine. They do say which check went unrun, since an -rpath nobody verified is
# the failure this whole block exists to pre-empt.
DIFFERS="" UNCOMPARED=""
uncompared_add() {
    case ", ${UNCOMPARED}, " in *", $1, "*) return 0 ;; esac
    UNCOMPARED="${UNCOMPARED}${UNCOMPARED:+, }$1"
}
compare_to_marker() {
    local prev="$1" name recorded field value mine
    DIFFERS="" UNCOMPARED=""
    # A marker that says nothing at all is not a partial answer, it is silence,
    # and silence is `built_by`'s case above -- listing all four fields as
    # unchecked would turn every unmarked directory into two warning lines.
    [ -n "${prev}" ] || return 0
    while IFS=$'\t' read -r name recorded; do
        [ -n "${name}" ] || continue
        mine=""
        while IFS=$'\t' read -r field value; do
            [ "${field}" = "${name}" ] && mine="${value}"
        done <<< "${HERE}"
        if [ -z "${mine}" ] || [ -z "${recorded}" ]; then
            uncompared_add "${name}"
        elif [ "${mine}" != "${recorded}" ] && [ -z "${DIFFERS}" ]; then
            DIFFERS="${name}"
        fi
    done <<< "${prev}"
    while IFS=$'\t' read -r name mine; do
        [ -n "${name}" ] || continue
        recorded=""
        while IFS=$'\t' read -r field value; do
            [ "${field}" = "${name}" ] && recorded="${value}"
        done <<< "${prev}"
        [ -n "${recorded}" ] || uncompared_add "${name}"
    done <<< "${HERE}"
}

# The one line that says a check did not run, for the two modes that let it not
# run. Deliberately not a die: the fields that DID compare are this host's.
say_uncompared() {
    warn "${SIM#"${REPO}/"}: ${UNCOMPARED} went unchecked — the marker and this host do not both name one"
    warn "  what did compare is this host's; if the model's -rpath is not, the loader will say so"
}

# ---------------------------------------------------------------- check ------
if [ "${MODE}" = check ]; then
    rc=0
    prev="$(built_by)"
    compare_to_marker "${prev}"
    if [ -n "${DIFFERS}" ]; then
        warn "${SIM#"${REPO}/"} was filled by another host — its ${DIFFERS} is not this one's — run --build"
        show_marker
        rc=1
    elif [ -n "${UNCOMPARED}" ]; then
        say_uncompared
    fi
    [ -x "${MODEL}" ] || { warn "no model at ${MODEL#"${REPO}/"} — run --build"; rc=1; }
    for elf in "${BUILD}"/fw/*/*.elf; do
        [ -f "${elf}" ] || { warn "no programs built — run the fw stage"; rc=1; break; }
    done
    [ "${rc}" = 0 ] && say "model and programs are present"
    exit "${rc}"
fi

# ---------------------------------------------------------------- build ------
if [ "${MODE}" = build ]; then
    need verilator "it is a host prerequisite, like pycc and the OpenROAD binaries"
    need bender    "it fetches this design's CVA6 — see designs/${DESIGN}/hw/README.md"
    [ -d "${ARA_HW}/deps/cva6" ] || die "CVA6 is not checked out:
     cd designs/${DESIGN}/hw/ara/hardware && bender checkout"
    [ -f "${BUILD}/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv" ] || die "the generated SoC
     package is missing — run designs/${DESIGN}/hw/tools/gen-soc.sh"
    bash "${HW}/ara-patches/apply.sh" --check >/dev/null 2>&1 || \
        die "the patch set is not fully applied — run designs/${DESIGN}/hw/ara-patches/apply.sh"

    mkdir -p "${SIM}"

    # AN OBJECT DIR IS SIZED TO ITS HOST AS WELL AS TO THE DESIGN, and nothing in
    # it used to say which host. Verilator rewrites V<top>.mk with this host's
    # paths at every verilate, so that file is never the problem -- but
    # verilated.mk ends with `DEPS := $(wildcard *.d)` / `include $(DEPS)`, and a
    # .d names its source by ABSOLUTE path. One cluster run whose build tree came
    # back through scripts/slurm/pull.sh (RESULT_GLOBS carries designs/*/build
    # whole, object dir included) therefore leaves .d files here rooted at the
    # cluster's checkout, and make stops on the first one it reads:
    #
    #   No rule to make target '<cluster>/.../dpi_memutil.cc', needed by 'dpi_memutil.o'
    #
    # --MP cannot rescue that: verilator emits phony targets for the HEADERS a .d
    # lists, never for the primary source. The .o files beside them are another
    # host's toolchain output and the model another host's -rpath, so none of it
    # is worth keeping either.
    #
    # So the dir records the host that filled it, and a disagreement empties it.
    # ALL of it, not a list of suffixes: beside the .d and .o files sit two
    # precompiled headers, which are one g++ version's binary and nothing else's,
    # and V<top>__verFiles.dat, which is verilator's own --skip-identical cache
    # of the last command line -- absolute paths and all. A wipe that named
    # extensions would have to be kept in step with whatever verilator writes
    # next; emptying the directory needs no such list and leaves nothing behind.
    # Only build products are in here, and this invocation is about to remake
    # every one of them.
    #
    # A dir holding anything at all with NO marker is foreign as far as this can
    # tell -- it predates the marker -- and is cleared on the same terms: the
    # cost of being wrong is a rebuild this invocation was about to do anyway.
    # A marker that answers for only SOME of the identity is the same case one
    # field down, and gets the same terms, which is where this mode parts
    # company with --check and --run: see compare_to_marker.
    prev="$(built_by)"
    compare_to_marker "${prev}"
    stale=no
    # Only if the dir actually holds something, so a first build into an empty
    # one says nothing, and a re-verilate of a dir this host already owns stays
    # incremental.
    if [ -n "$(ls -A "${SIM}" 2>/dev/null)" ] &&
       { [ -z "${prev}" ] || [ -n "${DIFFERS}" ] || [ -n "${UNCOMPARED}" ]; }; then
        stale=yes
    fi
    if [ "${stale}" = yes ]; then
        # An rm -rf earns one assertion about what it is pointed at. ${SIM} comes
        # from design.py's DESIGN_BUILD, and a manifest is a file somebody edits.
        case "${SIM}" in
            "${REPO}"/designs/*/build/sim) ;;
            "${REPO}"/designs/*/build/conform/*/sim) ;;
            *) die "refusing to clear ${SIM} — that is not a design's build/sim" ;;
        esac
        if [ -n "${DIFFERS}" ]; then
            warn "${SIM#"${REPO}/"} was filled by another host, not this one — its ${DIFFERS} differs:"
            show_marker
        elif [ -n "${UNCOMPARED}" ]; then
            warn "${SIM#"${REPO}/"} cannot account for its ${UNCOMPARED} — treating it as another host's:"
            show_marker
        else
            warn "${SIM#"${REPO}/"} holds a build that never recorded which host made it"
        fi
        warn "  its *.d name their sources by absolute path, and make reads every one of them"
        warn "  clearing $(find "${SIM}" -type f | wc -l) file(s) — rebuilding all of it"
        rm -rf "${SIM}"
        mkdir -p "${SIM}"
    fi
    # Written BEFORE the build rather than after it. From here the directory is
    # either empty or already this host's, so the claim is true as it is made --
    # and a build that dies half way then leaves objects the next invocation can
    # still pick up, instead of a dir that cannot say whose they are and gets
    # cleared for it.
    #
    # Rewritten on any TEXTUAL difference, not on the field-wise verdict above:
    # writing costs nothing, and a marker that merely fell short of the identity
    # -- one this host can now answer for more completely than whoever wrote it
    # -- should stop being the reason the next build clears the directory.
    if [ "${prev}" != "${HERE}" ]; then
        { printf '%s\n' "${HERE}"
          printf '# %s filled this directory on %s\n' \
              "$(uname -n)" "$(date -u '+%Y-%m-%d %H:%M:%S UTC')"
          printf '# It is host-shaped: hdl/scripts/rtlsim.sh --build empties it when this changes.\n'
        } > "${MARKER}"
    fi

    # ---- what this leg points verilator at ---------------------------------
    # conform.sh's header: "the differences between the legs are exactly three
    # lines -- which netlist, which cell models, which verilator flags". This is
    # those three lines, and nothing below this block knows which leg it is on.
    if [ "${LEG}" = rtl ]; then
        say "flist    bender script flist-plus (Ara + CVA6, cv64a6_imafdcv_sv39)"
        ( cd "${ARA_HW}" && bender script flist-plus \
            -t rtl -t cv64a6_imafdcv_sv39 \
            -t tech_cells_generic_include_tc_sram \
            -t tech_cells_generic_include_tc_clk \
            -t exclude_first_pass_decoder \
            -t ara_test -t cva6_test -t verilator \
            -t tech_cells_generic_exclude_deprecated \
            --define COMMON_CELLS_ASSERTS_OFF ) > "${SIM}/flist.f"
        say "         $(wc -l < "${SIM}/flist.f") lines"
        DUT=( -f "${HW}/soc/lint.f" -f "${SIM}/flist.f" -f "${HW}/soc/cva6ara_rtl.f" )
        LEG_FLAGS=()
    else
        [ -f "${NETLIST}" ] || die "no ${NETLIST#"${REPO}/"} — this leg reads ORFS's own
     output, so run the ${LEG} stage first: scripts/flow.sh --design ${DESIGN} --to ${LEG}"

        # TWO PARAMETERS THE NETLIST LOST. The testbench instantiates
        # `cva6ara_soc #(.NrLanes, .VLEN)`, and an elaborated netlist has no
        # parameters at all, so verilator refuses the override. Declaring two
        # unused ones puts the override back in range without touching the
        # testbench -- which is the SoC workspace's file, and a gate-level fork of it is
        # exactly the drift this script exists to avoid. Both netlists are a
        # single flat module ending on `endmodule`, so this is an append.
        #
        # The VALUES are already baked into the netlist: it was synthesised at
        # NrLanes=2 / VLEN=2048. These carry nothing and are never read; they
        # exist so a named port-and-parameter connection elaborates.
        mkdir -p "${SIM}"
        if [ ! -s "${SIM}/dut.v" ] || [ "${NETLIST}" -nt "${SIM}/dut.v" ]; then
            say "netlist  ${NETLIST#"${REPO}/"} ($(du -h "${NETLIST}" | cut -f1))"
            { head -n -1 "${NETLIST}"
              printf '\n  // hdl/scripts/rtlsim.sh --leg %s: two unused parameters, so the\n' "${LEG}"
              printf '  // testbench'"'"'s #(.NrLanes, .VLEN) override has something to bind to.\n'
              printf '  parameter NrLanes = 0;\n  parameter VLEN = 0;\nendmodule\n'
            } > "${SIM}/dut.v"
        fi

        # ASAP7's own cell models, and the two files ORFS ships BESIDE them
        # rather than instead of them: the vendor's SEQ file is 1995 UDP tables
        # verilator will not implement (verilator#5243), so dff.v re-implements
        # the DFFHQN flops and empty.v the filler/tap/decap cells. TODO #28
        # established this set; conform.sh reads the same one.
        CELL_V=("${CELLS}/asap7sc7p5t_AO_RVT_TT_201020.v"
                "${CELLS}/asap7sc7p5t_INVBUF_RVT_TT_201020.v"
                "${CELLS}/asap7sc7p5t_OA_RVT_TT_201020.v"
                "${CELLS}/asap7sc7p5t_SIMPLE_RVT_TT_201020.v"
                "${CELLS}/dff.v" "${CELLS}/empty.v"
                # And the two ORFS does not re-implement, because no design it
                # exercises resets asynchronously. This one does: 63 266 of this
                # netlist's flops are DFFASRHQNx1. See the file's own header.
                "${REPO}/hdl/verilog/asap7/seq.v")
        for v in "${CELL_V[@]}"; do
            [ -f "$v" ] || die "cell model missing: ${v#"${REPO}/"} — the ASAP7 platform is not populated"
        done
        SRAM_V=("${SRAMS}"/fakeram7_*.v)
        [ ${#SRAM_V[@]} -gt 0 ] || die "no SRAM models in ${SRAMS#"${REPO}/"} — the netlist
     instantiates black boxes and nothing can simulate them. Generate them:
     designs/${DESIGN}/hw/syn/gen-srams.sh"
        say "cells    $(( ${#CELL_V[@]} )) ASAP7 file(s) + ${#SRAM_V[@]} SRAM macro model(s)"

        DUT=( "${SIM}/dut.v" "${CELL_V[@]}" "${SRAM_V[@]}" +incdir+"${SRAMS}" )
        # `--x-assign 0 --x-initial 0` is load-bearing, not tidiness: ASAP7's
        # flops have no reset pin, so an uninitialised mapped netlist starts
        # every register at X and stays there (TODO #28). `--language` because
        # the SRAM models are `.v` and carry the SystemVerilog DPI exports the
        # firmware backdoor needs.
        # SPECIFYIGN: every SRAM model carries a `specify` block of SDF
        # back-annotation placeholders. Verilator ignores them, and it is right
        # to -- this leg asks whether the netlist COMPUTES the right thing, not
        # whether it meets timing, which is what `pnr`'s own stage answers.
        # TIMESCALEMOD: ASAP7's cell models carry a timescale and the netlist
        # does not. Nothing here is delay-annotated, so there is one unit of
        # time in this simulation and no two modules can disagree about it.
        LEG_FLAGS=(--x-assign 0 --x-initial 0 --language 1800-2017
                   -Wno-SPECIFYIGN -Wno-TIMESCALEMOD)
    fi

    # Ara waives these for its own (third-party) RTL; this stage is not a lint.
    WARN=(-Wno-fatal -Wno-PINCONNECTEMPTY -Wno-BLKANDNBLK -Wno-CASEINCOMPLETE
          -Wno-CMPCONST -Wno-LATCH -Wno-LITENDIAN -Wno-UNOPTFLAT -Wno-UNPACKED
          -Wno-UNSIGNED -Wno-WIDTH -Wno-WIDTHCONCAT -Wno-ENUMVALUE -Wno-COMBDLY)
    # libelf comes from the same prefix as verilator: the testbench loads the
    # program image out of an ELF rather than a hex dump.
    PREFIX="$(command -v verilator)"; PREFIX="${PREFIX%/bin/verilator}"

    say "verilate leg ${LEG} — NrLanes=${NR_LANES} VLEN=${VLEN} top ${VTOP}"
    ( cd "${REPO}" && verilator \
        "${DUT[@]}" \
        "${TB}/cva6ara_tb_verilator.sv" \
        -GNrLanes="${NR_LANES}" -GVLEN="${VLEN}" \
        "${LEG_FLAGS[@]}" \
        -O3 "${WARN[@]}" "${TBV}/waiver.vlt" --MP --compiler gcc \
        -CFLAGS "-DTOPLEVEL_NAME=${VTOP}" -CFLAGS "-DNR_LANES=${NR_LANES}" \
        -CFLAGS -I"${TBV}/lowrisc_dv_verilator_memutil_dpi/cpp" \
        -CFLAGS -I"${TBV}/lowrisc_dv_verilator_memutil_verilator/cpp" \
        -CFLAGS -I"${TBV}/lowrisc_dv_verilator_simutil_verilator/cpp" \
        -CFLAGS -I"${PREFIX}/include" \
        -LDFLAGS "-L${PREFIX}/lib -Wl,-rpath,${PREFIX}/lib -lelf" \
        --Mdir "${SIM}" \
        --exe $(ls "${TBV}"/lowrisc_dv_verilator_memutil_dpi/cpp/*.cc \
                   "${TBV}"/lowrisc_dv_verilator_memutil_verilator/cpp/*.cc \
                   "${TBV}"/lowrisc_dv_verilator_simutil_verilator/cpp/*.cc) \
        "${TB}/cva6ara_tb.cpp" \
        --cc --top-module "${VTOP}" )

    say "compile  -j ${JOBS} (measured: 3.5 GiB peak, 15 min at -j 16; RTLSIM_JOBS overrides)"
    make -C "${SIM}" -j "${JOBS}" CXX=g++ CC=gcc LINK=g++ OBJCACHE='' -f "V${VTOP}.mk" >/dev/null
    [ -x "${MODEL}" ] || die "verilator and make succeeded and left no ${MODEL#"${REPO}/"}"
    say "model    ${MODEL#"${REPO}/"} ($(du -h "${MODEL}" | cut -f1))"
    exit 0
fi

# ------------------------------------------------------------------ run ------
# A model that came back from the cluster in a pulled build tree is an ELF that
# exists, is executable, and dies on its own -rpath. Say that, rather than let
# the loader say it.
prev="$(built_by)"
compare_to_marker "${prev}"
if [ -n "${DIFFERS}" ]; then
    warn "the model in ${SIM#"${REPO}/"} was not built on this host — its ${DIFFERS} is not this one's:"
    show_marker
    die "it links against that host's libraries and would die on its own -rpath. Rebuild it:
     hdl/scripts/rtlsim.sh --design ${DESIGN} --build"
elif [ -n "${UNCOMPARED}" ]; then
    say_uncompared
fi
[ -x "${MODEL}" ] || die "no model — run hdl/scripts/rtlsim.sh --design ${DESIGN} --build"

# THE SCOPE IS READ OUT OF THE MODEL, not constructed. Verilator registers the
# SRAM macros' scopes WITHOUT the `TOP.` prefix the RTL leg's path carries --
# `cva6ara_tb_verilator.dut.i_rom.i_tc_sram.g_rom.i_macro`, as a SCOPE_OTHER in
# V<top>__Syms.cpp -- and `svGetScopeFromName` matches the string exactly. A
# constructed path was wrong on its first try for exactly that reason, and the
# cost of being wrong is a run that dies at startup after a build measured in
# tens of minutes. So the built model is asked what it called them.
#
# The fallback is the constructed pair, so this degrades to a guess rather than
# to nothing if verilator ever stops emitting the table in this shape.
if [ "${LEG}" != rtl ]; then
    shopt -s nullglob
    syms=("${SIM}"/V"${VTOP}"__Syms*.cpp)
    if [ ${#syms[@]} -gt 0 ]; then
        # `TOP.` back on the front. Verilator REGISTERS these without it --
        # `cva6ara_tb_verilator.dut.…` in the VerilatedScope table -- and
        # svGetScopeFromName is called WITH it; the RTL leg has always passed
        # `TOP.cva6ara_tb_verilator.dut.i_rom.i_tc_sram` against a registration
        # that reads the same way. Taking the registered string verbatim looks
        # like the careful thing and is wrong: it is the half of the name the
        # table stores, not the name the lookup wants.
        found=$(grep -ohE '"[^"]*\.i_rom\.i_tc_sram\.[^"]*i_macro"' "${syms[@]}" | head -1 | tr -d '"')
        [ -n "${found}" ] && ROM_SCOPE="TOP.${found}"
        found=$(grep -ohE '"[^"]*\.i_ram\.i_tc_sram\.[^"]*i_macro"' "${syms[@]}" | head -1 | tr -d '"')
        [ -n "${found}" ] && RAM_SCOPE="TOP.${found}"
    fi
    say "backdoor rom ${ROM_SCOPE}"
    say "         ram ${RAM_SCOPE}"
fi

shopt -s nullglob
elves=("${BUILD}"/fw/*/*.elf)
[ ${#elves[@]} -gt 0 ] || die "no programs — run the fw stage (scripts/fw.sh --design ${DESIGN})"

pass=0 fail=0
for elf in "${elves[@]}"; do
    name="$(basename "${elf}" .elf)"
    # The run's evidence goes in its own directory, not beside the model: two
    # stages, two artifacts, and a report collects them apart.
    mkdir -p "${RUN_DIR}"
    log="${RUN_DIR}/${name}.run.log"
    say "run      ${name}"
    set +e
    # Run FROM the run's own directory. CVA6's tracer writes trace_hart_0.dasm
    # relative to its working directory, and this stage used to leave that
    # wherever flow.sh was called -- the repository root. A 400 KB untracked
    # trace there is inside the tree identity that scripts/flow.sh and
    # scripts/slurm/sync.sh both build with `git add -A`, so every run of this
    # stage moved the tree under itself: job 4800386's report renamed itself
    # status_..._moved_7fdb6d2b01d0_871404f763c9 and disclaimed its own numbers.
    # ${MODEL}, ${elf} and ${log} are all absolute, so the cd reaches nothing else.
    ( cd "${RUN_DIR}" && CVA6ARA_ROM_SCOPE="${ROM_SCOPE}" CVA6ARA_RAM_SCOPE="${RAM_SCOPE}" \
        CVA6ARA_RESET_DELAY="${RESET_DELAY}" \
        timeout "${SIM_TIMEOUT}" stdbuf -o0 \
        "${MODEL}" -E "${elf}" ) > "${log}" 2>&1
    st=$?
    set -e
    # One trace per program, named like its log. The tracer's filename is fixed,
    # so without the rename the last program to run is the only one with a trace.
    if [ -f "${RUN_DIR}/trace_hart_0.dasm" ]; then
        mv "${RUN_DIR}/trace_hart_0.dasm" "${RUN_DIR}/${name}.dasm"
    fi
    # Three different failures, three different messages: the program never
    # finished, the model died, or it ran and the program was not satisfied.
    if [ "${st}" = 124 ]; then
        warn "${name}: no end of test within ${SIM_TIMEOUT}s — deadlock?"; fail=$((fail + 1))
    elif [ "${st}" != 0 ]; then
        warn "${name}: the model exited ${st} — see ${log#"${REPO}/"}"; fail=$((fail + 1))
    elif ! grep -q 'exit code = 0' "${log}"; then
        warn "${name}: ran and did not report its end-of-test marker — cut short?"
        fail=$((fail + 1))
    else
        say "         PASS — $(grep -c . "${log}") line(s) of output, ${log#"${REPO}/"}"
        pass=$((pass + 1))
    fi
done

say "${pass} passed, ${fail} failed"
[ "${fail}" = 0 ] || exit 1
}; exit
