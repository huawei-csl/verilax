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
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"

# WHERE THE VIEWS GO, and it is not beside this script. Upstream keeps the macro
# views next to the generator; this tree keeps them with the rest of the P&R
# recipe, because `pnr/config.mk` is what binds them (ADDITIONAL_LEFS/LIBS point
# at `pnr/lef` and `pnr/lib`). The script still wrote to `hw/syn/{lef,lib}` after
# the move, so a regeneration landed in a directory nothing reads and the run
# went on using the old views. `verilog/` joins them: the behavioural bodies are
# the gate-level firmware run's, and they belong wherever the other two views are.
VIEWS="$DESIGN_DIR/pnr"

# And the work dir is a build artifact, so it goes under the design's build root
# rather than into a `hw/syn/work` this projection does not have.
WORK="${1:-$DESIGN_DIR/build/srams}"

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
# --force, because the PATCHES below edit these files in place: without it a
# re-run patches an already-patched tree and every anchor below has to be able
# to recognise its own output. Checking the pin out clean makes each patch a
# function of upstream's text alone.
git -C "$FR_DIR" checkout --quiet --force "$FAKERAM_PIN"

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
# (d) the write is an OR, and it is whole-word. Two defects in one line. The
#     stock generator emits `mem[addr_in] <= (wd_in) | (mem[addr_in])`, with the
#     correct masked form sitting commented out below it (create_verilog.py:74-75),
#     and it emits no write-mask port at all -- the whole `w_mask_in` bus is
#     commented out of all three views. A bit set once can never be cleared, and
#     a sub-word write clobbers the rest of the word. Both are invisible to the
#     LEF/LIB flow these macros were generated for and fatal to the gate-level
#     firmware run that reads them. So this patch restores the masked write AND
#     the port it needs: `w_mask_in`, byte-granular, which is exactly tc_sram's
#     `be_i` (tc_sram.sv wires one to the other).
#
#     WHY A BYTE MASK AND NOT THE BIT MASK UPSTREAM COMMENTED OUT. Every driver
#     in this SoC is byte-granular -- AXI `wstrb` on the RAM, CVA6's dcache data
#     array (`BYTE_ACCESS(1)`), Ara's VRF banks -- so a bit mask would cost 8x
#     the pins to carry information nothing has. `w_mask_in` is therefore
#     ceil(BITS/8) wide and each bit gates eight stored bits, the last one
#     partially when BITS is not a multiple of 8 (64x46, 64x47). That is bit for
#     bit what the behavioural tc_sram does (tech_cells_generic tc_sram.sv:151).
#
#     WHAT IT COST TO FIND: with `be_i` dropped, `sw`/`fsw` to a 64-bit word
#     overwrote its neighbour, so hello_world's own inputs came back corrupted --
#     `conform-synth` measured a netlist that DISAGREED with firmware the `rtl`
#     leg passes, with exactly half the FP elements wrong (the even ones, each
#     clobbered by the store to the odd one beside it).
# (e) the LEF and (f) the LIB carry the same port, for the same reason: a macro
#     whose Verilog has a pin its physical views do not is a macro P&R cannot
#     place. Both are upstream's own commented-out code, re-widened to the byte
#     mask and switched on.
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
# (d) utils/create_verilog.py — a masked write, and the mask port to drive it
cv = root / "utils" / "create_verilog.py"
s = cv.read_text()
if "MASK_BITS" in s:
    print("gen-srams.sh: create_verilog.py already patched")
