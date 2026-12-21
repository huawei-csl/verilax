"""The inter-prediction unit's Spire module (hw-spire/inter.py, ARCH-INTER-001).

inter_sim.py runs under Spire's own interpreter and is skipped, with its
reason, when Spire is not installed at its pin: it plays ctx's PART tokens,
the frame stores and recon around the unit from what the golden model does
with each P and P_Skip macroblock (sd_sim's random streams, half of their
slices corrupted, and corpus streams), and holds every row out to the model's
prediction and every read to the frame and the port's rules. spire_hier_eq.sh
proves the unit's hierarchy (h264_inter, h264_qpel with its h264_tap16 and
h264_tap21 filters (D-0018), h264_epel) equal to its flat emission
(VER-HIER-001).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from test_nal_spire import TOOL, _spire_ready

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


@pytest.fixture(scope="module", autouse=True)
def spire():
    why = _spire_ready()
    if why:
        pytest.skip(f"Spire is not installed at its pin: {why}")


def test_the_prediction_against_the_model():
    # seed 2's 60 random streams reach P and P_Skip macroblocks over every edge
    # of their frames, refusals inside a P macroblock and restarts with reads
    # outstanding and a request on the port (40 did until the rows went out
    # through registers, D-0019, and then missed the last); motion-8x6 adds
    # every partition shape and every luma fraction
    done = subprocess.run([str(TOOL), "python", str(HERE / "inter_sim.py"), "2", "60", "motion-8x6"],
                          capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_rate_on_the_macroblocks_that_read_most():
    # every block its own partition, fractional both ways, every row two words,
    # every read answered in 32 cycles: within ARCH-INTER-001's 800 cycles
    done = subprocess.run([str(TOOL), "python", str(HERE / "inter_sim.py"), "--rate"],
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert ": 0 errors" in done.stdout


def test_the_inter_units_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "inter.py"),
                           "--module", "Inter", "--top", "h264_inter", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(5 modules) is equivalent to the flat one" in done.stdout
