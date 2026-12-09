"""`ir-em` and `antenna`: ORFS's own measurements, read and judged (TODO #178).

Every log here is invented, in the shape ORFS prints, so that the reader is held
to the lines it parses and not to one run's numbers. What matters most is the
evidence rule: a log that is missing, or that lacks the lines, is MISSING (42)
and leaves no record behind. It is never a zero.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "hdl" / "scripts"))
sys.path.insert(0, str(REPO / "scripts"))

import design as DM  # noqa: E402
import orfs_checks as OC  # noqa: E402

CLAUSE = """# Constraints

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 -->

The grid MUST hold the drop.

```text ndf:normative
static IR drop      5 %    of VDD
dynamic IR drop    10 %    of VDD
```
"""


def ir_block(net: str, supply: float, worst: float, avg: float = 0.001) -> str:
    return (f"########## IR report #################\n"
            f"Net              : {net}\n"
            f"Corner           : tc\n"
            f"Total power      : 1.00e-02 W\n"
            f"Supply voltage   : {supply:.2e} V\n"
            f"Worstcase voltage: {supply - worst:.2e} V\n"
            f"Average voltage  : {supply - avg:.2e} V\n"
            f"Average IR drop  : {avg:.2e} V\n"
            f"Worstcase IR drop: {worst:.2e} V\n"
            f"Percentage drop  : 0.00 %\n"
            f"######################################\n")


def ant(nets: int, pins: int) -> str:
    return (f"[INFO ANT-0002] Found {nets} net violations.\n"
            f"[INFO ANT-0001] Found {pins} pin violations.\n")


@pytest.fixture
def layout(tmp_path, monkeypatch):
    """A design with an NDF tree, a build root and an empty ORFS log directory."""
    ndf = tmp_path / "ndf"
    (ndf / "40-constraints").mkdir(parents=True)
    (ndf / "40-constraints" / "c.md").write_text(CLAUSE)
    build = tmp_path / "build"
    logs = build / "pnr" / "logs" / "asap7" / "top" / "base"
    logs.mkdir(parents=True)
    monkeypatch.setenv("FLOW_BUILD_ROOT", str(build))
    d = DM.Design(name="toy", ndf=str(ndf), build=str(build), top="top",
                  ir_limit="CON-IR-001")
    return d, logs, build


def test_ir_within_the_limit_is_partial_and_records_both_nets(layout):
    d, logs, build = layout
    (logs / "6_report.log").write_text(
        "noise\n" + ir_block("VDD", 0.7, 0.0300) + ir_block("VSS", 0.0, 0.0100))
    assert OC.ir_em(d, "base") == 2
    rec = dict(line.split("\t") for line in
               (build / "ir-em" / "ir-em.txt").read_text().splitlines()
               if line and not line.startswith("#"))
    assert rec["supply_v"] == "0.7"
    assert rec["limit_static_pct"] == "5" and rec["limit_dynamic_pct"] == "10"
    assert rec["VDD_worst_drop_pct"] == "4.29"
    assert rec["VSS_worst_drop_pct"] == "1.43"      # held to VDD, not to its own 0 V
    assert rec["static_verdict"] == "within"
    assert rec["dynamic_ir"] == "not analysed"


def test_ir_over_the_limit_fails_on_either_net(layout):
    d, logs, _ = layout
    (logs / "6_report.log").write_text(
        ir_block("VDD", 0.7, 0.0100) + ir_block("VSS", 0.0, 0.0360))
    assert OC.ir_em(d, "base") == 1


def test_ir_limit_is_read_from_the_clause_not_assumed(layout):
    d, logs, _ = layout
    (logs / "6_report.log").write_text(ir_block("VDD", 0.7, 0.0300))
    clause = Path(d.ndf) / "40-constraints" / "c.md"
    clause.write_text(CLAUSE.replace("static IR drop      5 %", "static IR drop      4 %"))
    assert OC.ir_em(d, "base") == 1                 # 4.29 % is over 4 %


@pytest.mark.parametrize("text", [None, "[INFO PSM-0040] nothing else\n"])
def test_ir_without_evidence_is_missing_and_leaves_no_record(layout, text):
    d, logs, build = layout
    out = build / "ir-em" / "ir-em.txt"
    out.parent.mkdir(parents=True)
    out.write_text("an earlier run's record\n")
    if text is not None:
        (logs / "6_report.log").write_text(text)
    with pytest.raises(OC.Missing):
        OC.ir_em(d, "base")
    assert not out.exists()


def test_the_command_line_exits_42_for_missing(layout):
    # FLOW_BUILD_ROOT points at the fixture's empty build, so a real design has no log.
    assert OC.main(["ir-em", "--design", "fir"]) == OC.MISSING
    assert OC.main(["antenna", "--design", "fir"]) == OC.MISSING


def test_a_variant_writes_beside_the_base_record(layout):
    d, logs, build = layout
    vlogs = logs.parent / "clk300ps"
    vlogs.mkdir()
    (vlogs / "6_report.log").write_text(ir_block("VDD", 0.7, 0.001))
    assert OC.ir_em(d, "clk300ps") == 2
    assert (build / "ir-em" / "clk300ps" / "ir-em.txt").is_file()
    assert not (build / "ir-em" / "ir-em.txt").exists()


def test_antenna_reads_the_last_check_after_the_final_repair(layout):
    d, logs, build = layout
    (logs / "5_1_grt.log").write_text(ant(3, 4))
    (logs / "5_2_route.log").write_text(
        "[WARNING GRT-0246] No diode with LEF class CORE ANTENNACELL found.\n"
        + ant(2, 2) + ant(0, 0))
    assert OC.antenna(d, "base") == 0
    text = (build / "antenna" / "antenna.txt").read_text()
    assert "violating_nets\t0" in text and "grt_violating_nets\t3" in text
    assert "diode_cell\tnone" in text


def test_antenna_violation_fails(layout):
    d, logs, _ = layout
    (logs / "5_2_route.log").write_text(ant(0, 0) + ant(1, 0))
    assert OC.antenna(d, "base") == 1


@pytest.mark.parametrize("text", [None, "Took 67 seconds: detailed_route\n",
                                  "[INFO ANT-0002] Found 0 net violations.\n"])
def test_antenna_without_a_complete_check_is_missing(layout, text):
    d, logs, build = layout
    if text is not None:
        (logs / "5_2_route.log").write_text(text)
    with pytest.raises(OC.Missing):
        OC.antenna(d, "base")
    assert not (build / "antenna" / "antenna.txt").exists()


# ---------------------------------------------------------------- the manifest

def _manifest(ir_em: str, limit: str = "") -> DM.Design:
    d = DM.Design(name="toy", ndf="ndf")
    d.flow["ir-em"] = ir_em
    d.ir_limit = limit
    return d


def test_design_check_wants_a_clause_for_a_run_row(tmp_path):
    (tmp_path / "ndf").mkdir()
    (tmp_path / "ndf" / "c.md").write_text(CLAUSE)
    assert DM._check_ir_limit(_manifest("run", "CON-IR-001"), tmp_path) == []
    assert DM._check_ir_limit(_manifest("unserved"), tmp_path) == []
    assert "no ir-limit" in DM._check_ir_limit(_manifest("run"), tmp_path)[0]
    assert "not a clause" in DM._check_ir_limit(_manifest("run", "CON-IR-009"), tmp_path)[0]
    assert "does not say run" in DM._check_ir_limit(_manifest("unserved", "CON-IR-001"),
                                                    tmp_path)[0]
    (tmp_path / "ndf" / "c.md").write_text(CLAUSE.replace("static IR drop", "static drop"))
    assert "no ndf:normative row" in DM._check_ir_limit(_manifest("run", "CON-IR-001"),
                                                        tmp_path)[0]


def test_every_design_that_runs_ir_em_names_a_clause_with_a_static_row():
    import ndf_surface as NS
    ran = 0
    for name in DM.known_designs():
        d = DM.load(name, hdl="")
        if d.flow.get("ir-em") != "run":
            continue
        ran += 1
        tree, clause_id, err = DM.ir_limit_tree(d, REPO)
        assert not err, err
        clause = NS.load_clauses(tree)[clause_id]
        static = NS.extract(clause, {"block": {"row": "static IR drop"}})
        assert isinstance(static, (int, float)) and 0 < static < 100, name
    assert ran, "no design runs ir-em"


def test_an_inherited_clause_is_read_from_the_tree_that_states_it(tmp_path):
    """A deltas-only tree names the clause it inherits as `<project>:<ID>`."""
    clean, delta = tmp_path / "clean" / "ndf", tmp_path / "delta" / "ndf"
    clean.mkdir(parents=True)
    delta.mkdir(parents=True)
    (clean / "ndf.yaml").write_text("project: clean\n")
    (clean / "c.md").write_text(CLAUSE)
    (delta / "ndf.yaml").write_text("project: delta\nsources:\n  authoritative:\n"
                                    "    - ../../clean/ndf      # inherited\n")
    d = _manifest("run", "clean:CON-IR-001")
    d.ndf = "delta/ndf"
    tree, clause, err = DM.ir_limit_tree(d, tmp_path)
    assert (tree, clause, err) == (clean.resolve(), "CON-IR-001", "")
    assert DM._check_ir_limit(d, tmp_path) == []
    d.ir_limit = "other:CON-IR-001"
    assert "lists no source tree" in DM._check_ir_limit(d, tmp_path)[0]
    d.ir_limit = "clean:CON-IR-009"
    assert "not a clause" in DM._check_ir_limit(d, tmp_path)[0]


# ---------------------------------------------------------------- hardened by block

@pytest.fixture
def blocks(layout, monkeypatch):
    """Two blocks at the variants an assembly takes, and a top not yet assembled."""
    d, logs, build = layout
    root = build / "pnr" / "logs" / "asap7"
    plan = [("A", "chip_A/facing", True), ("B", "chip_B/base", True),
            ("top", "chip/assembly", False)]
    for _, where, _ in plan[:2]:
        (root / where).mkdir(parents=True)
    return d, root, build, plan


def _write(root, where, report=None, route=None):
    if report is not None:
        (root / where / "6_report.log").write_text(report)
    if route is not None:
        (root / where / "5_2_route.log").write_text(route)


def _rec(path):
    return dict(line.split("\t", 1) for line in path.read_text().splitlines()
                if line and not line.startswith("#"))


def test_blocks_within_the_limit_are_partial_and_the_top_is_recorded(blocks):
    d, root, build, plan = blocks
    _write(root, "chip_A/facing", ir_block("VDD", 0.7, 0.0300) + ir_block("VSS", 0.0, 0.01))
    _write(root, "chip_B/base", ir_block("VDD", 0.7, 0.0070) + ir_block("VSS", 0.0, 0.01))
    assert OC.ir_em_blocks(d, "base", plan) == 2
    rec = _rec(build / "ir-em" / "ir-em.txt")
    assert rec["A_VDD_worst_drop_pct"] == "4.29" and rec["B_VDD_worst_drop_pct"] == "1.00"
    assert rec["worst"] == "A VDD" and rec["static_verdict"] == "within"
    assert rec["top"].startswith("not assembled")


def test_one_block_over_the_limit_fails_even_with_another_missing(blocks):
    d, root, build, plan = blocks
    _write(root, "chip_A/facing", ir_block("VDD", 0.7, 0.0400) + ir_block("VSS", 0.0, 0.01))
    assert OC.ir_em_blocks(d, "base", plan) == 1
    rec = _rec(build / "ir-em" / "ir-em.txt")
    assert rec["over_limit"] == "A VDD 5.71 %"
    assert rec["missing"] == "B" and rec["B"].startswith("MISSING")


def test_a_missing_block_with_none_over_is_missing_not_a_pass(blocks):
    d, root, build, plan = blocks
    _write(root, "chip_A/facing", ir_block("VDD", 0.7, 0.0100) + ir_block("VSS", 0.0, 0.01))
    with pytest.raises(OC.Missing):
        OC.ir_em_blocks(d, "base", plan)
    assert not (build / "ir-em" / "ir-em.txt").exists()


def test_antenna_by_block(blocks):
    d, root, build, plan = blocks
    _write(root, "chip_A/facing", route=ant(3, 1) + ant(0, 0))
    _write(root, "chip_B/base", route=ant(0, 0))
    assert OC.antenna_blocks(d, "base", plan) == 0
    _write(root, "chip_B/base", route=ant(2, 0))
    assert OC.antenna_blocks(d, "base", plan) == 1
    assert _rec(build / "antenna" / "antenna.txt")["failing"] == "B 2 nets 0 pins"
    (root / "chip_B/base" / "5_2_route.log").unlink()
    with pytest.raises(OC.Missing):
        OC.antenna_blocks(d, "base", plan)


def test_a_flat_design_has_no_blocks(layout):
    assert OC.block_layouts(layout[0]) is None


def test_xiangshan_blocks_come_from_its_assembly():
    d = DM.load("xiangshan", hdl="")
    layouts = OC.block_layouts(d)
    assert layouts and layouts[-1][0] == "top" and not layouts[-1][2]
    assert all(required for _, _, required in layouts[:-1])
    assert all("/" in where for _, where, _ in layouts)
