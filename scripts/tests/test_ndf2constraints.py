"""`ndf2constraints` writes a design's SDC from its constraint clauses, and gates it.

* **every design's verdict is pinned.** `--gate` compares the SDC each tree
  states with the one the `constraints` role binds; a design moving between
  `current`, `agrees`, `differs`, `unstated` and `unread` is a change somebody
  has to make on purpose, here, and say why;
* **a generated SDC is current.** `fir`'s is the generator's output; a clause
  edited without regenerating it is `stale`, and this goes red;
* **every difference is a finding with an owner.** fir10ghz's one timing
  difference is the pre-CTS ideal latency its tree does not state (its Q-014);
* **the comparison can fail.** A moved period, delay, latency or exception is a
  difference; a renamed clock, a comment or a variable is not; and the Tcl
  fallback reads an SDC the way the built-in interpreter does.
"""
from __future__ import annotations

import builtins
import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("ndf2constraints", REPO_ROOT / "scripts" / "ndf2constraints.py")
assert SPEC is not None and SPEC.loader is not None
N2C = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = N2C
SPEC.loader.exec_module(N2C)

# What each tree states against what its SDC is, on the day this was written
# (2026-12-14). A design missing here fails `test_every_design_is_pinned`.
EXPECTED = {
    "fir": "current",           # the generator's output since TODO #186
    "h264": "current",          # the generator's output from its first SDC (TODO #167h)
    "jpegdec": "agrees",        # CON-TIME-001 and the hand SDC, constraint for constraint
    "fir10ghz": "differs",      # the 70 ps pre-CTS latency (Q-014); its fan-out limit is a design rule
    "aes": "unstated",          # CON-TIME-001 is level=tbd (Q-001); 660 ps is a measurement
    "rv32i": "unstated",        # CON-FMAX-001 is ⟨TBD⟩ (Q-001); 1300 ps is a probe
    "mempool": "unstated",      # "about 60 gate delays", prose
    "mempool-pulp": "unstated",  # no 40-constraints at all
    "xiangshan": "unstated",
    "ringnoc": "unstated",      # CON-TIME-001 is level=tbd (Q-007); 1000 ps is a starting point (D-0008)
    "cv32e40p": "unread",       # the PULP suite's `clk on clk_i 1000 ps`, sourced verbatim
    "ibex": "unread",
    "cvfpu-fma": "unread",
    "serial-link": "unread",
    "cva6-ara": "unread",       # an SDC transcribed into a block
}


def designs() -> list[str]:
    return N2C.designs_with_sdc()


def test_every_design_is_pinned():
    assert sorted(designs()) == sorted(EXPECTED), (
        "a design gained or lost its pnr/constraint.sdc: pin its verdict in EXPECTED")


@pytest.mark.parametrize("design", sorted(EXPECTED))
def test_the_verdict_is_the_pinned_one(design):
    if design not in designs():
        pytest.skip(f"{design} has no SDC in this checkout")
    v = N2C.gate(design)
    assert v.verdict == EXPECTED[design], f"{design}: {v.verdict}\n  " + "\n  ".join(v.detail)


def test_fir_is_generated_and_current():
    sdc = (REPO_ROOT / "designs" / "fir" / N2C.SDC_REL).read_text()
    assert sdc.startswith(N2C.MARKER)
    assert sdc == N2C.render(N2C.read_spec("fir")), (
        "designs/fir/pnr/constraint.sdc is not what fir's tree states now: "
        "run scripts/ndf2constraints.py --design fir --write")


def test_fir10ghz_differs_by_one_timing_constraint():
    v = N2C.gate("fir10ghz")
    timing = [line for line in v.detail if not line.startswith(("design-rule", "meta"))]
    assert timing == ["only in the bound SDC: set_clock_latency clocks:clock[ports:clk] = 70"]
    assert "design-rule, not compared: only in the bound SDC: set_max_fanout design = 32" in v.detail


def test_the_sdc_is_the_same_bytes_twice():
    spec = N2C.read_spec("fir10ghz")
    assert N2C.render(spec) == N2C.render(N2C.read_spec("fir10ghz"))


def test_the_period_line_keeps_the_spelling_orfs_scrapes():
    import re
    text = N2C.render(N2C.read_spec("fir"))
    assert re.search(r"^set\s+clk_period\s+250\s*$", text, re.M)


