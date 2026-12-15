"""`scripts/ndf.py` against fixtures, and against the tree it has to read.

The linter is only as good as its parser, and its parser encodes four decisions
that are easy to get wrong and easy to regress. Each has a fixture here, and each
was made because the real tree forced it:

* a clause body runs past an *unanchored* subsection — `open/Q-040.md` puts its
  `[[refs]]` under `### Affected clauses`, and stopping at that heading orphans
  them from the question that wrote them;
* a `[[ref]]` inside an **inline code span** is notation, not an edge —
  `ndf/README.md` documents the syntax that way — while one inside a **fenced
  block** is a real edge, which `20-behavior/gmov.md` relies on for five of them;
* `handle` and `support` are banned "without an object", which needs both an
  object test and a verb-position test: `VID-MPMC-001` says "MUST support:" and
  then lists four objects, and `VID-000` ends a sentence with the *noun*
  "…synchronization handle.";
* a MUST inside a ```` ```text ndf:normative ```` block counts for keyword
  discipline, because those blocks are the normative text.

The whole-tree tests assert *shape*, not counts, and they assert it of EVERY
tree the checkout carries rather than of one: no ID anchored twice, no
retirement trail hidden in an HTML comment, every dangling ref classified, and
no tree saying anything the linter calls wrong. How many clauses a tree owes is
its budget's business, not this file's.

Ported from the tree the flow was built in, where it sat under one design's
`tests/unit/` although `ndf.py` is this repository's. Seven of these were
assertions about that one tree's contents — its clause count, its twenty-one
retired CUBE IDs, the three gaps its `VER-COV-001` names, the highest `Q-`
number it had reached. Those were the design's tests wearing the linter's name,
and each is now the general claim it was standing in for, made of every design.

TODO #8 owns the linter. Wiring it into `scripts/flow.sh` and `pre-commit` is #33.
"""
from __future__ import annotations

import functools
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "ndf.py"

