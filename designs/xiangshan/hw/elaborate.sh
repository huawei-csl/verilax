#!/usr/bin/env bash
#
# Elaborate the vendored XiangShan Chisel to SystemVerilog — `XSTop` at
# MinimalConfig, pin a355c552 — with the pinned Chisel toolchain (TODO #120b,
# Q-003 reading 2).
#
#   designs/xiangshan/hw/elaborate.sh                 # -> designs/xiangshan/build/rtl/
#   designs/xiangshan/hw/elaborate.sh --out <dir>     # somewhere else
#   designs/xiangshan/hw/elaborate.sh --config <C>    # another upstream config (default MinimalConfig)
#   designs/xiangshan/hw/elaborate.sh --mem-max 36G   # the cgroup cap (default: CON-HOST-001's 36 GiB)
#   designs/xiangshan/hw/elaborate.sh --xmx 30G       # the JVM heap (default 30G)
#   designs/xiangshan/hw/elaborate.sh --dry-run       # print the command, run nothing
#
# What it runs is upstream's own `make verilog` recipe, spelled out: the
# Makefile's TopMain invocation with its RELEASE_ARGS (the tapeout-side top,
# `--fpga-platform --reset-gen`, which drops difftest, perf prints and the
# debug databases). Spelled out rather than `make verilog` because the
# Makefile resolves `mill` from PATH and firtool from Chisel's resolver, and
# this repository needs both to be the pinned ones (hdl/scripts/chisel-toolchain.sh)
# and needs the command it ran on record.
#
# The run is wrapped in a transient systemd scope with MemoryMax, so on a
# shared host it dies alone at a recorded number instead of letting the
# kernel or systemd-oomd pick a victim, and the scope's memory.peak is the
# peak this script records (the whole tree: Mill, the forked elaborator JVM
# and firtool) — not one process's maxrss.
#
# Writes, under <out>:
#   XSTop.sv + ~2000 split modules      firtool's --split-verilog output
#   filelist.f                           every .sv/.v in it, sorted (what synthesis reads)
#   elaborate.tsv                        key<TAB>value: wall, peak, pins, command
#   elaborate.log                        the full Mill/Chisel/firtool log
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "${HERE}/../../.." && pwd)
XS="${HERE}/xiangshan"

die()  { printf '\033[31m[elaborate] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[elaborate]\033[0m %s\n' "$*" >&2; }

OUT="${REPO}/designs/xiangshan/build/rtl"
CONFIG=MinimalConfig
MEM_MAX="${XS_ELAB_MEM_MAX:-36G}"
XMX="${XS_ELAB_XMX:-30G}"
PIN=a355c5525a87981a89f50020ef4ddba8a29884df
DRY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --out)      OUT=${2:?}; shift 2 ;;
        --config)   CONFIG=${2:?}; shift 2 ;;
        --mem-max)  MEM_MAX=${2:?}; shift 2 ;;
        --xmx)      XMX=${2:?}; shift 2 ;;
        --dry-run)  DRY=1; shift ;;
        -h|--help)  sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *)          die "unknown argument $1" ;;
    esac
done

# ── the inputs: the pin, every nested module elaboration reads, the toolchain ──
[ -f "${XS}/build.mill" ] || die "designs/xiangshan/hw/xiangshan is not checked out — see designs/xiangshan/hw/README.md"
head=$(git -C "${XS}" rev-parse HEAD)
[ "${head}" = "${PIN}" ] || die "XiangShan is at ${head:0:9}, not the pin ${PIN:0:9}"
for m in rocket-chip rocket-chip/cde rocket-chip/hardfloat utility yunsuan XSCache XSCache/OpenNCB \
         difftest ChiselAIA ChiselIOPMP ready-to-run; do
    [ -n "$(ls -A "${XS}/${m}" 2>/dev/null)" ] || die "nested submodule ${m} is not fetched — designs/xiangshan/hw/README.md § Elaborating"
done
dirty=$(git -C "${XS}" status --porcelain --untracked-files=no --ignore-submodules=none | head -5)
[ -z "${dirty}" ] || die "the vendored tree is modified; elaboration measures the pin, not a working copy:
${dirty}"

"${REPO}/hdl/scripts/chisel-toolchain.sh" check "${XS}" >&2 \
    || die "the Chisel toolchain is not the pinned one — hdl/scripts/chisel-toolchain.sh install"
eval "$("${REPO}/hdl/scripts/chisel-toolchain.sh" env)"

FIRTOOL_OPT='-O=release --disable-annotation-unknown --lowering-options=explicitBitcast,disallowLocalVariables,disallowPortDeclSharing,locationInfoStyle=none'
ARGS=( --no-server --ticker false "-Djvm-xmx=${XMX}" -Djvm-xss=256m
       xiangshan.runMain top.TopMain
       --target-dir "${OUT}.tmp" --config "${CONFIG}" --issue E.b --num-cores 1
       --target systemverilog --firtool-opt "${FIRTOOL_OPT}" --split-verilog --dump-fir
       --firtool-binary-path "${FIRTOOL}"
       --fpga-platform --reset-gen --firtool-opt --ignore-read-enable-mem
       --firtool-opt --default-layer-specialization=disable )