else:
    # The port, the parameter and the declaration. Both generated views carry
    # them -- the .v the gate legs simulate and the .bb.v they do not -- so these
    # are deliberately not anchored to one of the two functions.
    for old, new in [
      ("""    for i in range(int(num_rwport)) :
      V_file.write('   wd_in,\\n')
    #for i in range(int(num_rwport)) :
    #  V_file.write('   w_mask_in,\\n')
""",
       """    for i in range(int(num_rwport)) :
      V_file.write('   wd_in,\\n')
    for i in range(int(num_rwport)) :
      V_file.write('   w_mask_in,\\n')
"""),
      ("""    V_file.write('   parameter corrupt_mem_on_X_p = 1;\\n')""",
       """    V_file.write('   parameter MASK_BITS = %s;\\n' % str(-(-int(bits) // 8)))
    V_file.write('   parameter corrupt_mem_on_X_p = 1;\\n')"""),
      ("""    for i in range(int(num_rwport)) :
      V_file.write('   input  [BITS-1:0]        wd_in;\\n')
    #for i in range(int(num_rwport)) :
    #  V_file.write('   input  [BITS-1:0]        w_mask_in;\\n')
""",
       """    for i in range(int(num_rwport)) :
      V_file.write('   input  [BITS-1:0]        wd_in;\\n')
    for i in range(int(num_rwport)) :
      V_file.write('   input  [MASK_BITS-1:0]   w_mask_in;\\n')
"""),
      # The mask, expanded to one bit per stored bit. A `generate` rather than a
      # loop in the write itself: it is a constant fan-out of the mask bus, and
      # Verilator elaborates it once instead of walking BITS iterations per write.
      ("""    V_file.write('   reg    [BITS-1:0]        mem [0:WORD_DEPTH-1];\\n')
    V_file.write('\\n')
    V_file.write('   integer j;\\n')""",
       """    V_file.write('   reg    [BITS-1:0]        mem [0:WORD_DEPTH-1];\\n')
    V_file.write('\\n')
    V_file.write('   // w_mask_in is byte-granular (tc_sram be_i); wmask is it expanded to\\n')
    V_file.write('   // one bit per stored bit, so a partial top byte -- BITS not a multiple\\n')
    V_file.write('   // of 8 -- masks exactly the bits that exist.\\n')
    V_file.write('   wire   [BITS-1:0]        wmask;\\n')
    V_file.write('   genvar gi;\\n')
    V_file.write('   generate\\n')
    V_file.write('      for (gi = 0; gi < BITS; gi = gi + 1) begin : g_wmask\\n')
    V_file.write('         assign wmask[gi] = w_mask_in[gi/8];\\n')
    V_file.write('      end\\n')
    V_file.write('   endgenerate\\n')
    V_file.write('\\n')
    V_file.write('   integer j;\\n')"""),
      ("""      V_file.write('            mem[addr_in] <= (wd_in) | (mem[addr_in]);\\n')""",
       """      V_file.write('            mem[addr_in] <= (wd_in & wmask) | (mem[addr_in] & ~wmask);\\n')"""),
      ("""    #V_file.write('      $setuphold (posedge clk, w_mask_in, 0, 0, notifier);\\n')""",
       """    V_file.write('      $setuphold (posedge clk, w_mask_in, 0, 0, notifier);\\n')"""),
    ]:
        assert old in s, "create_verilog.py: anchor not found (FakeRAM2.0 changed?)\n" + old
        s = s.replace(old, new)
    cv.write_text(s); print("gen-srams.sh: patched create_verilog.py (byte-masked write + w_mask_in)")

# (e) utils/create_lef.py — the mask pins, so the macro's physical view has the
#     port its Verilog has. Placed as their own group after wd_in, which is the
#     group they belong to; the pin budget the pin-fit floor (b) reads counts
#     them, so a macro that no longer fits grows rather than losing pins.
cl = root / "utils" / "create_lef.py"
s = cl.read_text()
if "w_mask_in[%d]" in s and "mask_bits" in s:
    print("gen-srams.sh: create_lef.py already patched (write mask)")
else:
    old_e1 = """    number_of_pins = 2*bits + addr_width + 3
    #number_of_pins = 3*bits + addr_width + 3 # 3 * bits -> write data, read data, write mask; + 3 -> clk, we_i, ce_i"""
    new_e1 = """    mask_bits = -(-int(bits) // 8) ;# cva6ara: byte write mask == tc_sram's BeWidth
    number_of_pins = 2*bits + mask_bits + addr_width + 3"""
    assert old_e1 in s, "create_lef.py: pin-count anchor not found (FakeRAM2.0 changed?)"
    s = s.replace(old_e1, new_e1)
    old_e2 = """    y_step += group_pitch-pin_pitch
    for i in range(int(addr_width)) :
        y_step = lef_add_pin( fid, mem, 'addr_in[%d]'%i, True, y_step, pin_pitch )"""
    new_e2 = """    y_step += group_pitch-pin_pitch
    for i in range(int(mask_bits)) :
        y_step = lef_add_pin( fid, mem, 'w_mask_in[%d]'%i, True, y_step, pin_pitch )

""" + old_e2
    assert old_e2 in s, "create_lef.py: addr_in pin-group anchor not found (FakeRAM2.0 changed?)"
    s = s.replace(old_e2, new_e2)
    cl.write_text(s); print("gen-srams.sh: patched create_lef.py (w_mask_in pins)")

# (f) utils/create_lib.py — the same port in the timing view. Upstream's own
#     commented-out bus, re-typed to the byte width and switched on. Its
#     memory_write() group is dropped: wd_in is the bus that writes the array,
#     and two buses claiming that group is not a thing a liberty reader is owed.
cb = root / "utils" / "create_lib.py"
s = cb.read_text()
if "_MASK)" in s:
    print("gen-srams.sh: create_lib.py already patched (write mask)")
