"""`needs-stage`: a stage does not run on a predecessor that did not stand behind itself.

`signoff` used to gate on one thing — does `6_final.gds` exist. That is a weaker
claim than it looks. `pnr` records PARTIAL for a design it ROUTED and did not
CLOSE (TODO #71), and such a design has a real, large GDS whose timing nothing
vouches for. So the artifact test passed, `signoff` ran, and on 2026-09-17 it
spent 3h31m of KLayout DRC on a non-closing layout before the host
killed the run — hours spent to answer a question that could not be acted on
until the design closes, and a run that lost its report on the way out.

The gate is therefore the RUN's verdict and not a file: `harness.yaml` names the
predecessor with `needs-stage:`, and `flow.sh` skips the stage as `not-run` when
that predecessor ran in this run and returned anything but `ok`.

Two boundaries matter as much as the gate itself, and both are asserted here:

* a predecessor that did **not run in this invocation** does not gate. `--from
  signoff` and `flow.sh --design d signoff` are explicit requests for the stage
  and there is no verdict to read; the stage proceeds to its own artifact test,
  the way `--exclude` lets an invocation make its own claim.
* `n/a` does not gate. A design that does no P&R has no GDS, and `signoff`
  reporting MISSING against the path it looked for is the more useful answer of
  the two.

The gate is lifted out of `scripts/flow.sh` by pattern rather than retyped,
because a copy of a mechanism is not a test of one: an edit that changes what the
gate *is* shows up here, and one that renames or deletes it fails the lift
instead of silently testing a stale copy.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_SH = REPO_ROOT / "scripts" / "flow.sh"
HARNESS_PY = REPO_ROOT / "scripts" / "harness.py"
HARNESS_YAML = REPO_ROOT / "harness.yaml"

SPEC = importlib.util.spec_from_file_location("harness_needs_stage", HARNESS_PY)
assert SPEC is not None and SPEC.loader is not None
HM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = HM               # dataclasses resolve through sys.modules
SPEC.loader.exec_module(HM)


class _args:                                   # argparse.Namespace, without the import
    def __init__(self, **kw):
        self.__dict__.update(kw)

# From the line that reads the manifest's answer to the `fi` that closes the
# skip: the whole of the gate and nothing of the stage run it guards.
_GATE = re.compile(
    r'^    need_var="FLOW_AFTER_\$\{s//-/_\}"$.*?^    fi$', re.S | re.M)


def _gate_source() -> str:
    m = _GATE.search(FLOW_SH.read_text())
    assert m, "the needs-stage gate is no longer in scripts/flow.sh under its own name"
    return m.group(0)


def _run_gate(tmp_path: Path, need: str, predecessor_status: str | None) -> str:
    """Drive the lifted gate for one stage and report what it decided.

    `predecessor_status` of None is the predecessor not appearing in this run at
    all, which is the `--from signoff` case and not the same as an empty verdict.
    """
    set_status = (f'STATUS[{need}]="{predecessor_status}"'
                  if predecessor_status is not None else ":")
    script = f"""
