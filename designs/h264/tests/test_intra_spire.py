"""The intra-prediction and reconstruction units' Spire modules
(hw-spire/intra.py, recon.py; ARCH-INTRA-001, ARCH-RECON-001).

intra_sim.py runs under Spire's own interpreter and is skipped, with its
reason, when Spire is not installed at its pin: it wires the two units as the
top does, plays ctx, resid and inter from what the golden model does with each
macroblock (sd_sim's random streams, half of their slices corrupted, and
corpus streams), and holds every row out to the model's macroblock before
deblocking. spire_hier_eq.sh proves intra's hierarchy (h264_intra,
h264_i4pred, h264_iplane) equal to its flat emission (VER-HIER-001).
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


def test_the_reconstruction_against_the_model():
    # seed 2's 40 random streams reach every macroblock kind, refusals with part
    # of a macroblock out, and every Intra_4x4 mode; intra-6x4 adds every
    # Intra_16x16 and chroma mode with both neighbours there, dense-4x4 and
    # motion-8x6 P pictures with residuals
    done = subprocess.run([str(TOOL), "python", str(HERE / "intra_sim.py"), "2", "40",
                           "intra-6x4", "dense-4x4", "motion-8x6"],
                          capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_intra_units_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "intra.py"),
                           "--module", "Intra", "--top", "h264_intra", "--reset", "sync",
                           "--out", str(tmp_path),
                           "--macro-views", str(REPO / "designs" / "h264" / "pnr")], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(4 modules) is equivalent to the flat one" in done.stdout
