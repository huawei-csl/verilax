"""Shared fixtures for the `aes` regeneration's tests: the verilated model and the AESAVS corpus.

The tests here are the `golden` stage of `scripts/ndf2rtl.py`'s gate, and each
file answers one `50-verification/` clause:

    test_aes_model.py      VER-SBOX-001, VER-KAT-001 items 1-3, VER-MODEL-002 — the oracle itself
    test_aes_kat.py        VER-KAT-001 item 4 — the oracle against NIST's AESAVS vectors
    test_aes_gold.py       VER-GOLD-001 — the RTL against the oracle, the clause's whole stimulus set
    test_aes_stream.py     VER-STREAM-001 — latency, order, rate, and both handshakes
    test_aes_reset.py      VER-RESET-001 — reset in every cycle of a block, and the port list
    test_aes_structure.py  VER-RES-001 — register bits, S-box instances, round states at `state`

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import aes_sim  # noqa: E402
import aesavs  # noqa: E402


@pytest.fixture(scope="session")
def model() -> Path:
    """The verilated `aes128_top`, built once per session from the emitted Verilog."""
    return aes_sim.build()


@pytest.fixture(scope="session")
def aesavs_vectors() -> list[aesavs.Vector]:
    """VER-KAT-001's AESAVS corpus. Absent, it FAILS the test that asked for it (Q-006)."""
    if not aesavs.DATA.is_file():
        pytest.fail(aesavs.Q006.format(path=aesavs.DATA.relative_to(aes_sim.REPO)),
                    pytrace=False)
    return aesavs.load()
