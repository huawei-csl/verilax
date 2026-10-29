"""The IPU's early-exit divider, unit-tested (CORE-OPEN-001, D-0002 item 1).

A divide's latency is the one core timing this tree changes from the mempool
tree's: one cycle per significant bit of the dividend's magnitude instead of a
fixed 32. tb/mp_ipu_tb.sv drives mp_ipu alone and checks every result and every
latency.
"""
import shutil
import subprocess

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs verilator")


def test_divider_exits_early(tmp_path):
    rtl = ms.HERE.parent / "hw" / "rtl"
    subprocess.run(["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "--top-module", "mp_ipu_tb", "--Mdir", str(tmp_path / "obj"),
                    str(rtl / "mempool_pkg.sv"), str(rtl / "mp_core.sv"),
                    str(ms.HERE / "tb" / "mp_ipu_tb.sv")],
                   check=True, capture_output=True, text=True)
    out = subprocess.run([str(tmp_path / "obj" / "Vmp_ipu_tb")], capture_output=True, text=True,
                         timeout=60).stdout
    assert "PASS" in out and "FAIL" not in out, out