SPEC = importlib.util.spec_from_file_location("ndf_lint", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
NDF = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = NDF              # dataclasses resolve through sys.modules
SPEC.loader.exec_module(NDF)


def parse(text: str, path: str = "20-behavior/fixture.md"):
    return NDF._parse_file(path, text)


def tree_of(text: str, **manifest_kwargs) -> "NDF.Tree":
    """A one-file tree, so a rule can be exercised without touching the repository."""
    clauses, refs, tombstones = parse(text)
    manifest = NDF.Manifest(
        id_prefixes=manifest_kwargs.pop("id_prefixes", {"CUBE", "MEM", "Q", "D", "VID"}),
        layers=["L0", "L1", "L2", "L3"],
        edges={"refines", "depends-on", "conflicts-with", "verifies",
               "derived-from", "affects", "blocks"},
        ban_words=manifest_kwargs.pop("ban_words", ["appropriately", "etc.", "handle",
                                                    "support"]),
    )
    return NDF.Tree(clauses=clauses, refs=refs, files=["20-behavior/fixture.md"],
                    manifest=manifest, root=None,
                    tombstones={t.id: t for t in tombstones})


# ------------------------------------------------------------------ the parser

def test_body_runs_past_an_unanchored_subsection():
    """`open/Q-040.md`'s shape: refs under `### Affected clauses` belong to the question."""
    clauses, refs, _ = parse(
        "## A question {#Q-100}\n"
        "<!-- ndf: kind=question status=open author=someone -->\n\n"
        "Body.\n\n"
        "### Affected clauses\n\n"
        "[[CUBE-GONE-001]]\n\n"
        "## Next clause {#Q-101}\n"
        "<!-- ndf: kind=question status=open author=someone -->\n\nOther.\n"
    )
    assert [c.id for c in clauses] == ["Q-100", "Q-101"]
    assert "Affected clauses" in clauses[0].body
    assert [(r.target, r.source) for r in refs] == [("CUBE-GONE-001", "Q-100")]


def test_an_anchored_subsection_starts_its_own_clause():
    clauses, _, _ = parse(
        "## Parent {#CUBE-P-001}\n<!-- ndf: kind=req -->\n\nParent body.\n\n"
        "### Child {#CUBE-C-001}\n<!-- ndf: kind=req -->\n\nChild body.\n"
    )
    assert [c.id for c in clauses] == ["CUBE-P-001", "CUBE-C-001"]
    assert "Child body" not in clauses[0].body


def test_a_comment_line_inside_a_fenced_block_is_not_a_heading():
    """`docs/ndf-harness`'s catalogue quotes YAML, whose `# ...` comments are not headings."""
    clauses, _, _ = parse(
        "## An entry {#CUBE-E-001}\n<!-- ndf: kind=arch -->\n\n"
        "```text ndf:normative\n# a YAML comment\nkey: value\n```\n\n"
        "## Next {#CUBE-E-002}\n<!-- ndf: kind=arch -->\n\nNext body.\n"
    )
    assert [c.id for c in clauses] == ["CUBE-E-001", "CUBE-E-002"]
    assert clauses[0].blocks == ["# a YAML comment\nkey: value\n"]


def test_inline_code_refs_are_notation_and_fenced_refs_are_edges():
    _, refs, _ = parse(
        "## Conventions {#CUBE-X-001}\n<!-- ndf: kind=info -->\n\n"
        "Cross-reference with `[[ID]]` (optionally `[[ID | display text]]`).\n\n"
        "```text\n  writeback ---> ([[CUBE-Y-001]])\n```\n"
    )
    assert [r.target for r in refs] == ["CUBE-Y-001"]


def test_html_comment_tombstones_are_read_with_their_successor():
    _, _, tombstones = parse(
        "## Deprecated v4 clauses {#CUBE-DEPRECATED}\n<!-- ndf: kind=info -->\n\n"
        "<!-- CUBE-ISQ-001: ISQ 32-entry → superseded by CUBE-IQ-001. Q-045 -->\n"
        "<!-- CUBE-L0MX-001: L0A_MX/L0B_MX → deprecated, no v5 equivalent. Q-050 -->\n"
    )
    found = {t.id: t for t in tombstones}
    assert found["CUBE-ISQ-001"].successor == "CUBE-IQ-001"
    assert found["CUBE-L0MX-001"].successor == ""       # deprecated, nothing replaced it
    assert "ISQ 32-entry" in found["CUBE-ISQ-001"].note


def test_metadata_comments_are_not_mistaken_for_tombstones():
    """`<!-- ndf: … -->` is metadata; only `<!-- ID: … -->` is a retirement."""
    _, _, tombstones = parse(
        "## A clause {#CUBE-Z-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nBody.\n"
    )
    assert tombstones == []


# ------------------------------------------------------------------ the manifest

def test_manifest_reads_the_six_keys_it_needs():
    manifest = NDF.read_manifest(
        "project: p\n"
        "id-prefixes:\n  - CHR      # charter / intent\n  - CUBE     # CUBE MAC\n"
        "layers:\n  L0: intent\n  L1: contract\n"
        "edges:\n  - refines\n  - verifies\n"
        "groups:\n"
        "  smw:\n    desc: multi-warp\n    prefixes: [WARP, PRED]\n    since: 0.2\n"
        "lint:\n  ban-words: [appropriately, etc., handle]   # in must-level clauses\n"
        "  require-keyword-in-req: true\n"
    )
    assert manifest.id_prefixes == {"CHR", "CUBE"}          # trailing comments stripped
    assert manifest.layers == ["L0", "L1"]
    assert manifest.edges == {"refines", "verifies"}
    assert manifest.ban_words == ["appropriately", "etc.", "handle"]
    assert manifest.require_keyword_in_req is True
    assert manifest.group_of_prefix == {"WARP": "smw", "PRED": "smw"}


# ------------------------------------------------------------------ the rules

def test_ban_words_needs_both_an_object_and_a_verb_position():
    tree = tree_of(
        "## MPMC support {#VID-A-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "Each vid MUST support:\n\n- Up to 3 producer slots.\n\n"
        "## Handle the noun {#VID-B-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "The vid is a synchronization handle. Producers MUST write it.\n\n"
        "## The real offender {#VID-C-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "The unit MUST handle. And MUST support.\n"
    )
    flagged = {f.clause for f in NDF.rule_ban_words(tree)}
    assert flagged == {"VID-C-001"}


def test_ban_words_only_reads_must_level_clauses():
    body = ("## Loose {{#CUBE-A-001}}\n"
            "<!-- ndf: kind=req level={level} layer=L1 -->\n\n"
            "Widths are chosen appropriately.\n")
    assert NDF.rule_ban_words(tree_of(body.format(level="must")))
    assert not NDF.rule_ban_words(tree_of(body.format(level="may")))


def test_keyword_discipline_counts_normative_blocks_and_flags_info_clauses():
    tree = tree_of(
        "## Only normative in the block {#CUBE-A-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "For m16, one CELL = 16 rows:\n\n"
        "```text ndf:normative\nEach bank MUST have RQ_CUBE(4).\n```\n\n"
        "## Silent requirement {#CUBE-B-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "The layout is 16 rows by 8 B.\n\n"
        "## A note that legislates {#CUBE-C-001}\n"
        "<!-- ndf: kind=info level=may layer=L1 -->\n\n"
        "The unit MUST do this.\n"
    )
    flagged = {f.clause for f in NDF.rule_keyword_discipline(tree)}
    assert flagged == {"CUBE-B-001", "CUBE-C-001"}


def test_empty_clause_body_is_a_schema_error():
    tree = tree_of(
        "## No accumulate bit {#CUBE-ACC-001}\n"
        "<!-- ndf: kind=req level=may layer=L1 status=stable -->\n\n"
        "## Next {#CUBE-NEXT-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 status=stable -->\n\nMUST do a thing.\n"
    )
    findings = NDF.rule_metadata_schema(tree)
    assert [(f.clause, "empty body" in f.message) for f in findings] \
        == [("CUBE-ACC-001", True)]


def test_status_enum_is_per_kind_and_superseded_by_must_resolve():
    tree = tree_of(
        "## A question {#Q-100}\n"
        "<!-- ndf: kind=question status=stable author=someone -->\n\nBody.\n\n"
        "## A clause {#CUBE-A-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 status=open -->\n\nMUST do it.\n\n"
        "## Retired {#CUBE-B-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 status=superseded-by=CUBE-NOPE-001 -->\n\n"
        "MUST have done it.\n"
    )
    messages = {f.clause: f.message for f in NDF.rule_metadata_schema(tree)}
    assert "status=stable is not legal for kind=question" in messages["Q-100"]
    assert "status=open is not legal for kind=req" in messages["CUBE-A-001"]
    assert "does not exist" in messages["CUBE-B-001"]


def test_authority_names_a_rung_and_reference_binds_nothing():
    tree = tree_of(
        "## Encoded {#CUBE-E-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 authority=architecture "
        "origin=isa#enc origin-status=verbatim -->\n\nMUST a.\n\n"
        "## Chosen {#CUBE-C-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 authority=architecture "
        "origin=isa#enc origin-status=interpretation -->\n\nMUST b.\n\n"
        "## Measured {#CUBE-M-001}\n"
        "<!-- ndf: kind=constraint level=must layer=L1 authority=reference -->\n\n"
        "MUST c.\n\n"
        "## Reported {#CUBE-R-001}\n"
        "<!-- ndf: kind=info level=may layer=L1 authority=reference -->\n\n"
        "A number.\n\n"
        "## Nowhere {#CUBE-N-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 authority=upstream -->\n\nMUST d.\n"
    )
    messages = {f.clause: f.message for f in NDF.rule_metadata_schema(tree)}
    assert "CUBE-E-001" not in messages          # the key is known, the value legal
    assert "CUBE-R-001" not in messages          # info may restate reference
    assert "not the architecture's" in messages["CUBE-C-001"]
    assert "reference owns no fact" in messages["CUBE-M-001"]
    assert "is not one of" in messages["CUBE-N-001"]


def test_gate_is_a_rung_of_the_ladder_and_only_on_a_verif_clause():
    """FMT-META-001's `gate=`: valued from HAR-FREE-002, read out of the clause."""
    rungs = [rung for rung, _, _ in NDF.ladder()]
    assert "simulation" in rungs and rungs[-1] == "none", rungs
    tree = tree_of(
        "## Run {#CUBE-V-001}\n"
        "<!-- ndf: kind=verif level=must layer=L3 gate=simulation verifies=CUBE-R-001 -->\n\n"
        "A test MUST run.\n\n"
        "## Wished {#CUBE-V-002}\n"
        "<!-- ndf: kind=verif level=must layer=L3 gate=proved verifies=CUBE-R-001 -->\n\n"
        "A test MUST prove.\n\n"
        "## Contract {#CUBE-R-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 gate=unit -->\n\nMUST a.\n"
    )
    messages = {f.clause: f.message for f in NDF.rule_metadata_schema(tree)}
    assert "CUBE-V-001" not in messages
    assert "is not a rung of HAR-FREE-002" in messages["CUBE-V-002"]
    assert "only a verif clause" in messages["CUBE-R-001"]


def test_gate_with_no_ladder_is_unchecked_not_wrong(monkeypatch):
    monkeypatch.setitem(NDF._LADDERS, (str(NDF.REPO_ROOT), ""), [])
    tree = tree_of(
        "## Run {#CUBE-V-001}\n"
        "<!-- ndf: kind=verif level=must layer=L3 gate=anything verifies=CUBE-V-001 -->\n\n"
        "A test MUST run.\n")
    [finding] = [f for f in NDF.rule_metadata_schema(tree) if f.clause == "CUBE-V-001"]
    assert finding.severity == NDF.WARNING and "unchecked" in finding.message


def test_coverage_splits_by_rung_strongest_verifier_wins(capsys):
    """Every rung printed, an empty one as 0; a contract counts once, on its strongest."""
    tree = tree_of(
        "## A {#CUBE-R-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n\n"
        "## B {#CUBE-R-002}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST b.\n\n"
        "## Sim {#CUBE-V-001}\n"
        "<!-- ndf: kind=verif level=must layer=L3 gate=simulation verifies=CUBE-R-001 -->\n\n"
        "A test MUST run.\n\n"
        "## Unit {#CUBE-V-002}\n"
        "<!-- ndf: kind=verif level=must layer=L3 gate=unit verifies=CUBE-R-001,CUBE-R-002 -->\n\n"
        "A test MUST run.\n\n"
        "## Bare {#CUBE-V-003}\n"
        "<!-- ndf: kind=verif level=must layer=L3 verifies=CUBE-R-002 -->\n\nA test MUST run.\n")
    args = NDF.build_parser().parse_args(["--format", "json", "coverage"])
    assert NDF.cmd_coverage(tree, args) == 0
    import json
    gates = json.loads(capsys.readouterr().out)["gates"]
    assert list(gates["verif_clauses"])[:-1] == gates["ladder"]
    assert gates["verif_clauses"]["simulation"] == 1
    assert gates["verif_clauses"]["unit"] == 1
    assert gates["verif_clauses"]["none-declared"] == 1
    assert gates["verified_l1_musts"]["simulation"] == 1     # R-001: sim beats unit
    assert gates["verified_l1_musts"]["unit"] == 1           # R-002: the bare one is ignored
    assert gates["verified_l1_musts"]["ungated"] == 0
    assert gates["verified_l1_musts"]["proof"] == 0


def test_fir_coverage_prints_a_per_rung_split(capsys):
    """N1's falsifier: `ndf.py coverage --design fir` with no per-rung split."""
    tree = tree_for("fir")
    assert NDF.cmd_coverage(tree, NDF.build_parser().parse_args(["coverage"])) == 0
    out = capsys.readouterr().out
    for rung, _, _ in NDF.ladder():
        assert re.search(rf"^\s+gate={rung}\s+\d+$", out, re.M), rung
    assert re.search(r"no gate= \(or one off the ladder\)\s+0$", out, re.M), out


def test_duplicate_id_points_at_the_first_definition():
    tree = tree_of(
        "## First {#CUBE-ACC-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n\n"
        "## Second {#CUBE-ACC-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST b.\n"
    )
    findings = NDF.rule_duplicate_id(tree)
    assert len(findings) == 1
    assert "already defined at" in findings[0].message


def test_layer_refines_exempts_arch_def_and_info_but_not_req():
    tree = tree_of(
        "## Top {#CUBE-T-001}\n<!-- ndf: kind=arch level=must layer=L1 -->\n\nMUST a.\n\n"
        "## Term {#CUBE-D-001}\n<!-- ndf: kind=def level=must layer=L1 -->\n\nMUST b.\n\n"
        "## Note {#CUBE-N-001}\n<!-- ndf: kind=info level=may layer=L1 -->\n\nA note.\n\n"
        "## Contract {#CUBE-R-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST c.\n\n"
        "## Mechanism {#CUBE-M-001}\n<!-- ndf: kind=req level=must layer=L2 -->\n\nMUST d.\n"
    )
    flagged = {f.clause for f in NDF.rule_layer_refines(tree)}
    assert flagged == {"CUBE-R-001", "CUBE-M-001"}


def test_dangling_refs_classify_retired_reserved_and_typo():
    tree = tree_of(
        "## Live {#CUBE-IQ-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n\n"
        "## Deprecated v4 clauses {#CUBE-DEPRECATED}\n<!-- ndf: kind=info level=may layer=L0 -->\n\n"
        "<!-- CUBE-ROBWORK-001: ROBWork → superseded by CUBE-DSAQ-001. Q-044 -->\n\n"
        "## A question {#Q-100}\n<!-- ndf: kind=question status=open author=someone -->\n\n"
        "Refers to [[CUBE-ROBWORK-001]] and [[CUBE-CELLREG-001]].\n\n"
        "## A contract {#CUBE-R-001}\n<!-- ndf: kind=req level=must layer=L1 refines=CUBE-IQ-001 -->\n\n"
        "MUST talk to [[CUBE-IQ-002]] and [[WAT-NOPE-001]].\n"
    )
    verdicts = {cid: info["verdict"]
                for cid, info in NDF.classify_dangling(tree, use_history=False).items()}
    assert verdicts == {
        "CUBE-ROBWORK-001": "retired",     # the HTML comment says so
        "CUBE-CELLREG-001": "reserved",     # only a question names it
        "CUBE-IQ-002": "typo",              # one edit from the live CUBE-IQ-001
        "WAT-NOPE-001": "malformed",        # WAT is not a registered prefix
    }


def test_an_anchor_in_an_untracked_file_is_not_a_retirement(tmp_path):
    """rv32i's `spec` stage, 2026-09-07: four errors, none of them about the NDF.

    `50-verification/model.md` was written and not added, so `load()` — tracked
    files only, on purpose — could not see the four anchors it defines, while the
    tracked `acceptance.md` referenced all four. The verdict was `retired`, "an
    anchor with this ID exists in git history and no longer does", and `git add`
    with no edit to any file took the stage green. The verdict has to name the
    file, so this needs a real repository rather than `tree_of`: what is under
    test is precisely what git can and cannot see.
    """
    ndf = tmp_path / "designs" / "toy" / "ndf" / "50-verification"
    ndf.mkdir(parents=True)
    (ndf.parent / "ndf.yaml").write_text("id-prefixes:\n  - CUBE\n  - Q\n")
    (ndf / "acceptance.md").write_text(
        "## Acceptance {#CUBE-ACC-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "MUST compare against [[CUBE-MODEL-001]].\n")
    (ndf / "model.md").write_text(
        "## The golden model {#CUBE-MODEL-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "MUST be executable.\n")

    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True,
                       capture_output=True)

    git("init", "-q")
    git("add", "designs/toy/ndf/ndf.yaml", "designs/toy/ndf/50-verification/acceptance.md")

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        stranded = NDF.classify_dangling(NDF.load(root=tmp_path), use_history=False)
        assert list(stranded) == ["CUBE-MODEL-001"]
        info = stranded["CUBE-MODEL-001"]
        assert info["verdict"] == "untracked"
        # The fix, named: the file, the line, and the command.
        assert "50-verification/model.md:1" in info["detail"]
        assert "git add designs/toy/ndf/50-verification/model.md" in info["detail"]
        assert "no stub" in NDF.propose_stubs(NDF.load(root=tmp_path), use_history=False)

        # And once it is tracked, the ref resolves — no edit to any file.
        git("add", "designs/toy/ndf/50-verification/model.md")
        assert NDF.classify_dangling(NDF.load(root=tmp_path), use_history=False) == {}
    finally:
        NDF.NDF_REL = previous


def test_untracked_outranks_the_verdicts_that_are_inferences(tmp_path):
    """An unregistered prefix, a near match and a tombstone all lose to the file.

    Precedence exists because the other classes are guesses about an absent
    anchor and this one is a present one. A target that is *both* one edit from a
    live ID and defined in an unadded file is not a typo, and saying so sends the
    reader to correct a reference that is already right.
    """
    ndf = tmp_path / "designs" / "toy" / "ndf"
    ndf.mkdir(parents=True)
    (ndf / "ndf.yaml").write_text("id-prefixes:\n  - CUBE\n")
    (ndf / "live.md").write_text(
        "## Live {#CUBE-IQ-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "MUST a, unlike [[CUBE-IQ-002]] and [[WAT-NOPE-001]].\n")
    (ndf / "new.md").write_text(
        "## Nearly {#CUBE-IQ-002}\n<!-- ndf: kind=req level=must layer=L1 -->\n\n"
        "MUST b.\n\n"
        "## Unregistered prefix {#WAT-NOPE-001}\n"
        "<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST c.\n")

    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "designs/toy/ndf/ndf.yaml",
                    "designs/toy/ndf/live.md"], check=True, capture_output=True)

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        verdicts = {cid: info["verdict"] for cid, info
                    in NDF.classify_dangling(NDF.load(root=tmp_path),
                                             use_history=False).items()}
        assert verdicts == {"CUBE-IQ-002": "untracked", "WAT-NOPE-001": "untracked"}
    finally:
        NDF.NDF_REL = previous


def test_proposed_tombstone_carries_the_successor_from_the_comment():
    tree = tree_of(
        "## Deprecated {#CUBE-DEPRECATED}\n<!-- ndf: kind=info level=may layer=L0 -->\n\n"
        "<!-- CUBE-ISQ-001: ISQ 32-entry → superseded by CUBE-IQ-001. Q-045 -->\n\n"
        "## Live {#CUBE-IQ-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n\n"
        "## A question {#Q-100}\n<!-- ndf: kind=question status=open author=someone -->\n\n"
        "See [[CUBE-ISQ-001]].\n"
    )
    stub = NDF.propose_stubs(tree, use_history=False)
    assert "{#CUBE-ISQ-001}" in stub
    assert "status=superseded-by=CUBE-IQ-001" in stub
    assert "## ISQ 32-entry (retired)" in stub


def test_comment_tombstone_is_silent_once_the_clause_exists():
    text = ("## Deprecated {#CUBE-DEPRECATED}\n<!-- ndf: kind=info level=may layer=L0 -->\n\n"
            "<!-- CUBE-ISQ-001: ISQ 32-entry → superseded by CUBE-IQ-001. Q-045 -->\n")
    assert len(NDF.rule_comment_tombstone(tree_of(text))) == 1
    landed = text + ("\n## ISQ (retired) {#CUBE-ISQ-001}\n"
                     "<!-- ndf: kind=req level=tbd layer=L1 status=deprecated -->\n\n"
                     "Tombstone.\n")
    assert NDF.rule_comment_tombstone(tree_of(landed)) == []


def test_author_required_covers_decisions_and_questions_only():
    tree = tree_of(
        "## A decision {#D-0100}\n<!-- ndf: kind=decision status=stable -->\n\nBecause.\n\n"
        "## A question {#Q-100}\n<!-- ndf: kind=question status=open author=someone -->\n\nWhy?\n\n"
        "## A contract {#CUBE-R-001}\n<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n"
    )
    assert {f.clause for f in NDF.rule_author_required(tree)} == {"D-0100"}


def test_glossary_drift_ignores_id_fragments_and_rfc2119_tails():
    """`[[MEM-BYPASS-001]]` is a reference, not prose using a term "BYPASS"."""
    body = ("Text mentioning [[MEM-BYPASS-001]] and [[CUBE-BYPASS-002]]. "
            "A thing MUST NOT happen. A CubeRdBuf is a real term.\n")
    tree = tree_of("".join(
        f"## Clause {n} {{#CUBE-R-00{n}}}\n"
        f"<!-- ndf: kind=req level=must layer=L1 status=draft refines=CUBE-L0-001 -->\n\n{body}\n"
        for n in (1, 2, 3)))
    flagged = {f.message.split("'")[1] for f in NDF.rule_glossary_drift(tree)}
    assert "BYPASS" not in flagged          # only ever inside a [[ref]]
    assert "NOT" not in flagged             # the tail of MUST NOT
    assert "CubeRdBuf" in flagged           # a real term of art still surfaces


# ------------------------------------------------------------------ --design

def test_set_design_takes_a_name_or_a_path_and_restores(monkeypatch):
    """`--design` rebinds one module global; the default must survive the test."""
    monkeypatch.setattr(NDF, "NDF_REL", NDF.NDF_REL)   # restored on teardown
    assert NDF.set_design("cva6-ara") == "designs/cva6-ara/ndf"
    assert NDF.NDF_REL == "designs/cva6-ara/ndf"
    assert NDF.set_design("designs/fir/ndf") == "designs/fir/ndf"
    assert NDF.set_design("/designs/fir/ndf/") == "designs/fir/ndf"


def test_the_default_design_is_unchanged():
    """Every existing invocation reads the same tree it always did."""
    assert NDF.NDF_REL == f"designs/{NDF.DEFAULT_DESIGN}/ndf"
    assert NDF.DEFAULT_DESIGN in NDF.known_designs(REPO_ROOT)


def test_known_designs_needs_a_manifest_not_just_a_directory(tmp_path):
    (tmp_path / "designs/with-manifest/ndf").mkdir(parents=True)
    (tmp_path / "designs/with-manifest/ndf/ndf.yaml").write_text("project: x\n")
    (tmp_path / "designs/no-manifest/ndf").mkdir(parents=True)
    assert NDF.known_designs(tmp_path) == ["with-manifest"]


def test_the_designs_command_prints_name_then_path(capsys):
    """Two columns per line, and the name comes first.

    `scripts/ndf-check.sh` word-splits this output to pick the trees to gate, so
    the column order is a contract, not a layout: a consumer that forgets to take
    column 1 reads `designs/<name>/ndf` as a design *name*, whose basename is
    `ndf`, and then looks for a budget at `ndf-lint-budget.ndf.tsv` that cannot
    exist. That is how `pre-commit run --all-files` came to fail on four
    "no budget" errors while every tree it actually checked passed (TODO #50).
    """
    assert NDF.main(["designs"]) == 0
    rows = [line.split("\t") for line in capsys.readouterr().out.splitlines()]
    assert rows == [[name, f"designs/{name}/ndf"] for name in NDF.known_designs()]


# ------------------------------------------------------------- the real trees
#
# Every NDF tree the checkout carries, not one of them. These were written as
# assertions about a single design's tree — its clause count, its twenty-one
# retired CUBE IDs, the three gaps its `VER-COV-001` names — and that is what
# made them the design's tests rather than the linter's. What the LINTER owes is
# the same for every tree: it loads one, every rule runs on it, nothing in it is
# anchored twice, every dangling ref gets a class, and no rule calls a tree that
# is merely incomplete wrong. So each of these runs over `known_designs()` and
# names the design in its own failure message. A tree added to the repository
# joins them; a tree removed takes only itself.


@functools.lru_cache(maxsize=None)
def tree_for(design: str) -> "NDF.Tree":
    """One design's tree, loaded with `NDF_REL` put back afterwards.

    The module-level global is how `ndf.py` addresses a tree, and leaving it
    pointed somewhere else would make every later test in this file depend on
    which tree ran last.
    """
    previous = NDF.NDF_REL
    NDF.set_design(design)
    try:
        return NDF.load()
    finally:
        NDF.NDF_REL = previous


def every_tree():
    for design in NDF.known_designs():
        yield design, tree_for(design)


def test_there_is_at_least_one_tree_to_read():
    """The rest of this section is vacuous without it, and silence would hide that."""
    assert NDF.known_designs(), "no designs/*/ndf/ndf.yaml in the checkout"


def test_every_tree_loads_and_every_rule_runs():
    for design, tree in every_tree():
        assert tree.clauses, design
        assert tree.manifest.id_prefixes and tree.manifest.ban_words, design
        for name, rule in NDF.RULES.items():
            if name in ("dangling-ref", "due-care"):
                continue                  # exercised with their own arguments below
            assert isinstance(rule(tree), list), f"{design}: {name}"
        assert isinstance(NDF.rule_dangling_ref(tree, use_history=False), list), design
        assert NDF.rule_due_care(tree, base="") == [], design


def test_no_clause_id_is_anchored_twice():
    """`duplicate-id` found a real one once: a clause moved by writing it at its
    new position and deleting only the *body* at the old one, which left an
    orphaned heading and metadata comment behind — two findings from one
    remnant. No tree in the repository may carry that shape. The rule's own
    behaviour is covered synthetically by
    `test_duplicate_id_points_at_the_first_definition`.
    """
    for design, tree in every_tree():
        assert NDF.rule_duplicate_id(tree) == [], design


def test_no_tree_keeps_its_retirement_trail_in_html_comments():
    """A retired-but-referenceable ID lives in a tombstone CLAUSE.

    An HTML comment is invisible to everything but a human reader, so a
    supersession trail written in one cannot be followed by the linter that has
    to resolve a reference to the retired ID. The rule that finds them must find
    nothing in any tree here; its own behaviour is covered synthetically above,
    by `test_comment_tombstone_is_silent_once_the_clause_exists`.
    """
    for design, tree in every_tree():
        assert NDF.rule_comment_tombstone(tree) == [], design
        assert tree.tombstones == {}, design


def test_every_dangling_ref_gets_a_class():
    """A dangling ref with no verdict is a finding nobody can act on.

    Vacuous for a tree that has none, and that is the right answer for one —
    what must not happen is a tree WITH one getting an unclassified finding, and
    the assertion below is made of every tree so no checkout can retire it.
    """
    for design, tree in every_tree():
        classified = NDF.classify_dangling(tree, use_history=False)
        assert all(info["verdict"] in
                   ("untracked", "malformed", "retired", "reserved", "typo", "unknown")
                   for info in classified.values()), design
        # Every retired verdict must be able to name its evidence.
        for cid, info in classified.items():
            if info["verdict"] == "retired":
                assert (info["tombstone"] is not None
                        or "git history" in info["detail"]), f"{design}: {cid}"


def test_coverage_reports_the_gaps_a_trees_own_clause_names(capsys):
    """"`ndf coverage` should report them until closed" — so it does.

    A deliberate gap is named by the tree's own `VER-COV-001` and not derived
    from counts, because a gap that falls outside the L1-must denominator would
    otherwise never be reported at all. Checked on every tree that names one; a
    tree with no such clause has nothing to print and is not a failure.
    """
    checked = 0
    for design, tree in every_tree():
        named = {r.target for r in tree.refs if r.source == "VER-COV-001"}
        args = NDF.build_parser().parse_args(["coverage"])
        assert NDF.cmd_coverage(tree, args) == 0, design
        out = capsys.readouterr().out
        if not named:
            continue
        checked += 1
        assert "deliberate gaps VER-COV-001 names" in out, design
        for cid in named:
            assert cid in out, f"{design}: {cid}"
    assert checked, "no tree names a deliberate gap — drop this test if that is settled"


def test_new_id_never_reuses_a_number(capsys):
    """`ndf new-id` counts the tree; the free number is above every ID in it.

    Asked of every prefix each tree registers, rather than of the one prefix the
    tree this file was written against happened to number highest. `--no-history`
    because the history half needs a repository the git calls can reach, and the
    claim here is about the tree — the retired-ID half is `cmd_new_id`'s own
    docstring and is exercised by the toy-tree tests below.
    """
    for design, tree in every_tree():
        for prefix in sorted(tree.manifest.id_prefixes):
            # `PREFIX-NNN` or `PREFIX-AREA-NNN`, which is the shape `cmd_new_id`
            # numbers. Matched here rather than split on the last dash, or an ID
            # with two area segments counts towards a pool the command does not
            # draw from and the comparison below is against the wrong maximum.
            shape = re.compile(rf"^{re.escape(prefix)}-(?:[A-Z0-9]+-)?(\d+)$")
            used = [int(m.group(1)) for m in
                    (shape.match(cid) for cid in tree.by_id) if m]
            if not used:
                continue
            args = NDF.build_parser().parse_args(["new-id", prefix, "--no-history"])
            assert NDF.cmd_new_id(tree, args) == 0, f"{design}: {prefix}"
            free = capsys.readouterr().out.strip()
            assert int(free.rsplit("-", 1)[1]) > max(used), f"{design}: {free}"


def _toy(tmp_path, files: dict[str, str]) -> None:
    """Write a throwaway NDF tree and track it — `NDF.load` reads `git ls-files`."""
    ndf = tmp_path / "designs" / "toy" / "ndf"
    ndf.mkdir(parents=True)
    for name, body in files.items():
        (ndf / name).write_text(body)
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"],
                   check=True, capture_output=True)


