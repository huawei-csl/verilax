"""A tree's exchange rate, its score and an A/B judged on it (docs/ndf-harness
FMT-OBJ-001, HAR-OBJ-001, HAR-OBJ-002; VER-OBJ-001).

Each tree here is a throwaway git repository holding one design, `d`, so
`scripts/ndf.py` reads it the way it reads a real one: tracked files only.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import flow_report  # noqa: E402
import ndf  # noqa: E402
import noise  # noqa: E402

OBJECTIVE = """
## The exchange rate {#CON-OBJ-001}
<!-- ndf: kind=objective level=should layer=L1 status=draft since=0.1
     rates=area:1,energy:1,period:3 reference=area:100,energy:2,period:100 -->

Among layouts that meet every cap, the lower score SHOULD be preferred.
"""
AREA = """
## Area {#CON-AREA-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 -->

The block MUST fit 1000 um2.
"""
POWER = """
## Power {#CON-PWR-001}
<!-- ndf: kind=constraint level=should layer=L1 status=draft since=0.1 -->

A power figure SHOULD come from a simulated trace.
"""


def tree(tmp_path: Path, body: str) -> Path:
    """A repository whose design `d` has one constraints file holding `body`."""
    root = tmp_path / "r"
    path = root / "designs" / "d" / "ndf" / "40-constraints" / "c.md"
    path.parent.mkdir(parents=True)
    path.write_text("# Constraints\n" + body)
    (root / "designs" / "d" / "ndf" / "ndf.yaml").write_text(
        "id-prefixes:\n  - CON\n")
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root


def findings(root: Path) -> list:
    saved = ndf.NDF_REL
    try:
        ndf.set_design("d")
        return ndf.rule_objective(ndf.load(root=root))
    finally:
        ndf.NDF_REL = saved


# ---------------------------------------------------------------- the format

def test_the_objective_is_read_with_its_rates_and_reference(tmp_path):
    obj = ndf.read_objective("d", tree(tmp_path, OBJECTIVE))
    assert obj.clause == "CON-OBJ-001"
    assert obj.rates == {"area": 1.0, "energy": 1.0, "period": 3.0}
    assert obj.reference == {"area": 100.0, "energy": 2.0, "period": 100.0}


def test_a_tree_with_no_objective_states_none(tmp_path):
    assert ndf.read_objective("d", tree(tmp_path, AREA)) is None
    assert ndf.read_objective("no-such-design", tmp_path) is None


@pytest.mark.parametrize("meta, says", [
    ("rates=area:1,energy:1", "no reference="),
    ("reference=area:1,energy:1", "no rates="),
    ("rates=area:1 reference=area:1", "relates nothing"),
    ("rates=area:1,speed:2 reference=area:1,speed:2", "'speed' is not one of"),
    ("rates=area:1,period:0 reference=area:1,period:1", "positive"),
    ("rates=area:1,period:x reference=area:1,period:1", "not a number"),
    ("rates=area:1,period period:1 reference=area:1,period:1", "not metric:number"),
    ("rates=area:1,period:3 reference=area:1,energy:1", "must name the same figures"),
])
def test_a_malformed_objective_is_an_error(tmp_path, meta, says):
    body = OBJECTIVE.replace(
        "rates=area:1,energy:1,period:3 reference=area:100,energy:2,period:100", meta)
    root = tree(tmp_path, body)
    errors = [f for f in findings(root) if f.severity == ndf.ERROR]
    assert len(errors) == 1 and says in errors[0].message, errors
    with pytest.raises(ndf.NdfError):
        ndf.read_objective("d", root)


def test_a_tree_states_one_objective(tmp_path):
    second = OBJECTIVE.replace("CON-OBJ-001", "CON-OBJ-002")
    root = tree(tmp_path, OBJECTIVE + second)
    assert [f.clause for f in findings(root) if f.severity == ndf.ERROR] == ["CON-OBJ-002"]
    with pytest.raises(ndf.NdfError, match="a tree states one"):
        ndf.read_objective("d", root)


def test_rates_belong_on_an_objective_only(tmp_path):
    body = AREA.replace("since=0.1 -->", "since=0.1 rates=area:1,period:1 -->")
    errors = [f for f in findings(tree(tmp_path, body)) if f.severity == ndf.ERROR]
    assert len(errors) == 1 and "belongs on kind=objective" in errors[0].message


def test_an_area_cap_and_a_power_figure_with_no_objective_is_warned(tmp_path):
    warned = findings(tree(tmp_path, AREA + POWER))
    assert [(f.severity, f.clause) for f in warned] == [(ndf.WARNING, "CON-AREA-001")]
    assert findings(tree(tmp_path / "a", AREA)) == []
    assert findings(tree(tmp_path / "b", AREA + POWER + OBJECTIVE)) == []


def test_an_objective_is_normative_and_carries_a_keyword(tmp_path):
    body = OBJECTIVE.replace("SHOULD be preferred", "is preferred")
    saved = ndf.NDF_REL
    try:
        ndf.set_design("d")
        kw = ndf.rule_keyword_discipline(ndf.load(root=tree(tmp_path, body)))
    finally:
        ndf.NDF_REL = saved
    assert [f.clause for f in kw] == ["CON-OBJ-001"]


def test_fir10ghz_states_a_well_formed_objective():
    obj = ndf.read_objective("fir10ghz", REPO)
    assert obj is not None and set(obj.rates) == set(ndf.OBJECTIVE_METRICS)


# ---------------------------------------------------------------- the score

OBJ = ndf.Objective("CON-OBJ-001", {"area": 1.0, "energy": 1.0, "period": 3.0},
                    {"area": 100.0, "energy": 2.0, "period": 100.0})


def test_the_score_is_zero_at_the_reference_and_lower_is_better():
    score, terms, missing = OBJ.score({"area": 100.0, "energy": 2.0, "period": 100.0})
    assert score == pytest.approx(0.0) and not missing
    faster, _, _ = OBJ.score({"area": 103.0, "energy": 2.0, "period": 99.0})
    assert faster == pytest.approx(100 * (math.log(1.03) + 3 * math.log(0.99)))
    assert faster < 0          # 1 % of period is worth more than 3 % of area


def test_a_difference_does_not_depend_on_the_reference():
    a = {"area": 120.0, "energy": 2.5, "period": 90.0}
    b = {"area": 110.0, "energy": 2.7, "period": 95.0}
    other = ndf.Objective("X", OBJ.rates, {"area": 7.0, "energy": 1.0, "period": 300.0})
    d1 = OBJ.score(b)[0] - OBJ.score(a)[0]
    d2 = other.score(b)[0] - other.score(a)[0]
    assert d1 == pytest.approx(d2) == pytest.approx(OBJ.delta(a, b)[0])


def test_a_run_missing_a_figure_is_not_scored_on_the_rest():
    score, _, missing = OBJ.score({"area": 100.0, "period": 100.0})
    assert score is None and missing == ["energy"]
    assert OBJ.delta({"area": 1.0}, {"area": 2.0}) == (None, ["energy", "period"])


PNR = {"design_area_um2": "100", "fmax_mhz": "10000", "setup_slack_ns": "0.001",
       "clock_period_ps": "100"}
POWER_REC = {"total_w": "2e-02", "clock_period_ps": "100", "activity": "simulated"}


def test_the_figures_come_from_the_routed_and_power_records():
    figures, why = noise.objective_figures(PNR, POWER_REC)
    assert figures == pytest.approx({"area": 100.0, "period": 100.0, "energy": 2.0})
    assert why == {}


def test_energy_from_default_activity_is_not_a_figure():
    figures, why = noise.objective_figures(PNR, {**POWER_REC, "activity": "default"})
    assert "energy" not in figures and "not a simulated trace" in why["energy"]
    assert "no power figure" in noise.objective_figures(PNR, {})[1]["energy"]


# ---------------------------------------------------------------- the report

def report_rows(tmp_path, body, pnr, power):
    root = tree(tmp_path, body)
    return flow_report.objective_rows("d", {"src": str(root)}, pnr, power)


def test_the_report_prints_one_score(tmp_path):
    rows = report_rows(tmp_path, OBJECTIVE, PNR, POWER_REC)
    assert len(rows) == 1
    label, value, note, _ = rows[0]
    assert label == "**Objective**" and value == "+0.00 % of area"
    assert "CON-OBJ-001" in note


def test_the_report_says_why_a_run_is_not_scored(tmp_path):
    rows = report_rows(tmp_path / "a", OBJECTIVE, PNR, {**POWER_REC, "activity": "default"})
    assert rows[0][1] == "not scored" and "energy" in rows[0][2]
    rows = report_rows(tmp_path / "b", OBJECTIVE, {**PNR, "setup_slack_ns": "-0.002"}, POWER_REC)
    assert rows[0][1] == "not scored" and "outside the caps" in rows[0][2]


def test_a_tree_with_no_objective_gets_no_row(tmp_path):
    assert report_rows(tmp_path, AREA, PNR, POWER_REC) == []


# ---------------------------------------------------------------- the A/B

def build(path: Path, area: str, fmax: str, total_w: str = "2e-02") -> Path:
    (path / "pnr").mkdir(parents=True)
    (path / "power").mkdir()
    (path / "pnr" / "pnr.txt").write_text(
        f"design_area_um2\t{area}\nfmax_mhz\t{fmax}\nsetup_slack_ns\t0.001\n")
    (path / "power" / "power.txt").write_text(
        f"total_w\t{total_w}\nclock_period_ps\t100\nactivity\tsimulated\n")
    return path


@pytest.fixture
def judged(tmp_path, monkeypatch, capsys):
    """Run `noise.py objective` with OBJ as the tree's and `floors` as its noise.yaml."""
    def run(a: Path, b: Path, floors: dict) -> tuple[int, str]:
        monkeypatch.setattr(noise, "read_objective", lambda design, root=None: OBJ)
        monkeypatch.setattr(noise, "_paths", lambda d, b: (tmp_path, tmp_path, {}))
        monkeypatch.setattr(noise, "load_noise", lambda d: {"pnr": {
            k: {"floor_pct": v} for k, v in floors.items()}})
        args = type("A", (), {"design": "d", "a": str(a), "b": str(b)})()
        code = noise.cmd_objective(args)
        return code, capsys.readouterr().out
    return run


