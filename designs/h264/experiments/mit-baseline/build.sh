#!/usr/bin/env bash
#
# mkH264Mit — MIT's decoder with its line buffers on macros — as Verilog for the
# flow, and its harness mkTHMit under Verilator for the gate.
#
#   designs/h264/experiments/mit-baseline/build.sh [OUT]
#
# OUT defaults to designs/h264/build/experiments/mit-baseline/rtl. Writes:
#
#   bsc/            hw/baseline/build.sh's patched copy of upstream (patches/ and
#                   fixes/) and its Verilog, under H264_BASELINE_OUT
#   verilog/        bsc -verilog of mkH264Mit and mkTHMit (this directory's bsv/
#                   on top of the patched copy)
#   mkH264Mit.f     every file the block reads, one a line, absolute: its modules,
#                   the compiler's primitives it instantiates, mit_lbuf.v; NOT the
#                   macros' models, which mkH264Mit.macros.f lists
#   mkH264Mit.macros.f  the five FakeRAM models (../pnr/verilog/), for simulation
#   verilator/th    mkTHMit under Verilator 5 with those models, run as
#                   hw/baseline/sim.py --th <it> runs it
#   build.log       the compilers' output
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "${HERE}/../../../.." && pwd)
OUT="${1:-${REPO}/designs/h264/build/experiments/mit-baseline/rtl}"
BSC_TC="${REPO}/hdl/scripts/bsc-toolchain.sh"
PY="${PYTHON:-python3}"

die()  { printf '\033[31m[mit-baseline]\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[mit-baseline]\033[0m %s\n' "$*" >&2; }

mkdir -p "${OUT}"; OUT=$(cd "${OUT}" && pwd)
LOG="${OUT}/build.log"; : > "${LOG}"

step "upstream patched and compiled (hw/baseline/build.sh, with fixes/)"
H264_BASELINE_FIXES=1 H264_BASELINE_OUT="${OUT}/bsc" "${REPO}/designs/h264/hw/baseline/build.sh" verilog >> "${LOG}" 2>&1 \
    || { tail -30 "${LOG}" >&2; die "hw/baseline/build.sh failed — ${LOG}"; }
[ "$(cat "${OUT}/bsc/src/.fixes")" = 1 ] || die "the patched copy is not the fixed build"

step "bsc -verilog mkH264Mit, mkTHMit -> verilog/"
rm -rf "${OUT}/verilog" "${OUT}/bdir"; mkdir -p "${OUT}/verilog" "${OUT}/bdir"
for top in mkH264Mit mkTHMit; do
    (cd "${OUT}/bsc/src" && "${BSC_TC}" run bsc -u -verilog -bdir "${OUT}/bdir" -vdir "${OUT}/verilog" \
        -p "${HERE}/bsv:.:%/Libraries" -g "${top}" "${HERE}/bsv/${top}.bsv") >> "${LOG}" 2>&1 \
        || { tail -30 "${LOG}" >&2; die "bsc ${top} failed — ${LOG}"; }
done
[ -s "${OUT}/verilog/mkH264Mit.v" ] || die "no mkH264Mit.v written"

BSVLIB=$("${BSC_TC}" run sh -c 'printf %s "$BLUESPECDIR"')/Verilog
[ -f "${BSVLIB}/FIFO2.v" ] || die "no FIFO2.v in the compiler's Verilog library ${BSVLIB}"

# The files mkH264Mit reads: walk instantiations from it, each module found in
# verilog/, then this directory's verilog/, then the compiler's library; the
# macros (fakeram7_*) are black boxes to synthesis and listed apart.
"${PY}" - "${OUT}" "${HERE}" "${BSVLIB}" <<'EOF' || die "the file list could not be closed"
import re, sys
from pathlib import Path
out, here, lib = (Path(p) for p in sys.argv[1:4])
dirs = [out / "verilog", here / "verilog", lib]
macros = {p.stem: p for p in (here / "pnr" / "verilog").glob("fakeram7_*.v")}
# An instance: `<module> [#(...)] <name>(.<port>(` — named ports only, as
# bsc and mit_lbuf.v write them.
inst = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:#\s*\([^;]*?\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*\.", re.M | re.S)
kw = {"module", "if", "else", "begin", "end", "always", "assign", "wire", "reg", "input", "output",
      "case", "for", "initial", "generate", "localparam", "parameter", "function", "task"}
files, used_macros, todo, seen = [], set(), ["mkH264Mit"], set()
while todo:
    m = todo.pop()
    if m in seen:
        continue
    seen.add(m)
    if m in macros:
        used_macros.add(m); continue
    f = next((d / f"{m}.v" for d in dirs if (d / f"{m}.v").is_file()), None)
    if f is None:
        if m == "mit_lbuf_no_macro_of_this_shape":
            continue
        sys.exit(f"no Verilog for module {m}")
    files.append(f)
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", f.read_text(), flags=re.S)
    for a, b in inst.findall(text):
        if a not in kw and a != m:
            todo.append(a)
missing = set(macros) - used_macros
if missing:
    sys.exit(f"macros never instantiated: {sorted(missing)}")
(out / "mkH264Mit.f").write_text("".join(f"{f}\n" for f in sorted(files)))
(out / "mkH264Mit.macros.f").write_text("".join(f"{macros[m]}\n" for m in sorted(used_macros)))
print(f"{len(files)} files, {len(used_macros)} macros", file=sys.stderr)
EOF
step "$(wc -l < "${OUT}/mkH264Mit.f") files in mkH264Mit.f, $(wc -l < "${OUT}/mkH264Mit.macros.f") macro models"

if [ "${MIT_SKIP_VERILATOR:-0}" != 1 ]; then
    command -v verilator >/dev/null || die "verilator is not on PATH"
    step "verilator mkTHMit -> verilator/th"
    rm -rf "${OUT}/verilator"; mkdir -p "${OUT}/verilator"
    # main.v (the compiler's) drives CLK and RST_N of `TOP. A gate-level build
    # passes MIT_DUT_FILES: those files stand in for mkH264Mit.f's.
    dut=$(cat "${MIT_DUT_FILES:-${OUT}/mkH264Mit.f}" | tr '\n' ' ')
    # shellcheck disable=SC2086
    verilator --binary --timing -O3 -j "$(nproc)" -Wno-fatal -Wno-lint -Wno-style \
        --top-module main -DTOP=mkTHMit -y "${OUT}/verilog" -y "${BSVLIB}" +libext+.v \
        "${BSVLIB}/main.v" ${dut} $(cat "${OUT}/mkH264Mit.macros.f" | tr '\n' ' ') \
        ${MIT_VERILATOR_ARGS:-} --Mdir "${OUT}/verilator/obj" -o ../th >> "${LOG}" 2>&1 \
        || { tail -30 "${LOG}" >&2; die "verilator failed — ${LOG}"; }
    [ -x "${OUT}/verilator/th" ] || die "no Verilator executable written"
fi
step "done — ${LOG}"
}; exit
