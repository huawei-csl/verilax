#!/usr/bin/env bash
# gen-sources.sh — assemble the cva6ara_soc SystemVerilog source set for ORFS'
# native slang front-end (TODO #41). This REPLACES gen-slang.sh: with the 26Q2
# OpenROAD/yosys (0.63) ORFS reads the SV directly via `SYNTH_HDL_FRONTEND=slang`
# (synth_preamble.tcl → `plugin -i slang; read_slang ...`), elaborating the SoC
# *hierarchically* and running `proc` per-module — so there is no flat 258k-cell
# blob for the pinned yosys to choke on (the #38 PROC_DLATCH segfault). We no
# longer pre-`proc` in a separate yosys (the retired cva6ara-fe env) nor emit a
# JSON cell-netlist; we just hand ORFS a curated list of sources.
#
# Output: three plain token files in <work-dir>, consumed by config.mk via
# `$(shell cat ...)` and exported as ORFS' standard slang inputs:
#   cva6ara_soc.files.f    -> VERILOG_FILES         (one source file per line)
#   cva6ara_soc.defines.f  -> VERILOG_DEFINES       (`-D NAME` tokens)
#   cva6ara_soc.incdirs.f  -> VERILOG_INCLUDE_DIRS  (bare include dirs)
# We deliberately do NOT use slang's `-F` command-file form for VERILOG_FILES:
# ORFS lists VERILOG_FILES as Makefile prerequisites (YOSYS_DEPENDENCIES), so a
# bare `-F` token would become a bogus prereq ("No rule to make target '-F'").
# Real file paths are valid prereqs and give correct incremental rebuilds — this
# mirrors ORFS' own asap7/cva6 + asap7/ibex slang designs.
#
# Usage:  designs/cva6-ara/hw/syn/gen-sources.sh <work-dir>
#         (the flow runs it; <work-dir> defaults to designs/cva6-ara/build/syn)
# env:    BENDER (default: bender),
#         TC_SRAM_BLACKBOX=1 → legacy single tc_sram blackbox (no fakeram macros).
set -euo pipefail

WORK="${1:?usage: gen-sources.sh <work-dir>}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# designs/<name>/hw/syn -> designs/<name>/hw, and the repository two above it.
HW="$(cd "$HERE/.." && pwd)"
DESIGN_DIR="$(cd "$HW/.." && pwd)"
REPO="$(cd "$DESIGN_DIR/../.." && pwd)"
BENDER="${BENDER:-bender}"
ARA_HW="$HW/ara/hardware"

mkdir -p "$WORK"
cd "$REPO"

# --- 0. behaviour-preserving slang-compat rewrites (idempotent, in-place) ----
# slang parses CVA6/Ara's SystemVerilog fully; two tiny source rewrites are still
# needed because yosys-slang's RTLIL lowering can't take them (the parser accepts
# them). Both are mechanical and behaviour-preserving; applied only if not already
# present (re-run safe). Same two rewrites the retired gen-slang.sh applied.
DISP="$ARA_HW/src/ara_dispatcher.sv"
APKG="$ARA_HW/include/ara_pkg.sv"

# (a) enum methods .next()/.prev() on vew_e / vlmul_e. Both are dense, contiguous
#     3-bit enums (000..111) declared in numeric order, so .next()/.prev() are
#     exactly type'(x +/- 1) with natural 3-bit wraparound. yosys-slang does not
#     lower enum methods on non-constant operands; the cast form is equivalent.
if grep -q '\.next()\|\.prev()' "$DISP"; then
  perl -i -pe "s/\Qcsr_vtype_q.vsew.next()\E/vew_e'(csr_vtype_q.vsew + 1)/g;
               s/\Qcsr_vtype_q.vsew.prev()\E/vew_e'(csr_vtype_q.vsew - 1)/g;
               s/\Qara_req.emul.next()\E/vlmul_e'(ara_req.emul + 1)/g;" "$DISP"
  echo "gen-sources.sh: rewrote enum .next()/.prev() in ara_dispatcher.sv"
else
  echo "gen-sources.sh: ara_dispatcher enum rewrite already applied"
fi

# (b) an elaboration-only $error in a case default that flags unsupported
#     NrLanes (1/2/4/8/16). NrLanes is always valid here, so the branch is dead;
#     yosys-slang rejects $error as an unsupported system task regardless. Drop
#     it to a null statement.
if grep -q '\$error("Error. Supported number of lanes' "$APKG"; then
  perl -i -pe 's/\$error\("Error\. Supported number of lanes are 1, 2, 4, 8, 16\."\);/; \/\/ synth: elaboration-only \$error dropped for yosys-slang/g' "$APKG"
  echo "gen-sources.sh: dropped elaboration \$error in ara_pkg.sv"
