"""The NDF format's clauses against `scripts/ndf.py` and every `ndf.yaml` they describe.

`docs/ndf-harness/30-interfaces/ndf-format.md` states the format every NDF tree
here is written in (the harness tree's D-0010). `scripts/ndf.py` is the
mechanism. These tests keep the two equal on what a test can read: the
vocabulary and the manifest's shape. This is VER-FMT-002.

* **the metadata vocabulary is one list.** FMT-META-001 and FMT-SPELL-001 name
  every key a clause may carry, and the values of `kind=`, `level=`, `status=`
  and `authority=`. `ndf.py`'s `META_KEYS`, `KINDS`, `LEVELS`, `STATUSES`,
  `QUESTION_STATUSES`, `AUTHORITIES`, `EDGE_KEYS` and fold tables MUST be the
  same sets. A key the linter starts accepting without a clause fails here, and
  so does a clause row the linter would refuse;
* **every `ndf.yaml` is FMT-MAN-001's shape.** No top-level key outside the
  table, every `required` one present, all three `sources:` rungs, and
  `designs/NDF.md` among the references;
* **the hand-written reader agrees with a YAML parser** on each key it reads.
  A key `read_manifest` silently drops becomes a lint rule that does not fire.

As in `test_harness_ndf_schema.py`, each table is read out of its clause at run
time and never copied here. TODO #132f wrote this.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
FORMAT = REPO_ROOT / "docs" / "ndf-harness" / "30-interfaces" / "ndf-format.md"

SPEC = importlib.util.spec_from_file_location("ndf_format", REPO_ROOT / "scripts" / "ndf.py")
assert SPEC is not None and SPEC.loader is not None
NDF = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = NDF
SPEC.loader.exec_module(NDF)

# Tracked trees only: a design that is a clone of its own repository sits in
# the user's checkout and in no worktree (`design.py`, `tracked_paths`).
MANIFESTS = [REPO_ROOT / "designs" / name / "ndf" / "ndf.yaml"
             for name in NDF.known_designs(REPO_ROOT)] + [
    REPO_ROOT / "docs" / "ndf-harness" / "ndf.yaml"]


def blocks(clause_id: str) -> list[str]:
    """The normative blocks of one clause, in order."""
    text = FORMAT.read_text()
    at = text.find(f"{{#{clause_id}}}")
    assert at >= 0, f"{clause_id} is not in {FORMAT.name}"
    end = re.search(r"\n## .*\{#", text[at + 1:])
    body = text[at:at + 1 + end.start()] if end else text[at:]
    found = re.findall(r"```text ndf:normative\n(.*?)```", body, re.S)
    assert found, f"{clause_id} has no normative block"
    return found


def rows(block: str) -> list[tuple[str, list[str]]]:
    return [(line.split()[0], line.split()[1:]) for line in block.splitlines() if line.strip()]


def meta_table() -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    for key, rest in rows(blocks("FMT-META-001")[0]):
        out.setdefault(key, []).append(rest)
    return out


# ---------------------------------------------------------------- the vocabulary

def test_every_key_a_clause_may_carry_is_a_key_the_linter_accepts():
    named = set(meta_table())
    named |= {key for key, _ in rows(blocks("FMT-SPELL-001")[1])}
    named |= {key.rstrip("=") for key, _ in rows(blocks("FMT-SPELL-001")[0])
              if key.endswith("=")}
    assert named == NDF.META_KEYS, (
        f"in the clauses only: {sorted(named - NDF.META_KEYS)}; "
        f"in ndf.py only: {sorted(NDF.META_KEYS - named)}")


def test_the_enumerated_values_are_the_linters():
    table = meta_table()
    assert set(table["kind"][0]) == NDF.KINDS
    assert set(table["level"][0]) == NDF.LEVELS
    assert set(table["authority"][0]) == NDF.AUTHORITIES
    plain, question = table["status"]
    assert set(plain) - {"superseded-by=ID"} == NDF.STATUSES
    assert set(question[:3]) == NDF.QUESTION_STATUSES


def test_the_edge_rows_are_the_linters_edges():
    edges = {key for key, rest in rows(blocks("FMT-META-001")[0]) if rest[:2] == ["ID", "list"]}
    assert edges == set(NDF.EDGE_KEYS)


def test_the_fold_table_is_the_linters():
    folds = {}
    for line in blocks("FMT-SPELL-001")[0].splitlines():
        if line.strip():
            long, short = re.split(r"\s{2,}", line.strip())[:2]
            folds[long] = short
    for long, short in NDF.DIALECT_KEYS.items():
        assert folds[f"{long}="] == f"{short}="
    for long, short in NDF.DIALECT_KINDS.items():
        assert folds[f"kind={long}"] == f"kind={short}"
    for long, short in NDF.DIALECT_STATUSES.items():
        assert folds[f"status={long}"] == f"status={short}"
    assert len(folds) == (len(NDF.DIALECT_KEYS) + len(NDF.DIALECT_KINDS)
                          + len(NDF.DIALECT_STATUSES) + 1)   # + the split superseded


# ---------------------------------------------------------------- the manifests

def man_table() -> dict[str, str]:
    return {key: rest[0] for key, rest in rows(blocks("FMT-MAN-001")[0])}


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_every_ndf_yaml_is_the_manifest_shape(path):
    table = man_table()
    data = yaml.safe_load(path.read_text())
    unknown = set(data) - set(table)
    assert not unknown, f"{path}: keys FMT-MAN-001 does not name: {sorted(unknown)}"
    missing = {k for k, need in table.items() if need == "required"} - set(data)
    assert not missing, f"{path}: required keys missing: {sorted(missing)}"
    rungs = data["sources"]
    assert set(rungs) == {"architecture-authoritative", "authoritative", "reference"}, path
    assert all(rungs[r] for r in rungs), f"{path}: a rung is empty rather than `none`"
    assert any(str(ref).endswith("designs/NDF.md") or str(ref).endswith("../NDF.md")
               for ref in rungs["reference"]), f"{path}: designs/NDF.md is not a reference"


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_the_linters_reader_agrees_with_a_yaml_parser(path):
    data = yaml.safe_load(path.read_text())
    got = NDF.read_manifest(path.read_text())
    assert got.id_prefixes == set(data["id-prefixes"])
    assert got.layers == list(data["layers"])
    assert got.edges == set(data["edges"])
    assert got.ban_words == list(data["lint"]["ban-words"])
    assert got.require_keyword_in_req == bool(data["lint"]["require-keyword-in-req"])


def test_an_unknown_manifest_key_is_caught(tmp_path):
    """The check has to be able to fail."""
    bad = tmp_path / "ndf.yaml"
    bad.write_text(MANIFESTS[0].read_text() + "colour: blue\n")
    with pytest.raises(AssertionError, match="colour"):
        test_every_ndf_yaml_is_the_manifest_shape(bad)
