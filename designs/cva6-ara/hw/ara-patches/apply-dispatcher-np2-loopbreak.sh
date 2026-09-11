#!/usr/bin/env bash
# apply-dispatcher-np2-loopbreak.sh — break the residual false comb-loops in
# Ara's SLDU power-of-two (NP2) stride detection.
#
# --- The loop ---------------------------------------------------------------
# After the PULP->THMULTI div/sqrt swap (apply-divsqrt-thmulti.sh) cleared the
# divsqrt loop-nets, the synth `yosys CHECK` *still* reports false combinational
# self-loops — now inside `i_system.i_ara.i_dispatcher`, on the nets
# `is_stride_np2` and `sldu_popc` (hw/syn/work / ORFS 1_2_yosys.log).
#
# Mechanism (ara_dispatcher.sv:269-287): the popcount `i_np2_stride` reads the
# *muxed* decoder output `ara_req.stride`, and its result `is_stride_np2` is
# written straight back into the SAME decoder struct as `ara_req.is_stride_np2`
# (e.g. lines 968/1219/1941/2627). At net granularity the tool collapses the
# giant decoder `$pmux` and sees:
#
#     ara_req.stride -> i_np2_stride (popcount $add tree) -> $gt (>1)
#                    -> is_stride_np2 -> ara_req.is_stride_np2 -> (ara_req) ...
#
# i.e. a self-loop through `ara_req`. It is FALSE — `stride` (an input-derived
# field) and `is_stride_np2` (a different field) never truly feed each other;
# the cycle is pure whole-struct aliasing, the same class as the divsqrt loops
# (see hw/syn/designs/cva6ara_soc/TIMING-RESULTS.md Appendix A). Verilator waives
# it via -Wno-UNOPTFLAT; yosys proceeds; but OpenSTA cannot trace an arc through
# it, so it muddies synth-level timing.
#
# --- The fix (two steps) ----------------------------------------------------
# STEP A — feed the popcount from the stride *source* rather than the muxed
# `ara_req.stride`. Every `ara_req.stride = X` assignment in the decoder takes X
# from inputs/constants only (`acc_req_i.rs1`, the sign-extended immediate,
# `acc_req_i.rs2`, `1`, `'0`) — never from `ara_req`. So we introduce a shadow
# net `slide_stride` that mirrors each of those assignments (same RHS, same
# branch, same blocking order, all inside the one `p_decoder` always_comb) and
# point `i_np2_stride.data_i` at the shadow. `slide_stride` therefore carries the
# identical value `ara_req.stride` would — popcount/`is_stride_np2` results are
# bit-identical — but it is NOT a field of `ara_req`, so the popcount input no
# longer traces back through the struct and the whole-struct SCC is broken.
#
# STEP B — give `slide_stride` a TOP-LEVEL default. `ara_req.stride` gets a
# value in *every* state because the whole struct is defaulted at the top of
# `p_decoder` (`ara_req = '{... default:'0}`, before `case (state_q)`). The
# shadow's step-A mirrors, however, live only inside the NORMAL_OPERATION decode
# branch — so in the other states (RESHUFFLE, WAIT_IDLE, WAIT_IDLE_FLUSH, ...)
# `slide_stride` is *unassigned* and yosys models it as holding its previous
# value: `slide_stride = (state==RESHUFFLE) ? slide_stride : decoded`. That
# state-hold feedback mux is a NEW false self-loop through the decoder
# ($procmux ... -> slide_stride -> $procmux), i.e. step A alone merely *moved*
# the false loop from `ara_req.stride` onto `slide_stride` (confirmed: ORFS
# hierarchical_cva6_ara 1_2_yosys.log — 64 slide_stride + 11 i_np2_stride loop
# citations, and nothing else in the dispatcher). Adding a top-level
# `slide_stride = '0;` before the state case — mirroring `ara_req`'s own
# top-level struct default — makes it a full combinational function of the
# decode with no hold path, so the SCC disappears. Behaviour is unchanged: in
# the non-NORMAL states `slide_stride` was never consumed anyway (the popcount
# feeds `ara_req.is_stride_np2`, written only inside NORMAL_OPERATION).
#
# Per the rule in ../README.md the submodule is never edited by hand: this is a
# build-time fixup (idempotent, independently-marker-guarded per step), applied
# by the same two flows as apply-divsqrt-thmulti.sh — the sim Makefile `patches`
# target and the synth gen-sources.sh. Reverted by `make vendor` / `bender
# checkout` re-checkout and re-applied on the next build. Upstream-report it too
# (Ara SLDU NP2 path).

set -euo pipefail

ARA="$(cd "$(dirname "${BASH_SOURCE[0]}")/../ara" && pwd)"
DISP="$ARA/hardware/src/ara_dispatcher.sv"

