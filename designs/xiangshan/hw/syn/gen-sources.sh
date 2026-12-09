#!/usr/bin/env bash
#
# The XiangShan source set ORFS synthesises, macros included (TODO #120c, #120e).
#
#   designs/xiangshan/hw/syn/gen-sources.sh <work-dir>     # the synth stage runs it
#
# hdl/scripts/synth.sh calls this for a design whose RTL this repository does
# not generate, before handing pnr/config.mk to ORFS -- the same hook cva6-ara's
# source list uses. Here it does four things, each only when its input moved:
#
#   1. elaborate.     designs/xiangshan/hw/elaborate.sh, when build/rtl has no
#                     elaboration of the pin (elaborate.tsv names the pin it
#                     measured). ~5 min, ~15 GiB; see hw/README.md.
#   2. inventory.     gen_sources.py reads every memory out of the Verilog,
#                     decides macro or flops (D-0008), and writes the file
#                     lists, the macro wrappers and srams.cfg.
#   3. macro views.   hdl/scripts/gen-srams.sh with a bit mask, into
#                     <work-dir>/views/{lef,lib,verilog} -- what config.mk's
#                     ADDITIONAL_LEFS/LIBS bind.
#   4. FF views.      derate-views-ff.py derives <work-dir>/views/lib_ff from
#                     views/lib (D-0013): the bc corner's macro liberty, which
#                     the configs' CORNERS = tc bc reads hold against. It
#                     rewrites only a file whose text changed.
#
# Nothing here is committed output: the views are derived from the elaboration
# on every run, so a pin move that changes a cache changes the macros with it.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

WORK="${1:?usage: gen-sources.sh <work-dir>}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HW="$(cd "$HERE/.." && pwd)"
DESIGN_DIR="$(cd "$HW/.." && pwd)"
REPO="$(cd "$DESIGN_DIR/../.." && pwd)"
RTL="$DESIGN_DIR/build/rtl"
PIN="$(git -C "$HW/xiangshan" rev-parse HEAD 2>/dev/null || echo none)"
PYTHON="${PYTHON:-python3}"

mkdir -p "$WORK"

# 1. The elaboration, if the one on disk is not of this pin.
if [ "$(sed -n 's/^pin\t//p' "$RTL/elaborate.tsv" 2>/dev/null)" != "$PIN" ]; then
    echo "gen-sources.sh: no elaboration of ${PIN:0:9} under build/rtl -- elaborating" >&2
    bash "$HW/elaborate.sh" --out "$RTL" >&2
else
    echo "gen-sources.sh: elaboration of ${PIN:0:9} is current ($(sed -n 's/^date\t//p' "$RTL/elaborate.tsv"))" >&2
fi

# 2. The inventory and the file lists.
"$PYTHON" "$HERE/gen_sources.py" "$RTL" "$WORK" >&2

# 3. The macro views, regenerated only when srams.cfg changed.
if ! cmp -s "$WORK/srams.cfg" "$WORK/views/srams.cfg" 2>/dev/null; then
    rm -rf "$WORK/views"
    SRAM_MASK_GRANULE=1 bash "$REPO/hdl/scripts/gen-srams.sh" \
        "$WORK/srams.cfg" "$WORK/views" "$DESIGN_DIR/build/srams" >&2
    cp "$WORK/srams.cfg" "$WORK/views/srams.cfg"
fi

# 4. The macros' FF views, for the bc corner.
"$PYTHON" "$HERE/derate-views-ff.py" "$WORK" >&2
echo "gen-sources.sh: $(ls "$WORK/views/lef" | wc -l) macro views under ${WORK#"$REPO/"}/views" >&2
}; exit
