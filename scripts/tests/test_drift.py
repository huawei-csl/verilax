"""Drift: synthesis's figures held to the routed ones (docs/ndf-harness HAR-DRIFT-*).

Each limit is shown holding on a synthetic build shaped like a real one, then
breached, and the stage's exit says PARTIAL for a breach and never FAIL
(D-0041). A pair with one end missing is `unchecked` and is PARTIAL too: no
evidence is never a pass. A design whose synthesis is ORFS's own front end is
read from its `synth_stat.txt`, and its fmax pair is `n/a`. Last, the clauses
and `LIMITS` are held to each other both ways, numbers included, so a band
cannot move in the code while its clause still states the old one.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLAUSES = REPO_ROOT / "docs" / "ndf-harness" / "20-behavior" / "drift.md"

if "drift_under_test" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("drift_under_test", REPO_ROOT / "scripts" / "drift.py")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["drift_under_test"] = _mod
    _spec.loader.exec_module(_mod)
D = sys.modules["drift_under_test"]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import flow_report  # noqa: E402

SYNTH = "# synth record\ncells\t100\narea_um2\t{area}\nclock_period_ps\t250\nfmax_mhz\t{fmax}\n"
PNR = "orfs_target\tfinish\nclock_period_ps\t250\ndesign_area_um2\t{area}\nfmax_mhz\t{fmax}\n"
STAT = """   Number of cells:     2741
   Chip area for module '\\sub': 10.0
   Chip area for top module '\\{top}': {area}
