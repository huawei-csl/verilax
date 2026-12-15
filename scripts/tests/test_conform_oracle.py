"""`hdl/scripts/conform.sh` — which oracle a design has, and who decides.

One script points one oracle at three artifacts, and the artifacts are this
repository's business: which netlist, which ASAP7 cell models, which simulator
flags. The ORACLE is not. It is the design's, and the three kinds differ in what
a pass even means:

  golden        an acceptance suite against a model written apart from the design
  firmware      the design's own self-checking programs, run on the artifact
  differential  a program replayed through the artifact, its event stream
                compared against an architecture authority outside the flow

What has to hold is that the kind is DERIVED — from the manifest, and from what
the design carries at a path that is a function of its name — and never read off
a list of design names in this file. Three reasons, and the third is the one
that forced it:

  * a name list is a second address for a fact `design.yaml` already carries,
    and two addresses for one fact is what this repository's whole design-shape
    rule exists to prevent (designs/README.md, "One shape, and no exceptions");
  * a design that grows an oracle should be served by the script the moment it
    has one, not when somebody remembers to edit this file;
  * a design whose name this repository is not allowed to write cannot be added
    to a list here at all. `.githooks/scan-forbidden.sh` rejects a commit whose
    staged CONTENT or staged PATHS match the local term list, and at least one
    design served by this flow is named in it. `designs/README.md` states the
    arrangement name-free under "A design this repository does not carry".

So this file asserts the shape and never a name: that the dispatch is on the
kind, that each kind resolves from something the design carries, and that a
design with no oracle still lands on 42 rather than on a pass.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CONFORM = REPO / "hdl" / "scripts" / "conform.sh"


@pytest.fixture(scope="module")
def text() -> str:
    return CONFORM.read_text(encoding="utf-8")


def test_the_dispatch_is_on_the_oracle_kind(text: str) -> None:
    assert 'case "${ORACLE}" in' in text, "the dispatch is no longer on the oracle kind"
    tail = text.split('case "${ORACLE}" in', 1)[1]
    for kind in ("golden", "firmware", "differential"):
        assert re.search(rf"^\s*{kind}\)", tail, re.M), f"no arm for the {kind} oracle"


def test_no_design_name_decides_anything(text: str) -> None:
    """The property, stated as bluntly as it can be: this file has no `case` on
    a design's name. A design is named in the COMMENTARY — `fir` is the worked
    example of a golden model and that is worth saying — but nothing branches
    on it."""
    assert 'case "${DESIGN}" in' not in text, (
        "conform.sh branches on a design's name again; see this file's docstring "
        "for why at least one design cannot be added to such a list")


def test_each_kind_is_derived_from_something_the_design_carries(text: str) -> None:
    """Not declared twice. A manifest field, a manifest row, or a file at a
    path that is a function of the design's name."""
    block = text.split("if [ -f \"${GATE_LEG}\" ]", 1)
    assert len(block) == 2, "the oracle kind is no longer chosen by what the design carries"
    chooser = "if [ -f \"${GATE_LEG}\" ]" + block[1].split("fi\n", 1)[0]
    assert "${DESIGN_TESTS}" in chooser, "the golden kind no longer comes from the manifest"
    assert "rtlsim" in chooser, "the firmware kind no longer comes from the manifest's rows"
    assert 'GATE_LEG="${REPO_DIR}/designs/${DESIGN}/' in text, (
        "the differential kind's leg is no longer at a path derived from the name")


def test_the_gate_leg_is_asked_before_the_test_root(text: str) -> None:
    """Order is load-bearing and it is not obvious.

    A differential design has a pytest tree too — its unit and integration
    suite — and that tree is not an oracle anything can point at a netlist.
    Asking `DESIGN_TESTS` first would select the golden path for it and run a
    suite of unit tests against a gate netlist, which fails for reasons that
    have nothing to do with the netlist.
    """
    chooser = text.split("# Derived from what the design carries", 1)[1]
    gate = chooser.index("${GATE_LEG}")
    tests = chooser.index("${DESIGN_TESTS}")
    assert gate < tests, "the test root is now consulted before the design's own gate leg"


def test_a_design_with_no_oracle_is_42_and_not_a_pass() -> None:
    """42 is a MISSING stage. Never a skip, never a pass — a conformance run
    that reports green over a hole is the one outcome the gate exists to
    prevent (fir's VER-DUT-001), and 0 here would be exactly that."""
    tail = CONFORM.read_text(encoding="utf-8").split('case "${ORACLE}" in', 1)[1]
    fallback = tail.split("*)", 1)[1]
    assert "verdict_exit MISSING" in fallback, "a design with no oracle no longer lands on 42"
    assert "exit 0" not in fallback.split("esac", 1)[0]


def test_the_help_text_still_prints_without_a_design(text: str) -> None:
    """The header is the contract, and `-h` is how it is read. It is extracted
    by an awk that stops at the first non-comment line, so a stray blank line in
    the banner silently truncates it."""
    out = subprocess.run(["bash", str(CONFORM), "--help"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stderr
    for phrase in ("golden", "firmware", "differential", "42"):
        assert phrase in out.stdout, f"--help no longer explains {phrase!r}"
