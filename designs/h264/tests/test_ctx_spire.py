"""The neighbour-context unit's Spire module (hw-spire/ctx.py, ARCH-CTX-002).

ctx_sim.py runs under Spire's own interpreter and is skipped, with its reason,
when Spire is not installed at its pin: it plays h264_sd, feeding the unit the
tokens of each slice the golden model decodes (random streams, half of their
slices given an out-of-range vector or a changed reference index, and corpus
streams), and holds every nC answer, Intra_4x4 mode, partition vector and
store, the context sent for the filter, and every refusal to the model.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from test_nal_spire import TOOL, _spire_ready

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module", autouse=True)
def spire():
    why = _spire_ready()
    if why:
        pytest.skip(f"Spire is not installed at its pin: {why}")


def test_the_neighbour_context_against_the_model():
    # seed 4's 30 random streams reach its three refusals, every macroblock kind and
    # every P mb_type; the corpus streams add P_Skip runs, many references, a
    # row of one macroblock and slices that start inside a row
    done = subprocess.run([str(TOOL), "python", str(HERE / "ctx_sim.py"), "4", "30",
                           "column-1x6", "slices-4x3", "refs-3x2", "motion-8x6"],
                          capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout
