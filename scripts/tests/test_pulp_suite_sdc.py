"""Each PULP suite design's pnr/constraint.sdc states the period the suite's own
SDC sets (TODO #177a): ORFS reads the committed file's `set clk_period` for
ABC and pnr.sh reports against it, while the constraints themselves are sourced
from the fetched package. A shim whose period drifts would time one clock and
report another."""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"
DESIGNS = ["serial-link", "cvfpu-fma", "ibex", "cv32e40p"]
PERIOD = re.compile(r"^set\s+clk_period\s+(\S+)", re.M)


@pytest.mark.parametrize("design", DESIGNS)
def test_the_shim_states_the_suites_period(design):
    shim = (REPO / "designs" / design / "pnr" / "constraint.sdc").read_text()
    assert "source $::env(PULP_SUITE_SDC)" in shim
    suite = Path(subprocess.run(["bash", str(SUITE), "sdc", design], capture_output=True,
                                text=True, check=True).stdout.strip())
    if not suite.is_file():
        pytest.skip("the PULP suite is not fetched on this host")
    assert PERIOD.findall(shim) == PERIOD.findall(suite.read_text())[:1]
