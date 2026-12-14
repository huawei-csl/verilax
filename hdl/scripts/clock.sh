# shellcheck shell=bash
# hdl/scripts/clock.sh — the one nanoseconds-to-picoseconds conversion.
#
# Sourced by scripts/flow.sh, hdl/scripts/pnr.sh and hdl/scripts/synth.sh,
# which each had their own `awk '{printf "%d", ns*1000}'`. `%d` truncates, and
# a decimal period is rarely exact in binary: 2.01 * 1000 is 2009.999…, so
# `--clock-ns 2.01` asked ORFS for 2009 ps. It bit hardest on --relax-clock,
# which hands pnr.sh a period it holds in ps as `%.3f` ns and reads it back:
# 95 of the first 10 000 whole-ps periods came back 1 ps short (1001 → 1000),
# and pnr.sh then named the variant after a period flow.sh never asked for.
#
# ns_to_ps <ns> — prints the period in whole picoseconds, rounded to nearest.
ns_to_ps() {
    awk -v ns="$1" 'BEGIN { ps = ns * 1000; printf "%d", (ps < 0 ? -int(-ps + 0.5) : int(ps + 0.5)) }'
}
