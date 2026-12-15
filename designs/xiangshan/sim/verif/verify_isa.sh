#!/usr/bin/env bash
#
# The `isa` stage for XiangShan: every program in the corpus run on the DiffTest
# `emu` with NEMU co-simulating, and every committed instruction compared
# (VER-DIFF-001, VER-MODEL-001; TODO #120i, Q-006).
#
#   designs/xiangshan/sim/verif/verify_isa.sh --design xiangshan [--max-cycles N]
#
# This is the stage's own question, asked of this design the way upstream asks
# it: the retire stream against an INDEPENDENT architecture model. NEMU is the
# prebuilt object vendored in ready-to-run at the pin; nothing here builds it,
# and VER-MODEL-001 says why that is acceptable and what it costs.
#
# THE CORPUS, and how narrow it is. CoreMark as `fw` builds it (the program the
# measurement of record ran), and upstream's own `microbench` and two-iteration
# CoreMark from ready-to-run. All three are scalar-integer, machine-mode, bare
# metal: green here widens VER-DIFF-001's 663,689 instructions by repetition,
# not by kind. Vector, hypervisor, Sv48 and supervisor entry remain uncovered
# (ISA-CONF-002, Q-006's *widening* half), and a pass here must not be read as
# saying otherwise.
#
# Exit, per the stage's contract in harness.yaml:
#   0  every program reached its good trap with no divergence
#   1  a divergence, a bad trap, a model that died, or no model to run
#   2  PARTIAL: none failed, and --max-cycles ended at least one before its trap
#
# Writes <build>/isa/: one log per program and summary.tsv.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "${HERE}/../../../.." && pwd)
. "${REPO}/hdl/scripts/verdict.sh"   # the 0 / 2 / 42 convention
D="${REPO}/designs/xiangshan"
EMU_SH="${D}/hw/sim/emu.sh"

DESIGN="" CYCLES=""
while [ $# -gt 0 ]; do
    case "$1" in
        --design)     DESIGN=${2:?}; shift 2 ;;
        --max-cycles) CYCLES=${2:?}; shift 2 ;;
        *) echo "verify_isa.sh: unknown argument $1" >&2; exit 1 ;;
    esac
done
[ "${DESIGN:-xiangshan}" = xiangshan ] || { echo "verify_isa.sh: this comparator is xiangshan's, not ${DESIGN}'s" >&2; exit 1; }

OUT="${D}/build/isa"
EMU="${XS_EMU_HOME:-${D}/build/sim/xs}/build/emu"
# No model is not a divergence: say so before the loop could count it as one.
[ -x "${EMU}" ] || { echo "verify_isa.sh: no emu at ${EMU#"${REPO}/"} — the rtlsim stage builds it (designs/xiangshan/hw/sim/emu.sh build)" >&2; exit 1; }
mkdir -p "${OUT}"
say() { printf '\033[36m[isa]\033[0m %s\n' "$*"; }

# The corpus. CoreMark's raw image is made from the ELF `fw` built, by fw's own
# Makefile, so the bytes `emu -i` loads are the ones that stage vouched for.
corpus=()
if [ -f "${D}/build/fw/coremark/coremark.elf" ]; then
    make -s -C "${D}/fw/coremark" bin >/dev/null && corpus+=( "${D}/build/fw/coremark/coremark.bin" )
else
    say "no build/fw/coremark/coremark.elf — the fw stage has not run; CoreMark is left out"
fi
# ready-to-run is read wherever emu.sh reads it (its own submodule, else the main checkout's).
RTR=$("${EMU_SH}" where ready-to-run)
for b in microbench.bin coremark-2-iteration.bin; do
    [ -n "${RTR}" ] && [ -f "${RTR}/${b}" ] && corpus+=( "${RTR}/${b}" )
done
[ "${#corpus[@]}" -gt 0 ] || { say "no program to run"; exit 1; }

printf 'program\tverdict\tinstr\tcycles\twall_s\n' > "${OUT}/summary.tsv"
fail=0 capped=0
for img in "${corpus[@]}"; do
    name=$(basename "${img%.bin}")
    log="${OUT}/${name}.log"
    set +e
    "${EMU_SH}" run --image "${img}" --diff ${CYCLES:+--max-cycles "${CYCLES}"} --log "${log}"
    rc=$?
    set -e
    case "${rc}" in
        0) verdict=good ;;
        2) verdict=capped; capped=$((capped + 1)) ;;
        1) verdict=diverged-or-bad-trap; fail=$((fail + 1)) ;;
        *) verdict=died; fail=$((fail + 1)) ;;
    esac
    text=$(sed 's/\x1b\[[0-9;]*m//g' "${log}" 2>/dev/null || true)
    instr=$(grep -oE 'instrCnt = [0-9,]+' <<<"${text}" | tail -1 | tr -dc 0-9 || true)
    cyc=$(grep -oE 'cycleCnt = [0-9,]+' <<<"${text}" | tail -1 | tr -dc 0-9 || true)
    wall=$(sed -n 's/^\[emu.sh\] wall_s \([0-9]*\).*/\1/p' "${log}" 2>/dev/null | tail -1 || true)
    printf '%s\t%s\t%s\t%s\t%s\n' "${name}" "${verdict}" "${instr:--}" "${cyc:--}" "${wall:--}" >> "${OUT}/summary.tsv"
done

column -t -s $'\t' "${OUT}/summary.tsv"
# A capped program is an open question; an empty corpus checked nothing.
isa_verdict=$(verdict_of_counts "$(( ${#corpus[@]} - fail - capped ))" "${fail}" "${capped}")
case "${isa_verdict}" in
    FAIL)    say "${fail} of ${#corpus[@]} failed against NEMU" ;;
    PARTIAL) [ "${capped}" -gt 0 ] || { say "PARTIAL: no program ran — the corpus is empty"; }
             [ "${capped}" = 0 ] || say "PARTIAL: ${capped} of ${#corpus[@]} capped at ${CYCLES} cycles before their trap" ;;
    *)       say "all ${#corpus[@]} agree with NEMU to their good trap" ;;
esac
verdict_exit "${isa_verdict}"
}; exit