# ── the owed severity ─────────────────────────────────────────────────────
#
# `error` and `owed` answer different questions: is what the tree SAYS wrong, or
# has it not said something yet. The tests below pin the three places that
# distinction is made, because collapsing them is exactly what made `spec` report
# "30 error(s)" for a tree with one wrong reference and twenty-nine unwritten
# clauses. `scripts/ndf-check.sh` turns the split into FAIL vs PARTIAL, and
# `scripts/flow.sh` into a red row vs an amber one.


def test_severity_of_verdict_splits_authoring_from_editing():
    """The one mapping, asserted directly: retired and reserved are owed.

    The other four are errors because the fix is determined by what is already on
    disk — `git add` the file, register the prefix, correct the reference. These
    two need a clause written, which nothing in an editor can do.
    """
    assert NDF.severity_of_verdict("retired") == NDF.OWED
    assert NDF.severity_of_verdict("reserved") == NDF.OWED
    for verdict in ("untracked", "malformed", "typo", "unknown"):
        assert NDF.severity_of_verdict(verdict) == NDF.ERROR, verdict


def test_a_reserved_ref_is_owed_and_a_typo_is_an_error(tmp_path):
    """Two dangling refs in one tree, and the rule must not give them one severity.

    `[[TOY-RESERVED-001]]` is named only by a question — the clause it wants
    written does not exist, which is a gap the tree is recording on purpose.
    `[[TOY-LIVE-002]]` is one edit from a clause that does exist, which is a
    mistake in what somebody wrote.
    """
    _toy(tmp_path, {
        "ndf.yaml": "id-prefixes:\n  - TOY\n  - Q\n",
        "live.md": ("## Live {#TOY-LIVE-001}\n<!-- ndf: kind=req level=must layer=L1"
                    " refines=TOY-INTENT-000 -->\n\nMUST a, near [[TOY-LIVE-002]].\n\n"
                    "## Intent {#TOY-INTENT-000}\n"
                    "<!-- ndf: kind=arch level=must layer=L0 -->\n\nWhy.\n"),
        "q.md": ("## A question {#Q-001}\n<!-- ndf: kind=question level=tbd layer=L0"
                 " author=someone -->\n\nShould [[TOY-RESERVED-001]] exist?\n"),
    })

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        tree = NDF.load(root=tmp_path)
        by_target = {cid: info["verdict"] for cid, info
                     in NDF.classify_dangling(tree, use_history=False).items()}
        assert by_target == {"TOY-RESERVED-001": "reserved", "TOY-LIVE-002": "typo"}

        sev = {f.severity for f in NDF.rule_dangling_ref(tree, use_history=False)}
        assert sev == {NDF.OWED, NDF.ERROR}
    finally:
        NDF.NDF_REL = previous


