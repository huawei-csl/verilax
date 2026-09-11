#!/usr/bin/env bash
# apply-verilator-compat.sh — make Ara's vendored CVA6 RTL parse under our
# Verilator (5.044). Idempotent: safe to run repeatedly; a no-op once applied.
#
# Per the rule in ../README.md, vendored IP is not edited by hand — fixups live here
# and are applied at build time (by designs/cva6-ara/hw/ara-patches/apply.sh). Each entry below records
# WHAT, WHERE and WHY so the change is auditable and revertible.
#
# Upstream: these are Verilator-version sensitivities in CVA6's HPDcache, not
# bugs. Track/àupstream as Verilator support catches up, then drop the entry.

set -euo pipefail

ARA_HW="$(cd "$(dirname "${BASH_SOURCE[0]}")/../ara/hardware" && pwd)"
CVA6="$ARA_HW/deps/cva6"

say() { printf '  \033[1;34m·\033[0m %s\n' "$*"; }

# ---------------------------------------------------------------------------
# [1] hpdcache: `localparam type T = <type_param> [N-1:0]` — a packed array of
#     a *type parameter*. Verilator 5.044 rejects the type-parameter-with-
#     packed-dimension form ("Data type used where a non-data type is
#     expected"). Rewrite to the bit-identical logic-vector form.
# ---------------------------------------------------------------------------
f="$CVA6/core/cache_subsystem/hpdcache/rtl/src/utils/hpdcache_mem_resp_demux.sv"
if [[ -f "$f" ]] && grep -qE 'localparam type rt_t\s*=\s*resp_id_t \[RT_DEPTH-1:0\]' "$f"; then
  sed -i -E \
    's/localparam type rt_t(\s*)=\s*resp_id_t \[RT_DEPTH-1:0\]/localparam type rt_t\1= logic [RT_DEPTH-1:0][$bits(resp_id_t)-1:0]/' \
    "$f"
  say "patched hpdcache_mem_resp_demux.sv (rt_t type-param packed array)"
else
  say "hpdcache_mem_resp_demux.sv already compatible (skip)"
fi

echo "verilator-compat patches applied."
