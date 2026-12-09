"""Where this run's jpegdec artifacts are: the build root, derived once.

designs/jpegdec/tests/ -> designs/jpegdec/build/, which is what `build:` in
designs/jpegdec/design.yaml names, unless the flow moved it: `scripts/flow.sh
--build <dir>` exports FLOW_BUILD_ROOT, relative to the repository, and every
stage builds there.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OWN = Path(__file__).resolve().parents[1] / "build"
BUILD = (REPO / os.environ["FLOW_BUILD_ROOT"] if os.environ.get("FLOW_BUILD_ROOT")
         else OWN).resolve()
