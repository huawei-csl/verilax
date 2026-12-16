"""The picture unit's Spire module (hw-spire/dpb.py; ARCH-DPB-001).

dpb_sim.py runs under Spire's own interpreter and is skipped, with its reason,
when Spire is not installed at its pin: it plays h264_sh's header fields and
tokens, the slice data's end and refusals, dbf's `done` and the consumer's
`pic_ready` from what the golden model's `_begin`, `_reflist` and `_mark` do,
on random scenarios and on corpus streams decoded alongside, and holds every
refusal, `go`, RefPicList0, store, `drop` and announcement to the model's.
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


def test_the_picture_unit_against_the_model():
    # seed 1's 12 scenarios reach every refusal dpb makes or is told of (a
    # frame_num gap, a list modification and each marking refusal; in a
    # header, in slice data, between pictures, while a marking runs), every
    # marking operation, all six stores and a header waiting for the
    # announcement; refs-3x2 and wrap-2x2 are the corpus's marking and
    # frame_num-wrap streams
    done = subprocess.run([str(TOOL), "python", str(HERE / "dpb_sim.py"), "1", "12",
                           "refs-3x2", "wrap-2x2"],
                          capture_output=True, text=True, timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout
