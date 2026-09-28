"""This tree's clauses against the Chisel they were read out of.

`designs/xiangshan/ndf/` projects XiangShan Kunminghu at `MinimalConfig`
(CHR-SCOPE-003). Since D-0006 that Chisel is vendored, at its pin, under
`designs/xiangshan/hw/xiangshan/`. This file is the gate between the two: every
parameter a clause states is re-read out of the source on every run and compared
against the clause that states it (VER-PARAM-001).

**Neither side is written down twice, and that is the whole design.**
`designs/xiangshan/hw/xs_params.py` parses the Chisel at import rather than
tabulating it; the map holds extractions rather than values. A map of
transcribed numbers would agree forever — including after a pin move that
changed the design — which is the failure this arrangement exists to prevent.

**It is a check on configuration, not on elaboration.** A green row says a
clause states what the pinned Chisel *configures*. It says nothing about what
elaborating that Chisel *builds*: nothing here elaborates it (Q-003), and the
one place the two could differ is marked `level=tbd` rather than guessed
(MEM-DC-002, Q-001).

Unlike the map this replaced, this one starts green and is meant to stay green.
There are no recorded divergences and `test_no_row_is_a_recorded_divergence`
refuses to let one be added quietly: a clause that disagrees with its source is a
defect in one of them, not a finding to file.

Read by `scripts/flow.sh`'s `params` stage for this design, and by
`pytest designs/xiangshan/tests` like every other file here.

How to read a failure:

* **the whole module skips** — the submodule is not initialised. `git submodule
  update --init designs/xiangshan/hw/xiangshan` and, for the L2 and cde
  parameters, its own `rocket-chip` and `XSCache`.
* **`ChiselDrift` at import** — the tree is there and an anchor the reader parses
  by has moved. That is what a pin move looks like from here, and the message
  names the file and the key.
* **`test_extraction_matches_its_clause`** — a clause was edited and its row's
  regex or normative-block row no longer matches. Nothing is asserted about the
  source until this passes: an extraction that silently returned nothing would
  turn every comparison green.
* **`test_conformance`** — a clause and the pinned Chisel disagree. Read the
  source first: this tree is a projection, so the clause is what moves, and the
  change log gets an entry naming the pin.
* **`test_clause_inventory_is_complete`** / **`test_code_inventory_is_complete`**
  — the tree grew or lost a clause, or the reader grew or lost a constant.
  Bucket it.
"""
from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
DESIGN = HERE.parent
SCRIPT = REPO_ROOT / "scripts" / "ndf_surface.py"
READER = DESIGN / "hw" / "xs_params.py"
SUBMODULE = DESIGN / "hw" / "xiangshan"

