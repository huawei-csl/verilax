"""The field tables in `docs/ndf-harness/30-interfaces/` against the manifests they describe.

The harness's own NDF tree states the SHAPE of `harness.yaml`'s entries and of a
`design.yaml` as normative field tables, one per entry kind, and leaves the
entries themselves in the manifests (the tree's D-0004). Those tables are only
worth something while they are the shape: a key the manifest starts using that
no clause names is a field nobody specified, and a `required` row some entry
omits is a clause the manifest already contradicts. This is VER-SCHEMA-001.

The table is read out of the clause at run time and never copied here, the rule
`scripts/ndf_surface.py` keeps for the design trees: the first token of each
row is the field and the second is `required` or `optional`.

TODO #132 owns the tree.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TREE = REPO_ROOT / "docs" / "ndf-harness"

SPEC = importlib.util.spec_from_file_location("harness_schema", REPO_ROOT / "scripts" / "harness.py")
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM
SPEC.loader.exec_module(HM)

DM = HM.DM

# clause -> the `harness.yaml` section whose entries it describes
CLOSED_TABLES = {
    "HAR-ROLE-001": "roles",
    "HAR-GEN-001": "generators",
    "STG-STAGE-001": "stages",
    "STG-ART-001": "artifacts",
}
ROW = re.compile(r"^(?P<field>[a-z][a-z0-9-]*)\s+(?P<need>required|optional)\b", re.M)


def field_table(clause_id: str) -> dict[str, str]:
    """field -> required|optional, from the first normative block after the anchor."""
    text = "\n".join(p.read_text() for p in sorted((TREE / "30-interfaces").glob("*.md")))
    at = text.find(f"{{#{clause_id}}}")
    assert at >= 0, f"{clause_id} is not in {TREE / '30-interfaces'}"
    block = re.search(r"```text ndf:normative\n(.*?)```", text[at:], re.S)
    assert block, f"{clause_id} has no normative field table"
    rows = {m["field"]: m["need"] for m in ROW.finditer(block[1])}
    assert rows, f"{clause_id}'s table has no `<field> required|optional` rows"
    return rows


@pytest.mark.parametrize("clause_id,section", sorted(CLOSED_TABLES.items()))
def test_every_key_the_manifest_uses_is_a_field_its_clause_names(clause_id, section):
    table = field_table(clause_id)
    entries = HM.load()[section]
    unnamed = sorted({f"{key} (on {name})" for name, entry in entries.items()
                      for key in entry if key not in table})
    assert not unnamed, f"{section}: keys {clause_id} does not name: {unnamed}"


@pytest.mark.parametrize("clause_id,section", sorted(CLOSED_TABLES.items()))
def test_every_required_field_is_on_every_entry(clause_id, section):
    required = [f for f, need in field_table(clause_id).items() if need == "required"]
    entries = HM.load()[section]
    lacking = sorted(f"{name} lacks {f}" for name, entry in entries.items()
                     for f in required if f not in entry)
    assert not lacking, f"{section} against {clause_id}: {lacking}"


@pytest.mark.parametrize("name", DM.known_designs())
def test_every_design_carries_the_fields_des_man_001_requires(name):
    required = [f for f, need in field_table("DES-MAN-001").items() if need == "required"]
    text = (REPO_ROOT / "designs" / name / "design.yaml").read_text()
    present = set(re.findall(r"^([a-z][a-z0-9-]*):", text, re.M))
    assert not [f for f in required if f not in present], \
        f"designs/{name}/design.yaml lacks {[f for f in required if f not in present]}"


def test_a_key_no_clause_names_is_caught(monkeypatch):
    """The check has to be able to fail: a stage carrying an undeclared key."""
    real = HM.load()
    stages = dict(real["stages"])
    first = next(iter(stages))
    stages[first] = {**stages[first], "colour": "blue"}
    monkeypatch.setattr(HM, "load", lambda: {**real, "stages": stages})
    with pytest.raises(AssertionError, match="colour"):
        test_every_key_the_manifest_uses_is_a_field_its_clause_names("STG-STAGE-001", "stages")
