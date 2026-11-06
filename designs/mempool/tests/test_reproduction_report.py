"""The reproduction report (TODO #141h): its ledger keeps VER-TOL-001's rules,
judges every reproduction clause of acceptance.md, quotes the paper's values as
make_figures.py does, and README.md is what make_report.py writes today."""
import ast
import sys
from pathlib import Path

import pytest
import yaml

REPORTS = Path(__file__).resolve().parents[1] / "reports"
sys.path.insert(0, str(REPORTS / "reproduction"))
import make_report  # noqa: E402

LEDGER = yaml.safe_load(make_report.LEDGER.read_text())


def test_ledger_keeps_its_rules():
    assert make_report.check(LEDGER) == []


def test_report_is_current():
    assert make_report.REPORT.read_text() == make_report.render(LEDGER, *make_report.load_records()), \
        "README.md is stale: run designs/mempool/reports/reproduction/make_report.py"


def _paper_constants():
    tree = ast.parse((REPORTS / "paper" / "scripts" / "make_figures.py").read_text())
    return {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
            for t in n.targets if isinstance(t, ast.Name) and t.id.startswith("P_")}


def _rows(title, table, metric):
    sec = next(s for s in LEDGER["sections"] if s["title"].startswith(title))
    return {r["measure"].get("item", r.get("item")): r["paper"] for r in sec["rows"]
            if r.get("measure", {}).get("table") == table and r["measure"]["metric"] == metric}


@pytest.mark.parametrize("title, table, metric, const, idx, scale", [
    ("Table 1", "kernels", "ipc", "P_TAB1", 0, 1),
    ("Table 1", "kernels", "opc", "P_TAB1", 1, 1),
    ("Fig. 13", "kernels", "speed_bar", "P_FIG13", 0, 1),
    ("Fig. 13", "kernels", "speed_nobar", "P_FIG13", 1, 1),
    ("Fig. 15", "dbuf", "ipc", "P_DBUF", 0, 1),
    ("Fig. 15", "dbuf", "steady_opc", "P_DBUF", 1, 1),
    ("§8.2.2", "apps", "of_ideal", "P_APP", None, 100),
])
def test_paper_values_match_make_figures(title, table, metric, const, idx, scale):
    want = {k: (v if idx is None else v[idx]) * scale for k, v in _paper_constants()[const].items()}
    assert _rows(title, table, metric) == pytest.approx(want)


def test_the_latency_row_is_what_the_sweep_recorded():
    """ledger.yaml states VER-LAT-001's verdict, so the record it restates must still say so."""
    rec = make_report.load_records()[1]["gaps"]["latency_all"]
    for cls, loads, cycles in (("local", 256, 1), ("group", 3840, 3), ("remote-group", 12288, 5)):
        assert rec[cls] == {"loads": loads, "min": cycles, "max": cycles}
    assert rec["wrong_data_cores"] == 0 and rec["slot_used"] < rec["slot"]
    assert rec["reach"] == {"cores": 256, "banks": 1024, "wrong": 0}