"""


def build(tmp: Path, synth: dict | None = None, pnr: dict | None = None,
          stat: tuple[str, str] | None = None, variant: str = "base") -> Path:
    if synth is not None:
        (tmp / "synth").mkdir(parents=True)
        (tmp / "synth" / "area.txt").write_text(SYNTH.format(**synth))
    if pnr is not None:
        (tmp / "pnr").mkdir(parents=True, exist_ok=True)
        name = "pnr.txt" if variant == "base" else f"pnr-{variant}.txt"
        (tmp / "pnr" / name).write_text(PNR.format(**pnr))
    if stat is not None:
        top, area = stat
        d = tmp / "pnr" / "reports" / "asap7" / top / variant
        d.mkdir(parents=True)
        (d / "synth_stat.txt").write_text(STAT.format(top=top, area=area))
    return tmp


def by_figure(pairs):
    return {p.figure: p for p in pairs}


def test_within_both_limits_is_ok_and_power_is_na(tmp_path):
    b = build(tmp_path, {"area": "786.795120", "fmax": "1282.1"}, {"area": "453", "fmax": "4193.73"})
    p = by_figure(D.check(b))
    assert p["area_um2"].verdict == D.WITHIN and p["area_um2"].ratio == pytest.approx(453 / 786.79512)
    assert p["fmax_mhz"].verdict == D.WITHIN and p["fmax_mhz"].ratio == pytest.approx(3.271, abs=1e-3)
    assert p["power_mw"].verdict == D.NA and "no stage before pnr" in p["power_mw"].said
    assert D.main(["--build", str(b)]) == 0
    t = flow_report.read_stimulus(b / "drift" / "stimulus.tsv")
    assert (t["oracle"], t["compared"], t["matched"]) == ("limits", 2, 2)
    assert t["oracle"] in flow_report.ORACLE_KINDS
    assert flow_report.STIMULUS_STAGES["drift"] == "drift/stimulus.tsv"


@pytest.mark.parametrize("synth,pnr,figure", [
    ({"area": "931.749480", "fmax": "258.4"}, {"area": "1753", "fmax": "1554.04"}, "area_um2"),
    ({"area": "1000", "fmax": "2.0"}, {"area": "800", "fmax": "514.24"}, "fmax_mhz"),
    ({"area": "1000", "fmax": "1000"}, {"area": "1000", "fmax": "400"}, "fmax_mhz"),
    ({"area": "1000", "fmax": "1000"}, {"area": "499", "fmax": "1000"}, "area_um2"),
])
def test_a_breach_is_outside_and_the_stage_is_partial_not_fail(tmp_path, capsys, synth, pnr, figure):
    b = build(tmp_path, synth, pnr)
    assert by_figure(D.check(b))[figure].verdict == D.OUTSIDE
    assert D.main(["--build", str(b)]) == 2
    out = capsys.readouterr().out
    assert "PARTIAL" in out and "report-only" in out
    t = flow_report.read_stimulus(b / "drift" / "stimulus.tsv")
    assert t["compared"] == 2 and t["matched"] == 1


def test_the_ends_of_a_band_are_inside(tmp_path):
    b = build(tmp_path, {"area": "1000", "fmax": "100"}, {"area": "1500", "fmax": "1000"})
    assert {p.verdict for p in D.check(b) if p.clause} == {D.WITHIN}
    b2 = build(tmp_path / "lo", {"area": "1000", "fmax": "100"}, {"area": "500", "fmax": "50"})
    assert {p.verdict for p in D.check(b2) if p.clause} == {D.WITHIN}


def test_a_missing_end_is_unchecked_never_within(tmp_path):
    b = build(tmp_path, {"area": "1000", "fmax": "unmeasured"}, {"area": "900", "fmax": "800"})
    p = by_figure(D.check(b))
    assert p["area_um2"].verdict == D.WITHIN and p["fmax_mhz"].verdict == D.UNCHECKED
    assert D.main(["--build", str(b)]) == 2
    nosynth = build(tmp_path / "n", None, {"area": "900", "fmax": "800"})
    assert {p.verdict for p in D.check(nosynth) if p.clause} == {D.UNCHECKED}
    zero = build(tmp_path / "z", {"area": "0", "fmax": "100"}, {"area": "900", "fmax": "800"})
    assert by_figure(D.check(zero))["area_um2"].verdict == D.UNCHECKED


def test_no_routed_record_is_missing(tmp_path, capsys):
    b = build(tmp_path, {"area": "1000", "fmax": "100"}, None)
    assert D.main(["--build", str(b)]) == D.MISSING
    assert "run `pnr` first" in capsys.readouterr().out
    assert not (b / "drift").exists()


def test_orfs_synthesis_reads_synth_stat_and_its_fmax_is_na(tmp_path):
    b = build(tmp_path, None, {"area": "208918", "fmax": "102.62"}, stat=("soc", "192506.938900"))
    p = by_figure(D.check(b, top="soc"))
    assert p["area_um2"].early == "192506.938900" and p["area_um2"].verdict == D.WITHIN
    assert p["fmax_mhz"].verdict == D.NA and "ORFS's own front end" in p["fmax_mhz"].said
    # the top is found without --top when one variant directory has one report
    assert by_figure(D.check(b))["area_um2"].verdict == D.WITHIN
    assert D.main(["--build", str(b), "--top", "soc"]) == 0


def test_a_variant_reads_its_own_routed_record(tmp_path):
    b = build(tmp_path, {"area": "1000", "fmax": "100"}, {"area": "1000", "fmax": "120"},
              variant="clk300ps")
    assert D.main(["--build", str(b)]) == D.MISSING
    assert D.main(["--build", str(b), "--variant", "clk300ps", "--print"]) == 0


def test_print_writes_nothing(tmp_path):
    b = build(tmp_path, {"area": "1000", "fmax": "100"}, {"area": "1000", "fmax": "120"})
    assert D.main(["--build", str(b), "--print"]) == 0
    assert not (b / "drift").exists()


# ---------------------------------------------------------------- clauses <-> limits

def _clause_body(text: str, clause: str) -> str:
    start = text.index(f"{{#{clause}}}")
    nxt = text.find("{#HAR-DRIFT-", start + 1)
    return text[start:nxt if nxt > 0 else None]


def test_every_limit_has_a_clause_and_every_limit_clause_a_limit():
    text = CLAUSES.read_text()
    clauses = set(re.findall(r"\{#(HAR-DRIFT-\d{3})\}", text))
    # 001 is the contract over all of them, 005 scores predictions and has no limit
    assert clauses - {"HAR-DRIFT-001", "HAR-DRIFT-005"} == set(D.LIMITS), clauses ^ set(D.LIMITS)


@pytest.mark.parametrize("clause", sorted(D.LIMITS))
def test_each_clause_states_the_band_the_code_checks(clause):
    lo, hi, _ = D.LIMITS[clause]
    body = _clause_body(CLAUSES.read_text(), clause)
    m = re.search(r"limit\s+([0-9.]+)\s*<=\s*ratio\s*<=\s*([0-9.]+)", body)
    assert m, f"{clause} states no `limit lo <= ratio <= hi` line"
    assert (float(m.group(1)), float(m.group(2))) == (lo, hi)