if [ "${DRY}" = 1 ]; then
    printf '(cd %q && %q' "${XS}" "${MILL}"; printf ' %q' "${ARGS[@]}"; printf ')\n'
    exit 0
fi

# ── run, capped, measured ─────────────────────────────────────────────────
rm -rf "${OUT}.tmp" && mkdir -p "${OUT}.tmp"
LOG="${OUT}.tmp/elaborate.log"
step "XSTop at ${CONFIG}, pin ${PIN:0:9}; heap ${XMX}, cgroup MemoryMax ${MEM_MAX}"
step "log ${LOG#"${REPO}/"}"
PEAK_FILE="${OUT}.tmp/.peak"
t0=$(date +%s)
set +e
# memory.peak counts page cache, and writing ~1800 files fills the cap with it
# (the first run read exactly MemoryMax). The number that answers "how much
# does this cost the host" is the anonymous memory, so that is sampled too.
export NOOP_HOME="${OUT}.tmp/noop"     # difftest writes its generated headers here
mkdir -p "${NOOP_HOME}"
# TopMain writes its side files (XSTop.dts, .graphml, .json, .plusArgs) to a
# hard-coded "./build" relative to the forked JVM's cwd, the workspace root
# (top/Top.scala, utility FileRegisters). Upstream's Makefile creates that dir
# as a side effect; here it is created, and emptied of those files afterwards
# into <out>/aux, so the vendored tree keeps nothing of a run. `build` is in
# XiangShan's own .gitignore.
mkdir -p "${XS}/build"
systemd-run --user --scope --quiet -p "MemoryMax=${MEM_MAX}" -p MemorySwapMax=0 \
    --unit "xs-elaborate-$$" -- bash -c '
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
        exit $rc' _ "${XS}" "${PEAK_FILE}" "${MILL}" "${ARGS[@]}" >"${LOG}" 2>&1
rc=$?
set -e
t1=$(date +%s)
peak=$(sed -n 's/^peak //p' "${PEAK_FILE}" 2>/dev/null); peak=${peak:-0}
anon=$(sed -n 's/^anon //p' "${PEAK_FILE}" 2>/dev/null); anon=${anon:-0}
ooms=$(sed -n 's/^oom_kill //p' "${PEAK_FILE}" 2>/dev/null || true)
peak_gib=$(awk -v b="${peak}" 'BEGIN{printf "%.2f", b/1073741824}')
anon_gib=$(awk -v b="${anon}" 'BEGIN{printf "%.2f", b/1073741824}')
wall=$((t1 - t0))
step "exit ${rc}, wall ${wall} s, anon peak ${anon_gib} GiB (cgroup peak incl. cache ${peak_gib} GiB)${ooms:+, oom_kill ${ooms}}"
[ "${rc}" = 0 ] || { tail -30 "${LOG}" >&2; die "elaboration failed (exit ${rc}); the log is ${LOG}"; }
[ -f "${OUT}.tmp/XSTop.sv" ] || die "elaboration exited 0 and wrote no XSTop.sv"
mkdir -p "${OUT}.tmp/aux" && find "${XS}/build" -maxdepth 1 -name 'XSTop.*' -exec mv -t "${OUT}.tmp/aux" {} +

( cd "${OUT}.tmp" && find . -maxdepth 1 \( -name '*.sv' -o -name '*.v' \) -printf '%P\n' | LC_ALL=C sort ) \
    > "${OUT}.tmp/filelist.f"
{
    printf 'config\t%s\n' "${CONFIG}"
    printf 'top\tXSTop\n'
    printf 'pin\t%s\n' "${PIN}"
    printf 'wall_s\t%s\n' "${wall}"
    printf 'peak_bytes\t%s\n' "${peak}"
    printf 'peak_gib\t%s\n' "${peak_gib}"
    printf 'anon_peak_bytes\t%s\n' "${anon}"
    printf 'anon_peak_gib\t%s\n' "${anon_gib}"
    printf 'mem_max\t%s\n' "${MEM_MAX}"
    printf 'xmx\t%s\n' "${XMX}"
    printf 'files\t%s\n' "$(wc -l < "${OUT}.tmp/filelist.f")"
    printf 'lines\t%s\n' "$(cd "${OUT}.tmp" && cat $(cat filelist.f) | wc -l)"
    printf 'host\t%s\n' "$(hostname)"
    printf 'date\t%s\n' "$(date -Is)"
    "${REPO}/hdl/scripts/chisel-toolchain.sh" check 2>/dev/null | awk '{printf "%s\t%s\n", $1, $2}'
    printf 'command\t%s' "${MILL}"; printf ' %q' "${ARGS[@]}"; printf '\n'
} > "${OUT}.tmp/elaborate.tsv"
rm -f "${PEAK_FILE}"
rm -rf "${OUT}" && mv "${OUT}.tmp" "${OUT}"
# --target-dir was the .tmp path; the TSV and filelist are path-free on purpose.
step "$(wc -l < "${OUT}/filelist.f") files under ${OUT#"${REPO}/"}"
}; exit
