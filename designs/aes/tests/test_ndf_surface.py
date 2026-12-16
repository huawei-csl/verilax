"""The hardware's parameters against the clauses they came from — the aes surface map.

`designs/aes/hw/` was written from `designs/aes/ndf/`, so the map starts green;
what it is for is that the two sides move independently afterwards. Read by
`scripts/flow.sh`'s `params` stage for this design, and by `pytest
designs/aes/tests` like every other file here. The tests are fir's
(designs/fir/tests/test_ndf_surface.py), and so is how to read a failure:

* `test_extraction_matches_its_clause` — a clause was edited and its row's
  regex or normative-block row no longer matches. Fix the extraction in
  `data/ndf_rtl_surface.yaml`.
* `test_conformance` — the code moved away from a clause, or the clause from
  the code.
* `test_clause_inventory_is_complete` — the tree grew or lost a clause; bucket
  it in the map's `clauses:` section.
* `test_code_inventory_is_complete` — `aes_params.py` grew a constant; say
  which clause owns it.

The map holds no NDF values: every row reads its value out of the clause when
this runs.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
DESIGN = HERE.parent
SCRIPT = REPO_ROOT / "scripts" / "ndf_surface.py"

SPEC = importlib.util.spec_from_file_location("ndf_surface", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SURFACE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SURFACE          # dataclasses resolve through sys.modules
SPEC.loader.exec_module(SURFACE)

MAP_PATH = HERE / "data" / "ndf_rtl_surface.yaml"
MAP = SURFACE.load_map(MAP_PATH)

# The map compares the clauses with one parameter module. A suite judging an
# implementation that has no such file (`designs/aes/hw/regen/`, P-0026) skips
# this file with that reason rather than failing its whole session at collection.
CODE = REPO_ROOT / MAP["code"]["root"] / f"{MAP['code']['module']}.py"
if not CODE.is_file():
    pytest.skip(f"{CODE.relative_to(REPO_ROOT)} is absent: the surface map reads its "
                "constants from it", allow_module_level=True)
CLAUSES = SURFACE.load_clauses(DESIGN / "ndf")
FACTS = {row["id"]: row for row in MAP["facts"]}
ROWS = [pytest.param(row["id"], id=row["id"]) for row in MAP["facts"]]


@pytest.fixture(scope="module")
def results() -> dict:
    return {result.id: result for result in SURFACE.evaluate(MAP, CLAUSES)}


@pytest.mark.parametrize("row_id", ROWS)
def test_extraction_matches_its_clause(row_id: str) -> None:
    row = FACTS[row_id]
    clause = CLAUSES.get(row["clause"])
    assert clause is not None, f"{row_id}: {row['clause']} is not in the NDF"
    value = SURFACE.extract(clause, row["ndf"])
    assert value not in (None, ""), f"{row_id}: extracted nothing from {clause.id}"


@pytest.mark.parametrize("row_id", ROWS)
def test_conformance(row_id: str, results: dict) -> None:
    result = results[row_id]
    assert result.verdict == result.recorded, (
        f"{result.clause.id} ({result.clause.path}) says {result.row['fact']} is "
        f"{result.ndf_text()}{' ' + result.row.get('unit', '')}; "
        f"{result.code_ref} is {result.code_text()} — verdict {result.verdict}, "
        f"the map records {result.recorded}")
    assert result.verdict in (SURFACE.AGREES, SURFACE.SPEC_TBD)


def test_clause_inventory_is_complete() -> None:
    triaged, in_tree = set(MAP["clauses"]), set(CLAUSES)
    assert not in_tree - triaged, f"clauses the map has never looked at: {sorted(in_tree - triaged)}"
    assert not triaged - in_tree, f"the map triages clauses the NDF lacks: {sorted(triaged - in_tree)}"


def test_every_fact_clause_has_a_row() -> None:
    compared = set()
    for row in MAP["facts"]:
        compared.add(row["clause"])
        compared.update(row.get("corroborates", []))
    claimed = {cid for cid, b in MAP["clauses"].items()
               if (b["bucket"] if isinstance(b, dict) else b) == "fact"}
    assert claimed == compared, (
        f"bucketed fact with no row: {sorted(claimed - compared)}; "
        f"compared but not bucketed fact: {sorted(compared - claimed)}")


def test_code_inventory_is_complete() -> None:
    cov = SURFACE.coverage(MAP, CLAUSES)
    assert not SURFACE.untriaged_symbols(cov), SURFACE.untriaged_symbols(cov)
