#!/usr/bin/env bash
#
# The DiffTest simulator of the vendored XiangShan — `SimTop` at MinimalConfig,
# pin a355c552, verilated into upstream's `emu` — and one program run on it,
# with or without NEMU co-simulating every committed instruction (TODO #120i,
# Q-006, VER-DIFF-001).
#
#   designs/xiangshan/hw/sim/emu.sh build                     # -> designs/xiangshan/build/sim/xs/build/emu
#   designs/xiangshan/hw/sim/emu.sh build --dry-run           # print both commands, run nothing
#   designs/xiangshan/hw/sim/emu.sh run --image <bin> [--diff] [--max-cycles N] [--log <file>]
#   designs/xiangshan/hw/sim/emu.sh classify <log>            # the verdict a run log carries
#   designs/xiangshan/hw/sim/emu.sh where [<sub>]              # the vendored tree this reads
#
# `build` is two steps, both upstream's own recipe spelled out, for the reason
# elaborate.sh gives: the JDK, Mill and firtool must be the pinned ones and the
# command must be on record.
#
#   1. `make sim-verilog`: `top.XiangShanSim` with upstream's DEBUG_ARGS
#      (`--enable-difftest`, layer specialization enabled), then the two `sed`s
#      the Makefile applies to the emitted SystemVerilog. `SimTop`, not the
#      tapeout-side `XSTop` the physical stages read (SOC-SIM-001).
#   2. `make -C difftest emu`: Verilator, then g++ over the result. Compiling is
#      the expensive half, per concurrent compiler (CON-HOST-001), which is why
#      the defaults are that clause's own: `OPT_FAST=-O1 -j3` in a 48 GiB scope.
#
# Each step runs in a transient systemd scope with MemoryMax and no swap, so on
# a shared host it dies alone at a recorded number, and the scope's anonymous
# memory peak is what `build.tsv` records — the whole tree, not one process.
#
# NOTHING IS WRITTEN INTO THE VENDORED TREE. Both upstream Makefiles put their
# output under `$NOOP_HOME/build`; NOOP_HOME here is the design's build root
# (`build/sim/xs`), so `rtl/`, `generated-src/`, the Verilator object dir and
# `emu` all land there. XiangShanSim's side files go to a hard-coded `./build`
# in the vendored workspace, as TopMain's do, and are moved out after.
#
# `run` exits with what the log says, told apart because they mean different
# things (the RTL leg's three, plus the one only a co-simulation can return):
#
#   0  HIT GOOD TRAP          the program finished and was satisfied
#   1  HIT BAD TRAP / ABORT   it finished unsatisfied, or (with --diff) the DUT
#                             and NEMU disagreed at a committed instruction
#   2  cycle limit            --max-cycles ended it first: no verdict either way
#   3  the model died         no trap line at all — a crash, a signal, a timeout
#
# Measured 2026-10-06: nothing yet. The build is scheduled after GDS (#120h),
# by the user's choice, so it does not share the host with synth and pnr.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "${HERE}/../../../.." && pwd)
XS="${HERE}/../xiangshan"
# A worktree carries no submodules (scripts/wt.sh); read the main checkout's, as
# hdl/scripts/toolchains.sh does for pycircuit and openroad.
if [ ! -f "${XS}/build.mill" ]; then
    main=$(dirname "$(git -C "${REPO}" rev-parse --path-format=absolute --git-common-dir)")
    XS="${main}/designs/xiangshan/hw/xiangshan"
fi
XS=$(cd "${XS}" 2>/dev/null && pwd || echo "${XS}")

die()  { printf '\033[31m[emu] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[emu]\033[0m %s\n' "$*" >&2; }

NOOP="${XS_EMU_HOME:-${REPO}/designs/xiangshan/build/sim/xs}"
EMU="${NOOP}/build/emu"
NEMU="${XS}/ready-to-run/riscv64-nemu-interpreter-so"
PIN=a355c5525a87981a89f50020ef4ddba8a29884df
CONFIG=MinimalConfig

# ── classify: the verdict a log carries, as `run`'s exit code ───────────────
# One place, because `run`, verify_isa.sh and the tests all read logs and three
# readings of "did it pass" are how a stage drifts from the script it calls.
classify() {
    local log="$1"
    [ -f "${log}" ] || { echo died; return 3; }
    # emu colours its verdict; strip escapes before matching.
    local text; text=$(sed 's/\x1b\[[0-9;]*m//g' "${log}")
    if   grep -q 'HIT GOOD TRAP' <<<"${text}";                    then echo good;  return 0
    elif grep -qE 'HIT BAD TRAP|ABORT at pc' <<<"${text}";        then echo bad;   return 1
    elif grep -q 'EXCEEDING CYCLE/INSTR LIMIT' <<<"${text}";      then echo limit; return 2
    else echo died; return 3
    fi
}