def test_a_target_has_one_verdict_however_it_is_referenced(tmp_path):
    """`blocks=X` and `[[X]]` are the same finding and must not differ in severity.

    Before `rule_edge_target` shared `classify_target`, an edge at a reserved
    clause was a hard error while the identical `[[ref]]` was owed — so the
    gate's verdict depended on which syntax the author had reached for.

    The sharing has to go one step further than calling the same function, and
    this test is why. `reserved` is the claim that *only questions* ask for an
    ID, which is a fact about the whole tree, not about the call site: classified
    per-reference, the question's own `blocks=` would have been judged without
    knowing about its `[[ref]]`. So both rules classify against
    `reference_sources`, the combined index.
    """
    _toy(tmp_path, {
        "ndf.yaml": ("id-prefixes:\n  - TOY\n  - Q\n  - D\n"
                     "edges:\n  - affects\n  - blocks\n"),
        "q.md": ("## A question {#Q-001}\n<!-- ndf: kind=question level=tbd layer=L0"
                 " author=someone blocks=TOY-RESERVED-001 -->\n\n"
                 "Should [[TOY-RESERVED-001]] exist?\n"),
    })

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        tree = NDF.load(root=tmp_path)
        assert NDF.reference_sources(tree)["TOY-RESERVED-001"] == ["Q-001", "Q-001"]

        def severities(t):
            return {f.severity for f in
                    NDF.rule_dangling_ref(t, use_history=False)
                    + NDF.rule_edge_target(t, use_history=False)
                    if "TOY-RESERVED-001" in f.message}

        # Only a question asks for it, by either syntax: reserved, so owed.
        assert severities(tree) == {NDF.OWED}

        # A decision now points at it too, so "only questions reference it" is no
        # longer true — and it stops being true for BOTH rules at once, which is
        # the property a per-reference classification could not have.
        (tmp_path / "designs/toy/ndf/d.md").write_text(
            "# D-0001: a decision {#D-0001}\n<!-- ndf: kind=decision"
            " date=2026-01-01 affects=TOY-RESERVED-001 author=someone -->\n\nWhy.\n")
        subprocess.run(["git", "-C", str(tmp_path), "add", "-A"],
                       check=True, capture_output=True)
        assert severities(NDF.load(root=tmp_path)) == {NDF.ERROR}
    finally:
        NDF.NDF_REL = previous


