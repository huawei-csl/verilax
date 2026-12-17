"""`hdl/scripts/lec_regs.py`: the register correspondence lec.sh pairs flops by (P-0016).

A flat netlist loses its register names in mapping, so synth.sh names each flop
after the register bit it holds and writes a register map; this helper turns the
two into yosys commands. What is pinned here is the part a wrong guess would
silently weaken: which liberty state variable is the true-polarity one, how a
register bit is spelled (it must match `splitnets` on the gold side), that
only merged bits become lemmas, and that a folded bit becomes a gate-side
wire driven by its constant -- never an `equiv_add` against the constant,
which rewires every use of that constant in the equivalence module.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "hdl" / "scripts" / "lec_regs.py"
_spec = importlib.util.spec_from_file_location("lec_regs", SCRIPT)
LR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LR)

LIB = """
library (t) {
  cell (DFFHQNx1_ASAP7_75t_SL) {
    ff (IQN,IQNN) {
      clocked_on : "CLK";
      next_state : "!D";
    }
  }
  cell (DFFHQx4_ASAP7_75t_SL) {
    ff (IQ,IQN) {
      clocked_on : "CLK";
      next_state : "D";
    }
  }
  cell (SDFHx1_ASAP7_75t_SL) {
    ff (IQN,IQNN) {
      next_state : "(!D * !SE) + (!D * !SI) + (SE * !SI)";
    }
  }
  cell (INVx1_ASAP7_75t_SL) {
  }
}
"""

NETLIST = r"""module top(clk, y);
  input clk;
  output [1:0] y;
  wire _0_;
  wire \taken ;
  DFFHQNx1_ASAP7_75t_SL \acc[0]_reg  (.CLK(clk), .D(_0_), .QN(y[0]));
  DFFHQx4_ASAP7_75t_SL v1_reg (.CLK(clk), .D(_0_), .QN(y[1]));
  DFFHQNx1_ASAP7_75t_SL \taken_reg  (.CLK(clk), .D(_0_), .QN(_0_));
  DFFHQNx1_ASAP7_75t_SL y_reg (.CLK(clk), .D(_0_), .QN(_0_));
  INVx1_ASAP7_75t_SL _1_ (.A(_0_), .Y(y[1]));
endmodule
module other(a);
  input a;
  DFFHQNx1_ASAP7_75t_SL \z_reg  (.CLK(a), .D(a), .QN(a));
endmodule
"""


def test_true_pin_follows_next_state(tmp_path):
    lib = tmp_path / "seq.lib"
    lib.write_text(LIB)
    pins = LR.lib_true_pins([str(lib)])
    assert pins["DFFHQNx1_ASAP7_75t_SL"] == "IQNN"    # IQN holds !D
    assert pins["DFFHQx4_ASAP7_75t_SL"] == "IQ"       # IQ holds D
    assert pins["SDFHx1_ASAP7_75t_SL"] == "IQNN"      # scan off: !D
    assert "INVx1_ASAP7_75t_SL" not in pins


def test_unreadable_next_state_is_skipped():
    assert LR.evaluates_inverted("D ^ SE") is None
    assert LR.evaluates_inverted("SE") is None
    assert LR.evaluates_inverted("__import__") is None


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True, check=True)


def test_gate_renames_this_module_only_and_skips_taken_names(tmp_path):
    lib = tmp_path / "seq.lib"
    lib.write_text(LIB)
    net = tmp_path / "m.v"
    net.write_text(NETLIST)
    out = _run("gate", "--mapped", str(net), "--module", "top", "--lib", str(lib)).stdout
    lines = out.splitlines()
    assert "setattr -set keep 1 w:*_reg.IQNN" in lines
    assert "setattr -set keep 1 w:*_reg.IQ" in lines
    assert lines[lines.index("cd top") + 1:lines.index("cd ..")] == [
        "rename acc[0]_reg.IQNN acc[0]",
        "rename v1_reg.IQ v1",
        "rename taken taken_netlist",       # a net named after the register: moved aside
        "rename taken_reg.IQNN taken",
    ]                                       # y is a port: never a rename target
    assert "z_reg" not in out


REGMAP = {"modules": {"top": {
    "cells": {
        "acc[1]_reg": {"connections": {"Q": [7]}},
        "acc[2]_reg": {"connections": {"Q": [8]}},
    },
    "netnames": {
        "acc": {"bits": ["0", 7, 8, 7], "attributes": {"vlx_reg": "1"}},
        "flag": {"bits": ["1"], "attributes": {"vlx_reg": "1"}},
        "w": {"bits": ["0"], "attributes": {}},
        "dn": {"bits": [7, 8], "offset": 4, "upto": 1,
               "attributes": {"vlx_reg": "1"}},
    },
}}}


def test_lemmas_only_for_merged_bits(tmp_path):
    path = tmp_path / "top.regs.json"
    path.write_text(json.dumps(REGMAP))
    lines = _run("lemmas", "--regmap", str(path), "--module", "top").stdout.splitlines()
    assert lines == [
        "equiv_add -try acc[3]_gold acc[1]_gate",  # merged into acc[1]'s flop
        "equiv_add -try dn[5]_gold acc[1]_gate",  # [4:5] upto: bits run upward
        "equiv_add -try dn[4]_gold acc[2]_gate",
    ]       # acc[0] and flag are folded (gate's job); acc[1], acc[2] hold themselves; w is no register
    assert not any("1'b" in ln for ln in lines)


def test_gate_gives_folded_bits_their_constant(tmp_path):
    lib = tmp_path / "seq.lib"
    lib.write_text(LIB)
    net = tmp_path / "m.v"
    net.write_text(NETLIST)
    path = tmp_path / "top.regs.json"
    path.write_text(json.dumps(REGMAP))
    out = _run("gate", "--mapped", str(net), "--module", "top", "--lib", str(lib),
               "--regmap", str(path)).stdout
    lines = out.splitlines()
    body = lines[lines.index("cd top") + 1:lines.index("cd ..")]
    # acc[0] has a flop in this netlist, so it is renamed, not given a constant;
    # flag was folded to 1 and gets a wire of its own name driven by it.
    assert body == [
        "rename acc[0]_reg.IQNN acc[0]",
        "rename v1_reg.IQ v1",
        "rename taken taken_netlist",
        "rename taken_reg.IQNN taken",
        "add -wire flag 1",
        "connect -set flag 1'b1",
    ]


def test_no_map_no_lemmas(tmp_path):
    r = _run("lemmas", "--regmap", str(tmp_path / "absent.json"), "--module", "top")
    assert r.stdout == ""
