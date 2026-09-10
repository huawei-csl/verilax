"""`scripts/ndf2harness.py`'s gate, against fixtures and against `fir`.

The script is a loop around a gate, and the loop half is `ndf2rtl.py`'s,
imported rather than copied — so what needs testing here is the gate half, and
above all the two verdicts the AGENT never gets to write:

* **`independent` is measured by the wrapper, not by a test the agent wrote.**
  The harness this generator produces is what `ndf2rtl.py` measures
  implementations against, so an oracle that reads the implementation would
  make every later gate agree with the design by construction. The AST check
  must flag an import that resolves under the design's rtl root and a
  non-docstring string that names the rtl root or the build tree — and must
  NOT flag a docstring, because `fir`'s own oracle states its independence in
  prose that names the very path it must not read.
* **`bound` fails on `unbound` and on a conflict, never on MISSING.** An
  address whose file is not written yet is exactly the state before
  generation; a role nothing names is the state no generator can act on.

And one calibration invariant: the class's worked example — `fir`'s
hand-written harness — passes the whole static half of the gate. A gate the
worked example fails is measuring something other than what
`50-verification/model.md` specifies.

TODO #88 owns the generator.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "ndf2harness.py"

SPEC = importlib.util.spec_from_file_location("ndf2harness_gate", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
N2H = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = N2H              # dataclasses resolve through sys.modules
SPEC.loader.exec_module(N2H)

DM = N2H.design_mod
HM = N2H.harness_mod
Gate = N2H.Gate


def _gate() -> "Gate":
    return Gate("x", "x", ["python-internal:x"], "x")


def _fake_design(tmp_path: Path, model_source: str) -> "DM.Design":
    """A design whose oracle lives in tmp — absolute paths displace REPO_ROOT.

    `REPO_ROOT / "/abs/path"` is `Path("/abs/path")`, which is what lets a
    fixture design point outside the repository without writing into it.
    """
    rtl = tmp_path / "rtl"
    rtl.mkdir()
    (rtl / "secret.py").write_text("WIDTH = 8\n")
    model = tmp_path / "model.py"
    model.write_text(model_source)
    return DM.Design(name="nonesuch", tests=str(tmp_path),
                     rtl_root=str(rtl), build="designs/nonesuch/build",
                     harness={"oracle": str(model)})


# ------------------------------------------------------------- `independent`

def test_an_import_that_resolves_under_the_rtl_root_fails(tmp_path):
    d = _fake_design(tmp_path, "import secret\nTAPS = secret.WIDTH\n")
    gate = _gate()
    N2H._gate_independent(gate, d)
    assert gate.status == "fail"
    assert "secret" in gate.output


def test_a_non_docstring_string_naming_the_build_tree_fails(tmp_path):
    d = _fake_design(tmp_path,
                     'VERILOG = "designs/nonesuch/build/top.v"\n')
    gate = _gate()
    N2H._gate_independent(gate, d)
    assert gate.status == "fail"
    assert "build" in gate.output


def test_a_docstring_naming_the_forbidden_path_passes(tmp_path):
    """fir's oracle SAYS "imports nothing from designs/fir/rtl/" in prose."""
    d = _fake_design(tmp_path, (
        f'"""This module imports nothing from {tmp_path / "rtl"}/."""\n'
        "def golden(c, x):\n"
        f'    """Nor does this read designs/nonesuch/build."""\n'
        "    return [sum(a * b for a, b in zip(c, x))]\n"))
    gate = _gate()
    N2H._gate_independent(gate, d)
    assert gate.status == "ok", gate.output


def test_a_clean_model_passes(tmp_path):
    d = _fake_design(tmp_path, "def golden(c, x):\n    return list(x)\n")
    gate = _gate()
    N2H._gate_independent(gate, d)
    assert gate.status == "ok", gate.output


def test_a_relative_import_is_not_mistaken_for_the_rtl_root(tmp_path):
    """`from . import x` stays inside the model's own tree by construction."""
    d = _fake_design(tmp_path, "from . import helpers  # noqa\n")
    gate = _gate()
    N2H._gate_independent(gate, d)
    assert gate.status == "ok", gate.output