say()  { printf '  \033[1;34m·\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m!\033[0m %s\n' "$*" >&2; }

if [[ ! -f "$DISP" ]]; then
  warn "ara_dispatcher.sv not found: $DISP — run 'make vendor' / 'bender checkout' first?"
  exit 0
fi

# --- STEP A: shadow net + repointed popcount + mirrored stride assignments ----
if grep -q 'np2-loopbreak applied' "$DISP"; then
  say "dispatcher NP2 shadow net already applied (skip step A)"
else
  # Sanity: the net we transform must be where we expect it. If Ara moved it,
  # stop loudly rather than silently mis-patching.
  grep -q 'ara_req\.stride\[idx_width(VLENB << 3)-1:0\]' "$DISP" || {
    warn "apply-dispatcher-np2-loopbreak.sh: popcount data_i no longer reads"
    warn "  ara_req.stride[idx_width(VLENB << 3)-1:0] — Ara's dispatcher changed;"
    warn "  re-derive the loop-break before trusting it."
    exit 1
  }

  perl -i -pe '
    # 1. Declare the shadow net + idempotency marker right after sldu_popc.
    if (/^\s*logic\s*\[idx_width\(idx_width\(VLENB << 3\)\):0\]\s*sldu_popc;/) {
      $_ .= "\n"
          . "  // np2-loopbreak applied (TODO #33): a shadow of ara_req.stride driven\n"
          . "  // from the decode *sources* (acc_req_i/insn/constants) only, never from\n"
          . "  // the ara_req struct. The SLDU NP2 popcount reads THIS instead of the\n"
          . "  // muxed ara_req.stride, so stride and is_stride_np2 are independent\n"
          . "  // nodes and the false whole-struct comb-loop through ara_req is broken.\n"
          . "  logic [\$bits(ara_req.stride)-1:0] slide_stride;\n";
    }
    # 2. Feed the popcount from the shadow net instead of the muxed struct field.
    s/\.data_i(\s*)\(ara_req\.stride\[/.data_i$1(slide_stride[/;
    # 3. Mirror every ara_req.stride assignment onto the shadow (same RHS/scope).
    if (/^(\s*)ara_req\.stride(\s*)=\s*(.+);\s*$/) {
      $_ .= "$1slide_stride$2= $3;\n";
    }
  ' "$DISP"

  # Verify step A actually took (declaration + repointed popcount + at least one
  # shadow assignment), or fail before any build trusts a no-op.
  err=0
  grep -q 'logic \[\$bits(ara_req.stride)-1:0\] slide_stride;' "$DISP" || { warn "shadow net declaration missing"; err=1; }
  grep -q '\.data_i.*(slide_stride\[' "$DISP" || { warn "popcount not repointed to slide_stride"; err=1; }
  grep -qE '^\s*slide_stride\s*=' "$DISP" || { warn "no slide_stride assignments emitted"; err=1; }
  if [[ $err -ne 0 ]]; then
    warn "apply-dispatcher-np2-loopbreak.sh: step A did not apply cleanly — aborting."
    exit 1
  fi
  say "dispatcher NP2 loop-break step A applied (popcount fed from slide_stride shadow)"
fi

# --- STEP B: top-level default so slide_stride is assigned in EVERY state ------
# Independent marker so this applies even to trees that already have step A.
if grep -q 'np2-loopbreak top-level default' "$DISP"; then
  say "dispatcher NP2 top-level default already applied (skip step B)"
else
  # Sanity: the top-level default block must contain `ara_req_valid = 1'b0;`
  # (4-space indent, right after the `ara_req = '{...}` struct default). This is
  # our anchor; the deeper-indented occurrences inside the decode are untouched.
  grep -qE "^    ara_req_valid = 1'b0;\s*\$" "$DISP" || {
    warn "apply-dispatcher-np2-loopbreak.sh: top-level 'ara_req_valid = 1'b0;'"
    warn "  anchor not found — Ara's p_decoder default block changed; re-derive"
    warn "  the top-level default insertion before trusting it."
    exit 1
  }

  # Insert `slide_stride = '0;` immediately after the top-level ara_req_valid
  # default (before `case (state_q)`), mirroring ara_req's own top-level default.
  perl -i -pe "if (/^    ara_req_valid = 1'b0;\s*\$/) { \$_ .= \"    slide_stride        = '0; // np2-loopbreak top-level default (TODO #33): assigned in every state, no state-hold self-loop\n\"; }" "$DISP"

  grep -q "np2-loopbreak top-level default" "$DISP" || {
    warn "apply-dispatcher-np2-loopbreak.sh: step B did not apply cleanly — aborting."
    exit 1
  }
  say "dispatcher NP2 loop-break step B applied (slide_stride top-level default)"
fi

echo "dispatcher-np2-loopbreak fixup applied."