def test_a_contract_with_no_refines_is_owed_not_wrong(tmp_path):
    """`layer-refines` is the twenty-eight, and none of them is an error.

    Nothing about such a clause is wrong; the tree has not said what intent it
    serves. Note what the rule checks — the ABSENCE of `refines=`, never what the
    edge points at — so an error severity here would invite silencing all of them
    by pointing each at any live ID, which is the drive-by the budget file warns
    against.
    """
    _toy(tmp_path, {
        "ndf.yaml": "id-prefixes:\n  - TOY\n",
        "c.md": ("## No parent {#TOY-ORPHAN-001}\n"
                 "<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n\n"
                 "## No parent either {#TOY-ORPHAN-002}\n"
                 "<!-- ndf: kind=req level=must layer=L2 -->\n\nMUST b.\n"),
    })

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        found = NDF.rule_layer_refines(NDF.load(root=tmp_path))
        assert {f.clause for f in found} == {"TOY-ORPHAN-001", "TOY-ORPHAN-002"}
        assert {f.severity for f in found} == {NDF.OWED}
    finally:
        NDF.NDF_REL = previous


def test_check_exits_2_when_the_tree_only_owes_clauses(tmp_path):
    """The exit code the flow reads: 1 is a finding, 2 is an unanswered question.

    `scripts/flow.sh` maps 2 to PARTIAL for `spec` exactly as it does for `lec`,
    `pnr` and `signoff`. A tree that owes clauses and says nothing wrong must not
    return 1, or the gate is back to calling an incomplete specification a broken
    one.
    """
    _toy(tmp_path, {
        "ndf.yaml": "id-prefixes:\n  - TOY\n",
        "c.md": ("## No parent {#TOY-ORPHAN-001}\n"
                 "<!-- ndf: kind=req level=must layer=L1 -->\n\nMUST a.\n"),
    })

    previous = NDF.NDF_REL
    try:
        NDF.set_design("toy")
        tree = NDF.load(root=tmp_path)
        args = NDF.build_parser().parse_args(["check", "--no-history"])
        assert NDF.cmd_check(tree, args) == 2

        # And 1 the moment something is actually wrong — the owed finding is
        # still there, so this pins precedence, not just the two codes.
        (tmp_path / "designs/toy/ndf/c.md").write_text(
            "## No parent {#TOY-ORPHAN-001}\n"
            "<!-- ndf: kind=req level=must layer=L1 -->\n\n"
            "MUST a, unlike [[TOY-ORPHAN-002]].\n")
        subprocess.run(["git", "-C", str(tmp_path), "add", "-A"],
                       check=True, capture_output=True)
        assert NDF.cmd_check(NDF.load(root=tmp_path), args) == 1
    finally:
        NDF.NDF_REL = previous


