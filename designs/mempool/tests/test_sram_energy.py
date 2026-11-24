"""D-0043's power-only SRAM views (pnr/sram_energy.py, TODO #141q) and the
trace check that makes their `when` split exact (sram_access_check.py).
No build and no CACTI needed."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PNR = HERE.parent / "pnr"
sys.path.insert(0, str(PNR))
sys.path.insert(0, str(HERE.parent / "reports" / "paper" / "scripts"))
import sram_energy as se  # noqa: E402
import sram_access_check as sac  # noqa: E402


def test_views_are_current():
    """pnr/lib-power/ is what pnr/lib/ and the CACTI record give."""
    r = subprocess.run([sys.executable, str(PNR / "sram_energy.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def strip_power(text):
    """A liberty with every power group and value removed: what must not differ."""
    text = re.sub(r"/\* GENERATED.*?\*/\n", "", text, flags=re.S)
    out, pos = [], 0
    for m in re.finditer(r"internal_power\(\)", text):
        if m.start() < pos:
            continue
        end = se.find_block(text, m.start())
        out.append(text[pos:m.start()])
        pos = end
    out.append(text[pos:])
    text = "".join(out)
    text = re.sub(r"(?m)^\s*cell_leakage_power.*$", "", text)
    return re.sub(r"\s+", " ", text)


def test_only_power_differs():
    for name in se.MACROS:
        a = (PNR / "lib" / f"{name}.lib").read_text()
        b = (PNR / "lib-power" / f"{name}.lib").read_text()
        assert strip_power(a) == strip_power(b), name


def test_clock_energy_is_conditional():
    rec = json.loads((PNR / "sram-energy.json").read_text())
    for name in se.MACROS:
        e = sac.lib_energy(PNR / "lib-power", name)
        s = rec["macros"][name]["scaled"]
        assert abs(e["ce_in"] - s["read_pj"]) < 1e-4
        assert abs(e["ce_in"] + e["we_in"] - s["write_pj"]) < 1e-4
        text = (PNR / "lib-power" / f"{name}.lib").read_text()
        # no unconditional energy left anywhere: every nonzero table sits under a when
        clk = text[text.index("pin(clk)"): se.find_block(text, text.index("pin(clk)"))]
        assert clk.count("when :") == 2
        rest = text.replace(clk, "")
        for m in re.finditer(r"internal_power\(\)", rest):
            blk = rest[m.start(): se.find_block(rest, m.start())]
            assert all(float(x) == 0 for x in re.findall(r"[0-9.]+(?:e[+-]?\d+)?",
                       " ".join(re.findall(r'values\s*\(([^)]*)\)', blk)).replace('"', ""))), name


def test_scaling_rule():
    assert abs(se.DYN_SCALE - (7 / 22) * (0.7 / 0.8) ** 2) < 1e-12
    assert abs(se.LEAK_SCALE - (7 / 22) * (0.7 / 0.8)) < 1e-12


NETLIST = r"""
module mp_tile (clk_i);
 fakeram7_256x32m \g_bank[0].i_bank.i_sram.g_bank.i_macro  (.we_in(net1),
    .ce_in(\g_bank[0].i_bank.i_sram.ce_i ),
    .clk(clknet_leaf_2_clk_i));
endmodule
"""

VCD = """$timescale 1ps $end
$scope module TOP $end
$scope module t $end
$var wire 1 ! clk_i $end
$var wire 1 " net1 $end
$var wire 1 # g_bank[0].i_bank.i_sram.ce_i $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
0!
0"
0#
#10
1#
#15
1!
#20
0!
1"
#25
1!
0#
0"
#30
0!
#35
1!
#40
0!
"""


def test_access_count(tmp_path, capsys):
    (tmp_path / "n.v").write_text(NETLIST)
    (tmp_path / "a.vcd").write_text(VCD)
    out = tmp_path / "r.json"
    sys.argv = ["x", "--netlist", str(tmp_path / "n.v"), "--vcd", str(tmp_path / "a.vcd"),
                "--scope", "TOP/t", "--lib-dir", str(PNR / "lib-power"), "--out", str(out)]
    try:
        sac.main()
    except SystemExit:
        pass
    r = json.loads(out.read_text())
    row = r["macros"][0]
    assert r["edges"] == 3
    # edge at 15: ce=1 we=0 (a read); at 25: ce=1 we=1 (a write); at 35: idle
    assert (row["reads"], row["writes"], row["we_without_ce"]) == (1, 1, 0)
