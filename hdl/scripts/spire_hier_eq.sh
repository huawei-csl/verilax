#!/usr/bin/env bash
#
# Prove a Spire design's hierarchical emission equal to its flat one.
#
#   hdl/scripts/spire_hier_eq.sh --root <dir> --entry <file.py> --module <Class> \
#                                --top <name> --reset '<style>' --out <dir>
#
# hdl/scripts/spire_hier.py makes every `block` a black-box instance of a module
# of its own when emitting; under SPIRE_HIER=flat the same source emits inlined,
# as Spire always did. This script emits both (spire_export.py), flattens the
# hierarchical one, and proves the two equal from reset with the recipe
# lec.sh uses for its sequential rows: `miter -equiv`, rst forced high in cycle
# 0 and the check from cycle 1, ABC `dprove` on the AIGER. Exit 0 only for
# "equivalent"; the verdict and both texts are left in --out.
#
# What it proves: the instance lines, the port order and the clock and reset
# wiring of every block are right — that the black boxes changed nothing.
# It says nothing about whether the design is right; its tests do that.
#
# A memory array (Spire's MemoryPrimitive) is mapped to flip-flops for the
# proof (`memory`), and ABC's `zero` starts every flop at 0, so the two copies'
# arrays start equal; reset clears none of an array, and what the design reads
# of one before writing it is its own business (the h264 tree's ARCH-RESET-001).
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../.." && pwd)"
[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
YOSYS="${YOSYS_EXE:-yosys}"
case "${YOSYS}" in */*) ABC="${YOSYS%/*}/yosys-abc" ;; *) ABC=yosys-abc ;; esac
ABC="${ABC_EXE:-${ABC}}"

root= entry= module= top= reset= out=
while [ $# -gt 0 ]; do
    case "$1" in
        --root) root=$2; shift 2 ;; --entry) entry=$2; shift 2 ;;
        --module) module=$2; shift 2 ;; --top) top=$2; shift 2 ;;
        --reset) reset=$2; shift 2 ;; --out) out=$2; shift 2 ;;
        *) echo "spire_hier_eq: unknown argument $1" >&2; exit 2 ;;
    esac
done
for v in root entry module top reset out; do
    [ -n "${!v}" ] || { echo "spire_hier_eq: --${v} is required" >&2; exit 2; }
done
mkdir -p "${out}"
exp=("${HERE}/spire-toolchain.sh" python "${HERE}/spire_export.py" --root "${root}" --entry "${entry}"
     --module "${module}" --top "${top}" --reset "${reset}")
"${exp[@]}" -o "${out}/hier.v" 2>"${out}/export.log"
SPIRE_HIER=flat "${exp[@]}" -o "${out}/flat.v" 2>>"${out}/export.log"
[ "$(grep -c '^module' "${out}/flat.v")" = 1 ] || { echo "spire_hier_eq: the flat emission is not one module" >&2; exit 1; }

cat > "${out}/sec_wrap.v" <<'V'
module sec_top(input clk, input rst, output bad);
  wire trig;
  reg first = 1'b1;
  always @(posedge clk) first <= 1'b0;
  miter u_miter (.in_clk(clk), .in_rst(rst | first), .trigger(trig));
  assign bad = trig & ~first;
endmodule
V
cat > "${out}/eq.ys" <<Y
read_verilog ${out}/hier.v
hierarchy -check -top ${top}
proc
flatten
opt_clean
rename ${top} gate
design -stash gate
read_verilog ${out}/flat.v
proc
opt_clean
rename ${top} gold
design -copy-from gate -as gate gate
miter -equiv -flatten gold gate miter
read_verilog ${out}/sec_wrap.v
hierarchy -top sec_top
proc
flatten
memory
async2sync
dffunmap
techmap
opt_expr
opt_clean
setundef -undriven -anyseq
aigmap
write_aiger ${out}/miter.aig
Y
"${YOSYS}" -q -l "${out}/eq.log" -s "${out}/eq.ys" >/dev/null
( cd "${out}" && "${ABC}" -c "read_aiger miter.aig; zero; strash; dprove" ) > "${out}/dprove.log" 2>&1
if grep -Eq "Networks are equivalent|UNSATISFIABLE" "${out}/dprove.log"; then
    echo "spire_hier_eq: ${top}: the hierarchical emission ($(grep -c '^module' "${out}/hier.v") modules) is equivalent to the flat one from reset"
    exit 0
fi
echo "spire_hier_eq: ${top}: NOT proven equivalent — ${out}/dprove.log" >&2
tail -5 "${out}/dprove.log" >&2
exit 1
}; exit
