"""Where this run's fir10ghz artifacts are: the build root, derived once.

designs/fir10ghz/tests/ -> designs/fir10ghz/build/, which is what `build:` in
designs/fir10ghz/design.yaml names — derived from this file's place in the design
tree rather than written out, so a renamed or moved design cannot leave the
test harness and the manifest naming two roots.

Unless the flow moved it. `scripts/flow.sh --build <dir>` and `--hdl spire`
(whose root is designs/fir10ghz/build/spire/) export FLOW_BUILD_ROOT, relative to
the repository, and every stage script builds there; a suite that kept reading
designs/fir10ghz/build/ would check the design's own pyCircuit Verilog and report it
as the run's. `fir6_sim.py`, `fir6_netlist.py` and `test_ndf_surface.py` all
take the root from here, and nothing else here reads the Verilog.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OWN = Path(__file__).resolve().parents[1] / "build"
BUILD = (REPO / os.environ["FLOW_BUILD_ROOT"] if os.environ.get("FLOW_BUILD_ROOT")
         else OWN).resolve()
