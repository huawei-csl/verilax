#!/usr/bin/env bash
# VER-OUT-001's full campaign on the RTL leg; arguments pass to campaign.py.
#   scripts/experiment.py run ringnoc/ver-out-001
#   scripts/experiment.py run ringnoc/ver-out-001 -- --quick
set -euo pipefail
OUT=designs/ringnoc/build/experiments/ver-out-001
mkdir -p "$OUT"
exec python3 designs/ringnoc/experiments/ver-out-001/campaign.py --out "$OUT" "$@"
