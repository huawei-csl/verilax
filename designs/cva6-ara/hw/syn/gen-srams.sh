#!/usr/bin/env bash
# gen-srams.sh — generate the ASAP7 SRAM macro views (LEF + LIB + behavioural
# Verilog) for every distinct tc_sram geometry in cva6ara_soc (TODO #14).
#
# These are the *physical* macro views that OpenROAD needs to place & route the
# SoC's memories as hard macros instead of synthesising 256 KiB of RAM to flops.
# They are bound at floorplan via config.mk's ADDITIONAL_LEFS / ADDITIONAL_LIBS
# wildcards and instantiated (by name) through the tc_sram -> fakeram wrapper
# (tc_sram.sv). The list of geometries lives in srams.cfg; re-derive it after a
# NR_LANES / VLEN bump with the one-liner at the foot of MEMORY-INVENTORY.md.
#
# Generator: ABKGroup/BSG FakeRAM2.0 (the same black-box SRAM generator ORFS'
# own asap7 fakerams use), pinned below. It is fetched into the (git-ignored)
# work dir and lightly patched in place — two behaviour-preserving knobs the
# stock generator lacks (see PATCHES below). Output is copied into the design's
# lef/ lib/ verilog/ dirs (committed, so P&R runs offline).
#
# Usage:   hw/syn/designs/cva6ara_soc/gen-srams.sh [work-dir]
#   work-dir defaults to hw/syn/work. Network is needed only the first time
#   (to clone FakeRAM2.0); re-runs are offline and idempotent.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CVA6ARA_ROOT="${CVA6ARA_ROOT:-$(cd "$HERE/../../../.." && pwd)}"
WORK="${1:-$CVA6ARA_ROOT/hw/syn/work}"

FAKERAM_REPO="https://github.com/maliberty/FakeRAM2.0.git"
FAKERAM_PIN="964c34ed395603bacdc87f278c74eaeaf292c720"   # 2023-06-01, ORFS-compatible
FR_DIR="$WORK/fakeram20"
OUT_DIR="$WORK/fakeram_out"

mkdir -p "$WORK"

# --- 1. fetch the generator (pinned) ----------------------------------------
if [ ! -d "$FR_DIR/.git" ]; then
  echo "gen-srams.sh: cloning FakeRAM2.0 @ ${FAKERAM_PIN:0:10} -> $FR_DIR"
  git clone "$FAKERAM_REPO" "$FR_DIR"
fi
git -C "$FR_DIR" fetch --quiet origin || true
git -C "$FR_DIR" checkout --quiet "$FAKERAM_PIN"

# --- 2. PATCHES (idempotent, anchor-based) ----------------------------------
# (a) per-SRAM column_mux_factor: the stock generator only reads a single global
#     column_mux from the process block, so the deep ROM/RAM can't be reshaped
#     independently of the shallow cache arrays. Honour an optional per-SRAM
#     override in srams.cfg instead.
# (b) pin-fit height floor: a short, wide array (64x256) has too little height
#     to host its M4 pins at min pitch; the stock generator errors out. Grow the
#     LEF height (snapped) to fit the pins instead of failing.
python3 - "$FR_DIR" <<'PY'
import sys, pathlib
root = pathlib.Path(sys.argv[1])

# (a) utils/area.py
ap = root / "utils" / "area.py"
s = ap.read_text()
old_a = "  column_mux_factor   = process.column_mux_factor"
new_a = "  column_mux_factor   = int(sram_data.get('column_mux_factor', process.column_mux_factor))"
if new_a not in s:
    assert old_a in s, "area.py: column_mux anchor not found (FakeRAM2.0 changed?)"
    ap.write_text(s.replace(old_a, new_a)); print("gen-srams.sh: patched area.py (per-SRAM column_mux)")
else:
    print("gen-srams.sh: area.py already patched")

# (b) utils/create_lef.py
cl = root / "utils" / "create_lef.py"
s = cl.read_text()
old_b = '''    if number_of_spare_tracks < 0:
        print("Error: not enough tracks (num pins: %d, available tracks: %d)." % (number_of_pins, number_of_tracks_available))
        sys.exit(1)'''
new_b = '''    if number_of_spare_tracks < 0:
        # #H14 pin-fit height floor: a short, wide SRAM (e.g. 64x256) has
        # too little height to host all its M4 pins at min pitch. Grow the macro
        # height to fit them (+1 spare track), snapped to snap_height, keeping
        # w/h consistent for the SIZE + pin RECTs below. Predictive-only.
        req_h = (number_of_pins + 1) * min_pin_pitch + 2 * y_offset
        snap_h_um = mem.process.snap_height_nm / 1000.0
        h = math.ceil(req_h / snap_h_um) * snap_h_um
        mem.height_um = h
        mem.area_um2 = mem.width_um * mem.height_um
        number_of_tracks_available = math.floor((h - 2*y_offset) / min_pin_pitch)
        number_of_spare_tracks = number_of_tracks_available - number_of_pins
        print("Note: grew %s height to %.3f um to fit %d pins." % (name, h, number_of_pins))'''
if "pin-fit height floor" not in s:
    assert old_b in s, "create_lef.py: track-error anchor not found (FakeRAM2.0 changed?)"
    cl.write_text(s.replace(old_b, new_b)); print("gen-srams.sh: patched create_lef.py (pin-fit height floor)")
else:
    print("gen-srams.sh: create_lef.py already patched")
PY

# --- 3. generate -------------------------------------------------------------
rm -rf "$OUT_DIR"
( cd "$FR_DIR" && python3 run.py --output_dir "$OUT_DIR" "$HERE/srams.cfg" )

# --- 4. collect into the design's committed view dirs ------------------------
mkdir -p "$HERE/lef" "$HERE/lib" "$HERE/verilog"
n=0
for d in "$OUT_DIR"/*/; do
  name="$(basename "$d")"
  cp "$d/$name.lef" "$HERE/lef/$name.lef"
  cp "$d/$name.lib" "$HERE/lib/$name.lib"
  cp "$d/$name.v"   "$HERE/verilog/$name.v"
  n=$((n+1))
done
echo "gen-srams.sh: wrote $n macros -> lef/ lib/ verilog/"
printf '  %-22s %s\n' "MACRO" "SIZE (w BY h, um)"
for f in "$HERE"/lef/*.lef; do
  printf '  %-22s %s\n' "$(basename "$f" .lef)" "$(grep -iE '^\s*SIZE' "$f" | tr -s ' ' | sed 's/^ *SIZE //; s/ ;//')"
done
