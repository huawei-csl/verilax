"""Test bootstrap for the CVFPU fp32_fma unit: the fetched package, or a skip.

The sources live outside the repository (ndf/decisions/D-0002.md). A host that
has never fetched them skips every test that reads them; a host whose copy does
not match the pin fails, because that copy would be measured as if it were the
design."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"


@pytest.fixture(scope="session")
def pkg() -> Path:
    where = subprocess.run(["bash", str(SUITE), "where", "cvfpu-fma"],
                           capture_output=True, text=True, check=True).stdout.strip()
    if not Path(where).is_dir():
        pytest.skip("the PULP suite is not fetched on this host: hdl/scripts/pulp-suite.sh fetch")
    return Path(where)
