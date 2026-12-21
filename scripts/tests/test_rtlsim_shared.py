"""`hdl/scripts/rtlsim.py` and `port_coverage.py` — the shared RTL model and the
measurement over its dump (TODO #131c, #131d).

What is checked:

* **the dump is read at the DUT's scope, and only its ports count.** A signal
  of the same name one scope deeper is a different signal; an internal net of
  the DUT is not interface.
* **a port the dump does not carry is an error, not a zero.** "Never toggled"
  and "never traced" are different findings, and the second must not print as
  the first.
* **one model, built once.** A real verilator build of a three-port module and
  its driver: the second `build` is the stamp's, not verilator's, and a changed
  source rebuilds.
* **the port list is the module header's**, from verilator's own elaboration.
* **a design with nothing to verilate is MISSING** (42), never a pass.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
import port_coverage  # noqa: E402
import rtlsim  # noqa: E402

VCD = """$timescale 1ps $end
$scope module TOP $end
 $var wire 1 ! clk $end
 $var wire 8 " q [7:0] $end
 $var wire 1 # stuck $end
 $scope module dut $end
  $var wire 1 $ stuck $end
  $var wire 8 % inner [7:0] $end
 $upscope $end
$upscope $end
$enddefinitions $end
#0
0!
b0 "
0#
0$
b0 %
#1
1!
b101 "
1$
b1 %
#2
0!
"""

PORTS = [("input", "clk"), ("output", "q"), ("output", "stuck")]


def test_the_dump_is_read_at_the_dut_scope_only(tmp_path):
    vcd = tmp_path / "t.vcd"
    vcd.write_text(VCD)
    vals = port_coverage.read_vcd(vcd, "TOP", {"clk", "q", "stuck", "inner"})
    assert vals == {"clk": 2, "q": 2, "stuck": 1, "inner": 0}   # TOP.dut.stuck moved; TOP.stuck did not
    moved = port_coverage.measure([vcd], PORTS, "TOP")
    assert moved == {"clk": True, "q": True, "stuck": False}


def test_a_port_the_dump_does_not_carry_is_an_error(tmp_path):
    vcd = tmp_path / "t.vcd"
    vcd.write_text(VCD)
    with pytest.raises(rtlsim.RtlsimError, match="not in any dump"):
        port_coverage.measure([vcd], PORTS + [("output", "valid")], "TOP")


def test_the_report_names_what_never_moved(tmp_path, capsys):
    tsv = tmp_path / "coverage.tsv"
    port_coverage.report(PORTS, {"clk": True, "q": True, "stuck": False}, tsv, "dut")
    out = capsys.readouterr().out
    assert "toggling:   1 of 2 outputs of dut" in out
    assert "  stuck" in out
    assert "output\tstuck\t0" in tsv.read_text()


def _verilator_lacks_json_only() -> str:
    """Why this host's verilator cannot serve `rtlsim.ports`, or "" if it can.

    `ports` reads the module header from `--json-only`, which older releases do
    not have; that is a host to upgrade, not a failure of the code under test.
    Probed on a one-line module rather than read off `--version`, so the answer
    is the binary's and not a release table's.
    """
    exe = shutil.which("verilator")
    if exe is None:
        return "verilator is a host prerequisite of the flow"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "m.sv").write_text("module m(input logic a); endmodule\n")
        proc = subprocess.run([exe, "--json-only", "-Mdir", d, str(Path(d) / "m.sv")],
                              capture_output=True, text=True)
    if proc.returncode != 0 and "json-only" in proc.stderr:
        version = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()
        return f"{version or 'this verilator'} has no --json-only, which rtlsim.ports needs"
    return ""


_NO_JSON = _verilator_lacks_json_only()
needs_verilator = pytest.mark.skipif(bool(_NO_JSON), reason=_NO_JSON)

COUNTER = """module ctr (input logic clk, input logic rst, output logic [3:0] q, output logic hi);
  always_ff @(posedge clk) q <= rst ? 4'd0 : q + 4'd1;
  assign hi = 1'b1;
