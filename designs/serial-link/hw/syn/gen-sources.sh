#!/usr/bin/env bash
# The source set ORFS's slang front end reads for serial-link (TODO #177a): the PULP
# suite's synthesis file list for this variant, resolved into the fetched
# package after its digests are checked. hdl/scripts/synth.sh runs this with
# <work-dir> = designs/serial-link/build/syn; pnr/config.mk reads what it writes.
{   # parse-whole guard (scripts/tests/test_parse_whole.py)
set -euo pipefail
WORK="${1:?usage: gen-sources.sh <work-dir>}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
bash "$REPO/hdl/scripts/pulp-suite.sh" sources serial-link "$WORK"
}; exit
