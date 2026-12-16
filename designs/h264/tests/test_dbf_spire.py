"""The deblocking unit's Spire module (hw-spire/dbf.py; ARCH-DBF-001,
ARCH-DBF-002).

dbf_sim.py runs under Spire's own interpreter and is skipped, with its reason,
when Spire is not installed at its pin: it plays ctx's BLK and MB tokens,
recon's rows and dpb's store from what the golden model does with each
macroblock (sd_sim's random streams, half of their slices corrupted, and
corpus streams), takes the writes against a random `w_ready`, and holds every
finished picture's store to the model's deblocked frame, every word written
once. spire_hier_eq.sh proves the unit's hierarchy (h264_dbf, h264_dbfl,
h264_dbfc) equal to its flat emission (VER-HIER-001).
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


def test_the_frames_written_against_the_model():
    # seed 1's 20 random streams reach every bS, every edge 0 filtered, not
    # filtered and absent, idc 1, restarts while filtering and writing, and a
    # write held across a restart; slices-4x3 many slices with idc 2,
    # dense-4x4 I_PCM and coded P blocks, motion-8x6 vectors and references
    done = subprocess.run([str(TOOL), "python", str(HERE / "dbf_sim.py"), "1", "20",
                           "slices-4x3", "dense-4x4", "motion-8x6"],
                          capture_output=True, text=True, timeout=5400)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_deblocking_units_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "dbf.py"),
                           "--module", "Dbf", "--top", "h264_dbf", "--reset", "sync",
                           "--out", str(tmp_path),
                           "--macro-views", str(REPO / "designs" / "h264" / "pnr")], capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(4 modules) is equivalent to the flat one" in done.stdout