endmodule
"""

DRIVER = """#include "Vctr.h"
#include "verilated.h"
#include "verilated_vcd_c.h"
#include <cstdlib>
int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    Vctr top;
    VerilatedVcdC* tfp = nullptr;
    if (const char* p = std::getenv("RTLSIM_VCD")) {
        Verilated::traceEverOn(true);
        tfp = new VerilatedVcdC; top.trace(tfp, 1); tfp->open(p);
    }
    for (int t = 0; t < 40; ++t) {
        top.rst = t < 2; top.clk = 0; top.eval();
        if (tfp) tfp->dump(t);
        top.clk = 1; top.eval();
    }
    if (tfp) { tfp->close(); delete tfp; }
    return 0;
}
"""


@needs_verilator
def test_one_model_built_once_and_its_ports_measured(tmp_path):
    (tmp_path / "ctr.sv").write_text(COUNTER)
    (tmp_path / "drv.cpp").write_text(DRIVER)
    m = rtlsim.Model(top="ctr", sources=(tmp_path / "ctr.sv", tmp_path / "drv.cpp"),
                     out=tmp_path / "sim", exe="ctr_sim", args=("-Wno-fatal",))
    exe = rtlsim.build(m)
    built = exe.stat().st_mtime_ns
    assert rtlsim.build(m) == exe and exe.stat().st_mtime_ns == built     # the stamp's answer
    assert rtlsim.ports(m) == [("input", "clk"), ("input", "rst"),
                               ("output", "q"), ("output", "hi")]

    vcd = tmp_path / "ctr.vcd"
    subprocess.run([str(exe)], check=True, env={**os.environ, "RTLSIM_VCD": str(vcd)})
    moved = port_coverage.measure([vcd], rtlsim.ports(m), m.scope)
    assert moved == {"clk": False, "rst": True, "q": True, "hi": False}   # clk: one phase a cycle

    (tmp_path / "ctr.sv").write_text(COUNTER.replace("1'b1", "q[3]"))
    rtlsim.build(m)
    assert exe.stat().st_mtime_ns != built                                # a changed source rebuilds


@needs_verilator
def test_concurrent_builders_of_one_model_build_it_once(tmp_path):
    """Every xdist worker of a whole-repository run builds its own session's
    model; four processes asking at once must all get it, and verilate once."""
    (tmp_path / "ctr.sv").write_text(COUNTER)
    (tmp_path / "drv.cpp").write_text(DRIVER)
    script = tmp_path / "b.py"
    script.write_text(
        "import sys; from pathlib import Path\n"
        f"sys.path.insert(0, {str(REPO / 'hdl' / 'scripts')!r})\n"
        "import rtlsim\n"
        f"t = Path({str(tmp_path)!r})\n"
        "m = rtlsim.Model(top='ctr', sources=(t / 'ctr.sv', t / 'drv.cpp'), out=t / 'sim',\n"
        "                 exe='ctr_sim', args=('-Wno-fatal',))\n"
        "calls = []\n"
        "run = rtlsim.subprocess.run\n"
        "rtlsim.subprocess.run = lambda cmd, **kw: (calls.append(cmd[1:2]), run(cmd, **kw))[1]\n"
        "rtlsim.build(m)\n"
        "print(sum(c != ['--version'] for c in calls))\n")
    procs = [subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) for _ in range(4)]
    outs = [p.communicate(timeout=600) for p in procs]
    assert [p.returncode for p in procs] == [0] * 4, [e[-2000:] for _, e in outs]
    assert sorted(int(o) for o, _ in outs) == [0, 0, 0, 1]        # one verilator build


def test_a_design_with_nothing_to_verilate_is_missing():
    proc = subprocess.run([sys.executable, str(REPO / "hdl/scripts/rtlsim.py"),
                           "--design", "xiangshan", "--build"], capture_output=True, text=True)
    assert proc.returncode == rtlsim.MISSING, proc.stderr
    assert "nothing to verilate" in proc.stderr
