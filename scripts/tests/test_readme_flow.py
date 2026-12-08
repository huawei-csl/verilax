"""The root `README.md`'s claims about the flow, against the manifests that own them.

The front door describes the flow, and a description is a second copy of
something `harness.yaml` already states once. Every other second copy in this
repository is checked — `design.py`'s ten-line stage scan against `harness.py`'s
full parse, each design's `flow:` table against the stage list, the report figure
against `artifacts:` — and this one was not. The cost was measured rather than
imagined: three READMEs said the flow had **23** stages for as long as it took
five more to be added, and the per-design counts beside them (`15 / 23`,
`14 / 23`, `5 / 23`) were wrong in both columns. Nothing failed, and no reader
could tell.

So the README states the stage table and the per-design counts in a form a test
can read, between HTML comments that say so, and this file is what makes adding
a stage a change to the front door as well as to `harness.yaml` and to every
`design.yaml`. The failure it prevents is not a typo; it is a reader who trusts
the first page of the repository.

What is checked, and what deliberately is not:

* **the stage table is the `stages:` block** — every stage, once, in the
  manifest's own order, and each one on the side of the spine/verification split
  that its `tier:` puts it on. Both directions: a stage missing from the table
  fails, and so does a name in the table that is not a stage.
* **the counts in prose are the counts in the manifest** — 28 stages, 11 + 17,
  and the 4 that keep a body in `flow.sh`.
* **each design's row states the number `design.py` computes**, which is the
  figure that went stale last time.
* **the README names only designs this repository CARRIES.** A design may sit
  under `designs/` as a clone of its own repository, and not publishing its name
  is the whole reason for that arrangement (`designs/README.md`, "A design this
  repository does not carry"). The README is published, so a row about one would
  be the leak. `design-consistency.py:designs-index` asks the same of
  `designs/README.md`; this asks it of the front page.
* **every path the layout table links to exists.** A navigation layer whose top
  entry 404s is worse than none.

Not checked: the prose. A gate over sentences would fail on rewording and teach
people to reword around it, and the sentences are not what went stale.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
README = REPO_ROOT / "README.md"
DESIGNS = REPO_ROOT / "designs" / "README.md"


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                   # dataclasses resolve through sys.modules
    spec.loader.exec_module(mod)
    return mod


HM = _module("harness_readme", REPO_ROOT / "scripts" / "harness.py")
DM = HM.DM
STAGES = HM.stages(HM.load())
TEXT = README.read_text()
FLAT = " ".join(TEXT.split())     # prose, with the line breaks taken out of it


def _block(tag: str, doc: Path = README) -> list[str]:
    """The lines between `<!-- tag: ... -->` and `<!-- /tag -->`.

    The marker carries the reason it is there, so the next person to edit the
    table is told by the file itself rather than by this test failing.
    """
    match = re.search(rf"<!--\s*{tag}:[^>]*-->(.*?)<!--\s*/{tag}\s*-->",
                      doc.read_text(), re.S)
    assert match, (
        f"{doc.name} has no `{tag}` block. It is the part of the page this test "
        f"checks against the manifest; do not drop the markers to silence a "
        f"failure — the table under them is the thing that goes stale.")
    return [line for line in match.group(1).splitlines() if line.strip().startswith("|")]


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _names(cell: str) -> list[str]:
    """The backticked names in one table cell, in order. `—` is none."""
    return re.findall(r"`([a-z0-9][a-z0-9-]*)`", cell)


def _rows(tag: str, doc: Path = README) -> list[list[str]]:
    """A marked table's body rows — the header and its `---` rule dropped."""
    rows = [_cells(line) for line in _block(tag, doc)]
    return [row for row in rows if not all(set(cell) <= set("-: ") for cell in row)][1:]


def _count(row: list[str]) -> str:
    """The `N / M` cell, found by its shape rather than by its column index.

    The two tables that carry one put it in different columns, and a column
    number is the kind of coupling that breaks on a reordering nobody thought
    was a change.
    """
    found = [cell for cell in row if re.fullmatch(r"\d+ / \d+", cell)]
    assert len(found) == 1, f"expected one `N / M` cell in {row}, got {found}"
    return found[0]


def _carried(name: str) -> bool:
    """Does *this* repository track the design's manifest? (`design-consistency.py`)"""
    done = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "--error-unmatch", "--",
         f"designs/{name}/{DM.MANIFEST}"], capture_output=True, text=True)
    return done.returncode == 0


# ---------------------------------------------------------------- the stages

def test_the_stage_table_is_the_manifests_stage_list():
    """Every stage, once, in the manifest's order — and nothing else.

    The order matters as much as the membership: the block's key order IS the
    run order (there is no `order:` field to disagree with it), so a table that
    lists the same stages in another sequence describes a flow that does not
    run.
    """
    table: list[str] = []
    for row in _rows("stages"):
        table.extend(_names(row[0]))
        table.extend(_names(row[2]))
    assert set(table) == set(STAGES), (
        f"README.md's stage table and harness.yaml disagree: "
        f"{sorted(set(table) ^ set(STAGES))}")
    assert len(table) == len(set(table)), "a stage is listed twice"
    assert table == list(STAGES), "the table's order is not the flow's run order"


