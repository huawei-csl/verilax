"""Physical bounds on the figures the status board quotes (docs/ndf-harness HAR-BND-*).

Each bound is shown holding on a synthetic build shaped like a real one, and
then broken by the one figure an agent would be tempted to let pass: an area
below its own sequential part or its macros, a total power below its leakage,
an fmax faster than its critical path's cells, a percentage above 100, a
speedup above the core count. Then the board: a broken bound fails the stage
that wrote the figure, and the stage gets its own verdict back once the bound
holds. Last, the clauses and the checks are held to each other both ways, so a
bound cannot be dropped from the code while its clause still promises it.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLAUSES = REPO_ROOT / "docs" / "ndf-harness" / "20-behavior" / "bounds.md"


def _load(name: str, file: str):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / file)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


B = _load("bounds_under_test", "bounds.py")

SYNTH = """# synth record
cells\t100
area_um2\t{area}
sequential_area_um2\t{seq}
sequential_share\t{share}%
clock_period_ps\t250
wns_ns\t-0.53
fmax_mhz\t{fmax}
"""

# OpenSTA's layout, no nets: every arc is a cell's (synth/sta.log).
STA = """Startpoint: a/_10_
Path Group: clk
Path Type: max

Fanout       Cap      Slew     Delay      Time   Description
-------------------------------------------------------------------------------
                    0.0000    0.0000    0.0000   clock clk (rise edge)
                              0.0000    0.0000   clock network delay (ideal)
                    0.0000    0.0000    0.0000 ^ a/_10_/CLK (DFFHQNx1_ASAP7_75t_SL)
     2    0.0011    0.0163    0.0292    0.0292 v a/_10_/QN (DFFHQNx1_ASAP7_75t_SL)
   433    0.1955    1.2971    0.5701    0.5993 ^ a/_05_/Y (INVx1_ASAP7_75t_SL)
     1    0.0006    0.0362    0.1709    0.7702 ^ a/_138_/Y (OAI21xp33_ASAP7_75t_SL)
                    0.0362    0.0000    0.7702 ^ a/_164_/D (DFFHQNx1_ASAP7_75t_SL)
                                        0.7702   data arrival time

                    0.0000    0.2500    0.2500   clock clk (rise edge)
                              0.0000    0.2500   clock network delay (ideal)
                                        0.2500 ^ a/_164_/CLK (DFFHQNx1_ASAP7_75t_SL)
                             -0.0102    0.2398   library setup time
                                        0.2398   data required time
-------------------------------------------------------------------------------
                                        0.2398   data required time
                                       -0.7702   data arrival time
-------------------------------------------------------------------------------
                                       -0.5303   slack (VIOLATED)
"""

PNR = """# pnr record
clock_period_ps\t250
design_area_um2\t{area}
utilization_pct\t{util}
setup_slack_ns\t0.012
fmax_mhz\t{fmax}
gds\t{gds}
"""

# A routed report in picoseconds, nets printed: the row after `(net)` is a wire.
RPT = """Startpoint: q0 (rising edge-triggered flip-flop clocked by core_clock)
Path Group: core_clock
Path Type: max
Corner: tc