set -uo pipefail
declare -A STATUS SECS
RUN_DIR="{tmp_path}"
FLOW_AFTER_signoff="{need}"
head1() {{ :; }}
{set_status}
s=signoff
{_gate_source()}
printf 'DECIDED=%s\\n' "${{STATUS[signoff]:-ran}}"
"""
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                         cwd=REPO_ROOT)
    assert out.returncode == 0, out.stderr
    return re.search(r"DECIDED=(\S+)", out.stdout).group(1)


@pytest.mark.parametrize("verdict", ["PARTIAL", "FAIL", "KILLED", "MISSING"])
def test_a_predecessor_that_did_not_stand_behind_itself_skips_the_stage(tmp_path, verdict):
    assert _run_gate(tmp_path, "pnr", verdict) == "not-run"


def test_the_skip_records_which_predecessor_and_which_verdict(tmp_path):
    _run_gate(tmp_path, "pnr", "PARTIAL")
    row = (tmp_path / "run.tsv").read_text().strip().split("\t")
    assert row[:3] == ["signoff", "not-run", "0"]
    # The reason is the whole point of the fourth column: "not-run" alone sends a
    # reader to the stage, and the stage is not where the answer is.
    assert "pnr" in row[3] and "PARTIAL" in row[3]


def test_a_predecessor_that_passed_does_not_gate(tmp_path):
    assert _run_gate(tmp_path, "pnr", "ok") == "ran"


def test_a_predecessor_outside_this_run_does_not_gate(tmp_path):
    # `--from signoff`: no verdict to read, and an explicit request for the stage.
    assert _run_gate(tmp_path, "pnr", None) == "ran"


def test_a_predecessor_that_does_not_apply_does_not_gate(tmp_path):
    assert _run_gate(tmp_path, "pnr", "n/a") == "ran"


def test_signoff_declares_the_dependency_in_the_manifest():
    # The gate is data; flow.sh only reads it. A signoff entry that stopped
    # declaring it would leave the mechanism above working and unused.
    entry = re.search(r"^  signoff:$(.*?)^  [a-z]", HARNESS_YAML.read_text(),
                      re.S | re.M)
    assert entry, "no signoff stage in harness.yaml"
    assert re.search(r"^    needs-stage: pnr$", entry.group(1), re.M)


def test_the_manifest_reader_emits_the_dependency_for_flow_sh():
    out = subprocess.run(["python3", str(HARNESS_PY), "stage-env", "fir"],
                         capture_output=True, text=True, cwd=REPO_ROOT)
    assert out.returncode == 0, out.stderr
    assert "FLOW_AFTER_signoff='pnr'" in out.stdout


@pytest.mark.parametrize("bad,complaint", [
    ("esl", "does not run before it"),       # a gate that can never be satisfied
    ("nosuch", "is not a stage in this file"),
])
def test_check_rejects_a_dependency_that_cannot_be_met(
        tmp_path, monkeypatch, capsys, bad, complaint):
    # An unmet gate SKIPS rather than fails, so a dependency pointing forwards or
    # at nothing would silently disable the stage forever and no run would say so.
    broken = tmp_path / "harness.yaml"
    broken.write_text(HARNESS_YAML.read_text().replace(
        "    needs-stage: pnr\n", f"    needs-stage: {bad}\n"))
    monkeypatch.setattr(HM, "MANIFEST", broken)
    assert HM.cmd_check(_args(design=None)) != 0
    assert complaint in capsys.readouterr().out


def _run_admitting_gate(tmp_path: Path, verdict: str, blocks: bool) -> str:
    """The gate for a stage declaring `admits-partial: by-block`."""
    design = tmp_path / "design"
    (design / "hw" / "pnr").mkdir(parents=True)
    if blocks:
        reporter = design / "hw" / "pnr" / "blocks-status.sh"
        reporter.write_text("#!/bin/sh\n")
        reporter.chmod(0o755)
    script = f"""
set -uo pipefail
declare -A STATUS SECS
RUN_DIR="{tmp_path}"
DESIGN_DIR="{design}"
FLOW_AFTER_signoff="pnr"
FLOW_ADMITS_signoff="by-block"
head1() {{ :; }}
STATUS[pnr]="{verdict}"
s=signoff
{_gate_source()}
printf 'DECIDED=%s\\n' "${{STATUS[signoff]:-ran}}"
"""
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                         cwd=REPO_ROOT)
    assert out.returncode == 0, out.stderr
    return re.search(r"DECIDED=(\S+)", out.stdout).group(1)


def test_a_block_hardened_partial_pnr_admits_a_stage_that_says_so(tmp_path):
    # xiangshan: every block routed, the top not assembled -- pnr is PARTIAL.
    assert _run_admitting_gate(tmp_path, "PARTIAL", blocks=True) == "ran"


@pytest.mark.parametrize("verdict,blocks", [
    ("PARTIAL", False),     # a flat layout that routed and did not close
    ("FAIL", True),         # admits a PARTIAL only, never a FAIL
    ("MISSING", True),
])
def test_admits_partial_relaxes_nothing_else(tmp_path, verdict, blocks):
    assert _run_admitting_gate(tmp_path, verdict, blocks) == "not-run"


def test_ir_em_and_antenna_declare_the_by_block_admission():
    text = HARNESS_YAML.read_text()
    for stage in ("ir-em", "antenna"):
        entry = re.search(rf"^  {stage}:$(.*?)^  [a-z]", text, re.S | re.M)
        assert entry and re.search(r"^    admits-partial: by-block$", entry.group(1), re.M)
