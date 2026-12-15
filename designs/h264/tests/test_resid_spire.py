"""The residual unit's Spire module (hw-spire/resid.py, ARCH-RESID-001).

resid_sim.py runs under Spire's own interpreter and is skipped, with its
reason, when Spire is not installed at its pin: it plays h264_sd, feeding the
unit the tokens of each slice the golden model decodes (sd_sim's random
streams, half of their slices corrupted, and corpus streams), and holds every
row of every residual block to the residual the model computes.
spire_hier_eq.sh proves its hierarchy (h264_resid and its four h264_it4
passes) equal to its flat emission (VER-HIER-001).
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


def test_the_residual_against_the_model():
    # seed 2's 40 random streams reach every macroblock kind with every
    # coded_block_pattern class and refusals inside the residual; the corpus
    # streams add dense and low-QP residuals, Intra_16x16 and P pictures, and
    # every QPY / 6 and QPC / 6
    done = subprocess.run([str(TOOL), "python", str(HERE / "resid_sim.py"), "2", "40",
                           "dense-4x4", "intra-6x4", "lowqp-5x4", "motion-8x6"],
                          capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_residual_units_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "resid.py"),
                           "--module", "Resid", "--top", "h264_resid", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(2 modules) is equivalent to the flat one" in done.stdout