Fanout     Cap    Slew   Delay    Time   Description
-----------------------------------------------------------------------------
                          0.00    0.00   clock core_clock (rise edge)
                          0.00    0.00   clock source latency
     1    3.37    0.00    0.00    0.00 ^ clk (in)
                                         clk (net)
                  3.42    1.08    1.08 ^ clkbuf_0_clk/A (BUFx8_ASAP7_75t_SL)
     2    2.91    9.02   14.99   16.07 ^ clkbuf_0_clk/Y (BUFx8_ASAP7_75t_SL)
                                         clknet_0_clk (net)
                  9.05    0.93   17.00 ^ q0/CLK (DFFHQNx1_ASAP7_75t_SL)
     1    1.00   10.00   50.00   67.00 v q0/QN (DFFHQNx1_ASAP7_75t_SL)
                                         n1 (net)
                 10.00   10.00   77.00 v u1/A (INVx1_ASAP7_75t_SL)
     1    1.00   10.00  150.00  227.00 ^ u1/Y (INVx1_ASAP7_75t_SL)
                                         n2 (net)
                 10.00    5.00  232.00 ^ q1/D (DFFHQNx1_ASAP7_75t_SL)
                                232.00   data arrival time

                        250.00  250.00   clock core_clock (rise edge)
                          0.00  250.00   clock source latency
     1    3.37    0.00    0.00  250.00 ^ clk (in)
                                         clk (net)
                  3.42    1.08  251.08 ^ clkbuf_0_clk/A (BUFx8_ASAP7_75t_SL)
     2    2.91    9.02   14.99  266.07 ^ clkbuf_0_clk/Y (BUFx8_ASAP7_75t_SL)
                                         clknet_0_clk (net)
                  9.05    0.93  267.00 ^ q1/CLK (DFFHQNx1_ASAP7_75t_SL)
                          0.00  267.00   clock reconvergence pessimism
                         -5.00  262.00   library setup time
                                262.00   data required time
-----------------------------------------------------------------------------
                                262.00   data required time
                               -232.00   data arrival time
-----------------------------------------------------------------------------
                                 30.00   slack (MET)
"""

LEF = """VERSION 5.7 ;
MACRO ram_a
  CLASS BLOCK ;
  SIZE 10 BY 20 ;
END ram_a
MACRO INVx1
  CLASS CORE ;
  SIZE 0.1 BY 0.2 ;
END INVx1
END LIBRARY
"""

NETLIST = """module top (clk);
 ram_a u_ram0 (.clk(clk));
 ram_a u_ram1 (.clk(clk));
 INVx1 u1 (.A(n1), .Y(n2));
endmodule
"""

POWER = """# power record
activity_coverage_pct\t{cov}
internal_w\t5.35e-03
switching_w\t1.72e-03
leakage_w\t{leak}
total_w\t{total}
#
group_sequential\t3.10e-03\t1.10e-04\t1.12e-05\t3.22e-03
group_combinational\t9.95e-04\t8.80e-04\t2.16e-05\t1.90e-03
group_clock\t1.26e-03\t7.34e-04\t1.83e-06\t2.00e-03
group_macro\t0\t0\t0\t0
"""


def build(tmp: Path, *, s_area=786.8, s_seq=209.1, share=26.6, s_fmax=1282.1,
          p_area=453.0, util=48, p_fmax=4193.73, leak="3.46e-05", total="7.11e-03",
          cov=100.0, macros=False, perf: str | None = None) -> Path:
    """A design dir and its build root, shaped like the flow's."""
    design = tmp / "designs" / "d"
    b = design / "build"
    (b / "synth").mkdir(parents=True)
    (b / "synth" / "area.txt").write_text(SYNTH.format(area=s_area, seq=s_seq, share=share,
                                                       fmax=s_fmax))
    (b / "synth" / "sta.log").write_text(STA)
    res = b / "pnr" / "results" / "asap7" / "top" / "base"
    rep = b / "pnr" / "reports" / "asap7" / "top" / "base"
    res.mkdir(parents=True)
    rep.mkdir(parents=True)
    (rep / "6_finish.rpt").write_text(RPT)
    (res / "6_final.v").write_text(NETLIST)
    (b / "pnr" / "pnr.txt").write_text(PNR.format(area=p_area, util=util, fmax=p_fmax,
                                                  gds=res / "6_final.gds"))
    if macros:
        (design / "pnr" / "lef").mkdir(parents=True)
        (design / "pnr" / "lef" / "ram_a.lef").write_text(LEF)
    (b / "power").mkdir()
    (b / "power" / "power.txt").write_text(POWER.format(cov=cov, leak=leak, total=total))
    if perf is not None:
        (b / "perf").mkdir()
        (b / "perf" / "perf.txt").write_text(perf)
    return b


def run(b: Path, cls="dataflow", **kw):
    return B.check(b, cls, design_dir=b.parent, **kw)


def verdicts(res, clause, stage=None):
    return [r.verdict for r in res if r.clause == clause and (stage is None or r.stage == stage)]