SPEC = importlib.util.spec_from_file_location("ndf_surface", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SURFACE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SURFACE          # dataclasses resolve through sys.modules
SPEC.loader.exec_module(SURFACE)

MAP_PATH = HERE / "data" / "ndf_rtl_surface.yaml"
NDF_ROOT = DESIGN / "ndf"

MAP = SURFACE.load_map(MAP_PATH)
CLAUSES = SURFACE.load_clauses(NDF_ROOT)
FACTS = {row["id"]: row for row in MAP["facts"]}
CODE_ROOT, DEFAULT_MODULE = SURFACE.code_config(MAP)

# The gate reads a vendored submodule, so a clone that has not fetched it has
# nothing to compare — skip with the command, rather than fail as though the
# design had no parameters.
pytestmark = pytest.mark.skipif(
    not (SUBMODULE / "src" / "main" / "scala" / "top" / "Configs.scala").is_file(),
    reason=(f"{SUBMODULE.relative_to(REPO_ROOT)} is not initialised — "
            f"git submodule update --init {SUBMODULE.relative_to(REPO_ROOT)}"),
)

ALL_ROWS = [pytest.param(row["id"], id=row["id"]) for row in MAP["facts"]]


@pytest.fixture(scope="module")
def results() -> dict:
    return {result.id: result for result in SURFACE.evaluate(MAP, CLAUSES)}


# ---------------------------------------------------------------- the surface

@pytest.mark.parametrize("row_id", ALL_ROWS)
def test_extraction_matches_its_clause(row_id: str) -> None:
    row = FACTS[row_id]
    clause = CLAUSES.get(row["clause"])
    assert clause is not None, f"{row_id}: {row['clause']} is not in the NDF"
    value = SURFACE.extract(clause, row["ndf"])
    assert value not in (None, ""), f"{row_id}: extracted nothing from {clause.id}"


@pytest.mark.parametrize("row_id", ALL_ROWS)
def test_conformance(row_id: str, results: dict) -> None:
    result = results[row_id]
    assert result.verdict == SURFACE.AGREES, (
        f"{result.clause.id} ({result.clause.path}) says {result.row['fact']} is "
        f"{result.ndf_text()}{' ' + result.row.get('unit', '')}; the Chisel at "
        f"the pin has {result.code_ref} = {result.code_text()}. This tree is a "
        f"projection, so the clause is what moves — and the change log gets an "
        f"entry naming the pin (CHR-SCOPE-002)."
    )


def test_no_row_is_a_recorded_divergence() -> None:
    """This map has no expected failures, and should not grow one quietly.

    The map it replaced recorded fourteen `diverges` rows, because its code side
    was a second, independent description of the architecture and the distance
    between the two was the finding. This one's code side is the source the
    clauses were read out of, so a disagreement is not a finding — it is a defect
    in the clause or a pin move nobody wrote down.

    Without this, a failing row could be made green by editing its `verdict:` to
    `diverges`, which would silence it forever.
    """
    recorded = {row["id"]: row["verdict"] for row in MAP["facts"]
                if row["verdict"] != SURFACE.AGREES}
    assert not recorded, (
        f"rows recorded as anything but `agrees`: {recorded}. A clause that "
        f"disagrees with the Chisel it projects is fixed, not recorded — see "
        f"the module docstring."
    )


def test_the_reader_transcribes_no_parameter_value() -> None:
    """`xs_params.py` must PARSE every compared constant, never assign a literal.

    This is the rule that makes the gate mean anything, and it is the one a
    tired edit would break: replacing a fiddly `_span(...)` lookup with the
    number it returned would turn that row into a comparison between the clause
    and a copy of itself, which agrees forever.

    Checked structurally rather than by eye — every module-level assignment whose
    target this map compares must have a call on its right-hand side, not a
    constant.
    """
    compared = {name for row in MAP["facts"]
                for name in SURFACE.symbols_of(row, DEFAULT_MODULE, DEFAULT_MODULE)}
    tree = ast.parse(READER.read_text(encoding="utf-8"))
    literals = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        targets = {t.id for t in node.targets if isinstance(t, ast.Name)}
        if not targets & compared:
            continue
        if isinstance(node.value, ast.Constant):
            literals.append(sorted(targets & compared)[0])
    assert not literals, (
        f"{READER.name} assigns a literal to {literals}, which this map "
        f"compares against a clause. The reader parses the Chisel; a constant "
        f"here makes that row compare the clause against a transcription of "
        f"itself."
    )


def test_the_reader_names_the_pin_the_tree_pins() -> None:
    """One pin, stated in CFG-PIN-001 and used by the reader — not two.

    The reader records the revision it believes it is reading so that its own
    error messages can name it. If that string and the clause's ever drift, the
    gate is reading one revision and the tree is citing another, and every green
    row means nothing.
    """
    import xs_params  # noqa: PLC0415 - imported here so the skip above applies

    clause = CLAUSES["CFG-PIN-001"]
    stated = SURFACE.extract(clause, {"regex": r"commit ([0-9a-f]{40})"})
    assert xs_params.PIN == stated, (
        f"CFG-PIN-001 pins {stated} and {READER.name} reads at "
        f"{xs_params.PIN}"
    )


# -------------------------------------------------------------- the inventory

def test_clause_inventory_is_complete() -> None:
    triaged = set(MAP["clauses"])
    in_tree = set(CLAUSES)
    assert not in_tree - triaged, (
        "the NDF has clauses this map has never looked at: "
        f"{sorted(in_tree - triaged)}"
    )
    assert not triaged - in_tree, (
        f"the map triages clauses the NDF no longer has: {sorted(triaged - in_tree)}"
    )


def test_every_fact_clause_has_a_row() -> None:
    compared = set()
    for row in MAP["facts"]:
        compared.add(row["clause"])
        compared.update(row.get("corroborates", []))
    claimed = {
        cid
        for cid, bucket in MAP["clauses"].items()
        if (bucket["bucket"] if isinstance(bucket, dict) else bucket) == "fact"
    }
    assert claimed == compared, (
        "bucketed `fact` but compared by no row: "
        f"{sorted(claimed - compared)}; compared but not bucketed `fact`: "
        f"{sorted(compared - claimed)}"
    )


def test_subsumed_clauses_name_a_row() -> None:
    for cid, bucket in MAP["clauses"].items():
        if isinstance(bucket, dict) and bucket["bucket"] == "subsumed":
            assert bucket["by"] in FACTS, f"{cid} is subsumed by no such row"


def test_code_inventory_is_complete() -> None:
    for module, triaged in MAP["code_symbols"].items():
        declared = set(SURFACE.module_constants(module, CODE_ROOT))
        assert not declared - set(triaged), (
            f"{module} declares constants no clause has been checked for: "
            f"{sorted(declared - set(triaged))}"
        )
        assert not set(triaged) - declared, (
            f"{module} no longer declares: {sorted(set(triaged) - declared)}"
        )


def test_compared_symbols_are_bucketed_as_facts() -> None:
    for module, triaged in MAP["code_symbols"].items():
        compared = {
            name
            for row in MAP["facts"]
            for name in SURFACE.symbols_of(row, module, DEFAULT_MODULE)
        }
        marked = {name for name, bucket in triaged.items() if bucket == "fact"}
        assert compared == marked, (
            f"{module}: compared by a row but not marked fact: "
            f"{sorted(compared - marked)}; marked fact but compared by no row: "
            f"{sorted(marked - compared)}"
        )
