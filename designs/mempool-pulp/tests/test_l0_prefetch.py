"""The L0's branch-scanning prefetch, unit-tested (D-0017 item 1, D-0024).

A program cannot tell a prefetched line from a demand-fetched one except by
timing, so this drives mp_l0 alone: tb/mp_l0_tb.sv.
"""
import shutil
import subprocess

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs verilator")


def test_prefetch_follows_branches(tmp_path):
    rtl = ms.HERE.parent / "hw" / "rtl"
    subprocess.run(["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "--top-module", "mp_l0_tb", "--Mdir", str(tmp_path / "obj"),
                    str(rtl / "mp_icache.sv"), str(ms.HERE / "tb" / "mp_l0_tb.sv")],
                   check=True, capture_output=True, text=True)
    out = subprocess.run([str(tmp_path / "obj" / "Vmp_l0_tb")], capture_output=True, text=True,
                         timeout=60).stdout
    assert "PASS" in out and "FAIL" not in out, out