def test_a_real_shaped_build_holds_every_bound(tmp_path):
    res = run(build(tmp_path))
    assert {r.verdict for r in res if r.clause != "HAR-BND-006"} == {B.HELD}, \
        [(r.clause, r.stage, r.said) for r in res if r.verdict != B.HELD]
    assert verdicts(res, "HAR-BND-006") == [B.NA]


def test_synth_area_below_its_sequential_part_is_broken(tmp_path):
    assert verdicts(run(build(tmp_path, s_area=100.0, s_seq=209.1)), "HAR-BND-002", "synth") \
        == [B.BROKEN]


def test_routed_area_below_its_macros_is_broken(tmp_path):
    # two 10 x 20 instances: 400 µm² of macro inside a 453 µm² design holds ...
    res = run(build(tmp_path / "a", macros=True))
    assert verdicts(res, "HAR-BND-002", "pnr") == [B.HELD]
    assert "2 macro instance" in next(r.said for r in res if r.stage == "pnr"
                                      and r.clause == "HAR-BND-002")
    # ... and a 300 µm² one cannot contain them
    assert verdicts(run(build(tmp_path / "b", macros=True, p_area=300.0)),
                    "HAR-BND-002", "pnr") == [B.BROKEN]


def test_macros_without_a_netlist_are_unchecked_not_held(tmp_path):
    b = build(tmp_path, macros=True)
    next(b.rglob("6_final.v")).unlink()
    assert verdicts(run(b), "HAR-BND-002", "pnr") == [B.UNCHECKED]


def test_the_macro_count_is_cached_against_the_netlist(tmp_path):
    b = build(tmp_path, macros=True)
    cache = tmp_path / "cache"
    run(b, cache_dir=cache)
    assert (cache / "macro-count.json").is_file()
    assert verdicts(run(b, cache_dir=cache), "HAR-BND-002", "pnr") == [B.HELD]


def test_power_below_leakage_is_broken(tmp_path):
    res = run(build(tmp_path, leak="9.00e-03", total="7.11e-03"))
    assert B.BROKEN in verdicts(res, "HAR-BND-003")


def test_a_total_that_is_not_its_parts_is_broken(tmp_path):
    res = run(build(tmp_path, total="1.50e-02"))
    said = {r.figure: r.verdict for r in res if r.clause == "HAR-BND-003"}
    assert said["total = internal + switching + leakage"] == B.BROKEN
    assert said["the groups sum to the total"] == B.BROKEN


def test_an_fmax_faster_than_the_cells_is_broken(tmp_path):
    # synth: the path's cells need 780.4 ps; 1/1282.1 MHz is 780.0 ps, inside
    # the 5 ps a WNS printed to 0.01 ns can hide. 1/1400 MHz is not.
    assert verdicts(run(build(tmp_path / "a")), "HAR-BND-004", "synth") == [B.HELD]
    assert verdicts(run(build(tmp_path / "b", s_fmax=1400)), "HAR-BND-004", "synth") \
        == [B.BROKEN]


def test_routed_period_floor_takes_the_wires_out(tmp_path):
    p = B.read_max_path(build(tmp_path) / "pnr" / "reports" / "asap7" / "top" / "base"
                        / "6_finish.rpt")
    # wires: 1.08 + 0.93 on the launch clock, 10 + 5 on the data path
    assert p.wires == pytest.approx(17.01)
    assert (p.arrival, p.required, p.edge) == (232.0, 262.0, 250.0)
    # floor = (232 - 17.01) - (262 - 250) = 202.99 ps: 1/4193.73 MHz = 238.5 ps holds,
    # 1/5500 MHz = 181.8 ps does not.
    assert verdicts(run(build(tmp_path / "b", p_fmax=5500)), "HAR-BND-004", "pnr") \
        == [B.BROKEN]


def test_a_missing_timing_report_is_unchecked(tmp_path):
    b = build(tmp_path)
    (b / "synth" / "sta.log").unlink()
    assert verdicts(run(b), "HAR-BND-004", "synth") == [B.UNCHECKED]


