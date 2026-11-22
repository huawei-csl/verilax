"""D-0042's attribution of a flat netlist's unnamed cells to the tile's components
(reports/paper/scripts/power_breakdown.py, TODO #141q). No build needed."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reports" / "paper" / "scripts"))
import power_breakdown as pb  # noqa: E402

NETLIST = r"""
module mp_tile (clk_i, rst_ni, axi_r_data_i, req_out_data_o);
 input clk_i;
 input rst_ni;
 input [1:0] axi_r_data_i;
 output [1:0] req_out_data_o;
 wire _1_; wire _2_; wire _3_; wire _4_; wire _5_; wire _6_; wire _7_;
 DFFHQNx1_ASAP7_75t_R \g_core[0].i_core.rf_q[0]  (.CLK(clknet_0_clk_i), .D(_2_), .QN(_1_));
 DFFHQNx1_ASAP7_75t_R \g_core[0].i_core.i_ipu.acc_q[0]  (.CLK(clknet_0_clk_i), .D(_4_), .QN(_3_));
 DFFHQNx1_ASAP7_75t_R \g_bank[0].i_bank.meta_q[0]  (.CLK(clknet_0_clk_i), .D(_6_), .QN(_5_));
 BUFx2_ASAP7_75t_R clkbuf_0_clk_i (.A(clk_i), .Y(clknet_0_clk_i));
 INVx1_ASAP7_75t_R _10_ (.A(_1_), .Y(_2_));
 AND2x2_ASAP7_75t_R _11_ (.A(_1_), .B(_3_), .Y(_4_));
 AND2x2_ASAP7_75t_R _12_ (.A(_1_), .B(rst_ni), .Y(_6_));
 AND2x2_ASAP7_75t_R _13_ (.A(_5_), .B(axi_r_data_i[0]), .Y(_7_));
 BUFx2_ASAP7_75t_R _14_ (.A(_7_), .Y(req_out_data_o[1]));
endmodule
"""


def test_rules_on_a_small_tile(tmp_path):
    v = tmp_path / "t.v"
    v.write_text(NETLIST)
    cells, drives, reads, ports, assigns = pb.parse_netlist(v, {})
    label, rule = pb.attribute(cells, drives, reads, ports, assigns)
    assert label["clkbuf_0_clk_i"] == "clock"
    assert label["g_core[0].i_core.rf_q[0]"] == "snitch0"
    assert label["g_core[0].i_core.i_ipu.acc_q[0]"] == "ipu0"
    assert (label["_10_"], rule["_10_"]) == ("snitch0", "1")      # the register file's own loop
    assert (label["_11_"], rule["_11_"]) == ("ipu0", "2")         # the IPU's next state
    assert label["_12_"] == "spm_ic"                              # core -> bank: between them
    assert label["_13_"] == "spm_ic"                              # bank and AXI -> remote port
    assert label["_14_"] == "spm_ic"


def test_decide():
    d = pb.decide
    assert d({"snitch0"}, {"snitch0"}) == ("snitch0", "1")
    assert d({"snitch0", "spm"}, {"snitch0"}) == ("snitch0", "2")
    # the core's decode: its instruction in, its result out to everything
    assert d({"icache", "snitch1"}, {"icache", "snitch1", "spm", "axi", "snitch2"})[0] == "snitch1"
    # operands into the IPU's registers from the core and its instruction
    assert d({"icache", "snitch0"}, {"ipu0"}) == ("ipu0", "4")
    # a response into a core from the memory side is the interconnect's
    assert d({"axi", "spm", "spm_ic"}, {"snitch3"}) == ("spm_ic", "5")
    assert d({"axi"}, {"snitch3"}) == ("axi", "5")
    assert d({"snitch0"}, {"spm"}) == ("spm_ic", "5")
    assert d(set(), set()) == ("other", "unreached")
