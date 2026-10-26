"""`scripts/ndf2manifest.py`: the harness's NDF tree rebuilds `harness.yaml`, byte for byte.

Since `docs/ndf-harness`'s D-0006 the catalogue — which roles, stages, artifacts
and generators exist — lives in the tree as one verbatim chunk per clause, and
`harness.yaml` is what those chunks concatenate to. The properties that make
that worth anything:

* **the real tree rebuilds the real manifest.** This is the gate. It fails the
  commit that edits one side and not the other, and its message names the
  command that fixes it;
* **the split is lossless**, so a rebuild can never drop a comment;
* **IDs survive an edit.** An entry inserted in the middle takes the next number
  in its area rather than renumbering its neighbours, and an entry that left
  the manifest stays in the tree as `status=deprecated` and stops being built.

TODO #132g owns it.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("ndf2manifest", REPO_ROOT / "scripts" / "ndf2manifest.py")
assert SPEC is not None and SPEC.loader is not None
NM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = NM
SPEC.loader.exec_module(NM)


def test_the_tree_rebuilds_harness_yaml_byte_for_byte(capsys):
    assert NM.main(["--check"]) == 0, capsys.readouterr().out


def test_the_split_is_lossless_over_the_real_manifest():
    text = NM.MANIFEST.read_text()
    assert "".join(c.text for c in NM.split(text)) == text


def test_every_live_entry_of_every_section_is_its_own_clause():
    names = {(c.section, c.key) for c in NM.split(NM.MANIFEST.read_text())}
    for section in NM.SECTIONS:
        assert (section, section) in names, f"no clause for the `{section}:` section line"
    assert ("verdicts", "MISSING") in names and ("verdicts", "n/a") in names


SMALL = """\
# head
schema: 1
roles:

  alpha:
    title: a
  # between
  beta:
    title: b
"""


def test_an_inserted_entry_takes_the_next_number_and_a_removed_one_is_deprecated(tmp_path):
    NM.absorb(SMALL, tmp_path)
    before = {c.title: c.id for c in NM.read_catalogue(tmp_path)}
    assert NM.build(tmp_path) == SMALL

    edited = SMALL.replace("  alpha:\n    title: a\n",
                           "  alpha:\n    title: a\n  gamma:\n    title: g\n")
    edited = edited.replace("  # between\n  beta:\n    title: b\n", "")
    notes = NM.absorb(edited, tmp_path)
    after = {c.title: c for c in NM.read_catalogue(tmp_path)}

    assert after["Role `alpha`"].id == before["Role `alpha`"]
    assert after["Role `gamma`"].id == "MAN-ROLE-003"
    assert after["Role `beta`"].id == before["Role `beta`"] and after["Role `beta`"].deprecated
    assert any("gone" in n for n in notes)
    assert NM.build(tmp_path) == edited


def test_a_disagreement_names_the_command_that_fixes_it(tmp_path, capsys):
    NM.absorb(SMALL, tmp_path)
    manifest = tmp_path / "harness.yaml"
    manifest.write_text(SMALL + "  delta:\n    title: d\n")
    assert NM.main(["--check", "--manifest", str(manifest), "--catalogue", str(tmp_path)]) == 1
    assert "--absorb" in capsys.readouterr().out


def test_no_entry_states_a_key_twice():
    """A repeated key is silently last-wins in both readers, so one copy is text nobody reads.

    The `spec` role carried two `why:` keys until 2026-10-26, and the second one,
    which was the `spec` stage's rationale, was the one every reader saw.
    """
    import re
    twice = []
    for chunk in NM.split(NM.MANIFEST.read_text()):
        keys = re.findall(r"^    ([a-z][a-z0-9-]*):", chunk.text, re.M)
        twice += [f"{chunk.section}.{chunk.key}.{k}" for k in set(keys) if keys.count(k) > 1]
    assert not twice, f"keys stated twice: {sorted(twice)}"
