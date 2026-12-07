#!/usr/bin/env bash
#
# Dump XSTop's block-to-block connectivity for assign-pins.py (TODO #120o).
#
#   designs/xiangshan/hw/pnr/dump-conn.sh [top.odb]     # -> build/pnr/pins/conn.tsv
#
# One row per connected pin of every hardened block in the top:
#   <block master> <pin> <net> <partners: block masters, "cell", "port", sorted>
# The odb is any of the top's results that has its netlist with the blocks as
# masters; the default is the assembly's 1_synth.odb. Connectivity is all that is
# read, so which abstracts the odb was built over does not matter.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"
ODB="${1:-$DESIGN_DIR/build/pnr/results/asap7/xiangshan/assembly/1_synth.odb}"
OUT="$DESIGN_DIR/build/pnr/pins"
[ -s "$ODB" ] || { echo "dump-conn: no $ODB -- run the top's synth first" >&2; exit 2; }
[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
mkdir -p "$OUT"
cat > "$OUT/dump-conn.tcl" <<EOF
read_db {$ODB}
set f [open {$OUT/conn.tsv.tmp} w]
foreach inst [[ord::get_db_block] getInsts] {
  if {![[\$inst getMaster] isBlock]} continue
  set m [[\$inst getMaster] getName]
  foreach it [\$inst getITerms] {
    set n [\$it getNet]
    if {\$n eq "NULL"} continue
    set others {}
    foreach o [\$n getITerms] {
      set oi [\$o getInst]
      if {\$oi eq \$inst} continue
      if {[[\$oi getMaster] isBlock]} {lappend others [[\$oi getMaster] getName]} else {lappend others cell}
    }
    if {[llength [\$n getBTerms]]} {lappend others port}
    puts \$f "\$m\t[[\$it getMTerm] getName]\t[\$n getName]\t[lsort -unique \$others]"
  }
}
close \$f
exit
EOF
"$OPENROAD_EXE" -no_init -exit "$OUT/dump-conn.tcl" > "$OUT/dump-conn.log" 2>&1
mv "$OUT/conn.tsv.tmp" "$OUT/conn.tsv"
echo "dump-conn: $(wc -l < "$OUT/conn.tsv") block pins -> $OUT/conn.tsv"
