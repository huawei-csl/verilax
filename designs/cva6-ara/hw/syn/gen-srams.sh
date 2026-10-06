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
#
# The generator and its patch set moved to hdl/scripts/gen-srams.sh (TODO
# #120e) so a second design can use them; that script's header and PATCHES
# notes are the ones that were here. This wrapper keeps this design's paths,
# its byte mask (SRAM_MASK_GRANULE=8, the default), and the firmware backdoor,
# which is this design's alone.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO="$(cd "$DESIGN_DIR/../.." && pwd)"

# WHERE THE VIEWS GO, and it is not beside this script. Upstream keeps the macro
# views next to the generator; this tree keeps them with the rest of the P&R
# recipe, because `pnr/config.mk` is what binds them (ADDITIONAL_LEFS/LIBS point
# at `pnr/lef` and `pnr/lib`). `verilog/` joins them: the behavioural bodies are
# the gate-level firmware run's, and they belong wherever the other two views are.
VIEWS="$DESIGN_DIR/pnr"

# And the work dir is a build artifact, so it goes under the design's build root.
WORK="${1:-$DESIGN_DIR/build/srams}"

SRAM_MASK_GRANULE=8 bash "$REPO/hdl/scripts/gen-srams.sh" "$VIEWS/srams.cfg" "$VIEWS" "$WORK"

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