else
  echo "gen-sources.sh: ara_pkg \$error rewrite already applied"
fi

# (d) Tool-friendly div/sqrt: swap Ara's loopy PULP/Lei MVP unit for the loop-free
#     T-Head C910 multi-format unit (THMULTI). Shared, idempotent fixup also used
#     by the sim flow. See TIMING-RESULTS.md, TODO #17.
"$HW/ara-patches/apply-divsqrt-thmulti.sh"

# (e) Break the residual false comb-loops in Ara's SLDU NP2 stride detect: feed
#     the popcount from a shadow of ara_req.stride driven by the decode sources,
#     not the muxed struct field. Shared, idempotent fixup. See TODO #33.
"$HW/ara-patches/apply-dispatcher-np2-loopbreak.sh"

# --- 1. bender file list (CVA6 + Ara). Same target/defs as the sim flow. -----
FLIST="$WORK/cva6ara_soc.flist.f"
( cd "$ARA_HW" && "$BENDER" script flist-plus \
    -t rtl -t cv64a6_imafdcv_sv39 \
    -t tech_cells_generic_include_tc_sram \
    -t tech_cells_generic_include_tc_clk \
    -t exclude_first_pass_decoder \
    -t ara_test -t cva6_test -t verilator \
    -t tech_cells_generic_exclude_deprecated \
    --define COMMON_CELLS_ASSERTS_OFF ) > "$FLIST"

# --- 2. emit VERILOG_DEFINES (-D NAME tokens) --------------------------------
# VERILATOR: RTL is verilator-clean; sim/assert-only regions are `ifndef VERILATOR`.
DEFS="$WORK/cva6ara_soc.defines.f"
{
  echo "-D VERILATOR"
  # bender +define+NAME[=val] -> -D NAME[=val]
  grep -E '^\+define\+' "$FLIST" | sed -E 's/^\+define\+/-D /'
} > "$DEFS"

# --- 3. emit VERILOG_INCLUDE_DIRS (bare dirs) --------------------------------
# OT prim incdir first (guard precedence), then bender's incdirs (+incdir+ stripped).
INCS="$WORK/cva6ara_soc.incdirs.f"
{
  echo "$HW/opentitan/hw/ip/prim/rtl"
  grep -E '^\+incdir\+' "$FLIST" | sed -E 's/^\+incdir\+//'
} > "$INCS"

# --- 4. emit VERILOG_FILES (one source file per line) ------------------------
# slang compiles all files as one unit (order-independent), but we keep a sensible
# order for readability/diffing.
FILES="$WORK/cva6ara_soc.files.f"
{
  # tc_sram is swapped for the SRAM-macro mapping (#14): fakeram_bb.sv blackboxes
  # the ASAP7 macros, tc_sram.sv (our wrapper) maps each geometry to one. The
  # macros are also auto-blackboxed from ADDITIONAL_LIBS' liberty (config.mk).
  # TC_SRAM_BLACKBOX=1 → legacy single tc_sram blackbox (synthesis-only).
  if [ "${TC_SRAM_BLACKBOX:-0}" = "1" ]; then
    echo "$HERE/tc_sram_bb.sv"
  else
    echo "$HERE/fakeram_bb.sv"
    echo "$HERE/tc_sram.sv"
  fi
  # our SoC RTL + the OpenTitan prim/tlul subset (lint.f), absolute paths
  grep -E '\.sv$' "$HW/soc/lint.f" | grep -vE '^\s*//' | sed "s#^#$REPO/#"
  # CVA6 + Ara sources from bender, minus tb / ara_soc / the stock tc_sram
  grep -E '\.s?v$' "$FLIST" | grep -vE '/tb/|_tb\.sv|_tb_verilator\.sv|/ara_soc\.sv|/tc_sram\.sv'
  # our top-level SoC wiring (cva6ara_rtl.f), absolute paths
  grep -E '\.sv$' "$HW/soc/cva6ara_rtl.f" | grep -vE '^\s*//' | sed "s#^#$REPO/#"
} > "$FILES"

echo "gen-sources.sh: wrote"
echo "  $FILES   ($(wc -l < "$FILES") source files)"
echo "  $DEFS  ($(wc -l < "$DEFS") defines)"
echo "  $INCS  ($(wc -l < "$INCS") incdirs)"
