#!/usr/bin/env bash
# apply-divsqrt-thmulti.sh — make Ara's FP div/sqrt tool-friendly.
#
# Ara hardcodes the PULP/Lei "MVP" iterative div/sqrt unit
# (hardware/src/lane/vmfpu.sv: `DivSqrtSel = fpnew_pkg::PULP`). That unit
# contains structural (false) combinational loops in its unrolled radix-2
# iteration network — Verilator flags UNOPTFLAT, yosys CHECK prints
# "found logic loop", and OpenSTA cannot trace a timing arc through them, so
# synth-level timing is meaningless. See
# hw/syn/designs/cva6ara_soc/TIMING-RESULTS.md (Appendix A) for the mechanism.
#
# fpnew ships a loop-free alternative — the T-Head C910 multi-format div/sqrt
# (`DivSqrtSel = fpnew_pkg::THMULTI`, fpnew's own default). Its only format gap
# is FP8 / FP8alt; our SoC is FPUSupportHalfSingleDouble (FP16/FP32/FP64, no
# FP8), so THMULTI covers every format we use. The T-Head RTL is already
# checked out (hardware/deps/fpnew/vendor/opene906/...) and listed in fpnew's
# Bender.yml, so this is a pure unit swap.
#
# Per the rule in ../README.md the submodule is never edited by hand: this build-time
# fixup is applied to the Ara working tree by both flows that consume it — the
# apply.sh driver beside this script. Idempotent (marker-guarded), so safe to
# run repeatedly; reverted by a `bender checkout` re-checkout, and re-applied
# the next time the driver runs.

set -euo pipefail

ARA="$(cd "$(dirname "${BASH_SOURCE[0]}")/../ara" && pwd)"
# Two independent fpnew instances both hardcode the loopy PULP div/sqrt:
#   1. Ara's per-lane VECTOR FPU      — vmfpu.sv         (localparam form)
#   2. CVA6's SCALAR FPU              — cva6 fpu_wrap.sv (port-connection form)
# Both must be swapped, or the residual instance keeps its combinational loops.
# THMULTI (C910) supports FP64/FP32/FP16/FP16ALT (no FP8) — covers both the
# vector (FPUSupportHalfSingleDouble) and CVA6 cv64a6_imafdcv (F+D) formats.
VMFPU="$ARA/hardware/src/lane/vmfpu.sv"
FPUWRAP="$ARA/hardware/deps/cva6/core/fpu_wrap.sv"

say()  { printf '  \033[1;34m·\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m!\033[0m %s\n' "$*" >&2; }

# $1 = file, $2 = human label. Matches both the localparam form
# (`DivSqrtSel = fpnew_pkg::PULP`) and the port form (`.DivSqrtSel (fpnew_pkg::PULP)`):
# nothing but a `(` ever sits between `DivSqrtSel` and `fpnew_pkg::`, so [^)]* is safe.
swap() {
  local f="$1" label="$2"
  if [[ ! -f "$f" ]]; then
    warn "$label: $f not found — skipping (run 'make vendor' / 'bender checkout' first?)"
    return 0
  fi
  if grep -qE 'DivSqrtSel[^)]*fpnew_pkg::THMULTI' "$f"; then
    say "$label divsqrt already THMULTI (skip)"
  elif grep -qE 'DivSqrtSel[^)]*fpnew_pkg::PULP' "$f"; then
    sed -i -E 's/(DivSqrtSel[^)]*fpnew_pkg::)PULP/\1THMULTI/' "$f"
    say "$label: DivSqrtSel PULP -> THMULTI (loop-free T-Head C910 div/sqrt)"
  else
    echo "apply-divsqrt-thmulti.sh: no PULP DivSqrtSel found in $f — Ara/CVA6 may" >&2
    echo "  have changed; re-check the swap before trusting it." >&2
    exit 1
  fi
}

swap "$VMFPU"   "vmfpu.sv (Ara vector FPU)"
swap "$FPUWRAP" "fpu_wrap.sv (CVA6 scalar FPU)"

echo "divsqrt-thmulti fixup applied."
