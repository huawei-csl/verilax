"""README.md's quoted `harness.py report` headline, against what `report` computes.

The front page opens with the repository's claim measured: two lines of
`scripts/harness.py report`, the generators that exist and the roles that
survive a new NDF (HAR-VRD-003). It was a hand copy, and it went stale the way
hand copies do: it said `2 of 4 … 8 of 19 … 8 of 18` while the command printed
`4 of 6 … 10 of 21 … 9 of 20`, and the prose under it quoted the same old
numbers in words.

So the quote sits between `<!-- harness-report: -->` markers, `report`
rewrites it on every run when it differs (CLI-OUT-004), and the prose around it
carries no number. That keeps a run honest; this file keeps a commit honest. A
change to `harness.yaml` that moves a count fails here until the README moves
with it, so the count never changes on `main` without its quote — and a
`report` run in the main checkout, which would leave an uncommitted README edit
there, has nothing to rewrite.

Checked: the committed region is exactly what `report` would write; a stale
region is rewritten and said; an agreeing README is not touched; a README
without the markers is said, not guessed at.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod                   # dataclasses resolve through sys.modules
    spec.loader.exec_module(mod)
    return mod


HM = _module("harness_headline", REPO_ROOT / "scripts" / "harness.py")
LINES = HM.headline(HM.load())


def test_the_committed_readme_quotes_what_report_computes():
    match = HM.README_REGION.search(HM.README.read_text())
    assert match is not None, "README.md has lost its <!-- harness-report: --> markers"
    assert match.group(2) == HM.readme_region(LINES), (
        "README.md's quoted headline disagrees with `scripts/harness.py report`; "
        "run it, and commit the README it rewrites")


def test_the_headline_is_the_two_numbers():
    gens, roles = LINES
    assert gens.endswith("roles.") and "named generators exist; they own" in gens
    assert "roles survive a new NDF; the other" in roles and "arrive with a human" in roles
    assert roles.endswith(("is vendored.", "are vendored."))


def _readme(tmp_path: Path, quoted: str) -> Path:
    path = tmp_path / "README.md"
    path.write_text("# x\n\nprose before\n\n"
                    "<!-- harness-report: generated -->\n"
                    f"{quoted}"
                    "<!-- /harness-report -->\n\nprose after\n")
    return path


def test_a_stale_quote_is_rewritten_and_said(tmp_path):
    stale = "```console\n$ scripts/harness.py report\n  2 of 4 named generators exist.\n```\n"
    path = _readme(tmp_path, stale)
    said = HM.sync_readme(LINES, path)
    assert "rewritten" in said
    text = path.read_text()
    assert HM.readme_region(LINES) in text
    assert "2 of 4" not in text
    assert text.startswith("# x\n\nprose before\n\n") and text.endswith("prose after\n")
    assert HM.sync_readme(LINES, path) == ""      # and a second run finds nothing to do


def test_an_agreeing_readme_is_not_touched(tmp_path):
    path = _readme(tmp_path, HM.readme_region(LINES))
    before = path.stat().st_mtime_ns
    assert HM.sync_readme(LINES, path) == ""
    assert path.stat().st_mtime_ns == before


def test_a_readme_without_the_markers_is_said_not_guessed(tmp_path):
    path = tmp_path / "README.md"
    path.write_text("# x\n\n  6 of 7 named generators exist\n")
    said = HM.sync_readme(LINES, path)
    assert "no <!-- harness-report: --> region" in said
    assert path.read_text() == "# x\n\n  6 of 7 named generators exist\n"


def test_no_readme_is_nothing_to_keep(tmp_path):
    assert HM.sync_readme(LINES, tmp_path / "README.md") == ""
