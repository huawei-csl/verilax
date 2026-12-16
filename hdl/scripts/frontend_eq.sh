#!/usr/bin/env bash
#
# Prove one design's two front ends' Verilog equal from reset.
#
#   hdl/scripts/frontend_eq.sh --gold <pyCircuit .v> --gate <Spire .v> --top <name> --out <dir>
#
# A design with a Spire variant (design.yaml's `rtl-spire:`) has two emissions
# of one top module: `designs/<d>/build/<top>.v` and `designs/<d>/build/spire/<top>.v`.
# This proves them the same machine with the recipe hdl/scripts/spire_hier_eq.sh
# and lec.sh use for their sequential rows: both flattened, `miter -equiv`, rst
# forced high in cycle 0 and the outputs compared from cycle 1 with rst free
# afterwards, every latch from zero (ABC's `zero`), `dprove` on the AIGER. Exit
# 0 only for "equivalent"; the verdict, the scripts and the log are left in --out.
#
# Both sides start every flop at zero, so a register that reset leaves alone
# starts equal on both sides; what the design does with one before writing it is
# its own business. Both tops must have the same ports with a synchronous `rst`.
{   # Bash parses this whole group before it runs a line of it (TODO #113a).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
YOSYS="${YOSYS_EXE:-yosys}"
case "${YOSYS}" in */*) ABC="${YOSYS%/*}/yosys-abc" ;; *) ABC=yosys-abc ;; esac
ABC="${ABC_EXE:-${ABC}}"

gold= gate= top= out=
while [ $# -gt 0 ]; do
    case "$1" in
        --gold) gold=$2; shift 2 ;; --gate) gate=$2; shift 2 ;;
        --top) top=$2; shift 2 ;; --out) out=$2; shift 2 ;;
        *) echo "frontend_eq: unknown argument $1" >&2; exit 2 ;;
    esac
done
for v in gold gate top out; do
    [ -n "${!v}" ] || { echo "frontend_eq: --${v} is required" >&2; exit 2; }
done
gold=$(realpath "${gold}") gate=$(realpath "${gate}")
mkdir -p "${out}"
out=$(realpath "${out}")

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
read_verilog -sv ${gate}
hierarchy -check -top ${top}
proc
flatten
opt_clean
rename ${top} gate
design -stash gate
read_verilog -sv ${gold}
hierarchy -check -top ${top}
proc
flatten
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
    echo "frontend_eq: ${top}: $(basename "${gate}") (gate) is equivalent to $(basename "${gold}") (gold) from reset — $(grep -E 'Networks are equivalent' "${out}/dprove.log" | tail -1)"
    exit 0
fi
echo "frontend_eq: ${top}: NOT proven equivalent — ${out}/dprove.log" >&2
grep -E "asserted in frame|NOT EQUIVALENT|not equivalent|UNDECIDED" "${out}/dprove.log" | tail -2 >&2
exit 1
}; exit
