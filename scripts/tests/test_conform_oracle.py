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

import inspect
import re
import subprocess
import sys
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


@pytest.fixture(scope="module")
def chooser() -> str:
    """The rule itself, which lives in `scripts/design.py` since P-0025: the
    freshness check and the figure split the legs' declared logs by the same
    answer (`harness.yaml`'s `oracle:`), so a second copy in this script could
    let the flow look for a firmware `run.log` after a golden suite ran."""
    sys.path.insert(0, str(REPO / "scripts"))
    import design as DM
    return inspect.getsource(DM.Design.oracle.fget)


def test_the_script_reads_the_kind_the_manifest_reader_derives(text: str) -> None:
    assert 'ORACLE="${DESIGN_ORACLE' in text, (
        "conform.sh decides the oracle kind itself again, apart from design.py")
    assert "if [ -f \"${GATE_LEG}\" ]" not in text, (
        "conform.sh carries a second copy of the oracle rule")


def test_each_kind_is_derived_from_something_the_design_carries(text: str, chooser: str) -> None:
    """Not declared twice. A manifest field, a manifest row, or a file at a
    path that is a function of the design's name."""
    assert "self.tests" in chooser, "the golden kind no longer comes from the manifest"
    assert '"rtlsim"' in chooser, "the firmware kind no longer comes from the manifest's rows"
    assert 'self.dir / "sim" / "verif" / "conform_gate.sh"' in chooser, (
        "the differential kind's leg is no longer at a path derived from the name")
    assert 'GATE_LEG="${REPO_DIR}/designs/${DESIGN}/sim/verif/conform_gate.sh"' in text, (
        "the leg conform.sh runs is not the one the rule looks for")


def test_the_gate_leg_is_asked_before_the_test_root(chooser: str) -> None:
    """Order is load-bearing and it is not obvious.

    A differential design has a pytest tree too — its unit and integration
    suite — and that tree is not an oracle anything can point at a netlist.
    Asking the test root first would select the golden path for it and run a
    suite of unit tests against a gate netlist, which fails for reasons that
    have nothing to do with the netlist.
    """
    gate = chooser.index("conform_gate.sh")
    tests = chooser.index("self.tests")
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


def test_the_legs_logs_are_split_by_the_oracle_and_not_by_the_rtl() -> None:
    """P-0025: a design with hand-written RTL and a golden suite read both legs
    `absent` after every passing run, because the logs were split by `when:`
    (pyCircuit or vendored RTL) and the graph looked for a firmware `run.log`.
    Every log a leg writes per kind of oracle says which kind with `oracle:`,
    and none of them also carries `when:`."""
    sys.path.insert(0, str(REPO / "scripts"))
    import harness as HM
    arts = HM.artifacts(HM.load())
    logs = {k: a for k, a in arts.items()
            if a.get("by", "").startswith("conform-")
            and a["path"].rsplit("/", 1)[-1] in ("pytest.log", "run.log", "fwsim")}
    assert len(logs) == 6, sorted(logs)
    for key, art in logs.items():
        assert art.get("oracle") in HM.ORACLES, f"{key} is not split by the oracle's kind"
        assert "when" not in art, f"{key} is split by the kind of RTL as well"
        wants = "golden" if art["path"].endswith("pytest.log") else "firmware"
        assert art["oracle"] == wants, f"{key}: {art['path']} is not what a {art['oracle']} oracle writes"
