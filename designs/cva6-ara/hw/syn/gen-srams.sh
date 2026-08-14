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
# work dir and lightly patched in place — three behaviour-preserving knobs the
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
# (c) x-only pin depth: the stock generator uses pin_width_nm for both the
#     signal pin's y-height and x-depth. An optional "pin_depth_nm" cfg key
#     deepens only the x-extent (y pitch/height untouched, so no pin-to-pin
#     overlap at the 48 nm pitch). At >= pitch+width (72) every placement puts
#     a routing track inside the pin column, so every via access point is
#     on-pin — the #93/#62 DRT-0206 fix (DRT0206-PIN-ACCESS.md §12.2).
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

# (c) utils/class_process.py + utils/create_lef.py — x-only pin depth (#93/#62)
cp = root / "utils" / "class_process.py"
s = cp.read_text()
old_c = "    self.pin_width_um = self.pin_width_nm / 1000.0"
new_c = old_c + """
    # #H93/#H62: optional x-only signal-pin depth; default = pin_width
    # (stock geometry). See gen-srams.sh PATCHES note (c).
    self.pin_depth_um = int(json_data.get('pin_depth_nm', json_data['pin_width_nm'])) / 1000.0"""
if "pin_depth_um" not in s:
    assert old_c in s, "class_process.py: pin_width anchor not found (FakeRAM2.0 changed?)"
    cp.write_text(s.replace(old_c, new_c)); print("gen-srams.sh: patched class_process.py (pin_depth_nm key)")
else:
    print("gen-srams.sh: class_process.py already patched")

s = cl.read_text()
old_d = "  pw  = mem.process.pin_width_um"
new_d = "  pw  = mem.process.pin_depth_um ;# RECT x-depth only; y-height stays pin_width (#H93)"
if "pin_depth_um" not in s:
    assert old_d in s, "create_lef.py: lef_add_pin pin-width anchor not found (FakeRAM2.0 changed?)"
    cl.write_text(s.replace(old_d, new_d)); print("gen-srams.sh: patched create_lef.py (x-only pin depth)")
else:
    print("gen-srams.sh: create_lef.py already patched (pin depth)")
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
