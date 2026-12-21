"""D-0013: the group built from four quads is the group, cycle for cycle.

pnr/quad/mp_group_q.sv assembles four pnr/quad/mp_quad.sv into the group the
quad level hardens. tb/mp_quad_equiv_tb.sv runs it beside hw/rtl/mp_group.sv
with the tiles stubbed (the same stub in both, random valids and readies) and
compares every group output and every tile input each cycle, at three
request densities. The test also holds the generated mp_group_q.sv to
mp_group.sv (pnr/quad/gen-group-q.py --check).
"""
import shutil
import subprocess
import sys

import pytest

import mempool_sim as ms

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs verilator")

QUAD = ms.DESIGN / "pnr" / "quad"


def test_group_q_is_generated_from_mp_group():
    subprocess.run([sys.executable, str(QUAD / "gen-group-q.py"), "--check"], check=True)


@pytest.fixture(scope="module")
def tb():
    """Built once into the build root by `rtlsim` (stamped by content, one
    builder at a time), not once per xdist worker into a tmp directory: the
    build takes about 100 s, and a whole-repository `pytest -n auto` spreads
    the three densities over three workers."""
    rtl = ms.DESIGN / "hw" / "rtl"
    srcs = [rtl / f for f in ("mempool_pkg.sv", "mp_rr_arb.sv", "mp_xbar.sv", "mp_pipe_reg.sv",
                              "mp_bank.sv", "mp_roc.sv", "mp_axi_bmux.sv", "mp_dma.sv", "mp_group.sv")]
    srcs += sorted((ms.DESIGN / "pnr" / "verilog").glob("fakeram7_*.v"))
    srcs += sorted((ms.DESIGN / "pnr" / "group" / "verilog").glob("fakeram7_*.v"))
    srcs += [QUAD / "mp_quad.sv", QUAD / "mp_group_q.sv", ms.HERE / "tb" / "mp_quad_equiv_tb.sv"]
    return ms.rtlsim.build(ms.rtlsim.Model(
        top="mp_quad_equiv_tb", sources=tuple(srcs), out=ms.BUILD / "quad_equiv",
        exe="Vmp_quad_equiv_tb", binary=True, opt="",
        args=("-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-UNOPTFLAT", "-Wno-SPECIFYIGN",
              "--x-initial", "0", "--x-assign", "0")))


@pytest.mark.parametrize("density", [10, 50, 90])
def test_quads_equal_the_group(tb, density):
    out = subprocess.run([str(tb), "+CYCLES=20000", f"+DENSITY={density}"],
                         capture_output=True, text=True, timeout=600).stdout
    assert "PASS: 20000 cycles" in out and "FAIL" not in out, out
