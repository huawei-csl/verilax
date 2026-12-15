"""Two ways a status board disagreed with what it reports on.

* **"of N applicable" counted rows, not stages.** A stage the manifest gained
  after a design's last run had no row, so cva6-ara's board said 17 applicable
  where `design.py` and the README said 19. `manifest_rows` gives the renderer
  every stage the manifest has now; one with no row is shown as `never ran`.
* **An fmax that was not what it looked like.** No stage searches for a maximum:
  every fmax is 1/(target - slack). On a multi-clock design `pnr.sh` took the
  first clock ORFS printed, and serial-link reported 2 333.9 MHz beside a -205 ps
  slack at a 500 ps target. `pnr.sh` now takes the limiting clock and names it,
  and `fmax_said` labels every figure and flags an old record that disagrees
  with its own period and slack.

The finish-report lines below have the shape ORFS prints; the numbers are
serial-link's, as its 6_finish.rpt states them.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"


def _fr():
    spec = importlib.util.spec_from_file_location(
        "flow_report_board_counts", REPO_ROOT / "scripts" / "flow_report.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


FR = _fr()

FINISH = """worst slack max -205.01
clk period_min = 428.47 fmax = 2333.90
clk_reg period_min = 358.17 fmax = 2791.97
clk_sl period_min = 705.01 fmax = 1418.42
slink_rcv_clk period_min = 688.19 fmax = 1453.09
slink_tx_clk period_min = 0.00 fmax = inf
"""


def _awk_programs() -> list[str]:
    """The two awk programs pnr.sh runs over the finish report, verbatim."""
    text = PNR_SH.read_text()
    block = text[text.index("fmax_line=$(awk"):text.index("fmax_clocks=$(awk")]
    clocks = text[text.index("fmax_clocks=$(awk"):]
    progs = []
    for chunk in (block, clocks):
        m = re.search(r"awk '(.*?)'", chunk, re.S)
        progs.append(m.group(1).replace("\\\n", " "))
    return progs


def test_pnr_takes_the_limiting_clock_and_lists_every_clock(tmp_path):
    rpt = tmp_path / "6_finish.rpt"
    rpt.write_text(FINISH)
    best, every = _awk_programs()
    line = subprocess.run(["awk", best, str(rpt)], capture_output=True, text=True,
                          check=True).stdout.strip()
    assert line == "clk_sl 1418.42"
    listed = subprocess.run(["awk", every, str(rpt)], capture_output=True, text=True,
                            check=True).stdout.strip()
    assert listed == "clk=2333.90 clk_reg=2791.97 clk_sl=1418.42 slink_rcv_clk=1453.09"


def test_an_fmax_names_its_clock_corner_and_basis():
    said = FR.fmax_said({"fmax_mhz": "1418.42", "fmax_clock": "clk_sl", "corner": "TT",
                         "clock_period_ps": "500", "setup_slack_ns": "-0.205"}, "pnr")
    assert said.startswith("clk_sl, TT, 1/(target − slack)")
    assert "not the clock" not in said
    # synth has one clock, the one its sta.tcl creates.
    assert FR.fmax_said({"fmax_mhz": "105.0", "corner": "TT"}, "synth").startswith("clk, TT")


def test_an_old_record_on_the_wrong_clock_is_flagged():
    said = FR.fmax_said({"fmax_mhz": "2333.90", "corner": "TT",
                         "clock_period_ps": "500", "setup_slack_ns": "-0.205"}, "pnr")
    assert "clock not recorded" in said
    assert "not the clock the worst slack is on" in said and "1 418.4 MHz" in said
    # One clock, so the first line was the right one: nothing to flag.
    ok = FR.fmax_said({"fmax_mhz": "102.62", "corner": "TT",
                       "clock_period_ps": "10000", "setup_slack_ns": "0.255"}, "pnr")
    assert "not the clock" not in ok


def test_the_board_knows_every_stage_the_manifest_has():
    """cva6-ara's manifest, today: 14 run, 5 unserved, the rest n/a."""
    order = list(FR.HM.stages(FR.HM.load()))
    rows = FR.manifest_rows("cva6-ara", order)
    assert set(rows) == set(order)
    verdicts = [v for v, _ in rows.values()]
    design = FR.HM.DM.load("cva6-ara")
    assert verdicts.count("run") == len(design.applicable())
    assert verdicts.count("unserved") == len(design.unserved)
    assert all(why for v, why in rows.values() if v != "run")
