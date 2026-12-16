"""The decoder's Spire top (hw-spire/h264_top.py; ARCH-TOP-002, ARCH-TOP-003).

top_sim.py runs under Spire's own interpreter and is skipped, with its reason,
when Spire is not installed at its pin: bytes in at a random rate, a memory
and a consumer of the announcements each at their own, and every announcement
(its fields and the frame read from its store) and every refusal held to the
golden model's `decode` of the same stream. The interpreter runs the whole
decoder at about 50 cycles a second, so the test takes the smallest corpus
stream and a few small random ones; top_sim.py takes any corpus stream by name.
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


def test_the_decoder_against_the_model():
    done = subprocess.run([str(TOOL), "python", str(HERE / "top_sim.py"), "1", "tiny-1x1", "random:4"],
                          capture_output=True, text=True, timeout=7200)
    assert done.returncode == 0, done.stdout + done.stderr
    assert ": 0 errors" in done.stdout.splitlines()[-1]