def test_an_ab_with_no_energy_floor_claims_nothing(tmp_path, judged):
    floors = {"design_area_um2": 0.5, "fmax_mhz": 4.0}
    a = build(tmp_path / "a", "100", "10000")
    b = build(tmp_path / "b", "101", "10100")
    code, out = judged(a, b, floors)
    # energy has no floor here, so no claim is made either way
    assert code == 3 and "no measured floor for energy" in out


def test_an_ab_above_the_floor_says_which_side_wins(tmp_path, judged, monkeypatch):
    monkeypatch.setattr(noise, "objective_floor", lambda noise_, rates: (13.0, []))
    a = build(tmp_path / "a", "100", "10000")
    b = build(tmp_path / "b", "100", "13000")          # period -26 %, x3
    code, out = judged(a, b, {})
    assert code == 0 and "B better" in out
    near = build(tmp_path / "c", "102", "10100")
    code, out = judged(a, near, {})
    assert code == 0 and "within noise" in out


def test_an_ab_with_a_build_outside_the_caps_is_not_scored(tmp_path, judged):
    a = build(tmp_path / "a", "100", "10000")
    b = build(tmp_path / "b", "90", "10000")
    (b / "pnr" / "pnr.txt").write_text(
        "design_area_um2\t90\nfmax_mhz\t9000\nsetup_slack_ns\t-0.010\n")
    code, out = judged(a, b, {"design_area_um2": 0.5, "fmax_mhz": 4.0})
    assert code == 3 and "outside the caps" in out


def test_the_score_floor_is_the_rated_floors_summed():
    noise_ = {"pnr": {"design_area_um2": {"floor_pct": 0.5}, "fmax_mhz": {"floor_pct": 4.0}}}
    floor, missing = noise.objective_floor(noise_, OBJ.rates)
    assert floor == pytest.approx(0.5 + 3 * 4.0) and missing == ["energy"]


def sample(seed: int, area: str, arrival: str) -> noise.Sample:
    return noise.Sample(seed, Path("x"), {"area_um2": area, "arrival_ns": arrival})


def test_the_synth_ab_row_is_partial_without_energy():
    a = [sample(1, "100.0", "0.1000"), sample(2, "100.1", "0.1001")]
    b = [sample(1, "80.0", "0.0800"), sample(2, "80.1", "0.0801")]
    lines = noise.ab_objective_row(OBJ, a, b)
    assert "B better (partial)" in lines[0]
    assert "energy has no synth measure" in lines[1]
    same = noise.ab_objective_row(OBJ, a, a)
    assert "within noise" in same[0]