@pytest.mark.parametrize("kw", [{"util": 120}, {"share": 140}, {"cov": 101}])
def test_a_percentage_above_100_is_broken(tmp_path, kw):
    assert B.BROKEN in verdicts(run(build(tmp_path, **kw)), "HAR-BND-005")


def test_a_match_beyond_what_was_compared_is_broken(tmp_path):
    res = run(build(tmp_path), tallies={"conform-rtl": (10, 11), "conform-synth": (10, 10)})
    assert verdicts(res, "HAR-BND-005", "conform-rtl") == [B.BROKEN]
    assert verdicts(res, "HAR-BND-005", "conform-synth") == [B.HELD]


def test_a_speedup_above_the_core_count_is_broken(tmp_path):
    held = run(build(tmp_path / "a", perf="speedup\t15.2\ncores\t16\n"), "compute")
    assert verdicts(held, "HAR-BND-006", "perf") == [B.HELD]
    broke = run(build(tmp_path / "b", perf="speedup\t17.5\ncores\t16\n"), "compute")
    assert verdicts(broke, "HAR-BND-006", "perf") == [B.BROKEN]
    alone = run(build(tmp_path / "c", perf="speedup\t17.5\n"), "compute")
    assert verdicts(alone, "HAR-BND-006", "perf") == [B.UNCHECKED]
    # a dataflow design has no instruction stream to speed up
    assert verdicts(run(build(tmp_path / "d", perf="speedup\t17.5\ncores\t16\n")),
                    "HAR-BND-006") == [B.NA]


# ---------------------------------------------------------------- the board

FR = _load("flow_report_bounds", "flow_report.py")


def test_a_broken_bound_fails_its_stage_and_the_stage_gets_its_verdict_back():
    rows = {"synth": {"stage": "synth", "verdict": "ok", "why": ""},
            "power": {"stage": "power", "verdict": "reused", "why": "current"},
            "lec": {"stage": "lec", "verdict": "PARTIAL", "why": "did not converge"}}
    r = B.Result("HAR-BND-002", "synth", "cell area ≥ its sequential part", B.BROKEN, "1 < 2")
    assert FR.bound_rows(rows, {"synth": [r]})
    assert rows["synth"]["verdict"] == "FAIL"
    assert rows["synth"]["why"].startswith(B.MARK) and "HAR-BND-002" in rows["synth"]["why"]
    assert rows["power"]["verdict"] == "reused" and rows["lec"]["verdict"] == "PARTIAL"
    # rendering again changes nothing
    assert not FR.bound_rows(rows, {"synth": [r]})
    # the bound holds again: flow.sh's verdict comes back
    assert FR.bound_rows(rows, {})
    assert rows["synth"] == {"stage": "synth", "verdict": "ok", "why": ""}


def test_a_stage_that_failed_on_its_own_is_left_alone():
    rows = {"pnr": {"stage": "pnr", "verdict": "FAIL", "why": "route did not finish"}}
    r = B.Result("HAR-BND-004", "pnr", "x", B.BROKEN, "y")
    assert not FR.bound_rows(rows, {"pnr": [r]})
    assert not FR.bound_rows(rows, {})
    assert rows["pnr"]["why"] == "route did not finish"


# ---------------------------------------------------------------- clauses <-> checks

def test_every_bound_clause_has_a_check_and_every_check_a_clause():
    text = CLAUSES.read_text()
    clauses = set(re.findall(r"\{#(HAR-BND-\d{3})\}", text)) - {"HAR-BND-001"}
    assert clauses == set(B.BOUNDS), (clauses ^ set(B.BOUNDS))


@pytest.mark.parametrize("clause", sorted(B.BOUNDS))
def test_each_check_binds_the_classes_its_clause_names(clause):
    text = CLAUSES.read_text()
    body = text[text.index(f"{{#{clause}}}"):]
    body = body[:body.find("\n## ")] if "\n## " in body else body
    classes, _ = B.BOUNDS[clause]
    if "either class" in body:
        assert set(classes) == {"dataflow", "compute"}
    else:
        assert set(classes) == {"compute"} and "`compute` design" in body
