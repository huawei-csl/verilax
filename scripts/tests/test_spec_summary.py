"""The `spec` stage reports which clauses, not just how many.

`scripts/ndf-check.sh` runs `ndf.py check --all`, which produces every finding
with its file, line, clause and message. The script has always captured all of
it — it has to, because the per-rule severity split is counted out of those
lines — and then printed `tail -3` and dropped the rest. So a run reported

    0 error(s), 29 owed, 44 warning(s)

and named not one of the 73. `ndf-lint.txt` held per-rule COUNTS, while the
PARTIAL message beside it promised that file "names each one": the single
sentence pointing a reader at an answer pointed at a file that did not contain
it.

Both halves are asserted here, because they are different claims:

* **the log and the report file list every finding**, grouped by severity then
  rule. That is `ndf-check.sh`, and the test drives the real script over a
  design in this tree rather than a fixture, because the thing that broke was
  the wiring between two real formats.
* **the status report summarises them**. A report that inlined 73 findings
  would bury the ones that matter under the ones that are at budget by design,
  so the block names the rules, their budgets, and the owed clauses by ID, and
  leaves the message text to the file.

The parser is the fragile half: it reads a file another script writes, and the
two drift silently — a report that quietly renders nothing looks exactly like a
tree with no findings. So `read_ndf_lint` is tested against the real artifact
and against the shapes it has to survive.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
NDF_CHECK = REPO_ROOT / "scripts" / "ndf-check.sh"
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"

SPEC = importlib.util.spec_from_file_location("flow_report_spec", FLOW_REPORT)
assert SPEC is not None and SPEC.loader is not None
FR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = FR
SPEC.loader.exec_module(FR)

# A tree this repository carries, so the test does not depend on a design that
# may not be checked out. Its lint is clean, which is the point of the pairing
# below: the clean design proves the wiring, the synthetic one proves the shapes.
CARRIED = "fir"


def _run_check(design: str, report: Path) -> subprocess.CompletedProcess:
    env = {**dict(__import__("os").environ), "NDF_LINT_REPORT": str(report)}
    return subprocess.run(["bash", str(NDF_CHECK), "--strict", "--design", design],
                          capture_output=True, text=True, cwd=REPO_ROOT, env=env)


def test_the_report_file_gets_a_findings_section(tmp_path):
    report = tmp_path / "ndf-lint.txt"
    _run_check(CARRIED, report)
    text = report.read_text()
    # Written even when the tree is clean: a section that appears only when there
    # is something to say is one a reader cannot tell from a section that broke.
    assert "# findings" in text
    assert "# owed" in text and "a clause nobody has written yet" in text


def test_the_console_lists_findings_so_the_stage_log_carries_them(tmp_path):
    # The flow tees this stage into `spec.log`; whatever the console does not say,
    # that log does not contain.
    out = _run_check(CARRIED, tmp_path / "ndf-lint.txt").stdout
    assert "error(s)" in out          # the summary line the report's headline reads
    # A clean tree has nothing to list, and must not claim to have listed it.
    assert "findings — every one, by severity then rule" not in out


SYNTHETIC = """\
# NDF lint + coverage — example
#
# rule\terrors\tmax_err\towed\tmax_owed\twarnings\tmax_warn\tverdict
dangling-ref\t0\t0\t1\t1\t0\t0\tat budget
layer-refines\t2\t0\t3\t3\t1\t1\tSTRICT
clean-rule\t0\t0\t0\t0\t0\t0\tat budget

# findings — every one this run produced, by severity then rule.
# error   something the tree says that is wrong
#
error — 2
  layer-refines (2)
    designs/x/ndf/a.md:29: error[layer-refines] RES-CELL-003: layer=L1 with no refines=
    designs/x/ndf/b.md:7: error[layer-refines] a finding that names no clause at all
owed — 1
  dangling-ref (1)
    designs/x/ndf/open/Q-056.md:20: owed[dangling-ref] Q-056: [[GONE-001]] resolves to nothing

# coverage — VER-COV-001
# ndf coverage — designs/x/ndf
#
#   gap: 115/122 L1 must-level contracts (94 %) have no acceptance criterion
"""


@pytest.fixture
def synthetic(tmp_path) -> Path:
    p = tmp_path / "ndf-lint.txt"
    p.write_text(SYNTHETIC)
    return p


def test_the_parser_reads_rules_findings_and_coverage_apart(synthetic):
    rules, findings, coverage = FR.read_ndf_lint(synthetic)
    assert [r["rule"] for r in rules] == ["dangling-ref", "layer-refines", "clean-rule"]
    assert rules[1]["max_owed"] == "3" and rules[1]["verdict"] == "STRICT"
    assert [f["sev"] for f in findings] == ["error", "error", "owed"]
    assert any(c.strip().startswith("gap:") for c in coverage)


def test_a_finding_with_no_clause_does_not_invent_an_id(synthetic):
    # `Finding.render` omits the clause when the finding is not about one, so a
    # blind split on ": " would promote the first words of a message to an ID.
    _, findings, _ = FR.read_ndf_lint(synthetic)
    nameless = [f for f in findings if f["where"].endswith("b.md:7")]
    assert nameless and nameless[0]["clause"] == ""
    assert nameless[0]["message"] == "a finding that names no clause at all"


def test_the_summary_names_the_rules_their_budgets_and_the_owed_clauses(synthetic):
    head, rows = FR.spec_block(synthetic)
    body = "\n".join(rows)
    assert "2 errors · 4 owed · 1 warnings" in head
    # The rules that found nothing are counted, not listed: a table of twelve
    # rows of zeroes is how the three that fired get lost.
    assert "2 of 3 rules fired" in head and "1 over budget" in head
    assert "`clean-rule`" not in body and "1 further rule(s) found nothing" in body
    assert "| `layer-refines` | 2 / 0 | 3 / 3 | 1 / 1 | STRICT |" in body
    # The clause IDs are the thing a reader leaves with.
    assert "`RES-CELL-003`" in body and "`Q-056`" in body
    assert "115/122 L1 must-level contracts" in body


def test_an_absent_report_renders_nothing_rather_than_an_empty_table(tmp_path):
    assert FR.spec_block(tmp_path / "nope.txt") == ("", [])


def test_a_clean_tree_does_not_explain_an_amber_verdict(tmp_path):
    # The PARTIAL sentence is true only of a tree that owes something; under a
    # green row it sends a reader looking for a finding that is not there.
    clean = tmp_path / "ndf-lint.txt"
    clean.write_text(
        "# rule\terrors\tmax_err\towed\tmax_owed\twarnings\tmax_warn\tverdict\n"
        "dangling-ref\t0\t0\t0\t0\t0\t0\tat budget\n")
    _, rows = FR.spec_block(clean)
    assert "PARTIAL" not in "\n".join(rows)