# ── capped: run "$@" in a MemoryMax scope; leave peak/anon/oom in $PEAK_FILE ─
capped() {
    local mem="$1" peakf="$2" cwd="$3"; shift 3
    systemd-run --user --scope --quiet -p "MemoryMax=${mem}" -p MemorySwapMax=0 \
        --unit "xs-emu-$$-${RANDOM}" -- bash -c '
            cg=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)
            cd "$1"; shift; peak="$1"; shift
            ( m=0; while sleep 2; do
                  a=$(awk "\$1==\"anon\"{print \$2}" "$cg/memory.stat")
                  [ "${a:-0}" -gt "$m" ] && m=$a && echo "$m" > "$peak.anon"
              done ) & sp=$!
            "$@"; rc=$?
            kill "$sp" 2>/dev/null
            { echo "peak $(cat "$cg/memory.peak")"; echo "anon $(cat "$peak.anon" 2>/dev/null || echo 0)"
              grep -E "^oom_kill " "$cg/memory.events"; } > "$peak" 2>/dev/null
            rm -f "$peak.anon"
            exit $rc' _ "${cwd}" "${peakf}" "$@"
}
gib() { awk -v b="${1:-0}" 'BEGIN{printf "%.2f", b/1073741824}'; }
peak_of() { sed -n "s/^$1 //p" "$2" 2>/dev/null | head -1; }

check_tree() {
    [ -f "${XS}/build.mill" ] || die "designs/xiangshan/hw/xiangshan is not checked out — see designs/xiangshan/hw/README.md"
    local head; head=$(git -C "${XS}" rev-parse HEAD)
    [ "${head}" = "${PIN}" ] || die "XiangShan is at ${head:0:9}, not the pin ${PIN:0:9}"
    local m
    for m in rocket-chip rocket-chip/cde rocket-chip/hardfloat utility yunsuan XSCache XSCache/OpenNCB \
             difftest ChiselAIA ChiselIOPMP ready-to-run; do
        [ -n "$(ls -A "${XS}/${m}" 2>/dev/null)" ] || die "nested submodule ${m} is not fetched — designs/xiangshan/hw/README.md § Elaborating"
    done
    local dirty; dirty=$(git -C "${XS}" status --porcelain --untracked-files=no --ignore-submodules=none | head -5)
    [ -z "${dirty}" ] || die "the vendored tree is modified; the simulator measures the pin, not a working copy:
${dirty}"
}

