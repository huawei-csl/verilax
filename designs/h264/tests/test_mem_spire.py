"""The memory unit's Spire module (hw-spire/mem.py; ARCH-PORT-001).

mem_sim.py runs under Spire's own interpreter and is skipped, with its reason,
when Spire is not installed at its pin: it plays inter's reads, dbf's writes
and the memory at random rates and holds the port to IO-MEM-001, each source's
requests to its order, the choice to ARCH-PORT-001's turns and every response
to inter.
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


def test_the_memory_unit_keeps_the_port():
    # seed 1's 40 phases reach every outcome: both offering after a read and
    # after a write, a request held while the other arrives, a slow memory
    # filling inter's 36 reads outstanding
    done = subprocess.run([str(TOOL), "python", str(HERE / "mem_sim.py"), "1", "40"],
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout
