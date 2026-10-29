#!/usr/bin/env bash
# gen-sources.sh <out-dir> — the source set ORFS's slang front-end reads for
# MemPool's hardened configuration (pnr/config.mk), as absolute paths:
#   <out-dir>/mp_tile.files.f    hw/rtl/mempool.f, then the SRAM macros' port declarations
#                                (hw/syn/fakeram_bb.sv)
# Called by hdl/scripts/synth.sh before it hands the design to pnr.sh.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
OUT="${1:-$DESIGN_DIR/build/syn}"
mkdir -p "$OUT"
RTL="$DESIGN_DIR/hw/rtl"
{
  grep -vE '^\s*(//|$)' "$RTL/mempool.f" | sed "s#^#$RTL/#"
  echo "$HERE/fakeram_bb.sv"
} > "$OUT/mp_tile.files.f.tmp"
mv "$OUT/mp_tile.files.f.tmp" "$OUT/mp_tile.files.f"
echo "$OUT/mp_tile.files.f"