else:
    old_f1 = """    addr_width    = math.ceil(math.log2(mem.depth))
    addr_width_m1 = addr_width-1"""
    new_f1 = old_f1 + """

    # cva6ara: byte write mask == tc_sram's BeWidth = ceil(DataWidth/ByteWidth)
    mask_bits     = -(-bits // 8)"""
    assert old_f1 in s, "create_lib.py: addr_width anchor not found (FakeRAM2.0 changed?)"
    s = s.replace(old_f1, new_f1)

    old_f2 = """    LIB_file.write( '    type (%s_ADDRESS) {\\n' % name)"""
    new_f2 = """    LIB_file.write( '    type (%s_MASK) {\\n' % name )
    LIB_file.write( '        base_type : array ;\\n')
    LIB_file.write( '        data_type : bit ;\\n')
    LIB_file.write( '        bit_width : %d;\\n' % mask_bits)
    LIB_file.write( '        bit_from : %d;\\n' % (mask_bits-1))
    LIB_file.write( '        bit_to : 0 ;\\n')
    LIB_file.write( '        downto : true ;\\n')
    LIB_file.write( '    }\\n')
""" + old_f2
    assert old_f2 in s, "create_lib.py: ADDRESS bus-type anchor not found (FakeRAM2.0 changed?)"
    s = s.replace(old_f2, new_f2)

    head = "#    for i in range(int(num_rwport)) :\n#      LIB_file.write('    bus(w_mask_in)"
    assert head in s, "create_lib.py: commented w_mask_in bus not found (FakeRAM2.0 changed?)"
    start = s.index(head)
    end   = s.index("    LIB_file.write('    cell_leakage_power", start)
    block = "\n".join(l[1:] if l.startswith("#") else l for l in s[start:end].split("\n"))
    assert "bus_type : %s_DATA" in block
    block = block.replace("bus_type : %s_DATA", "bus_type : %s_MASK")
    mw = """      LIB_file.write('        memory_write() {\\n')
      LIB_file.write('            address : addr_in;\\n')
      LIB_file.write('            clocked_on : "clk";\\n')
      LIB_file.write('        }\\n')
"""
    assert mw in block
    block = block.replace(mw, "")
    s = s[:start] + block + s[end:]
    cb.write_text(s); print("gen-srams.sh: patched create_lib.py (w_mask_in bus)")

PY

# --- 3. generate -------------------------------------------------------------
rm -rf "$OUT_DIR"
# The geometry list moved with the views: `srams.cfg` is pnr/'s, beside the
# lef/ and lib/ it describes, and this still read it from beside the script.
( cd "$FR_DIR" && python3 run.py --output_dir "$OUT_DIR" "$VIEWS/srams.cfg" )

# --- 4. collect into the design's committed view dirs ------------------------
mkdir -p "$VIEWS/lef" "$VIEWS/lib" "$VIEWS/verilog"
n=0
for d in "$OUT_DIR"/*/; do
  name="$(basename "$d")"
  cp "$d/$name.lef" "$VIEWS/lef/$name.lef"
  cp "$d/$name.lib" "$VIEWS/lib/$name.lib"
  cp "$d/$name.v"   "$VIEWS/verilog/$name.v"
  n=$((n+1))
done
echo "gen-srams.sh: wrote $n macros -> ${VIEWS#"$(cd "$DESIGN_DIR/../.." && pwd)/"}/{lef,lib,verilog}"

# --- 5. the firmware backdoor ------------------------------------------------
# The generator has no idea a simulator will want to load a program into these.
# Ara patches the same three DPI exports into tc_sram.sv for the RTL leg; the
# gate legs need them here, because after synthesis tc_sram is gone and the
# array lives in the macro. Injected rather than kept in the committed file, so
# a regeneration cannot drop it — the same reason the four PATCHES above exist.
python3 - "$VIEWS"/verilog/fakeram7_*.v <<'PY'
import sys, pathlib
INC = '\n  // The firmware backdoor. See fakeram_memload.svh for why it is in here.\n  `include "fakeram_memload.svh"\n\n'
n = 0
for p in map(pathlib.Path, sys.argv[1:]):
    s = p.read_text()
    if "fakeram_memload.svh" in s:
        continue
    i = s.rindex("\nendmodule")
    p.write_text(s[:i] + "\n" + INC + s[i+1:])
    n += 1
print(f"gen-srams.sh: injected the memload backdoor into {n} model(s)")
PY
printf '  %-22s %s\n' "MACRO" "SIZE (w BY h, um)"
for f in "$VIEWS"/lef/*.lef; do
  printf '  %-22s %s\n' "$(basename "$f" .lef)" "$(grep -iE '^\s*SIZE' "$f" | tr -s ' ' | sed 's/^ *SIZE //; s/ ;//')"
done
