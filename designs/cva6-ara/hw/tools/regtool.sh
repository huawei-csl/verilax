#!/usr/bin/env bash
# regtool.sh — thin wrapper around OpenTitan's util/regtool.py.
#
# Usage:
#   tools/regtool.sh -r -t <build>/soc/blocks spec/blocks/csr.hjson   # SV reg block
#   tools/regtool.sh -D       spec/blocks/csr.hjson > <build>/soc/sw/csr.h # C header
#   tools/regtool.sh -d       spec/blocks/csr.hjson > <build>/soc/doc/csr.md # markdown
#
# Driven by gen-soc.sh beside it, which is this repository's `make spec`.
# Adopted from the SoC workspace, whose ADR-0003 is the rationale.

set -euo pipefail

HW="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"       # designs/cva6-ara/hw
OT_UTIL="$HW/opentitan/util"

if [[ ! -f "$OT_UTIL/regtool.py" ]]; then
  echo "regtool.sh: $OT_UTIL/regtool.py not found." >&2
  echo "  Did you initialize the submodule?  git submodule update --init designs/cva6-ara/hw/opentitan" >&2
  exit 1
fi

# OpenTitan regtool imports `reggen.*` and `version_file` from util/.
export PYTHONPATH="$OT_UTIL:${PYTHONPATH:-}"

# reggen's own imports fail with a bare traceback that reads like a broken
# vendored submodule; the real cause is almost always the *wrong interpreter*
# (a leaked conda env whose PATH wins over the one the deps were installed in —
# CONDA_PREFIX can still claim `base` while `python3` resolves elsewhere).  Name
# the interpreter, mirroring topgen-lite.py's check.
# One interpreter start, not one per module — `make spec` calls this 6 times.
missing="$(python3 - <<'PY'
import importlib.util
print(" ".join(m for m in ("hjson", "mako", "tabulate", "semantic_version",
                          "yaml", "mistletoe",
                          "systemrdl", "peakrdl_systemrdl", "Crypto")
                if importlib.util.find_spec(m) is None))
PY
)"
if [[ -n "$missing" ]]; then
  echo "regtool.sh: OpenTitan reggen needs Python modules that are missing: $missing" >&2
  echo "  interpreter: $(command -v python3) ($(python3 -V 2>&1))" >&2
  echo "  Almost always the wrong interpreter, not a missing install: run" >&2
  echo "  pip install them into the interpreter this repository uses (.venv), or put\n  the env that has them first on PATH." >&2
  exit 1
fi

exec python3 "$OT_UTIL/regtool.py" "$@"