def test_no_tree_says_anything_wrong_and_the_two_severities_stay_apart():
    """Zero errors in every tree, and `owed` kept distinct from `error`.

    The `spec` gate has to be able to tell "this tree owes 29 clauses" from
    "this tree says 30 wrong things", and it can only do that if the rules that
    find both keep the severities apart. An error is something written that is
    wrong; it gets fixed or reclassified, and no tree in the repository carries
    one. Owed is a clause the tree has promised and not yet written, and how
    many of those a tree may carry is its budget's business
    (`designs/<name>/ndf-lint-budget.tsv`), not this file's.
    """
    for design, tree in every_tree():
        findings = (NDF.rule_dangling_ref(tree, use_history=False)
                    + NDF.rule_edge_target(tree, use_history=False)
                    + NDF.rule_layer_refines(tree))
        errors = [f for f in findings if f.severity == NDF.ERROR]
        assert not errors, (
            f"{design}: an error is something written that is wrong — "
            f"fix it or reclassify it: {[f.message for f in errors][:3]}")
        assert all(f.severity in (NDF.ERROR, NDF.OWED, NDF.WARNING) for f in findings), design


def test_a_pre_owed_budget_file_fails_loudly_instead_of_passing(tmp_path):
    """A budget the gate cannot read must not read as a budget it met.

    The three-column budgets that predate the `owed` split leave `max_warn`
    unset, and every comparison after it becomes `[: : integer expression
    expected` on stderr while the script goes on to print PASS — a check that did
    not run, reported as a check that found nothing. That is the failure shape
    `.pre-commit-config.yaml` pins the markdownlint interpreter to avoid, and it
    is caught here rather than by a reader noticing stderr.

    The empty last column is the case that matters: `0`, `0` and `` concatenate
    to something that still looks like a number, so the columns are checked one
    at a time.
    """
    budget = tmp_path / "old.tsv"
    budget.write_text(
        "# rule\tmax\tnote\n"
        + "".join(f"{rule}\t0\t0\t\n" for rule in NDF.RULES if rule != "due-care"))

    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "scripts" / "ndf-check.sh"),
         "--design", "fir", "--no-coverage"],
        cwd=REPO_ROOT, capture_output=True, text=True,
        # The report goes to tmp_path, not fir's build root: a test that writes
        # the repository's own build tree races the one that asserts nobody does
        # (test_build_root.py) once the suite runs in parallel.
        env={**os.environ, "NDF_LINT_BUDGET": str(budget),
             "NDF_LINT_REPORT": str(tmp_path / "ndf-lint.txt"),
             "PYTHON": sys.executable})

    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "BAD BUDGET" in proc.stderr
    # It must say the gate did not run, not that the tree is over budget.
    assert "NOT a finding about the NDF" in proc.stderr
    assert "--update" in proc.stderr          # and name the migration
    assert "PASS" not in proc.stdout
