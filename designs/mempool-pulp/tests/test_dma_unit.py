"""The DMA chain, unit-tested (DMA-SW-001, DMA-BE-001, D-0004, D-0005).

The programs in tests/sw/dma.c move a handful of transfers through the whole
cluster. This drives the chain alone — frontend, both midend levels, the
design point's four-tile backends — with random byte-granular transfers
against a byte model of the SPM and the L2, both sides stalling at random:
tb/mp_dma_tb.sv. It also times an idle engine's launch to its first read
request: the DMA engine paper's 2 cycles + 1 per midend, 5.
"""
import shutil
import subprocess

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs verilator")


def test_random_byte_transfers_and_launch_latency(tmp_path):
    rtl = ms.HERE.parent / "hw" / "rtl"
    subprocess.run(["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                    "--top-module", "mp_dma_tb", "--Mdir", str(tmp_path / "obj"),
                    str(rtl / "mp_pipe_reg.sv"), str(rtl / "mp_dma.sv"),
                    str(ms.HERE / "tb" / "mp_dma_tb.sv")],
                   check=True, capture_output=True, text=True)
    out = subprocess.run([str(tmp_path / "obj" / "Vmp_dma_tb")], capture_output=True, text=True,
                         timeout=120).stdout
    assert "launch to read request: 5 cycles" in out, out
    assert "PASS" in out and "FAIL" not in out, out