# ── build ────────────────────────────────────────────────────────────────────
do_build() {
    local dry=0
    local elab_mem="${XS_SIM_ELAB_MEM_MAX:-36G}" xmx="${XS_SIM_XMX:-30G}"
    local emu_mem="${XS_EMU_MEM_MAX:-48G}" jobs="${XS_EMU_JOBS:-3}" opt="${XS_EMU_OPT_FAST:--O1}"
    while [ $# -gt 0 ]; do
        case "$1" in
            --dry-run)  dry=1; shift ;;
            --mem-max)  emu_mem=${2:?}; shift 2 ;;
            --jobs)     jobs=${2:?}; shift 2 ;;
            --xmx)      xmx=${2:?}; shift 2 ;;
            *)          die "build: unknown argument $1" ;;
        esac
    done

    # A dry run prints the commands for a reader; only a real one needs the tree whole.
    if [ "${dry}" = 0 ]; then
        check_tree
        "${REPO}/hdl/scripts/chisel-toolchain.sh" check "${XS}" >&2 \
            || die "the Chisel toolchain is not the pinned one — hdl/scripts/chisel-toolchain.sh install"
    fi
    eval "$("${REPO}/hdl/scripts/chisel-toolchain.sh" env)"
    if [ "${dry}" = 0 ]; then
        command -v verilator >/dev/null || die "verilator is not on PATH — it is a host prerequisite"
        [ -f "${NEMU}" ] || die "the prebuilt NEMU is not at ${NEMU} — fetch ready-to-run"
    fi

    local rtl="${NOOP}/build/rtl"
    local firtool_opt='-O=release --disable-annotation-unknown --lowering-options=explicitBitcast,disallowLocalVariables,disallowPortDeclSharing,locationInfoStyle=none'
    local elab=( --no-server --ticker false "-Djvm-xmx=${xmx}" -Djvm-xss=256m
                 xiangshan.test.runMain top.XiangShanSim
                 --target-dir "${rtl}" --config "${CONFIG}" --issue E.b --num-cores 1
                 --target systemverilog --firtool-opt "${firtool_opt}" --split-verilog --dump-fir
                 --firtool-binary-path "${FIRTOOL}"
                 --enable-difftest --firtool-opt --default-layer-specialization=enable
                 --full-stacktrace )
    local mk=( make -C "${XS}/difftest" "-j${jobs}" emu
               "NOOP_HOME=${NOOP}" NUM_CORES=1 RTL_SUFFIX=sv "OPT_FAST=${opt}" EMU_THREADS=0 )

    if [ "${dry}" = 1 ]; then
        printf '(cd %q && %q' "${XS}" "${MILL}"; printf ' %q' "${elab[@]}"; printf ')\n'
        printf '%q' "${mk[0]}"; printf ' %q' "${mk[@]:1}"; printf '\n'
        return 0
    fi

    rm -rf "${NOOP}" && mkdir -p "${rtl}"
    export NOOP_HOME="${NOOP}"
    local tsv="${NOOP}/build.tsv" pf="${NOOP}/.peak" t0 t1 rc

    # 1. SimTop
    step "SimTop at ${CONFIG}, pin ${PIN:0:9}, difftest on; heap ${xmx}, MemoryMax ${elab_mem}"
    step "log ${NOOP#"${REPO}/"}/elaborate.log"
    mkdir -p "${XS}/build"
    t0=$(date +%s); set +e
    capped "${elab_mem}" "${pf}" "${XS}" "${MILL}" "${elab[@]}" >"${NOOP}/elaborate.log" 2>&1; rc=$?
    set -e; t1=$(date +%s)
    local e_wall=$((t1 - t0)) e_anon; e_anon=$(peak_of anon "${pf}")
    step "elaborate: exit ${rc}, ${e_wall} s, anon peak $(gib "${e_anon}") GiB$(o=$(peak_of oom_kill "${pf}"); [ -n "$o" ] && echo ", oom_kill $o")"
    [ "${rc}" = 0 ] || { tail -30 "${NOOP}/elaborate.log" >&2; die "SimTop elaboration failed (exit ${rc})"; }
    [ -f "${rtl}/SimTop.sv" ] || die "elaboration exited 0 and wrote no SimTop.sv"
    mkdir -p "${NOOP}/aux" && find "${XS}/build" -maxdepth 1 -name 'SimTop.*' -exec mv -t "${NOOP}/aux" {} +
    # The two rewrites upstream's sim-verilog recipe applies (Makefile, `$(SIM_TOP_OUT)`):
    # a $fatal becomes DiffTest's assertion hook, and an $error prints to stderr.
    sed -i -e 's/$fatal/xs_assert_v2(`__FILE__, `__LINE__)/g' \
           -e "s/\$error(/\$fwrite(32'h80000002, /g" "${rtl}"/*.sv

    # 2. emu
    step "emu: Verilator + g++ ${opt} -j${jobs}, MemoryMax ${emu_mem}"
    step "log ${NOOP#"${REPO}/"}/emu.log"
    t0=$(date +%s); set +e
    capped "${emu_mem}" "${pf}" "${XS}" "${mk[@]}" >"${NOOP}/emu.log" 2>&1; rc=$?
    set -e; t1=$(date +%s)
    local b_wall=$((t1 - t0)) b_anon; b_anon=$(peak_of anon "${pf}")
    step "emu: exit ${rc}, ${b_wall} s, anon peak $(gib "${b_anon}") GiB$(o=$(peak_of oom_kill "${pf}"); [ -n "$o" ] && echo ", oom_kill $o")"
    [ "${rc}" = 0 ] || { tail -30 "${NOOP}/emu.log" >&2; die "the emu build failed (exit ${rc})"; }
    [ -x "${EMU}" ] || die "make exited 0 and left no ${EMU#"${REPO}/"}"

    local dirty; dirty=$(git -C "${XS}" status --porcelain --ignore-submodules=none | head -5)
    [ -z "${dirty}" ] || step "warning: the build left files in the vendored tree:
${dirty}"
    {
        printf 'config\t%s\n' "${CONFIG}"
        printf 'top\tSimTop\n'
        printf 'pin\t%s\n' "${PIN}"
        printf 'elab_wall_s\t%s\n' "${e_wall}"
        printf 'elab_anon_peak_gib\t%s\n' "$(gib "${e_anon}")"
        printf 'elab_mem_max\t%s\n' "${elab_mem}"
        printf 'xmx\t%s\n' "${xmx}"
        printf 'emu_wall_s\t%s\n' "${b_wall}"
        printf 'emu_anon_peak_gib\t%s\n' "$(gib "${b_anon}")"
        printf 'emu_mem_max\t%s\n' "${emu_mem}"
        printf 'jobs\t%s\n' "${jobs}"
        printf 'opt_fast\t%s\n' "${opt}"
        printf 'verilator\t%s\n' "$(verilator --version)"
        printf 'cxx\t%s\n' "$(g++ --version | head -1)"
        printf 'nemu\t%s %s\n' "$(git -C "${XS}/ready-to-run" rev-parse --short HEAD)" "$(sha256sum "${NEMU}" | cut -c1-16)"
        printf 'host\t%s\n' "$(hostname)"
        printf 'date\t%s\n' "$(date -Is)"
        "${REPO}/hdl/scripts/chisel-toolchain.sh" check 2>/dev/null | awk '{printf "%s\t%s\n", $1, $2}'
        printf 'elaborate\t%s' "${MILL}"; printf ' %q' "${elab[@]}"; printf '\n'
        printf 'make\t%s' "${mk[0]}"; printf ' %q' "${mk[@]:1}"; printf '\n'
    } > "${tsv}"
    rm -f "${pf}"
    step "${EMU#"${REPO}/"}; record ${tsv#"${REPO}/"}"
}

# ── run ──────────────────────────────────────────────────────────────────────
do_run() {
    local image="" diff=0 cycles="" log="" mem="${XS_EMU_RUN_MEM_MAX:-2G}"
    while [ $# -gt 0 ]; do
        case "$1" in
            --image)      image=${2:?}; shift 2 ;;
            --diff)       diff=1; shift ;;
            --max-cycles) cycles=${2:?}; shift 2 ;;
            --log)        log=${2:?}; shift 2 ;;
            *)            die "run: unknown argument $1" ;;
        esac
    done
    [ -n "${image}" ] || die "run: --image is required"
    [ -f "${image}" ] || die "run: no image at ${image}"
    [ -x "${EMU}" ] || die "no emu at ${EMU#"${REPO}/"} — designs/xiangshan/hw/sim/emu.sh build"
    log="${log:-${NOOP}/runs/$(basename "${image%.*}")$([ "${diff}" = 1 ] && echo .diff).log}"
    mkdir -p "$(dirname "${log}")"

    local args=( -i "$(cd "$(dirname "${image}")" && pwd)/$(basename "${image}")" )
    if [ "${diff}" = 1 ]; then
        [ -f "${NEMU}" ] || die "the prebuilt NEMU is not at ${NEMU}"
        args+=( --diff "${NEMU}" )
    else
        args+=( --no-diff )
    fi
    [ -n "${cycles}" ] && args+=( -C "${cycles}" )

    step "$(basename "${image}")$([ "${diff}" = 1 ] && echo ' against NEMU')${cycles:+, at most ${cycles} cycles} -> ${log#"${REPO}/"}"
    local t0 t1 rc pf="${log}.peak"
    t0=$(date +%s); set +e
    # CON-HOST-001 declares 2 GiB for a run; the cost is wall clock.
    capped "${mem}" "${pf}" "${NOOP}" "${EMU}" "${args[@]}" >"${log}" 2>&1
    set -e; t1=$(date +%s)
    printf '\n[emu.sh] wall_s %s anon_peak_gib %s\n' "$((t1 - t0))" "$(gib "$(peak_of anon "${pf}")")" >>"${log}"
    rm -f "${pf}"
    set +e; local verdict; verdict=$(classify "${log}"); rc=$?; set -e
    step "${verdict} ($((t1 - t0)) s)"
    return "${rc}"
}

[ $# -gt 0 ] || { sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 2; }
mode="$1"; shift
case "${mode}" in
    build)    do_build "$@" ;;
    run)      do_run "$@" ;;
    classify) classify "${1:?classify needs a log}" ;;
    where)    echo "${XS}/${1:-}" ;;
    -h|--help) sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//' ;;
    *)        die "unknown mode ${mode} — build, run, classify or where" ;;
esac
}; exit