def test_each_stage_is_on_the_side_of_the_split_its_tier_declares():
    """Column 1 carries the design forward; column 3 checks what column 1 made.

    `tier: verification` is what the distinction is, and `flow.sh --list` indents
    on it. A verification stage promoted into the first column would read as a
    step of the flow, which is the one thing the tier exists to deny.
    """
    for row in _rows("stages"):
        spine = _names(row[0])
        assert len(spine) == 1, f"one stage per row in column 1, got {spine}"
        assert "tier" not in STAGES[spine[0]], (
            f"`{spine[0]}` is tier: verification and belongs in column 3")
        for checker in _names(row[2]):
            assert STAGES[checker].get("tier") == "verification", (
                f"`{checker}` is not a verification stage")


def test_the_counts_in_prose_are_the_counts_in_the_manifest():
    """The numbers the README states about the shape of the flow.

    Matched against the paragraph with its line breaks taken out, so that
    rewrapping a paragraph is not a failure. A gate that fires on reflowing
    teaches people to reflow around it.
    """
    verification = [n for n, s in STAGES.items() if s.get("tier") == "verification"]
    bodies = [n for n, s in STAGES.items() if s.get("body")]
    for claim in (f"**{len(STAGES)} stages**",
                  f"{len(STAGES) - len(verification)} of them carry the design forward",
                  f"the other {len(verification)} are `tier: verification`",
                  f"{len(bodies)} stages keep a bash body",
                  f"the other {len(STAGES) - len(bodies)} have none"):
        assert claim in FLAT, f"README.md does not say {claim!r}"


# ---------------------------------------------------------------- the designs

@pytest.mark.parametrize("doc", [README, DESIGNS], ids=lambda d: str(d.parent.name))
def test_each_design_row_states_the_count_design_py_computes(doc: Path):
    """`run / applicable` per design, against the manifest's own `flow:` table.

    `run` is what `design.py stages` counts as applying; `applicable` adds the
    stages the design marks `unserved` — owed, and nothing here serves them —
    and leaves out its `n/a` ones. The denominator was every stage until
    2026-12-08, which read a stage the design has no need of as work not done.

    This is the figure that went stale, and it goes stale in the quietest
    possible way: a stage added to the flow moves the numerator of each design
    that runs it and the denominator of each that is owed it, with nothing to
    notice.

    Both tables that state it, because both were wrong: the front page and
    `designs/README.md`'s implementation table. They are two views of one fact
    and neither is the authority — `design.yaml` is.
    """
    rows = {}
    for row in _rows("designs", doc):
        names = _names(row[0])
        assert len(names) == 1, f"one design per row, got {names}"
        rows[names[0]] = _count(row)
    carried = [n for n in DM.known_designs() if _carried(n)]
    assert set(rows) == set(carried), (
        f"{doc.name}'s design table and designs/*/design.yaml disagree: "
        f"{sorted(set(rows) ^ set(carried))}")
    for name, claimed in rows.items():
        design = DM.load(name)
        run = {stage for stage in STAGES
               if design.stage_verdict(stage)[0] == DM.RUN}
        owed = {stage for stage in STAGES
                if stage not in run and stage in design.unserved}
        expected = f"{len(run)} / {len(run) + len(owed)}"
        assert claimed == expected, (
            f"{name}: {doc.name} says {claimed}, design.py says {expected} "
            f"(run / run + unserved; n/a left out)")


def test_the_readme_names_no_design_this_repository_does_not_carry():
    """The check that is about publication rather than accuracy.

    A design that is a clone of its own repository is a design like any other to
    the flow and must not be a row here: the README is the most published file
    in the tree, and not publishing the name is the entire reason for the
    arrangement. Counted and never named, for the same reason
    `design-consistency.py` counts rather than names — an assertion message is
    read, and a name in one is a name someone may paste.
    """
    external = [n for n in DM.known_designs() if not _carried(n)]
    leaked = sum(1 for name in external if re.search(rf"\b{re.escape(name)}\b", TEXT))
    assert leaked == 0, (
        f"{leaked} design(s) this repository does not carry are named in README.md; "
        f"see designs/README.md, 'A design this repository does not carry'")


# ---------------------------------------------------------------- navigation

def test_every_path_the_readme_links_to_is_one_a_clone_has():
    """The navigation layer's top entry, checked the way the design trees' are.

    **Tracked, not merely present.** Every other dead-link check in this
    repository runs against a working tree that has the file; this one is about
    the README a stranger opens, so a link to something untracked — a skill
    nobody committed, a build product, a per-clone `local.env` — resolves here
    and 404s for them. The two failures look identical from inside the clone
    that wrote the link, which is why the test asks git rather than the
    filesystem.

    Only repository-relative links: an anchor or an external URL is not this
    test's business.
    """
    targets = sorted({t for t in re.findall(r"\]\(([^)#][^)]*)\)", TEXT)
                      if "://" not in t})
    done = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-files", "--", *targets],
                          capture_output=True, text=True, check=True)
    tracked = {Path(line) for line in done.stdout.splitlines()}
    for target in targets:
        under = Path(target.rstrip("/"))
        assert any(path == under or under in path.parents for path in tracked), (
            f"README.md links to `{target}`, which this repository does not track — "
            f"a link that resolves only in the clone that wrote it")
