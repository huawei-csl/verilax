#!/usr/bin/env bash
#
# MIT's Bluespec H.264 decoder (../upstream/release/), patched for today's
# compiler and compiled: Verilog for the flow, Bluesim for a quick run.
#
#   designs/h264/hw/baseline/build.sh [verilog|bluesim|all]   # default: verilog
#
# Writes under the design's build root, designs/h264/build/baseline/:
#
#   src/        a copy of upstream/release/ with patches/*.patch applied, in order,
#               then fixes/*.patch unless H264_BASELINE_FIXES=0
#   verilog/    `bsc -verilog` of mkH264 (the decoder, every (* synthesize *)
#               module a file) and mkTH (upstream's harness: the decoder with its
#               five line-buffer memories, the frame buffer, the input and output)
#   bluesim/th  `bsc -sim` of mkTH, run as `bsc-toolchain.sh run .../th`; it
#               reads input.hex / input_size.hex from its working directory
#   build.log   both compilers' output
#
# The vendored files are never edited: every change the 2007 sources need is a
# patch here, with its reason at its head (README.md). Two sets: patches/ for
# today's compiler, changing no value; fixes/ for faults in upstream's source,
# which change what the decoder computes. H264_BASELINE_FIXES=0 builds without
# fixes/, upstream's decoder as written. The compiler is
# hdl/scripts/bsc-toolchain.sh's pinned release, installed on first use.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "${HERE}/../../../.." && pwd)
UP="${HERE}/../upstream/release"
OUT="${H264_BASELINE_OUT:-${REPO}/designs/h264/build/baseline}"
BSC_TC="${REPO}/hdl/scripts/bsc-toolchain.sh"
WHAT="${1:-verilog}"

die()  { printf '\033[31m[baseline] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[baseline]\033[0m %s\n' "$*" >&2; }

case "${WHAT}" in verilog|bluesim|all) ;; *) die "usage: $0 [verilog|bluesim|all]" ;; esac
case "${OUT}" in /*) ;; *) die "H264_BASELINE_OUT must be absolute" ;; esac
case "${OUT}" in *..*) die "H264_BASELINE_OUT must not contain .." ;; esac

"${BSC_TC}" check >/dev/null 2>&1 || "${BSC_TC}" install

# --- the patched copy ---------------------------------------------------------
step "patching a copy of upstream/release into ${OUT#"${REPO}/"}/src"
rm -rf "${OUT}/src" "${OUT}/src.tmp"
mkdir -p "${OUT}"
cp -r "${UP}" "${OUT}/src.tmp"
FIXES="${H264_BASELINE_FIXES:-1}"
case "${FIXES}" in 0|1) ;; *) die "H264_BASELINE_FIXES must be 0 or 1" ;; esac
sets=("${HERE}"/patches/*.patch)
[ "${FIXES}" = 1 ] && sets+=("${HERE}"/fixes/*.patch)
for p in "${sets[@]}"; do
    patch -s -p1 -d "${OUT}/src.tmp" --no-backup-if-mismatch < "${p}" \
        || die "$(basename "${p}") does not apply to upstream/release"
done
[ "${FIXES}" = 1 ] && step "with fixes/ (upstream's faults fixed)" || step "WITHOUT fixes/ — upstream's decoder as written"
printf "%s\n" "${FIXES}" > "${OUT}/src.tmp/.fixes"
mv "${OUT}/src.tmp" "${OUT}/src"

LOG="${OUT}/build.log"
: > "${LOG}"
bsc() { (cd "${OUT}/src" && "${BSC_TC}" run bsc "$@") >> "${LOG}" 2>&1 \
            || { tail -30 "${LOG}" >&2; die "bsc $* failed — ${LOG#"${REPO}/"}"; }; }

if [ "${WHAT}" != bluesim ]; then
    step "bsc -verilog mkH264, mkTH -> ${OUT#"${REPO}/"}/verilog"
    rm -rf "${OUT}/verilog" "${OUT}/bdir-v"; mkdir -p "${OUT}/verilog" "${OUT}/bdir-v"
    for top in mkH264 mkTH; do
        bsc -u -verilog -bdir "${OUT}/bdir-v" -vdir "${OUT}/verilog" -p '.:%/Libraries' -g "${top}" "${top}.bsv"
    done
    [ -s "${OUT}/verilog/mkH264.v" ] || die "no mkH264.v written"
    step "$(ls "${OUT}/verilog" | wc -l) Verilog modules"
fi

if [ "${WHAT}" != verilog ]; then
    step "bsc -sim mkTH -> ${OUT#"${REPO}/"}/bluesim/th"
    rm -rf "${OUT}/bluesim"; mkdir -p "${OUT}/bluesim"
    bsc -u -sim -bdir "${OUT}/bluesim" -simdir "${OUT}/bluesim" -p '.:%/Libraries' -g mkTH mkTH.bsv
    bsc -sim -e mkTH -bdir "${OUT}/bluesim" -simdir "${OUT}/bluesim" -o "${OUT}/bluesim/th"
    [ -x "${OUT}/bluesim/th" ] || die "no Bluesim executable written"
fi
step "done — ${LOG#"${REPO}/"}"
}; exit