def test_an_unstated_tree_writes_nothing(tmp_path):
    assert N2C.main(["--design", "aes", "--out", str(tmp_path)]) == N2C.EXIT_UNSTATED
    assert not list(tmp_path.iterdir())


# ------------------------------------------------------------ the rows

def test_rows_join_their_continuation_lines():
    rows = N2C.rows_of("clock period      113 ps    = 8.85 GHz\n"
                       "reference clock   the edge of a clock whose\n"
                       "                  SOURCE latency is 50 ps (early) to 77 ps (late)\n")
    assert [r.key for r in rows] == ["clock period", "reference clock"]
    assert rows[1].text.endswith("to 77 ps (late)")


def test_a_delay_that_disagrees_with_its_share_is_an_error():
    row = N2C.Row("input delay", "60 ps   20 % of the period, on every non-clock input")
    with pytest.raises(N2C.TreeError, match="disagrees with itself"):
        N2C._delay(row, 250.0, "CON-TIME-001", "every non-clock input", "inputs")


def test_a_delay_on_named_ports_is_not_guessed():
    row = N2C.Row("input delay", "100 ps    the memory and debug inputs")
    with pytest.raises(N2C.TreeError, match="narrower scope"):
        N2C._delay(row, 1000.0, "CON-CLK-001", "every non-clock input", "inputs")


# ------------------------------------------------------------ the comparison

BASE = """\
current_design top
set clk_period 250
set io 0.2
create_clock -name core_clock -period $clk_period [get_ports clk]
set_input_delay  [expr $clk_period * $io] -clock core_clock [all_inputs -no_clocks]
set_output_delay [expr $clk_period * $io] -clock core_clock [all_outputs]
"""


def differs(other: str) -> list[str]:
    return N2C.compare(BASE, other).lines("timing")


def test_the_same_constraints_spelled_differently_agree():
    respelled = """\
# a comment, and other variable names
current_design top
create_clock -period 250.0 -name sys [get_ports {clk}]
set_output_delay 50 -clock [get_clocks sys] [all_outputs]
set_input_delay 50 -clock sys [all_inputs -no_clocks]
"""
    # `-clock [get_clocks sys]` is a token and `-clock sys` a name: both are the clk clock.
    assert differs(respelled) == []


def test_a_moved_period_is_a_difference():
    assert any("create_clock" in line for line in differs(BASE.replace("250", "251")))


def test_a_moved_delay_is_a_difference():
    assert any("set_input_delay" in line for line in differs(BASE.replace("set io 0.2", "set io 0.25")))


def test_a_new_exception_is_a_difference():
    extra = BASE + "set_false_path -from [get_ports rst]\n"
    assert differs(extra) == ["only in the tree's: set_false_path -from ports:rst"]


def test_a_multicycle_count_is_compared():
    a = BASE + "set_multicycle_path -setup 2 -from [get_ports rst]\n"
    cmp = N2C.compare(a, BASE + "set_multicycle_path -setup 3 -from [get_ports rst]\n")
    assert cmp.lines("timing") == ["set_multicycle_path -from ports:rst -setup: bound 2, tree 3"]


def test_source_and_network_latency_are_different_constraints():
    a = BASE + "set_clock_latency -source 70 [get_clocks core_clock]\n"
    b = BASE + "set_clock_latency 70 [get_clocks core_clock]\n"
    assert len(N2C.compare(a, b).lines("timing")) == 2


def test_a_design_rule_is_not_counted_as_timing():
    cmp = N2C.compare(BASE + "set_max_fanout 32 [current_design]\n", BASE)
    assert cmp.lines("timing") == []
    assert cmp.lines("design-rule") == ["only in the bound SDC: set_max_fanout design = 32"]


def test_an_unknown_command_counts_as_timing():
    assert differs(BASE + "set_some_new_thing 3 [all_outputs]\n") == [
        "only in the tree's: set_some_new_thing all_outputs = 3"]


@pytest.mark.skipif(shutil.which("tclsh") is None, reason="no tclsh on PATH to fall back to")
def test_the_tclsh_fallback_reads_the_same_records(monkeypatch):
    sdc = (REPO_ROOT / "designs" / "fir10ghz" / N2C.SDC_REL).read_text()
    native = N2C.tcl_records(sdc)
    real_import = builtins.__import__

    def no_tkinter(name, *args, **kwargs):
        if name == "tkinter":
            raise ImportError("tkinter withheld by the test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_tkinter)
    assert N2C.tcl_records(sdc) == native