def test_firs_hand_written_oracle_passes_the_independence_gate():
    """The calibration invariant: the worked example passes its own gate."""
    fir = DM.load("fir")
    gate = _gate()
    N2H._gate_independent(gate, fir)
    assert gate.status == "ok", gate.output


# ------------------------------------------------------------------- `bound`

def test_an_unbound_required_role_fails_the_bound_gate(tmp_path):
    """A fresh dataflow design with no bindings: nothing names the sim harness."""
    d = DM.Design(name="nonesuch", tests=str(tmp_path), rtl_root="",
                  build="designs/nonesuch/build", harness_class="dataflow")
    gate = _gate()
    N2H._gate_bound(gate, d)
    assert gate.status == "fail"
    assert "sim-harness" in gate.output


def test_missing_is_not_a_bound_failure(tmp_path):
    """An address whose file is not written yet is the state before generation."""
    d = DM.Design(name="nonesuch", tests=str(tmp_path), rtl_root="",
                  build="designs/nonesuch/build", harness_class="dataflow",
                  harness={"oracle": str(tmp_path / "model.py"),
                           "cycle-reference": str(tmp_path / "model.py"),
                           "stimulus-vocabulary": str(tmp_path / "model.py"),
                           "stimulus-generator": str(tmp_path / "model.py"),
                           "sim-harness": str(tmp_path / "sim.py")})
    gate = _gate()
    N2H._gate_bound(gate, d)
    assert gate.status == "ok", gate.output
    assert "MISSING" in gate.output       # bound, not written — and that is fine
    # bulk-engine is optional: unbound must skip it, not fail it.
    assert "optional, unbound" in gate.output


def test_fir_resolves_every_role_the_generator_owns():
    gate = _gate()
    N2H._gate_bound(gate, DM.load("fir"))
    assert gate.status == "ok", gate.output
    assert "unbound" not in gate.output.replace("optional, unbound", "")


# ------------------------------------------------------------------ the loop

def test_a_compute_design_is_refused_with_its_counterpart_named(capsys):
    assert N2H.main(["--design", "rv32i", "--gate-only"]) == 2
    err = capsys.readouterr().err
    assert "ndf2programs" in err


def test_the_gate_list_resolves_firs_addresses():
    fir = DM.load("fir")
    gates = N2H.gates_for(fir, sys.executable)
    assert [g.key for g in gates] == ["bound", "model", "independent", "selfcheck", "dut"]
    selfcheck = next(g for g in gates if g.key == "selfcheck")
    assert "designs/fir/tests/test_model.py" in selfcheck.cmd
    dut = next(g for g in gates if g.key == "dut")
    assert "designs/fir/tests" in dut.cmd


def test_the_dut_gate_is_na_with_its_reason_when_nothing_is_implemented(tmp_path):
    """`n/a` is a claim, not a skip: the suite is then ndf2rtl's golden gate."""
    d = DM.Design(name="nonesuch", tests=str(tmp_path), rtl_root="", entry="",
                  build="designs/nonesuch/build", harness_class="dataflow")
    gate = Gate("dut", "pytest", ["x", "-m", "pytest"], "x")
    N2H.run_gate(gate, d, sys.executable, {})
    assert gate.status == "na"
    assert "ndf2rtl" in gate.output


def test_green_counts_na_as_settled_and_fail_as_not():
    ok, na, fail = Gate("a", "", [], ""), Gate("b", "", [], ""), Gate("c", "", [], "")
    ok.status, na.status, fail.status = "ok", "na", "fail"
    assert N2H.green([ok, na])
    assert not N2H.green([ok, fail])


def test_the_generator_entry_and_this_script_agree_about_each_other():
    """harness.yaml names the script; the script reads its roles from harness.yaml."""
    manifest = HM.load()
    entry = manifest["generators"][N2H.GENERATOR]
    assert entry.get("script") == "scripts/ndf2harness.py"
    assert (REPO_ROOT / entry["script"]).is_file()
    assert set(N2H.owned_roles(manifest)) == set(entry.get("writes", []))
